"""Instagram tokenini 60 kunlik qiladi va muddati tugashidan oldin yangilaydi.

Birinchi marta: INSTAGRAM_ACCESS_TOKEN (qisqa) -> uzoq muddatli token.
Keyingi safar: ig_config dagi token 30 kundan eski bo'lsa yangilanadi.
"""
import os
from datetime import datetime, timedelta, timezone

import requests

from common import cfg_get, cfg_set


def ensure_token():
    now = datetime.now(timezone.utc)
    token = cfg_get("ig_token")

    if token:
        stamp = cfg_get("ig_token_at")
        if stamp and now - datetime.fromisoformat(stamp) < timedelta(days=30):
            return
        r = requests.get(
            "https://graph.instagram.com/refresh_access_token",
            params={"grant_type": "ig_refresh_token", "access_token": token},
            timeout=30,
        )
    else:
        r = requests.get(
            "https://graph.instagram.com/access_token",
            params={
                "grant_type": "ig_exchange_token",
                "client_secret": os.environ["INSTAGRAM_APP_SECRET"].strip(),
                "access_token": os.environ["INSTAGRAM_ACCESS_TOKEN"].strip(),
            },
            timeout=30,
        )

    if not r.ok:
        # Instagram javobining matnini ko'rsatamiz (token o'zi yashirilgan)
        raise RuntimeError(f"Token yangilanmadi ({r.status_code}): {r.text[:500]}")
    cfg_set("ig_token", r.json()["access_token"])
    cfg_set("ig_token_at", now.isoformat())
    print("Instagram token yangilandi")


if __name__ == "__main__":
    ensure_token()
