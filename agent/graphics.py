"""Reels kadrlari: sarlavha, ekran mokaplari va chaqiruv kadri. AI rasmsiz, kodda chiziladi."""
import math
import subprocess

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FPS = 30
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
WHITE = (255, 255, 255)
YELLOW = (255, 210, 63)
MUTED = (165, 175, 210)
CARD = (24, 31, 60)
DEVICE = (10, 12, 28)
EDGE = (95, 105, 160)
ACCENTS = [(96, 130, 255), (120, 205, 255), (255, 120, 170), (125, 232, 175)]
TEMPLATES = ("phone", "laptop", "stats", "list", "grid")
HANDLE = "@huquq_tayyorlov"
CTA_TEXT = "Botni bio'dagi havola orqali oching"

_fonts = {}


def _font(bold, size):
    key = (bold, size)
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(FONT_BOLD if bold else FONT, size)
    return _fonts[key]


def _short(text, n=20):
    text = (text or "").strip()
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _background():
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    top, bot = (12, 20, 56), (80, 32, 128)
    for y in range(H):
        t = y / (H - 1)
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    return img


def _centered(d, text, y, size, color=WHITE, bold=False):
    font = _font(bold, size)
    w = d.textlength(text, font=font)
    d.text(((W - w) / 2, y), text, font=font, fill=color, stroke_width=3, stroke_fill=(0, 0, 0))


def _wrap(d, text, font, width):
    lines, line = [], []
    for word in text.split():
        cand = " ".join(line + [word])
        if line and d.textlength(cand, font=font) > width:
            lines.append(line)
            line = [word]
        else:
            line.append(word)
    if line:
        lines.append(line)
    return lines


def _headline_words(d, text, highlight, top, size):
    """Sarlavha so'zlari: har biri alohida RGBA rasm va ekrandagi joyi. Qatorlar '\\n' bilan ajratiladi."""
    font = _font(True, size)
    hl = set((highlight or "").lower().split())
    space = d.textlength(" ", font=font)
    words, y = [], top
    for part in text.split("\n"):
        for line in _wrap(d, part, font, W - 140):
            total = sum(d.textlength(w, font=font) for w in line) + space * (len(line) - 1)
            x = (W - total) / 2
            for w in line:
                color = YELLOW if w.strip(".,!?:;").lower() in hl else WHITE
                l, t, r, b = font.getbbox(w, stroke_width=4)
                img = Image.new("RGBA", (r - l + 8, b - t + 8), (0, 0, 0, 0))
                ImageDraw.Draw(img).text((4 - l, 4 - t), w, font=font, fill=color,
                                         stroke_width=4, stroke_fill=(0, 0, 0, 255))
                words.append((img, int(x + l - 4), int(y + t - 4)))
                x += d.textlength(w, font=font) + space
            y += int(size * 1.17)
    return words


def _rrect(d, box, radius, fill, outline=None, width=0):
    d.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def _phone(d, items, top):
    x0, x1, y0, y1 = 300, 780, top, top + 1120
    _rrect(d, (x0, y0, x1, y1), 70, DEVICE, EDGE, 6)
    y = y0 + 80
    for i, item in enumerate(items[:4]):
        _rrect(d, (x0 + 36, y, x1 - 36, y + 200), 36, CARD)
        d.ellipse((x0 + 66, y + 40, x0 + 126, y + 100), fill=ACCENTS[i])
        d.text((x0 + 150, y + 42), _short(item, 16), font=_font(True, 38), fill=WHITE)
        bar = int((x1 - x0 - 140) * (0.5 + 0.15 * (i % 3)))
        _rrect(d, (x0 + 66, y + 140, x0 + 66 + bar, y + 162), 11, ACCENTS[i])
        y += 240


def _laptop(d, items, top):
    _rrect(d, (130, top, 950, top + 560), 36, DEVICE, EDGE, 6)
    _rrect(d, (60, top + 580, 1020, top + 616), 18, EDGE)
    cards = items[:3] or ["", "", ""]
    for i, item in enumerate(cards):
        x = 170 + i * 250
        _rrect(d, (x, top + 60, x + 220, top + 500), 28, CARD)
        d.text((x + 24, top + 90), _short(item, 10), font=_font(True, 30), fill=WHITE)
        points = [(x + 30 + k * 32, top + 460 - (k * 37 + i * 53) % 220) for k in range(6)]
        d.line(points, fill=ACCENTS[i], width=8, joint="curve")


def _stats(d, items, top):
    _rrect(d, (90, top, 990, top + 1100), 48, DEVICE, EDGE, 5)
    y = top + 90
    for i, item in enumerate(items[:4]):
        d.text((140, y), _short(item, 26), font=_font(True, 44), fill=WHITE)
        _rrect(d, (140, y + 80, 940, y + 120), 20, CARD)
        fill = int(800 * (0.35 + 0.2 * ((i * 2) % 3)))
        _rrect(d, (140, y + 80, 140 + fill, y + 120), 20, ACCENTS[i])
        y += 230


def _list(d, items, top):
    y = top
    for i, item in enumerate(items[:4]):
        _rrect(d, (100, y, 980, y + 180), 40, CARD, EDGE, 3)
        d.text((150, y + 60), _short(item, 22), font=_font(True, 44), fill=WHITE)
        _rrect(d, (830, y + 60, 920, y + 120), 30, ACCENTS[i])
        d.ellipse((872, y + 66, 912, y + 106), fill=WHITE)
        y += 230


def _grid(d, items, top):
    cells = items[:6] + [""] * (6 - len(items[:6]))
    for i, item in enumerate(cells):
        col, row = i % 2, i // 2
        x = 130 + col * 400
        y = top + row * 340
        _rrect(d, (x, y, x + 320, y + 290), 56, CARD, EDGE, 3)
        d.ellipse((x + 110, y + 40, x + 210, y + 140), fill=ACCENTS[i % 4])
        d.text((x + 30, y + 180), _short(item, 14), font=_font(True, 36), fill=WHITE)


MOCKUPS = {"phone": _phone, "laptop": _laptop, "stats": _stats, "list": _list, "grid": _grid}


def scene_assets(headline, highlight, template, items):
    """Sahna: base (fon + sarlavha bo'lmagan qism), words (sarlavha so'zlari), overlay (mokap)."""
    base = _background()
    d = ImageDraw.Draw(base)
    _centered(d, HANDLE, 90, 40, MUTED)
    words = _headline_words(d, headline, highlight, 200, 92)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    MOCKUPS.get(template, _phone)(ImageDraw.Draw(overlay), list(items or []), 720)
    return {"base": base, "words": words, "overlay": overlay}


def cta_assets():
    base = _background()
    d = ImageDraw.Draw(base)
    _centered(d, HANDLE, 90, 40, MUTED)
    words = _headline_words(d, "Huquqni\nbilib oling!", "bilib oling!", 560, 110)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    _rrect(od, (120, 1000, 960, 1200), 60, YELLOW)
    _centered(od, "Botga kirish", 1040, 72, (20, 20, 40), True)
    _centered(od, CTA_TEXT, 1420, 44, WHITE)
    return {"base": base, "words": words, "overlay": overlay}


def _ease(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def render_clip(assets, seconds, out, start=0.25, rise=180, word_gap=0.12, bob=7, fade_in=False):
    """Animatsiyali klip. Sarlavha so'zlari birma-bir chiqadi, overlay (mokap) yuqoridan ochilib suzadi.
    fade_in: birinchi klip uchun qora fondan paydo bo'lish. Kadrlar Pillow'da chiziladi, ffmpeg'ga stdin orqali."""
    base = assets["base"]
    layer = assets["overlay"]
    words = assets["words"]
    top, bottom = layer.getbbox()[1], layer.getbbox()[3]
    alpha = layer.getchannel("A")
    frames = max(1, int(round(seconds * FPS)))
    cmd = ["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast",
           "-pix_fmt", "yuv420p", out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    black = Image.new("RGB", (W, H), (0, 0, 0))
    try:
        for i in range(frames):
            t = i / FPS
            frame = base.copy()
            for k, (img, x, y) in enumerate(words):
                wp = _ease((t - 0.1 - k * word_gap) / 0.3)
                if wp <= 0:
                    continue
                wimg = img.copy()
                wimg.putalpha(img.getchannel("A").point(lambda a, p=wp: int(a * p)))
                frame.paste(wimg, (x, y + int(36 * (1 - wp))), wimg)
            mt = t - start
            if mt > 0:
                p = _ease(mt / 1.0)
                vis = top + int((bottom - top) * p) + 1
                piece = layer.crop((0, 0, W, min(H, vis)))
                fade = _ease(mt / 0.4)
                piece.putalpha(alpha.crop((0, 0, W, min(H, vis))).point(lambda a, f=fade: int(a * f)))
                y = int(rise * (1 - _ease(mt / 0.6)))
                if p >= 1:
                    y += int(bob * math.sin(2 * math.pi * t / 2.6))
                frame.paste(piece, (0, y), piece)
            if fade_in:
                frame = Image.blend(black, frame, min(1.0, t / 0.2))
            proc.stdin.write(frame.tobytes())
    finally:
        proc.stdin.close()
        err = proc.stderr.read()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg xatosi: " + err.decode(errors="ignore")[-800:])
