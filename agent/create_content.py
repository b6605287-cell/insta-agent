"""Kontent yaratuvchi: tahrir fikrlarini qayta ishlaydi va har turdan navbatda kamida 2 ta post saqlaydi.

- status = revising: fikr asosida qayta yaratiladi, status = draft (approve.py yuboradi).
- Navbat (draft, pending, editing, revising, approved) 2 tadan kam bo'lsa, yangi post yaratiladi.
Bir yurishda bitta yangi post yaratiladi.
"""
import uuid

import content
import media
from common import ADMIN_ID, db_insert, db_select, db_update, tg

ACTIVE = "in.(draft,pending_approval,editing,revising,approved)"
QUEUE_TARGET = 2


def produce(kind, post_id, version, feedback=None, prev=None, brief=None):
    if kind == "carousel":
        data, blobs = content.carousel(feedback, prev)
        names, ctype = [f"{i + 1}.png" for i in range(len(blobs))], "image/png"
    else:
        data, blobs = content.reel(feedback, prev, brief)
        names, ctype = ["reel.mp4"], "video/mp4"
    paths = [media.upload(f"{post_id}/v{version}/{n}", b, ctype) for n, b in zip(names, blobs)]
    return data, paths


def handle_revisions():
    for post in db_select("posts", status="eq.revising", select="*"):
        fb = db_select("post_revisions", post_id=f"eq.{post['id']}", applied="eq.false",
                       order="created_at.desc", limit="1", select="id,feedback")
        feedback = fb[0]["feedback"] if fb else None
        brief = None
        if post["type"] == "reel":
            req = db_select("reel_requests", post_id=f"eq.{post['id']}", select="brief")
            brief = req[0]["brief"] if req else None
        data, paths = produce(post["type"], post["id"], post["revision_count"], feedback, post["caption"], brief)
        db_update("posts", post["id"], {
            "caption": data["caption"], "hashtags": data["hashtags"],
            "media_paths": paths, "status": "draft",
        })
        if fb:
            db_update("post_revisions", fb[0]["id"], {"applied": True})
        print(f"Qayta yaratildi: {post['id']}")


def queue_size(kind):
    return len(db_select("posts", type=f"eq.{kind}", status=ACTIVE, select="id"))


def create_one():
    """Karusel navbatini to'ldiradi. Reels admin ma'lumotidan alohida yaratiladi (create_reel_from_request)."""
    if queue_size("carousel") < QUEUE_TARGET:
        post_id = str(uuid.uuid4())
        data, paths = produce("carousel", post_id, 0)
        db_insert("posts", {
            "id": post_id, "type": "carousel", "status": "draft",
            "caption": data["caption"], "hashtags": data["hashtags"], "media_paths": paths,
        })
        print(f"Yangi carousel yaratildi: {post_id}")


def create_reel_from_request():
    """Admin ma'lumot yuborgan bo'lsa, shu asosida reels yaratadi va tasdiqlashga yuboradi."""
    reqs = db_select("reel_requests", status="eq.answered", select="*", order="answered_at.asc", limit="1")
    if not reqs:
        return
    req = reqs[0]
    post_id = str(uuid.uuid4())
    try:
        data, paths = produce("reel", post_id, 0, brief=req["brief"])
    except Exception as e:  # noqa: BLE001
        db_update("reel_requests", req["id"], {"status": "asked"})
        tg("sendMessage", chat_id=ADMIN_ID,
           text=f"⚠️ Reels yaratishda xato bo'ldi:\n{str(e)[:300]}\n\nMa'lumotni qayta yuboring.")
        print(f"Reels xatosi: {e}")
        return
    db_insert("posts", {
        "id": post_id, "type": "reel", "status": "draft",
        "caption": data["caption"], "hashtags": data["hashtags"], "media_paths": paths,
    })
    db_update("reel_requests", req["id"], {"status": "done", "post_id": post_id})
    print(f"Yangi reel yaratildi: {post_id}")


if __name__ == "__main__":
    handle_revisions()
    create_one()
    create_reel_from_request()
