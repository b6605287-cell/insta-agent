"""Matn (Gemini) va vizual (Pixabay) bilan karusel va Reels yaratish."""
import io
import json
import os
import tempfile

import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

import media

TOPIC = os.environ.get("TOPIC") or "Shaxs, jamiyat, davlat"
SIZE = (1080, 1350)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = media.FONT_BOLD

CAROUSEL_PROMPT = """Sen O'zbekiston Huquq fani bo'yicha Instagram ta'lim kontenti muallifisan.
Mavzu: {topic}
{revision}
Vazifa: o'zbek tilida (lotin yozuvida) 7 slaydli karusel tayyorla.
Qoidalar:
- Faqat aniq, umumiy huquqiy tushunchalarni yoz. Qonun moddalarini yoki raqamlarni o'ylab topma.
- Har slayd: qisqa sarlavha (5 so'zgacha), 2-3 jumlali matn va query_en (fon rasmi uchun 2-3 so'zli INGLIZCHA qidiruv, masalan "courthouse", "community people").
- Birinchi slayd qiziqtiruvchi savol bo'lsin. Oxirgi slayd: "Mock testda bu savol bor, botda yeching".
- Caption: 2-4 jumla, oxirida chaqiriq. 5-8 ta o'zbekcha hashtag.
Faqat JSON qaytar: {{"caption": "...", "hashtags": ["#..."], "slides": [{{"title": "...", "body": "...", "query_en": "..."}}]}}"""

REEL_PROMPT = """Sen O'zbekiston Huquq fani bo'yicha Instagram Reels ssenariysi muallifisan.
Mavzu: {topic}
{revision}
Vazifa: o'zbek tilida (lotin yozuvida) 30-40 soniyalik Reels ssenariysi yoz.
Qoidalar:
- Faqat aniq, umumiy huquqiy tushunchalar. Qonun moddalari yoki raqamlarni o'ylab topma.
- narration: butun ovoz matni, 60-80 so'z, qiziqtiruvchi boshlanish va "botda yeching" bilan tugash.
- scenes: aynan 5 ta sahna. Har biri: subtitle (40 belgigacha, o'zbekcha, ekranda chiqadi) va query_en (video qidiruv uchun 2-3 so'zli INGLIZCHA ibora).
- Caption: 2-3 jumla. 5-8 ta o'zbekcha hashtag.
Faqat JSON qaytar: {{"caption": "...", "hashtags": ["#..."], "narration": "...", "scenes": [{{"subtitle": "...", "query_en": "..."}}]}}"""


# ---------- Gemini ----------

def _gemini_headers():
    return {"x-goog-api-key": os.environ["GEMINI_API_KEY"]}


def _candidate_models():
    import re
    if os.environ.get("GEMINI_MODEL"):
        return [os.environ["GEMINI_MODEL"]]
    r = requests.get(
        "https://generativelanguage.googleapis.com/v1beta/models",
        params={"pageSize": 1000}, headers=_gemini_headers(), timeout=30,
    )
    r.raise_for_status()
    pat = re.compile(r"^gemini-(\d+(?:\.\d+)?)-flash(-lite)?$")
    found = []
    for m in r.json().get("models", []):
        name = m["name"].removeprefix("models/")
        match = pat.match(name)
        if not match or "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        found.append(((float(match.group(1)), match.group(2) is None), name))
    if not found:
        raise RuntimeError("Gemini'da matnli flash modeli topilmadi")
    return [n for _, n in sorted(found, reverse=True)]


def _gemini_json(prompt):
    last = None
    for model in _candidate_models()[:5]:
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers=_gemini_headers(),
                json={"contents": [{"parts": [{"text": prompt}]}],
                      "generationConfig": {"responseMimeType": "application/json"}},
                timeout=300,
            )
        except requests.exceptions.Timeout:
            last = f"{model}: javob vaqtida kelmadi"
            print(last)
            continue
        if r.status_code in (400, 404, 429, 503):
            last = f"{model}: {r.status_code} {r.text[:300]}"
            print(last)
            continue
        r.raise_for_status()
        print(f"Ishlatildi: {model}")
        return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
    raise RuntimeError(f"Hech bir Gemini modeli ishlamadi. Oxirgi xato: {last}")


def _prompt(template, feedback, prev):
    revision = ""
    if prev:
        revision = (f"Oldingi caption: {prev}\n"
                    f"Admin tahrir fikri (shuni albatta hisobga ol): {feedback or 'umumiy yaxshilash'}\n")
    return template.replace("{topic}", TOPIC).replace("{revision}", revision)


# ---------- Karusel ----------

def _load_fonts():
    try:
        return ImageFont.truetype(FONT_BOLD, 84), ImageFont.truetype(FONT, 52), ImageFont.truetype(FONT, 36)
    except OSError:
        d = ImageFont.load_default()
        return d, d, d


def _wrap(draw, text, font, width):
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if draw.textlength(trial, font=font) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _render_slide(index, total, slide, photo):
    if photo:
        bg = ImageOps.fit(Image.open(io.BytesIO(photo)).convert("RGB"), SIZE)
    else:
        bg = Image.new("RGB", SIZE, (18, 38, 74))
    shade = Image.new("RGBA", SIZE, (10, 20, 45, 190))
    img = Image.alpha_composite(bg.convert("RGBA"), shade).convert("RGB")
    draw = ImageDraw.Draw(img)
    f_title, f_body, f_small = _load_fonts()
    margin = 90
    width = SIZE[0] - 2 * margin
    y = 260
    for line in _wrap(draw, slide["title"], f_title, width):
        draw.text((margin, y), line, font=f_title, fill=(255, 255, 255))
        y += 104
    y += 40
    for line in _wrap(draw, slide["body"], f_body, width):
        draw.text((margin, y), line, font=f_body, fill=(220, 228, 240))
        y += 70
    draw.text((margin, SIZE[1] - 120), f"{index + 1}/{total}", font=f_small, fill=(160, 180, 210))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def carousel(feedback=None, prev=None):
    """Qaytaradi: (data, [png_bytes...])."""
    data = _gemini_json(_prompt(CAROUSEL_PROMPT, feedback, prev))
    slides = data["slides"][:10]
    blobs = []
    for i, s in enumerate(slides):
        photo = media.pixabay_photo(s.get("query_en") or "law")
        blobs.append(_render_slide(i, len(slides), s, photo))
    return data, blobs


# ---------- Reels ----------

def reel(feedback=None, prev=None):
    """Qaytaradi: (data, [mp4_bytes]). Caption'ga musiqa muallifi qo'shiladi."""
    data = _gemini_json(_prompt(REEL_PROMPT, feedback, prev))
    scenes = data["scenes"][:6]
    with tempfile.TemporaryDirectory() as tmp:
        voice = os.path.join(tmp, "voice.mp3")
        with open(voice, "wb") as f:
            f.write(media.tts(data["narration"]))
        per = media.duration(voice) / len(scenes)

        clips = []
        for i, sc in enumerate(scenes):
            query = sc.get("query_en") or "law"
            clip = os.path.join(tmp, f"clip{i}.mp4")
            video = media.pixabay_video(query)
            if video:
                src = os.path.join(tmp, f"src{i}.mp4")
                open(src, "wb").write(video)
                media.make_clip("video", src, per, sc["subtitle"], clip, tmp)
            else:
                photo = media.pixabay_photo(query)
                if photo:
                    src = os.path.join(tmp, f"src{i}.jpg")
                    open(src, "wb").write(photo)
                    media.make_clip("image", src, per, sc["subtitle"], clip, tmp)
                else:
                    media.make_clip("color", None, per, sc["subtitle"], clip, tmp)
            clips.append(clip)

        track = media.jamendo_track("calm")
        music_path = None
        if track:
            music_path = os.path.join(tmp, "music.mp3")
            open(music_path, "wb").write(track["audio"])
            data["caption"] = f"{data['caption']}\n\n🎵 {track['artist']} – {track['name']} (Creative Commons)"

        video_all = os.path.join(tmp, "all.mp4")
        final = os.path.join(tmp, "final.mp4")
        media.concat(clips, video_all, tmp)
        media.mix(video_all, voice, final, music_path)
        with open(final, "rb") as f:
            blob = f.read()
    return data, [blob]
