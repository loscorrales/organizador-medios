"""Avisos por Telegram y actualización de la biblioteca de Plex."""
from __future__ import annotations

import html
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

log = logging.getLogger("avisos")


class ErrorAviso(Exception):
    pass


def telegram(token: str, chat: str, texto: str) -> None:
    if not token or not chat:
        raise ErrorAviso("Faltan el token del bot o el chat de Telegram.")
    datos = urllib.parse.urlencode({"chat_id": chat, "text": texto, "parse_mode": "HTML",
                                    "disable_web_page_preview": "true"}).encode()
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", datos, timeout=15) as r:
            respuesta = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            detalle = json.loads(e.read().decode()).get("description", "")
        except Exception:  # noqa: BLE001
            detalle = ""
        raise ErrorAviso(f"Telegram rechazó el mensaje ({e.code}) {detalle}".strip()) from e
    except (urllib.error.URLError, OSError) as e:
        raise ErrorAviso("No se pudo conectar con Telegram.") from e
    if not respuesta.get("ok"):
        raise ErrorAviso("Telegram rechazó el mensaje.")


def plex_actualizar(url: str, token: str) -> int:
    """Pide a Plex que revise todas las bibliotecas. Devuelve cuántas."""
    if not url or not token:
        raise ErrorAviso("Faltan la dirección o el token de Plex.")
    url = url.rstrip("/")
    try:
        with urllib.request.urlopen(f"{url}/library/sections?X-Plex-Token={urllib.parse.quote(token)}",
                                    timeout=15) as r:
            raiz = ET.fromstring(r.read())
        claves = [d.get("key") for d in raiz.iter("Directory") if d.get("key")]
        for clave in claves:
            with urllib.request.urlopen(
                    f"{url}/library/sections/{clave}/refresh?X-Plex-Token={urllib.parse.quote(token)}",
                    timeout=15):
                pass
        return len(claves)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise ErrorAviso("Plex no acepta ese token.") from e
        raise ErrorAviso(f"Plex respondió con un error ({e.code}).") from e
    except (urllib.error.URLError, OSError, ET.ParseError) as e:
        raise ErrorAviso("No se pudo conectar con Plex. Revisa la dirección (p. ej. http://192.168.1.99:32400).") from e


def resumen_telegram(nombre_tarea: str, resumen: dict) -> str:
    lineas = [f"📂 <b>{html.escape(nombre_tarea)}</b>"]
    for t in resumen.get("hechos_titulos", [])[:15]:
        lineas.append(f"✅ {html.escape(t)}")
    resto = len(resumen.get("hechos_titulos", [])) - 15
    if resto > 0:
        lineas.append(f"… y {resto} más")
    if resumen.get("subtitulos"):
        lineas.append(f"💬 {resumen['subtitulos']} subtítulo(s) descargado(s)")
    if resumen.get("revisar"):
        lineas.append(f"🔎 {resumen['revisar']} pendiente(s) de revisar en la web")
    for e in resumen.get("errores_detalle", [])[:5]:
        lineas.append(f"⚠️ {html.escape(e)}")
    return "\n".join(lineas)
