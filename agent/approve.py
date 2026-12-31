"""Yangi qoralamalarni tasdiqlash uchun adminga yuboradi.

Tugmalar (tasdiqlash / rad etish / tahrir) va tahrir fikrlari endi Supabase Edge Function
(`telegram-webhook`) orqali darhol qayta ishlanadi. Bu fayl faqat yangi qoralamalar uchun
preview yuboradi.
"""
from common import ADMIN_ID, db_select, db_update, public_media_url, tg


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


def send_new_drafts():
    for post in db_select("posts", status="eq.draft", select="*"):
        try:
            send_preview(post)
        except Exception as e:  # noqa: BLE001 - bitta xato boshqalarni to'xtatmasin
            db_update("posts", post["id"], {"error": f"preview: {e}"})


if __name__ == "__main__":
    send_new_drafts()
