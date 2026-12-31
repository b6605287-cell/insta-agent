"""Karusel postini Gemini yordamida yaratadi yoki tahrir fikriga ko'ra qayta yaratadi.

- Agar tahrirda (status = revising) post bo'lsa: fikr asosida qayta yaratiladi, status = draft.
- Aks holda, faol (kutilayotgan/tasdiqlangan) post bo'lmasa, yangi karusel yaratiladi.
"""
import io
import json
import os
import re
import uuid

import requests
from PIL import Image, ImageDraw, ImageFont

from common import HEADERS, SB_KEY, SB_URL, db_insert, db_select, db_update

TOPIC = os.environ.get("TOPIC") or "Shaxs, jamiyat, davlat"
SIZE = (1080, 1350)
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

PROMPT = """Sen O'zbekiston Huquq fani bo'yicha Instagram ta'lim kontenti muallifisan.
Mavzu: {topic}
{revision}
Vazifa: o'zbek tilida (lotin yozuvida) 7 slaydli karusel tayyorla.
Qoidalar:
- Faqat aniq, umumiy huquqiy tushunchalarni yoz. Qonun moddalarini yoki raqamlarni o'ylab topma.
- Har slayd: qisqa sarlavha (5 so'zgacha) va 2-3 jumlali matn.
- Birinchi slayd qiziqtiruvchi savol bo'lsin. Oxirgi slayd: "Mock testda bu savol bor, botda yeching".
- Caption: 2-4 jumla, oxirida chaqiriq.
- 5-8 ta hashtag, o'zbekcha va huquqqa oid.
Faqat JSON qaytar: {{"caption": "...", "hashtags": ["#..."], "slides": [{{"title": "...", "body": "..."}}]}}"""


TEXT_MODEL = re.compile(r"^gemini-(\d+(?:\.\d+)?)-flash(-lite)?$")


def gemini_headers():
    return {"x-goog-api-key": os.environ["GEMINI_API_KEY"]}


def candidate_models():
    """Matnli 'gemini-<versiya>-flash' modellari, eng yangisi birinchi. GEMINI_MODEL berilsa — faqat o'sha."""
    if os.environ.get("GEMINI_MODEL"):
        return [os.environ["GEMINI_MODEL"]]
    r = requests.get(
        "https://generativelanguage.googleapis.com/v1beta/models",
        params={"pageSize": 1000},
        headers=gemini_headers(),
        timeout=30,
    )
    r.raise_for_status()
    found = []
    for m in r.json().get("models", []):
        name = m["name"].removeprefix("models/")
        match = TEXT_MODEL.match(name)
        if not match or "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        # Versiya bo'yicha, bir xil versiyada oddiy flash lite'dan oldin
        found.append(((float(match.group(1)), match.group(2) is None), name))
    if not found:
        raise RuntimeError("Gemini'da matnli flash modeli topilmadi")
    return [name for _, name in sorted(found, reverse=True)]


def generate(feedback=None, previous_caption=None):
    revision = ""
    if previous_caption:
        revision = (
            f"Oldingi caption: {previous_caption}\n"
            f"Admin tahrir fikri (shuni albatta hisobga ol): {feedback or 'umumiy yaxshilash'}\n"
        )
    prompt = PROMPT.replace("{topic}", TOPIC).replace("{revision}", revision)
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    last_error = None
    for model in candidate_models()[:5]:
        print(f"Gemini modeli urinilmoqda: {model}")
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers=gemini_headers(),
            json=body,
            timeout=120,
        )
        if r.status_code in (400, 404, 429, 503):
            # Bu model mavjud emas yoki limiti tugagan: keyingisini sinaymiz
            last_error = f"{model}: {r.status_code} {r.text[:300]}"
            print(last_error)
            continue
        r.raise_for_status()
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        print(f"Ishlatildi: {model}")
        return json.loads(text)
    raise RuntimeError(f"Hech bir Gemini modeli ishlamadi. Oxirgi xato: {last_error}")


def load_fonts():
    try:
        return (
            ImageFont.truetype(FONT_BOLD, 84),
            ImageFont.truetype(FONT, 52),
            ImageFont.truetype(FONT, 36),
        )
    except OSError:
        d = ImageFont.load_default()
        return d, d, d


def wrap(draw, text, font, width):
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


def render_slide(index, total, slide):
    img = Image.new("RGB", SIZE, (18, 38, 74))
    draw = ImageDraw.Draw(img)
    f_title, f_body, f_small = load_fonts()
    margin = 90
    width = SIZE[0] - 2 * margin

    y = 260
    for line in wrap(draw, slide["title"], f_title, width):
        draw.text((margin, y), line, font=f_title, fill=(255, 255, 255))
        y += 104
    y += 40
    for line in wrap(draw, slide["body"], f_body, width):
        draw.text((margin, y), line, font=f_body, fill=(220, 228, 240))
        y += 70
    draw.text((margin, SIZE[1] - 120), f"{index + 1}/{total}", font=f_small, fill=(160, 180, 210))

    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def upload(path, data):
    r = requests.post(
        f"{SB_URL}/storage/v1/object/media/{path}",
        data=data,
        headers={
            "apikey": SB_KEY,
            "Authorization": f"Bearer {SB_KEY}",
            "Content-Type": "image/png",
            "x-upsert": "true",
        },
        timeout=60,
    )
    r.raise_for_status()
    return path


def build_media(post_id, version, slides):
    paths = []
    for i, slide in enumerate(slides):
        path = f"{post_id}/v{version}/{i + 1}.png"
        upload(path, render_slide(i, len(slides), slide))
        paths.append(path)
    return paths


def main():
    revising = db_select("posts", status="eq.revising", select="*")
    if revising:
        post = revising[0]
        fb = db_select(
            "post_revisions",
            post_id=f"eq.{post['id']}",
            applied="eq.false",
            order="created_at.desc",
            limit="1",
            select="id,feedback",
        )
        feedback = fb[0]["feedback"] if fb else None
        data = generate(feedback=feedback, previous_caption=post["caption"])
        slides = data["slides"][:10]
        paths = build_media(post["id"], post["revision_count"], slides)
        db_update("posts", post["id"], {
            "caption": data["caption"],
            "hashtags": data["hashtags"],
            "media_paths": paths,
            "status": "draft",
        })
        if fb:
            db_update("post_revisions", fb[0]["id"], {"applied": True})
        print(f"Qayta yaratildi: {post['id']}")
        return

    active = db_select(
        "posts",
        status="in.(draft,pending_approval,editing,approved,publishing)",
        select="id",
    )
    if active:
        print("Faol post bor, yangisi kerak emas")
        return

    data = generate()
    post_id = str(uuid.uuid4())
    slides = data["slides"][:10]
    paths = build_media(post_id, 0, slides)
    db_insert("posts", {
        "id": post_id,
        "type": "carousel",
        "status": "draft",
        "caption": data["caption"],
        "hashtags": data["hashtags"],
        "media_paths": paths,
    })
    print(f"Yangi karusel yaratildi: {post_id}")


if __name__ == "__main__":
    main()
