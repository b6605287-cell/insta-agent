"""Reels kunlari ertalab admindan mavzu/ma'lumot so'raydi.

- Reels kunlarida (Du, Chor, Juma, Yak) soat 07:00 dan keyin bir marta so'rov yuboriladi.
- 18:00 gacha admin javob bermasa, o'sha kuni reels chiqmaydi (status = skipped).
- Javobni webhook (telegram-webhook) reel_requests.brief ga yozadi (status = answered).
"""
from datetime import datetime, timedelta, timezone

from common import db_insert, db_select, db_update, tg, ADMIN_ID

TZ = timezone(timedelta(hours=5))  # Toshkent
REEL_DAYS = {0, 2, 4, 6}           # Du, Chor, Juma, Yak
ASK_HOUR = 7
DEADLINE_HOUR = 18


def say(text):
    tg("sendMessage", chat_id=ADMIN_ID, text=text)


def main():
    now = datetime.now(TZ)
    if now.weekday() not in REEL_DAYS:
        return
    today = now.date().isoformat()
    rows = db_select("reel_requests", day=f"eq.{today}", select="*")
    if not rows:
        if now.hour >= ASK_HOUR:
            db_insert("reel_requests", {"day": today})
            say("📝 Bugungi reels uchun ma'lumot kerak.\n\n"
                "Mavzu va asosiy faktlarni bitta xabarda yuboring. "
                f"{DEADLINE_HOUR}:00 gacha javob bo'lmasa, bugun reels chiqmaydi.")
            print(f"So'rov yuborildi: {today}")
        return
    req = rows[0]
    if req["status"] == "asked" and now.hour >= DEADLINE_HOUR:
        db_update("reel_requests", req["id"], {"status": "skipped"})
        say("⏰ Bugun ma'lumot kelmadi, reels chiqmaydi. Ertaga yana so'rov yuboriladi.")
        print(f"O'tkazib yuborildi: {today}")


if __name__ == "__main__":
    main()
