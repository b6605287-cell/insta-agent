"""Tasdiqlash oqimi: yangi qoralamalarni adminga yuboradi va tugmalarga javob beradi.

Har 15 daqiqada GitHub Actions tomonidan ishga tushadi (getUpdates offset bilan).
"""
from common import ADMIN_ID, cfg_get, cfg_set, db_insert, db_select, db_update, public_media_url, tg


def caption_text(post):
    tags = " ".join(post.get("hashtags") or [])
    when = post.get("scheduled_at") or "vaqt belgilanmagan"
    return f"📝 {post['type'].upper()} · {when}\n\n{post['caption']}\n\n{tags}".strip()


def buttons(post_id):
    return {
        "inline_keyboard": [[
            {"text": "✅ Tasdiqlash", "callback_data": f"ok:{post_id}"},
            {"text": "❌ Rad etish", "callback_data": f"no:{post_id}"},
            {"text": "✏️ Tahrirlash", "callback_data": f"ed:{post_id}"},
        ]]
    }


def send_preview(post):
    urls = [public_media_url(p) for p in post["media_paths"]]
    if post["type"] == "reel":
        msg = tg(
            "sendVideo",
            chat_id=ADMIN_ID,
            video=urls[0],
            caption=caption_text(post)[:1024],
            reply_markup=buttons(post["id"]),
        )
    else:
        # Karuselda media guruhga tugma qo'yib bo'lmaydi: rasmlar, so'ng tugmali xabar.
        tg("sendMediaGroup", chat_id=ADMIN_ID, media=[{"type": "photo", "media": u} for u in urls[:10]])
        msg = tg(
            "sendMessage",
            chat_id=ADMIN_ID,
            text=caption_text(post)[:4096],
            reply_markup=buttons(post["id"]),
        )
    db_update("posts", post["id"], {"status": "pending_approval", "telegram_message_id": msg["message_id"]})


def on_callback(cb):
    tg("answerCallbackQuery", callback_query_id=cb["id"])
    action, post_id = cb["data"].split(":", 1)

    if action == "ok":
        db_update("posts", post_id, {"status": "approved"})
        tg("sendMessage", chat_id=ADMIN_ID, text="✅ Tasdiqlandi. Belgilangan vaqtda joylanadi.")
    elif action == "no":
        db_update("posts", post_id, {"status": "rejected"})
        tg("sendMessage", chat_id=ADMIN_ID, text="❌ Rad etildi.")
    elif action == "ed":
        db_update("posts", post_id, {"status": "editing"})
        tg("sendMessage", chat_id=ADMIN_ID, text="✏️ Fikringizni yuboring. Keyingi xabaringiz shu postga tahrir sifatida qabul qilinadi.")


def on_text(msg):
    editing = db_select("posts", status="eq.editing", select="id,revision_count", order="updated_at.desc", limit="1")
    if not editing:
        tg("sendMessage", chat_id=ADMIN_ID, text="Hozir tahrirlanayotgan post yo'q.")
        return
    post = editing[0]
    db_insert("post_revisions", {"post_id": post["id"], "feedback": msg["text"]})
    db_update("posts", post["id"], {"status": "revising", "revision_count": post["revision_count"] + 1})
    tg("sendMessage", chat_id=ADMIN_ID, text="🔁 Fikringiz qabul qilindi, post tahrirlanmoqda. Yangi variant tayyor bo'lgach yuboraman.")


def poll_updates():
    offset = int(cfg_get("tg_offset", "0"))
    updates = tg("getUpdates", offset=offset, timeout=0, allowed_updates=["message", "callback_query"])
    for u in updates:
        if "callback_query" in u:
            cb = u["callback_query"]
            if cb["from"]["id"] == ADMIN_ID:
                on_callback(cb)
        elif "message" in u and "text" in u["message"]:
            if u["message"]["from"]["id"] == ADMIN_ID:
                on_text(u["message"])
        offset = u["update_id"] + 1
    if updates:
        cfg_set("tg_offset", offset)


def send_new_drafts():
    for post in db_select("posts", status="eq.draft", select="*"):
        try:
            send_preview(post)
        except Exception as e:  # noqa: BLE001 - bitta xato boshqalarni to'xtatmasin
            db_update("posts", post["id"], {"error": f"preview: {e}"})


if __name__ == "__main__":
    poll_updates()
    send_new_drafts()
