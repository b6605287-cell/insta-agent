"""Tashqi xizmatlar va media yordamchilari: Pixabay, ElevenLabs, Jamendo, Supabase Storage, ffmpeg."""
import base64
import os
import random
import subprocess

import requests

from common import SB_KEY, SB_URL

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
VIDEO_CHAIN = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30"
VOICE_ID = os.environ.get("ELEVEN_VOICE_ID", "xYNr7ASOv9x4zO9QtMy8")  # Akmal - Reels and Shorts
FPS = 30


def _run(cmd):
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        raise RuntimeError("ffmpeg xatosi: " + e.stderr.decode(errors="ignore")[-800:])


# ---------- Pixabay (zaxira: rasm va video) ----------

def _pix(endpoint, **params):
    r = requests.get(
        f"https://pixabay.com/api/{endpoint}",
        params={"key": os.environ["PIXABAY_API_KEY"], "safesearch": "true", "per_page": 10, **params},
        timeout=30,
    )
    r.raise_for_status()
    return r.json().get("hits", [])


def pixabay_photo(query):
    """Vertikal foto (bytes) yoki None. Yuklab olingan javob haqiqiy rasm ekanini tekshiradi."""
    hits = _pix("", q=query, image_type="photo", orientation="vertical")
    random.shuffle(hits)
    for hit in hits[:3]:
        r = requests.get(hit["largeImageURL"], timeout=60)
        ctype = r.headers.get("content-type", "")
        if r.ok and ctype.startswith("image/"):
            return r.content
        print(f"Pixabay rasm yuklanmadi: {r.status_code} {ctype}")
    return None


def pixabay_video(query):
    hits = _pix("videos/", q=query)
    random.shuffle(hits)
    for h in hits:
        v = h["videos"].get("medium") or h["videos"].get("small")
        if v and v.get("url") and v.get("height", 0) >= v.get("width", 0):
            return requests.get(v["url"], timeout=120).content
    return None


# ---------- ElevenLabs (ovoz + vaqt belgilari) ----------

def tts_with_timestamps(text):
    """(mp3 bytes, alignment) qaytaradi. alignment: belgilar va ularning boshlanish/tugash vaqtlari."""
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}/with-timestamps",
        params={"output_format": "mp3_44100_128"},
        headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"], "Content-Type": "application/json"},
        json={"text": text, "model_id": os.environ.get("ELEVEN_MODEL", "eleven_v4")},
        timeout=300,
    )
    r.raise_for_status()
    body = r.json()
    return base64.b64decode(body["audio_base64"]), body["alignment"]


def subtitle_chunks(alignment, max_chars=26):
    """Belgilar vaqtidan so'zlarni yig'ib, ekranga sig'adigan qatorlar (start, end, matn) ro'yxatini tuzadi."""
    words = []
    cur, ws, we = "", None, None
    for ch, s, e in zip(alignment["characters"], alignment["character_start_times_seconds"],
                        alignment["character_end_times_seconds"]):
        if ch.isspace():
            if cur:
                words.append((cur, ws, we))
                cur = ""
            continue
        if not cur:
            ws = s
        cur += ch
        we = e
    if cur:
        words.append((cur, ws, we))

    lines, line, ls, le = [], [], None, None
    for w, s, e in words:
        candidate = " ".join(line + [w])
        if line and len(candidate) > max_chars:
            lines.append((ls, le, " ".join(line)))
            line = []
        if not line:
            ls = s
        line.append(w)
        le = e
    if line:
        lines.append((ls, le, " ".join(line)))

    # Har qator oxiri keyingi qatorning boshiga yetsin (bo'shliqsiz)
    for i in range(len(lines) - 1):
        s, _, t = lines[i]
        lines[i] = (s, lines[i + 1][0], t)
    return lines


# ---------- Jamendo (CC musiqa) ----------

def jamendo_track(mood="calm"):
    """Yuklab olishga ruxsat berilgan birinchi CC treki (yoki None). Muallif va nomi caption uchun."""
    r = requests.get(
        "https://api.jamendo.com/v3.0/tracks/",
        params={
            "client_id": os.environ["JAMENDO_API_KEY"],
            "format": "json",
            "limit": 20,
            "tags": mood,
            "order": "popularity_week",
        },
        timeout=30,
    )
    r.raise_for_status()
    for t in r.json().get("results", []):
        if t.get("audiodownload_allowed") and t.get("audiodownload"):
            audio = requests.get(t["audiodownload"], timeout=120).content
            return {"audio": audio, "name": t.get("name", ""), "artist": t.get("artist_name", "")}
    return None


# ---------- ffmpeg ----------

def duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path],
        capture_output=True, text=True, check=True,
    ).stdout
    return float(out.strip())


def make_clip(kind, src, seconds, out):
    """kind: 'image' (AI rasm, sekin zoom) | 'video' (stok video) | 'color' (zaxira fon). 1080x1920."""
    frames = max(1, int(round(seconds * FPS)))
    if kind == "image":
        vf = (
            "scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,"
            f"zoompan=z='min(zoom+0.0012,1.2)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"s=1080x1920:fps={FPS},setsar=1,format=yuv420p"
        )
        _run(["ffmpeg", "-y", "-i", src, "-vf", vf, "-frames:v", str(frames),
              "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", out])
        return
    if kind == "video":
        inp = ["-stream_loop", "-1", "-i", src]
    else:
        inp = ["-f", "lavfi", "-i", f"color=c=0x122648:s=1080x1920:d={seconds:.2f}"]
    _run(["ffmpeg", "-y", *inp, "-t", f"{seconds:.2f}", "-an", "-vf", VIDEO_CHAIN,
          "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", out])


def make_animated_clip(base, overlay, seconds, out, start=0.25, rise=160, fade=0.5):
    """Fon (sekin zoom) ustida overlay pastdan ko'tarilib, asta paydo bo'ladi."""
    frames = max(1, int(round(seconds * FPS)))
    fc = (
        f"[0:v]scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,"
        f"zoompan=z='min(zoom+0.0012,1.2)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"s=1080x1920:fps={FPS},setsar=1,format=yuv420p[b];"
        f"[1:v]fps={FPS},format=rgba,fade=t=in:st={start}:d={fade}:alpha=1[o];"
        f"[b][o]overlay=x=0:y='if(lt(t,{start}),{rise},if(lt(t,{start}+{fade}),{rise}*(1-(t-{start})/{fade}),0))'"
        f":shortest=1,format=yuv420p[v]"
    )
    _run(["ffmpeg", "-y", "-loop", "1", "-i", base, "-loop", "1", "-i", overlay,
          "-filter_complex", fc, "-map", "[v]", "-frames:v", str(frames),
          "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", out])


def concat(clips, out, tmp):
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        for c in clips:
            f.write(f"file '{c}'\n")
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out])


def burn_subtitles(video, chunks, out, tmp):
    """Har bir qatorni o'z vaqtida video ustiga yozadi."""
    if not chunks:
        _run(["ffmpeg", "-y", "-i", video, "-c", "copy", out])
        return
    filters = []
    for i, (s, e, text) in enumerate(chunks):
        txt = os.path.join(tmp, f"sub{i}.txt")
        with open(txt, "w", encoding="utf-8") as f:
            f.write(text)
        filters.append(
            f"drawtext=fontfile={FONT_BOLD}:textfile={txt}:fontsize=60:fontcolor=white"
            f":box=1:boxcolor=black@0.55:boxborderw=22:x=(w-text_w)/2:y=h*0.88"
            f":enable='between(t,{s:.2f},{e:.2f})'"
        )
    _run(["ffmpeg", "-y", "-i", video, "-vf", ",".join(filters),
          "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "copy", out])


def mix(video, voice, out, music=None):
    """Ovoz asosiy, musiqa past ovozda (agar bo'lsa)."""
    if music:
        cmd = ["ffmpeg", "-y", "-i", video, "-i", voice, "-stream_loop", "-1", "-i", music,
               "-filter_complex", "[1:a]apad[v];[2:a]volume=0.12[m];[v][m]amix=inputs=2:duration=first:dropout_transition=2[a]",
               "-map", "0:v", "-map", "[a]"]
    else:
        cmd = ["ffmpeg", "-y", "-i", video, "-i", voice, "-filter_complex", "[1:a]apad[a]", "-map", "0:v", "-map", "[a]"]
    _run(cmd + ["-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", out])


# ---------- Supabase Storage ----------

def upload(path, data, content_type):
    r = requests.post(
        f"{SB_URL}/storage/v1/object/media/{path}",
        data=data,
        headers={
            "apikey": SB_KEY,
            "Authorization": f"Bearer {SB_KEY}",
            "Content-Type": content_type,
            "x-upsert": "true",
        },
        timeout=300,
    )
    r.raise_for_status()
    return path
