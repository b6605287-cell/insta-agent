"""Tashqi xizmatlar va media yordamchilari: Pixabay, ElevenLabs, Jamendo, Supabase Storage, ffmpeg."""
import os
import random
import subprocess

import requests

from common import SB_KEY, SB_URL

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
VIDEO_CHAIN = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30"
VOICE_ID = os.environ.get("ELEVEN_VOICE_ID", "xYNr7ASOv9x4zO9QtMy8")  # Akmal - Reels and Shorts


def _run(cmd):
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        raise RuntimeError("ffmpeg xatosi: " + e.stderr.decode(errors="ignore")[-800:])


# ---------- Pixabay (rasm va video) ----------

def _pix(endpoint, **params):
    r = requests.get(
        f"https://pixabay.com/api/{endpoint}",
        params={"key": os.environ["PIXABAY_API_KEY"], "safesearch": "true", "per_page": 10, **params},
        timeout=30,
    )
    r.raise_for_status()
    return r.json().get("hits", [])


def pixabay_photo(query):
    hits = _pix("", q=query, image_type="photo", orientation="vertical")
    if not hits:
        return None
    return requests.get(random.choice(hits)["largeImageURL"], timeout=60).content


def pixabay_video(query):
    hits = _pix("videos/", q=query)
    random.shuffle(hits)
    for h in hits:
        v = h["videos"].get("medium") or h["videos"].get("small")
        if v and v.get("url") and v.get("height", 0) >= v.get("width", 0):
            return requests.get(v["url"], timeout=120).content
    return None


# ---------- ElevenLabs (ovoz) ----------

def tts(text):
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}",
        params={"output_format": "mp3_44100_128"},
        headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"], "Content-Type": "application/json"},
        json={"text": text, "model_id": os.environ.get("ELEVEN_MODEL", "eleven_v4")},
        timeout=300,
    )
    r.raise_for_status()
    return r.content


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


def make_clip(kind, src, seconds, subtitle, out, tmp):
    """kind: 'video' | 'image' | 'color'. 1080x1920, ustida matn bilan."""
    sub = os.path.join(tmp, os.path.basename(out) + ".txt")
    with open(sub, "w", encoding="utf-8") as f:
        f.write(subtitle)
    vf = (
        f"{VIDEO_CHAIN},drawtext=fontfile={FONT_BOLD}:textfile={sub}:fontsize=58:fontcolor=white"
        f":box=1:boxcolor=black@0.55:boxborderw=24:x=(w-text_w)/2:y=h*0.72"
    )
    if kind == "video":
        inp = ["-stream_loop", "-1", "-i", src]
    elif kind == "image":
        inp = ["-loop", "1", "-i", src]
    else:
        inp = ["-f", "lavfi", "-i", f"color=c=0x122648:s=1080x1920:d={seconds:.2f}"]
    _run(["ffmpeg", "-y", *inp, "-t", f"{seconds:.2f}", "-an", "-vf", vf,
          "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", out])


def concat(clips, out, tmp):
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        for c in clips:
            f.write(f"file '{c}'\n")
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out])


def mix(video, voice, out, music=None):
    """Ovoz asosiy, musiqa past ovozda (agar bo'lsa)."""
    if music:
        cmd = ["ffmpeg", "-y", "-i", video, "-i", voice, "-stream_loop", "-1", "-i", music,
               "-filter_complex", "[2:a]volume=0.12[m];[1:a][m]amix=inputs=2:duration=first:dropout_transition=2[a]",
               "-map", "0:v", "-map", "[a]"]
    else:
        cmd = ["ffmpeg", "-y", "-i", video, "-i", voice, "-map", "0:v", "-map", "1:a"]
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
