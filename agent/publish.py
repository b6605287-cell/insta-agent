"""Tasdiqlangan postlarni Instagram'ga joylaydi (Reels yoki karusel).

Ishlatiladigan Graph API: Facebook Login (graph.facebook.com) orqali Instagram.
"""
import os
import time
from datetime import datetime, timezone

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


def due(post, now):
    return post.get("scheduled_at") is None or datetime.fromisoformat(post["scheduled_at"]) <= now


def main():
    now = datetime.now(timezone.utc)
    for post in db_select("posts", status="eq.approved", select="*"):
        if not due(post, now):
            continue
        db_update("posts", post["id"], {"status": "publishing"})
        try:
            media_id = publish_post(post)
            db_update("posts", post["id"], {"status": "published", "instagram_media_id": media_id})
            print(f"Joylandi: {post['id']} -> {media_id}")
        except Exception as e:  # noqa: BLE001
            db_update("posts", post["id"], {"status": "failed", "error": str(e)[:1000]})
            print(f"Xato: {post['id']}: {e}")


if __name__ == "__main__":
    main()
