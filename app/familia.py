"""Modo familia: una página aparte, solo para mirar, con lo último que ha llegado a casa."""
from __future__ import annotations

import html
import time

MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
CUANTOS = 60


def _dia(fecha: float, ahora: float) -> str:
    d, hoy, ayer = time.localtime(fecha), time.localtime(ahora), time.localtime(ahora - 86400)
    return "Hoy" if d[:3] == hoy[:3] else "Ayer" if d[:3] == ayer[:3] else f"{d.tm_mday} de {MESES[d.tm_mon - 1]}"


def pagina(operaciones: list[dict], ahora: float) -> str:
    """Solo títulos y días: ni rutas, ni ajustes, ni botones."""
    dias: dict[str, list[str]] = {}
    for o in operaciones:
        if o["estado"] == "hecho" and o["titulo"] and o["tipo"] in ("pelicula", "serie", "musica", "libro", "audiolibro", "comic"):
            lista = dias.setdefault(_dia(o["fecha"], ahora), [])
            if o["titulo"] not in lista:
                lista.append(o["titulo"])
    cuerpo = "".join(f"<h2>{d}</h2><ul>{''.join(f'<li>{html.escape(t)}</li>' for t in ts)}</ul>" for d, ts in dias.items()) or "<p>Todavía no hay nada nuevo.</p>"
    return ("<!DOCTYPE html><html lang=\"es\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            "<meta name=\"robots\" content=\"noindex\"><title>Lo nuevo en casa</title><link rel=\"icon\" href=\"/estaticos/icono.svg\"><style>"
            ":root{color-scheme:light dark}body{font:18px/1.5 system-ui,sans-serif;max-width:620px;margin:0 auto;padding:24px 18px 60px}"
            "h1{font-size:28px;margin:0 0 8px}h2{font-size:15px;opacity:.6;margin:26px 0 6px}ul{list-style:none;margin:0;padding:0}"
            "li{padding:13px 0;border-bottom:1px solid rgb(128 128 128 / .25);font-weight:600}</style></head>"
            f"<body><h1>Lo nuevo en casa</h1>{cuerpo}</body></html>")
