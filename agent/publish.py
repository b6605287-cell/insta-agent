"""Tasdiqlangan postlarni Instagram'ga joylaydi (Reels yoki karusel).

Ishlatiladigan Graph API: Facebook Login (graph.facebook.com) orqali Instagram.
"""
import os
import time
from datetime import datetime, timedelta, timezone

import requests

from common import cfg_get, db_select, db_update

GRAPH = "https://graph.facebook.com/v23.0"
IG_USER_ID = os.environ["INSTAGRAM_USER_ID"]


def ig(method, path, **params):
    params["access_token"] = cfg_get("ig_token") or os.environ["INSTAGRAM_ACCESS_TOKEN"]
    r = requests.request(method, f"{GRAPH}/{path}", params=params, timeout=60)
    if not r.ok:
        raise RuntimeError(f"Instagram xatosi: {r.text}")
    return r.json()


def wait_ready(container_id):
    for _ in range(60):  # ~10 daqiqa
        status = ig("GET", container_id, fields="status_code")["status_code"]
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Konteyner holati: {status}")
        time.sleep(10)
    raise RuntimeError("Konteyner tayyor bo'lishi kutilgan vaqtdan oshdi")


def publish_post(post):
    caption = f"{post['caption']}\n\n{' '.join(post.get('hashtags') or [])}".strip()
    urls = [f"{os.environ['SUPABASE_URL'].rstrip('/')}/storage/v1/object/public/media/{p}" for p in post["media_paths"]]

    if post["type"] == "reel":
        container = ig("POST", f"{IG_USER_ID}/media", media_type="REELS", video_url=urls[0], caption=caption, share_to_feed="true")["id"]
        wait_ready(container)
    else:
        children = []
        for url in urls[:10]:
            child = ig("POST", f"{IG_USER_ID}/media", image_url=url, is_carousel_item="true")["id"]
            wait_ready(child)
            children.append(child)
        container = ig("POST", f"{IG_USER_ID}/media", media_type="CAROUSEL", children=",".join(children), caption=caption)["id"]
        wait_ready(container)

    return ig("POST", f"{IG_USER_ID}/media_publish", creation_id=container)["id"]


TZ = timezone(timedelta(hours=5))  # Toshkent
REEL_DAYS = {0, 2, 4, 6}      # Du, Chor, Juma, Yak
CAROUSEL_DAYS = {1, 3, 5}     # Se, Pay, Shan
SLOT_HOUR = 20                # 20:00 Toshkent


def kinds_due(now):
    if now.hour != SLOT_HOUR:
        return []
    kinds = []
    if now.weekday() in REEL_DAYS:
        kinds.append("reel")
    if now.weekday() in CAROUSEL_DAYS:
        kinds.append("carousel")
    return kinds


def already_published_today(kind, now):
    start = now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    rows = db_select("posts", type=f"eq.{kind}", status="in.(published,publishing)",
                     updated_at=f"gte.{start}", select="id", limit="1")
    return bool(rows)


def publish_one(kind):
    rows = db_select("posts", type=f"eq.{kind}", status="eq.approved", select="*",
                     order="created_at.asc", limit="1")
    if not rows:
        print(f"Tasdiqlangan {kind} yo'q")
        return
    post = rows[0]
    db_update("posts", post["id"], {"status": "publishing", "updated_at": datetime.now(timezone.utc).isoformat()})
    try:
        media_id = publish_post(post)
        db_update("posts", post["id"], {"status": "published", "instagram_media_id": media_id,
                                        "updated_at": datetime.now(timezone.utc).isoformat()})
        print(f"Joylandi: {post['id']} -> {media_id}")
    except Exception as e:  # noqa: BLE001
        db_update("posts", post["id"], {"status": "failed", "error": str(e)[:1000]})
        print(f"Xato: {post['id']}: {e}")


def main():
    now = datetime.now(TZ)
    if os.environ.get("FORCE_PUBLISH") == "1":
        kinds = ["reel", "carousel"]  # qo'lda ishga tushirilganda darhol
    else:
        kinds = [k for k in kinds_due(now) if not already_published_today(k, now)]
    for kind in kinds:
        publish_one(kind)


if __name__ == "__main__":
    main()
