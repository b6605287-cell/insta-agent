"""Matn (Gemini), AI rasmlar va Pixabay zaxirasi bilan karusel va Reels yaratish."""
import base64
import io
import json
import os
import re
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
- scenes: aynan 5 ta sahna. Sahnalar narration'ning ketma-ket qismlari bo'lsin.
  Birinchi sahnaning text'i narration'ning boshidan boshlansin, oxirgi sahnaning text'i narration'ning oxiri bilan tugasin,
  va text'lar narration'dagi so'zlarni aynan o'zgartirmasdan, ketma-ket, bo'shliqsiz qoplasin.
  Har sahna uchun:
  - text: shu sahnada ovozda aytiladigan narration qismi, aynan narration'dan nusxa olingan (o'zbekcha).
  - visual_en: shu text'dagi ASOSIY fikrni ko'rsatadigan aniq sahna, INGLIZCHA, 1-2 jumla. Abstrakt emas, konkret narsa yoki odam
    (masalan "a judge reading a document in a courtroom, close-up"). Matn, harf, logotip, qonun nomi bo'lmasin.
    Huquqiy mavzu bo'lsa ham rasmda aniq ob'ekt bo'lsin: hujjat, sud zali, odamlar, shartnoma imzolash va hokazo.
  - query_en: zaxira qidiruv uchun 2-3 so'zli INGLIZCHA ibora (visual_en ga mos).
- Caption: 2-3 jumla. 5-8 ta o'zbekcha hashtag.
Faqat JSON qaytar: {{"caption": "...", "hashtags": ["#..."], "narration": "...", "scenes": [{{"text": "...", "visual_en": "...", "query_en": "..."}}]}}"""


# ---------- Gemini (matn) ----------

def _gemini_headers():
    return {"x-goog-api-key": os.environ["GEMINI_API_KEY"]}


def _model_names(must_contain=None, exclude=()):
    """Gemini modellari, eng yangi versiya birinchi. must_contain: nomida bo'lishi kerak bo'lgan so'z."""
    r = requests.get(
        "https://generativelanguage.googleapis.com/v1beta/models",
        params={"pageSize": 1000}, headers=_gemini_headers(), timeout=30,
    )
    r.raise_for_status()
    found = []
    for m in r.json().get("models", []):
        name = m["name"].removeprefix("models/")
        if not name.startswith("gemini-") or "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        if must_contain and must_contain not in name:
            continue
        if any(x in name for x in exclude):
            continue
        ver = re.search(r"gemini-(\d+(?:\.\d+)?)", name)
        found.append(((float(ver.group(1)) if ver else 0.0, "lite" not in name), name))
    return [n for _, n in sorted(found, reverse=True)]


def _text_models():
    if os.environ.get("GEMINI_MODEL"):
        return [os.environ["GEMINI_MODEL"]]
    names = _model_names(exclude=("image", "tts", "live", "embedding", "preview", "exp", "audio", "robotics", "omni"))
    names = [n for n in names if re.match(r"^gemini-\d+(\.\d+)?-flash(-lite)?$", n)]
    if not names:
        raise RuntimeError("Gemini'da matnli flash modeli topilmadi")
    return names


def _gemini_json(prompt):
    last = None
    for model in _text_models()[:5]:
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
        print(f"Matn modeli: {model}")
        return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
    raise RuntimeError(f"Hech bir Gemini modeli ishlamadi. Oxirgi xato: {last}")


def _scene_image(description):
    """Gemini rasm modeli bilan sahna rasmi (PNG bytes) yoki None."""
    prompt = ("Vertical 9:16 portrait composition, cinematic, realistic, high detail. "
              "No text, no letters, no logos, no watermark. Scene: " + description)
    try:
        models = _model_names(must_contain="image")
    except Exception as e:  # noqa: BLE001
        print(f"Rasm modellari ro'yxati olinmadi: {e}")
        return None
    for model in models[:2]:
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers=_gemini_headers(),
                json={"contents": [{"parts": [{"text": prompt}]}],
                      "generationConfig": {"responseModalities": ["IMAGE"]}},
                timeout=180,
            )
        except requests.exceptions.Timeout:
            print(f"{model}: rasm vaqtida kelmadi")
            continue
        if not r.ok:
            print(f"{model}: rasm xatosi {r.status_code} {r.text[:200]}")
            continue
        try:
            for part in r.json()["candidates"][0]["content"]["parts"]:
                if "inlineData" in part:
                    print(f"Rasm modeli: {model}")
                    return base64.b64decode(part["inlineData"]["data"])
        except (KeyError, IndexError, ValueError):
            continue
    return None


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

def _fallback_clip(query, per, out, tmp, i):
    """AI rasm bo'lmasa: Pixabay video, so'ng rasm, so'ng oddiy fon."""
    video = media.pixabay_video(query)
    if video:
        src = os.path.join(tmp, f"fv{i}.mp4")
        with open(src, "wb") as f:
            f.write(video)
        media.make_clip("video", src, per, out)
        return
    photo = media.pixabay_photo(query)
    if photo:
        src = os.path.join(tmp, f"fp{i}.jpg")
        with open(src, "wb") as f:
            f.write(photo)
        media.make_clip("image", src, per, out)
        return
    media.make_clip("color", None, per, out)


def _scene_durations(narration, scenes, alignment, total):
    """Har sahna o'z narration qismi ovozda aytilgan vaqtga teng bo'ladi. Topilmasa None."""
    starts = alignment["character_start_times_seconds"]
    begins, pos = [], 0
    for sc in scenes:
        part = (sc.get("text") or "").strip()
        idx = narration.find(part, pos) if part else -1
        if idx < 0:
            return None
        begins.append(idx)
        pos = idx + len(part)
    begins[0] = 0
    times = [starts[b] if b < len(starts) else total for b in begins] + [total]
    spans = [max(0.5, times[i + 1] - times[i]) for i in range(len(scenes))]
    scale = total / sum(spans)
    return [s * scale for s in spans]


def reel(feedback=None, prev=None):
    """Qaytaradi: (data, [mp4_bytes]). Caption'ga musiqa muallifi qo'shiladi."""
    data = _gemini_json(_prompt(REEL_PROMPT, feedback, prev))
    scenes = data["scenes"][:5]
    with tempfile.TemporaryDirectory() as tmp:
        voice_bytes, alignment = media.tts_with_timestamps(data["narration"])
        voice = os.path.join(tmp, "voice.mp3")
        with open(voice, "wb") as f:
            f.write(voice_bytes)
        total = media.duration(voice)
        durations = _scene_durations(data["narration"], scenes, alignment, total)
        if durations is None:  # sahna matni topilmadi: teng bo'lish
            durations = [total / len(scenes)] * len(scenes)
        chunks = media.subtitle_chunks(alignment)

        clips = []
        for i, sc in enumerate(scenes):
            clip = os.path.join(tmp, f"clip{i}.mp4")
            png = _scene_image(sc.get("visual_en") or sc.get("query_en") or "law")
            if png:
                src = os.path.join(tmp, f"img{i}.png")
                with open(src, "wb") as f:
                    f.write(png)
                media.make_clip("image", src, durations[i], clip)
            else:
                _fallback_clip(sc.get("query_en") or "law", durations[i], clip, tmp, i)
            clips.append(clip)

        track = media.jamendo_track("calm")
        music_path = None
        if track:
            music_path = os.path.join(tmp, "music.mp3")
            with open(music_path, "wb") as f:
                f.write(track["audio"])
            data["caption"] = f"{data['caption']}\n\n🎵 {track['artist']} – {track['name']} (Creative Commons)"

        video_all = os.path.join(tmp, "all.mp4")
        subbed = os.path.join(tmp, "subbed.mp4")
        final = os.path.join(tmp, "final.mp4")
        media.concat(clips, video_all, tmp)
        media.burn_subtitles(video_all, chunks, subbed, tmp)
        media.mix(subbed, voice, final, music_path)
        with open(final, "rb") as f:
            blob = f.read()
    return data, [blob]
