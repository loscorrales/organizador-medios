"""Lee los datos reales del archivo (resolución, códecs, audio) con MediaInfo."""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
from functools import lru_cache

log = logging.getLogger("mediainfo")

_AUDIO = [("E-AC-3", "EAC3"), ("AC-3", "AC3"), ("MLP FBA", "TrueHD"), ("TrueHD", "TrueHD"), ("DTS", "DTS"),
          ("AAC", "AAC"), ("FLAC", "FLAC"), ("MPEG Audio", "MP3"), ("Opus", "Opus"), ("Vorbis", "Vorbis"),
          ("ALAC", "ALAC"), ("PCM", "PCM")]
_VIDEO = {"AVC": "H264", "HEVC": "HEVC", "AV1": "AV1", "VC-1": "VC1", "VP9": "VP9", "MPEG Video": "MPEG2",
          "MPEG-4 Visual": "XviD"}


def disponible() -> bool:
    return shutil.which("mediainfo") is not None


def _numero(valor) -> float | None:
    m = re.search(r"\d+(?:\.\d+)?", str(valor or "").replace(" ", ""))
    return float(m.group()) if m else None


def resolucion(ancho: float | None, alto: float | None) -> str | None:
    """El ancho manda: una película en formato panorámico tiene menos alto."""
    if not ancho or not alto:
        return None
    for limite_ancho, limite_alto, nombre in ((3000, 1700, "2160p"), (1800, 1000, "1080p"), (1200, 700, "720p"),
                                              (1000, 560, "576p")):
        if ancho >= limite_ancho or alto >= limite_alto:
            return nombre
    return "480p"


def _canales(valor) -> str | None:
    n = int(_numero(valor) or 0)
    return {0: None, 1: "1.0", 2: "2.0", 6: "5.1", 7: "6.1", 8: "7.1"}.get(n, str(n))


def _hdr(v: dict) -> str | None:
    texto = " ".join(str(v.get(c) or "") for c in ("HDR_Format", "HDR_Format_Compatibility", "HDR_Format_Commercial"))
    partes = []
    if "Dolby Vision" in texto:
        partes.append("DV")
    if "2094" in texto or "HDR10+" in texto:
        partes.append("HDR10+")
    elif "HDR10" in texto or "2086" in texto or v.get("transfer_characteristics") == "PQ":
        partes.append("HDR10")
    elif v.get("transfer_characteristics") == "HLG":
        partes.append("HLG")
    return " ".join(partes) or None


def _codec_audio(a: dict) -> str | None:
    formato = str(a.get("Format") or "")
    extra = f"{a.get('Format_AdditionalFeatures') or ''} {a.get('Format_Commercial_IfAny') or ''}"
    if formato.startswith("DTS"):
        return "DTS-HD MA" if "XLL" in extra or "Master Audio" in extra else "DTS-HD" if "DTS-HD" in extra else "DTS"
    return next((corto for largo, corto in _AUDIO if formato.startswith(largo)), formato or None)


def _idioma(pista: dict) -> str | None:
    codigo = str(pista.get("Language") or "").split("-")[0].lower()
    return codigo.upper() if codigo and codigo not in ("und", "zxx") else None


def interpretar(datos: dict) -> dict:
    """Convierte la salida JSON de MediaInfo en los datos que se usan en los nombres."""
    pistas = ((datos or {}).get("media") or {}).get("track") or []
    general = next((p for p in pistas if p.get("@type") == "General"), {})
    videos = [p for p in pistas if p.get("@type") == "Video"]
    audios = [p for p in pistas if p.get("@type") == "Audio"]
    textos = [p for p in pistas if p.get("@type") == "Text"]
    r: dict = {}
    if videos:
        v = videos[0]
        r["resolucion"] = resolucion(_numero(v.get("Width")), _numero(v.get("Height")))
        biblioteca = str(v.get("Encoded_Library_Name") or v.get("Encoded_Library") or "").lower()
        r["codec_video"] = next((b for b in ("x265", "x264") if biblioteca.startswith(b)), None) \
            or _VIDEO.get(str(v.get("Format") or ""), v.get("Format"))
        r["hdr"] = _hdr(v)
        bits = _numero(v.get("BitDepth"))
        r["bits"] = f"{int(bits)}bit" if bits else None
    if audios:
        a = audios[0]
        r["codec_audio"] = _codec_audio(a)
        r["canales"] = _canales(a.get("Channels"))
        comercial = f"{a.get('Format_Commercial_IfAny') or ''} {a.get('Format_AdditionalFeatures') or ''}"
        r["atmos"] = "Atmos" if "Atmos" in comercial or "JOC" in comercial else None
        r["idiomas_audio"] = list(dict.fromkeys(filter(None, map(_idioma, audios))))
    r["idiomas_subtitulos"] = list(dict.fromkeys(filter(None, map(_idioma, textos))))
    duracion = _numero(general.get("Duration"))
    r["minutos"] = round(duracion / 60) if duracion else None
    r["segundos"] = duracion
    r["etiquetas"] = {
        "titulo": general.get("Title") or general.get("Track"), "artista": general.get("Performer"),
        "artista_album": general.get("Album_Performer"), "album": general.get("Album"),
        "pista": int(_numero(general.get("Track_Position")) or 0) or None,
        "disco": int(_numero(general.get("Part_Position")) or 0) or None,
        "discos": int(_numero(general.get("Part_Position_Total")) or 0) or None,
        "anio": int(m.group()) if (m := re.search(r"(?:19|20)\d\d", str(general.get("Recorded_Date") or ""))) else None,
        "genero": general.get("Genre"),
    }
    return r


@lru_cache(maxsize=4000)
def _leer(ruta: str, _tamano: int, _fecha: float) -> dict:
    try:
        r = subprocess.run(["mediainfo", "--Output=JSON", os.path.abspath(ruta)], capture_output=True, timeout=90,
                           check=False)
        return interpretar(json.loads(r.stdout.decode("utf-8", "replace") or "{}"))
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        log.warning("No se pudieron leer los datos de %s: %s", os.path.basename(ruta), type(e).__name__)
        return {}


def leer(ruta: str) -> dict:
    """Datos del archivo, o {} si MediaInfo no está o no puede leerlo."""
    if not disponible():
        return {}
    try:
        st = os.stat(ruta)
    except OSError:
        return {}
    return _leer(ruta, st.st_size, st.st_mtime)
