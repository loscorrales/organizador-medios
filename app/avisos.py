"""Avisos por Telegram: una ficha con carátula por cada título."""
from __future__ import annotations

import html
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
import uuid

log = logging.getLogger("avisos")
MAX_PIE = 1024      # límite de Telegram para el texto de una foto
MAX_FICHAS = 6      # más de estas, el resto va en un resumen


class ErrorAviso(Exception):
    codigo: int | None = None
    espera = 0          # segundos hasta poder reintentarlo; 0: no serviría de nada


def _con_imagen(datos: dict, imagen: bytes) -> tuple[bytes, str]:
    marca = "----organizador" + uuid.uuid4().hex
    partes = [f'--{marca}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in datos.items()]
    partes += [f'--{marca}\r\nContent-Disposition: form-data; name="photo"; filename="caratula.jpg"\r\n'
               'Content-Type: image/jpeg\r\n\r\n'.encode(), imagen, f"\r\n--{marca}--\r\n".encode()]
    return b"".join(partes), f"multipart/form-data; boundary={marca}"


def _llamar(token: str, metodo: str, datos: dict, imagen: bytes | None = None, espera: int = 30):
    cuerpo, tipo = _con_imagen(datos, imagen) if imagen else \
        (urllib.parse.urlencode(datos).encode(), "application/x-www-form-urlencoded")
    try:
        peticion = urllib.request.Request(f"https://api.telegram.org/bot{urllib.parse.quote(token, safe=':')}/{metodo}", cuerpo,
                                          {"Content-Type": tipo})
        with urllib.request.urlopen(peticion, timeout=espera) as r:
            respuesta = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            cuerpo = json.loads(e.read().decode())
            detalle, espera = cuerpo.get("description", ""), int((cuerpo.get("parameters") or {}).get("retry_after") or 30)
        except Exception:  # noqa: BLE001
            detalle, espera = "", 30
        error = ErrorAviso(f"Telegram rechazó el mensaje ({e.code}) {detalle}".strip())
        error.codigo = e.code
        error.espera = espera if e.code == 429 or e.code >= 500 else 0
        raise error from None
    except (urllib.error.URLError, OSError, ValueError):
        error = ErrorAviso("No se pudo conectar con Telegram. Revisa el token del bot.")
        error.espera = 60
        raise error from None
    if not respuesta.get("ok"):
        raise ErrorAviso("Telegram rechazó el mensaje.")
    return respuesta.get("result")


def telegram(token: str, chat: str, texto: str, foto: str | bytes | None = None, botones: list[tuple[str, str]] | None = None) -> None:
    """`botones`: [(texto, dato)], uno por fila."""
    if not token or not chat:
        raise ErrorAviso("Faltan el token del bot o el chat de Telegram.")
    extra = {"reply_markup": json.dumps({"inline_keyboard": [[{"text": t[:64], "callback_data": d[:64]}] for t, d in botones]})} if botones else {}
    if foto and len(texto) <= 1024:
        try:
            datos = {"chat_id": chat, "caption": texto, "parse_mode": "HTML", **extra}
            if isinstance(foto, bytes):
                return _llamar(token, "sendPhoto", datos, foto)
            return _llamar(token, "sendPhoto", {**datos, "photo": foto.replace("/t/p/w154/", "/t/p/w500/")})
        except ErrorAviso as e:
            if e.espera:          # no es por la carátula: ahora no pasaría ni el texto
                raise
            log.warning("La carátula no se pudo enviar (%s); va solo el texto.", e)
    _llamar(token, "sendMessage", {"chat_id": chat, "text": texto, "parse_mode": "HTML",
                                   "disable_web_page_preview": "true", **extra})


def tamano(bytes_: int | None) -> str:
    n = float(bytes_ or 0)
    for unidad in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unidad}" if unidad in ("B", "KB") else f"{n:.1f} {unidad}".replace(".", ",")
        n /= 1024
    return f"{n:.1f} TB".replace(".", ",")


COMPARTE = {"enlace_duro": "🌱 Sigue compartiendo · enlace duro, no ocupa más",
            "mover_y_enlazar": "🌱 Sigue compartiendo · acceso directo en Descargas",
            "copiar": "🌱 Sigue compartiendo · copia, ocupa el doble",
            "enlace_simbolico": "🌱 Sigue compartiendo · la biblioteca apunta a Descargas",
            "mover": "📦 Movido, ya no está en Descargas"}


def _enlace(d: dict) -> str:
    if d.get("fuente") == "tmdb" and d.get("id"):
        return f"https://www.themoviedb.org/{'movie' if d.get('tipo') == 'pelicula' else 'tv'}/{d['id']}"
    return f"https://www.imdb.com/title/{d['imdb_id']}/" if d.get("imdb_id") else ""


def agrupar(hechos: list[dict]) -> list[list[dict]]:
    """Los episodios de una misma temporada van en una sola ficha."""
    grupos: dict[tuple, list[dict]] = {}
    for h in hechos:
        d = h["detalle"]
        clave = (h["tipo"], d.get("titulo"), d.get("anio"), h.get("temporada") if h["tipo"] == "serie" else None)
        if h["tipo"] == "pelicula":
            clave = (*clave, h["destino"])
        grupos.setdefault(clave, []).append(h)
    return list(grupos.values())


def ficha(grupo: list[dict]) -> str:
    """Texto de la ficha. Cada elemento: tipo, detalle, temporada, episodios, titulo_episodio, media, tamano, modo."""
    e = lambda t: html.escape(str(t))  # noqa: E731
    h, d, m = grupo[0], grupo[0]["detalle"], grupo[0].get("media") or {}
    emoji = {"pelicula": "🎬", "serie": "📺", "musica": "🎵", "libro": "📚", "audiolibro": "🎧", "comic": "💥"}.get(h["tipo"], "📁")
    lineas = [f"{emoji} <b>{e(d.get('titulo') or '')}</b>" + (f" ({d['anio']})" if d.get("anio") else "")]
    if h["tipo"] == "serie":
        numeros = sorted({n for x in grupo for n in x.get("episodios") or []})
        if len(numeros) == 1:
            lineas.append(f"Temporada {h.get('temporada')} · Episodio {numeros[0]}"
                          + (f" · <i>{e(h['titulo_episodio'])}</i>" if h.get("titulo_episodio") else ""))
        else:
            tramos = f"{numeros[0]} al {numeros[-1]}" if numeros == list(range(numeros[0], numeros[-1] + 1)) \
                else ", ".join(map(str, numeros))
            lineas.append(f"Temporada {h.get('temporada')} · {len(numeros)} episodios ({tramos})")
    elif h["tipo"] == "musica":
        lineas.append(f"{len(grupo)} canciones" if len(grupo) > 1 else e(h.get("cancion") or ""))
    elif h["tipo"] in ("audiolibro", "comic") and len(grupo) > 1:
        lineas.append(f"{len(grupo)} {'partes' if h['tipo'] == 'audiolibro' else 'números'}")
    datos = [f"⭐ {d['nota']:.1f}".replace(".", ",") if d.get("nota") else "", e(d.get("genero") or ""),
             f"{d.get('minutos') or m.get('minutos')} min" if d.get("minutos") or m.get("minutos") else ""]
    if any(datos):
        lineas.append(" · ".join(filter(None, datos)))
    tecnica = [m.get("resolucion") or h.get("resolucion"), h.get("origen_video"), m.get("codec_video"), m.get("hdr"),
               " ".join(filter(None, [m.get("codec_audio"), m.get("canales"), m.get("atmos")]))]
    if any(tecnica):
        lineas += ["", "🎞 " + e(" · ".join(filter(None, tecnica)))]
    if m.get("idiomas_audio"):
        lineas.append("🔊 " + e(", ".join(m["idiomas_audio"]))
                      + (" · 💬 " + e(", ".join(m["idiomas_subtitulos"])) if m.get("idiomas_subtitulos") else ""))
    lineas.append("💾 " + tamano(sum(x.get("tamano") or 0 for x in grupo)))
    lineas += [COMPARTE[modo] for modo in dict.fromkeys(x["modo"] for x in grupo) if modo in COMPARTE]
    if h.get("en_plex"):
        lineas.append("▶️ Ya se puede ver en Plex")
    url = _enlace(d)
    final = ["", f'<a href="{e(url)}">Ver ficha</a>'] if url else []
    sinopsis = (d.get("sinopsis") or "").strip()
    hueco = MAX_PIE - len("\n".join(lineas + final)) - 60
    if sinopsis and hueco > 80:
        corta = sinopsis if len(sinopsis) <= min(hueco, 420) else sinopsis[:min(hueco, 420)].rsplit(" ", 1)[0] + "…"
        while len(e(corta)) > hueco:        # los signos especiales ocupan más al protegerlos
            corta = corta[:-20].rsplit(" ", 1)[0] + "…"
        lineas += ["", e(corta)]
    return "\n".join(lineas + final)


def resumen_telegram(nombre_tarea: str, resumen: dict, titulos: list[str]) -> str:
    """Lo que no cabe en fichas. Devuelve "" si no hay nada que contar."""
    lineas = [f"✅ {html.escape(t)}" for t in titulos[:15]]
    if len(titulos) > 15:
        lineas.append(f"… y {len(titulos) - 15} más")
    if resumen.get("revisar_nuevos"):
        lineas.append(f"🔎 {resumen['revisar']} pendiente(s) de revisar en la web")
    for e in resumen.get("errores_detalle", [])[:5]:
        lineas.append(f"⚠️ {html.escape(e)}")
    return "\n".join([f"📂 <b>{html.escape(nombre_tarea)}</b>", *lineas]) if lineas else ""
