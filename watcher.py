import hashlib
import json
import os
import re
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

TZ = ZoneInfo("America/Argentina/Buenos_Aires")
STATE_FILE = "seen_bora.json"
URL = "https://www.boletinoficial.gob.ar/seccion/primera"

KEYWORDS_AREA = ["operaciones conjuntas"]
KEYWORDS_ACTION = [
    "designase",
    "designa",
    "aceptase",
    "renuncia",
    "reemplaz",
    "relevo",
    "tornero",
    "estado mayor conjunto",
]


def normalize(text: str) -> str:
    no_accents = "".join(
        c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", no_accents.lower()).strip()


def matches_target(text: str) -> bool:
    t = normalize(text)
    return any(k in t for k in KEYWORDS_AREA) and any(k in t for k in KEYWORDS_ACTION)


def send_telegram(msg: str) -> None:
    token = os.environ["TG_BOT_TOKEN"]
    chat_id = os.environ["TG_CHAT_ID"]
    resp = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": chat_id, "text": msg, "disable_web_page_preview": False},
        timeout=20,
    )
    resp.raise_for_status()


def load_seen() -> set[str]:
    if not os.path.exists(STATE_FILE):
        return set()
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        return set(json.load(f))


def save_seen(seen: set[str]) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(seen), f, indent=2)


def main() -> None:
    now_str = datetime.now(TZ).strftime("%Y-%m-%d %H:%M ART")
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
    }

    r = requests.get(URL, headers=headers, timeout=25)
    r.raise_for_status()

    soup = BeautifulSoup(r.text, "html.parser")
    seen = load_seen()
    new_matches = 0

    for a in soup.select("a[href*='/detalleAviso/primera/']"):
        href = a.get("href", "")
        full_url = href if href.startswith("http") else f"https://www.boletinoficial.gob.ar{href}"
        uid = hashlib.sha256(full_url.encode()).hexdigest()[:16]
        if uid in seen:
            continue

        snippet = a.get_text(" ", strip=True)
        body = ""
        try:
            det = requests.get(full_url, headers=headers, timeout=25)
            if det.ok:
                body = BeautifulSoup(det.text, "html.parser").get_text(" ", strip=True)
        except requests.RequestException:
            body = ""

        if matches_target(f"{snippet} {body}"):
            send_telegram(
                f"🚨 BORA ({now_str})\n"
                f"Posible designación/relevo en Comandante de Operaciones Conjuntas:\n"
                f"{full_url}"
            )
            new_matches += 1

        seen.add(uid)

    save_seen(seen)
    print(f"OK {now_str} | total_vistos={len(seen)} | alertas_enviadas={new_matches}")


if __name__ == "__main__":
    main()
