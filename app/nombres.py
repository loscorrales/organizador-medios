"""Construye las rutas finales con el formato que Plex reconoce."""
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


def _con_anio(titulo: str, anio: int | None) -> str:
    return f"{titulo} ({anio})" if anio else titulo


def ruta_pelicula(base: str, titulo: str, anio: int | None, extension: str,
                  resolucion: str | None = None, incluir_calidad: bool = True) -> str:
    nombre = limpiar(_con_anio(titulo, anio))
    archivo = nombre + (f" - {resolucion}" if incluir_calidad and resolucion else "")
    return os.path.join(base, recortar(nombre), recortar(archivo, extension.lower()))


def ruta_episodio(base: str, serie: str, anio: int | None, temporada: int, episodios: list[int],
                  extension: str, titulo_episodio: str | None = None,
                  carpeta_temporada: str = "Temporada", incluir_titulo: bool = True) -> str:
    nombre_serie = limpiar(_con_anio(serie, anio))
    marca = f"S{temporada:02d}E{episodios[0]:02d}"
    if len(episodios) > 1:
        marca += f"-E{episodios[-1]:02d}"
    archivo = f"{nombre_serie} - {marca}"
    if incluir_titulo and titulo_episodio and len(episodios) == 1:
        archivo += f" - {limpiar(titulo_episodio)}"
    carpeta = f"{carpeta_temporada} {temporada:02d}" if temporada else "Especiales"
    return os.path.join(base, recortar(nombre_serie), carpeta, recortar(archivo, extension.lower()))


def ruta_libre(destino: str) -> str:
    """Si el destino ya existe devuelve «… (2).ext», «… (3).ext», etc."""
    if not os.path.lexists(destino):
        return destino
    raiz, ext = os.path.splitext(destino)
    n = 2
    while os.path.lexists(f"{raiz} ({n}){ext}"):
        n += 1
    return f"{raiz} ({n}){ext}"
