"""Un segundo contenedor, muy pequeño, que avisa por Telegram si el organizador deja de responder.

    python -m app.vigia

Lee el bot y el chat de los mismos ajustes, en solo lectura. Si se apaga el NAS entero tampoco puede avisar.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

from . import avisos

CADA, FALLOS = 60, 5


def responde(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError, ValueError):
        return False


def avisar(texto: str) -> None:
    try:
        with open(os.path.join(os.environ.get("CONFIG_DIR", "/config"), "ajustes.json"), encoding="utf-8") as f:
            a = json.load(f)
        if a.get("telegram_token") and a.get("telegram_chat"):
            avisos.telegram(a["telegram_token"], a["telegram_chat"], texto)
    except (OSError, ValueError, avisos.ErrorAviso) as e:
        print(type(e).__name__, flush=True)


def vuelta(url: str, fallos: int) -> int:
    """Cuántas veces seguidas ha fallado. Avisa al llegar a FALLOS y cuando vuelve."""
    if responde(url):
        if fallos >= FALLOS:
            avisar("✅ El organizador vuelve a responder.")
        return 0
    if fallos + 1 == FALLOS:
        avisar(f"🔴 <b>El organizador no responde</b>\nLleva {FALLOS} minutos sin contestar. Mira el contenedor en Portainer.")
    return fallos + 1


def main() -> None:
    url, fallos = os.environ.get("VIGILAR", "http://organizador-medios:8765/api/estado"), 0
    while True:
        fallos = vuelta(url, fallos)
        time.sleep(CADA)


if __name__ == "__main__":
    main()
