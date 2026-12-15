"""Limpia los nombres y construye las rutas finales."""
from __future__ import annotations

import os
import re

MAX_BYTES = 255  # límite real del sistema de archivos por cada nombre


def limpiar(nombre: str) -> str:
    """Quita caracteres que dan problemas en Windows, Samba o el NAS."""
    nombre = nombre.replace(": ", " - ").replace(":", "-")
    nombre = re.sub(r'[<>"/\\|?*\x00-\x1f]', "", nombre)
    nombre = re.sub(r"\s+", " ", nombre).strip().rstrip(".")
    return nombre or "Sin titulo"


def recortar(nombre: str, extension: str = "") -> str:
    """Limita el nombre a 255 bytes UTF-8 conservando la extensión."""
    disponible = MAX_BYTES - len(extension.encode("utf-8"))
    datos = nombre.encode("utf-8")
    if len(datos) > disponible:
        nombre = datos[:disponible].decode("utf-8", "ignore").rstrip(" .-")
    return nombre + extension


def ruta(base: str, partes: list[str], extension: str) -> str:
    """Une las partes que da el formato, respetando el largo máximo de cada una."""
    *carpetas, archivo = partes
    return os.path.join(base, *(recortar(c) for c in carpetas), recortar(archivo, extension.lower()))


def ruta_libre(destino: str) -> str:
    """Si el destino ya existe devuelve «… (2).ext», «… (3).ext», etc."""
    if not os.path.lexists(destino):
        return destino
    raiz, ext = os.path.splitext(destino)
    n = 2
    while os.path.lexists(f"{raiz} ({n}){ext}"):
        n += 1
    return f"{raiz} ({n}){ext}"
