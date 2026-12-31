"""Instagram (Facebook Login orqali olingan) tokenini 60 kunlik qiladi va yangilaydi.

Birinchi marta: INSTAGRAM_ACCESS_TOKEN (qisqa, EAA...) -> uzoq muddatli token.
Keyingi safar: ig_config dagi token 30 kundan eski bo'lsa yangilanadi.
"""
import os
from datetime import datetime, timedelta, timezone

import requests

from common import cfg_get, cfg_set

APP_ID = "1104453059313759"  # App ID: maxfiy emas
EXCHANGE_URL = "https://graph.facebook.com/v23.0/oauth/access_token"


def ensure_token():
    now = datetime.now(timezone.utc)
    token = cfg_get("ig_token")

    if token:
        stamp = cfg_get("ig_token_at")
        if stamp and now - datetime.fromisoformat(stamp) < timedelta(days=30):
            return
        source = token
    else:
        source = os.environ["INSTAGRAM_ACCESS_TOKEN"].strip()

    r = requests.get(
        EXCHANGE_URL,
        params={
            "grant_type": "fb_exchange_token",
            "client_id": APP_ID,
            "client_secret": os.environ["INSTAGRAM_APP_SECRET"].strip(),
            "fb_exchange_token": source,
        },
        timeout=30,
    )
    if not r.ok:
        raise RuntimeError(f"Token yangilanmadi ({r.status_code}): {r.text[:500]}")

    cfg_set("ig_token", r.json()["access_token"])
    cfg_set("ig_token_at", now.isoformat())
    print("Instagram token yangilandi")


if __name__ == "__main__":
    ensure_token()
