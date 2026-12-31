"""Kontent yaratuvchi: tahrir fikrlarini qayta ishlaydi va har turdan navbatda kamida 2 ta post saqlaydi.

- status = revising: fikr asosida qayta yaratiladi, status = draft (approve.py yuboradi).
- Navbat (draft, pending, editing, revising, approved) 2 tadan kam bo'lsa, yangi post yaratiladi.
Bir yurishda bitta yangi post yaratiladi.
"""
import uuid

import content
import media
from common import db_insert, db_select, db_update

ACTIVE = "in.(draft,pending_approval,editing,revising,approved)"
QUEUE_TARGET = 2


def produce(kind, post_id, version, feedback=None, prev=None):
    if kind == "carousel":
        data, blobs = content.carousel(feedback, prev)
        names, ctype = [f"{i + 1}.png" for i in range(len(blobs))], "image/png"
    else:
        data, blobs = content.reel(feedback, prev)
        names, ctype = ["reel.mp4"], "video/mp4"
    paths = [media.upload(f"{post_id}/v{version}/{n}", b, ctype) for n, b in zip(names, blobs)]
    return data, paths


def handle_revisions():
    for post in db_select("posts", status="eq.revising", select="*"):
        fb = db_select("post_revisions", post_id=f"eq.{post['id']}", applied="eq.false",
                       order="created_at.desc", limit="1", select="id,feedback")
        feedback = fb[0]["feedback"] if fb else None
        data, paths = produce(post["type"], post["id"], post["revision_count"], feedback, post["caption"])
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
    for kind in ("reel", "carousel"):
        if queue_size(kind) < QUEUE_TARGET:
            post_id = str(uuid.uuid4())
            data, paths = produce(kind, post_id, 0)
            db_insert("posts", {
                "id": post_id, "type": kind, "status": "draft",
                "caption": data["caption"], "hashtags": data["hashtags"], "media_paths": paths,
            })
            print(f"Yangi {kind} yaratildi: {post_id}")
            return


if __name__ == "__main__":
    handle_revisions()
    create_one()
