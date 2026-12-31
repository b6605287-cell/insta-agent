"""Umumiy yordamchilar: Supabase (REST) va Telegram Bot API."""
import os

import requests

SB_URL = os.environ["SUPABASE_URL"].rstrip("/")
SB_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
TG_BASE = f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}"
ADMIN_ID = int(os.environ["ADMIN_TELEGRAM_ID"])

HEADERS = {
    "apikey": SB_KEY,
    "Authorization": f"Bearer {SB_KEY}",
    "Content-Type": "application/json",
}


def db_select(table, **params):
    r = requests.get(f"{SB_URL}/rest/v1/{table}", params=params, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.json()


def db_update(table, row_id, data):
    r = requests.patch(
        f"{SB_URL}/rest/v1/{table}",
        params={"id": f"eq.{row_id}"},
        json=data,
        headers={**HEADERS, "Prefer": "return=minimal"},
        timeout=30,
    )
    r.raise_for_status()


def db_insert(table, data):
    r = requests.post(
        f"{SB_URL}/rest/v1/{table}",
        json=data,
        headers={**HEADERS, "Prefer": "return=minimal"},
        timeout=30,
    )
    r.raise_for_status()


def cfg_get(key, default=None):
    rows = db_select("ig_config", key=f"eq.{key}", select="value")
    return rows[0]["value"] if rows else default


def cfg_set(key, value):
    r = requests.post(
        f"{SB_URL}/rest/v1/ig_config",
        json={"key": key, "value": str(value)},
        headers={**HEADERS, "Prefer": "resolution=merge-duplicates,return=minimal"},
        timeout=30,
    )
    r.raise_for_status()


def public_media_url(path):
    return f"{SB_URL}/storage/v1/object/public/media/{path}"


def tg(method, **kwargs):
    r = requests.post(f"{TG_BASE}/{method}", json=kwargs, timeout=60)
    r.raise_for_status()
    return r.json()["result"]
