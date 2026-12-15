"""Las acciones sobre el disco: mover, enlazar, copiar y deshacer."""
from __future__ import annotations

import errno
import logging
import os
import shutil

from .analizador import EXT_AUDIO, EXT_SUBTITULOS

log = logging.getLogger("operaciones")

MODOS = {
    "mover": "Mover",
    "mover_y_enlazar": "Mover y dejar acceso directo en Descargas",
    "enlace_duro": "Enlace duro (sin ocupar espacio, sigue compartiendo)",
    "copiar": "Copiar",
    "enlace_simbolico": "Acceso directo en la biblioteca",
}

# Restos que se pueden borrar al mover una descarga (nunca vídeos).
EXT_RESTOS = {".nfo", ".txt", ".url", ".jpg", ".jpeg", ".png", ".gif", ".sfv", ".md5",
              ".exe", ".lnk", ".website", ".html", ".htm", ".db"}
CARATULAS = {"cover", "folder", "front", "album", "portada", "caratula"}
MAX_RESTO = 20 * 1024 * 1024


class ErrorOperacion(Exception):
    """Error con un mensaje pensado para mostrarse tal cual al usuario."""


def _explicar(e: OSError, accion: str) -> ErrorOperacion:
    if e.errno == errno.EXDEV:
        return ErrorOperacion(
            "Origen y destino están en discos (o carpetas montadas) distintos y los enlaces duros "
            "solo funcionan dentro del mismo disco. Elige «Copiar» o activa «Si no se puede, copiar».")
    if e.errno in (errno.EACCES, errno.EPERM):
        return ErrorOperacion(f"Sin permisos para {accion}. Revisa PUID/PGID del contenedor.")
    if e.errno == errno.ENOSPC:
        return ErrorOperacion("No queda espacio en el disco de destino.")
    if e.errno == errno.ENAMETOOLONG:
        return ErrorOperacion("El nombre del archivo es demasiado largo.")
    return ErrorOperacion(f"No se pudo {accion}: {e.strerror or e}")


def acompanantes(ruta_video: str) -> list[str]:
    """Subtítulos junto al vídeo: «peli.srt», «peli.es.srt», «peli.forced.spa.srt».
    Con las canciones viajan la letra (.lrc) y la carátula del álbum."""
    carpeta, archivo = os.path.split(ruta_video)
    raiz, ext_principal = os.path.splitext(archivo)
    es_audio = ext_principal.lower() in EXT_AUDIO
    encontrados = []
    try:
        nombres = os.listdir(carpeta or ".")
    except OSError:
        return []
    for nombre in nombres:
        base, ext = os.path.splitext(nombre)
        if es_audio:
            if (ext.lower() == ".lrc" and base == raiz) or es_caratula(nombre):
                encontrados.append(os.path.join(carpeta, nombre))
        elif ext.lower() in EXT_SUBTITULOS and (base == raiz or base.startswith(raiz + ".")):
            encontrados.append(os.path.join(carpeta, nombre))
    return sorted(encontrados)


def es_caratula(nombre: str) -> bool:
    base, ext = os.path.splitext(nombre.lower())
    return base in CARATULAS and ext in (".jpg", ".jpeg", ".png")


def destino_acompanante(ruta_sub: str, video_origen: str, video_destino: str) -> str:
    if es_caratula(os.path.basename(ruta_sub)) and os.path.splitext(video_origen)[1].lower() in EXT_AUDIO:
        return os.path.join(os.path.dirname(video_destino), os.path.basename(ruta_sub).lower())
    raiz_origen = os.path.splitext(os.path.basename(video_origen))[0]
    sufijo = os.path.basename(ruta_sub)[len(raiz_origen):]  # «.es.srt»
    return os.path.splitext(video_destino)[0] + sufijo.lower()


def aplicar(origen: str, destino: str, modo: str, copiar_si_falla: bool = False) -> str:
    """Ejecuta la operación y devuelve el modo realmente usado."""
    if modo not in MODOS:
        raise ErrorOperacion(f"Modo desconocido: {modo}")
    if not os.path.lexists(origen):
        raise ErrorOperacion("El archivo de origen ya no existe.")
    if os.path.lexists(destino):
        raise ErrorOperacion("Ya existe un archivo con ese nombre en el destino.")
    carpeta = os.path.dirname(destino)
    try:
        os.makedirs(carpeta, exist_ok=True)
    except OSError as e:
        raise _explicar(e, "crear la carpeta de destino") from e
    try:
        if modo in ("mover", "mover_y_enlazar"):
            shutil.move(origen, destino)
            if modo == "mover_y_enlazar":
                try:
                    os.symlink(destino, origen)
                except OSError as e:
                    log.warning("Movido, pero no se pudo dejar el acceso directo: %s", e)
            return modo
        if modo == "enlace_duro":
            try:
                os.link(origen, destino)
                return modo
            except OSError as e:
                if e.errno == errno.EXDEV and copiar_si_falla:
                    shutil.copy2(origen, destino)
                    return "copiar"
                raise
        if modo == "copiar":
            shutil.copy2(origen, destino)
            return modo
        os.symlink(os.path.abspath(origen), destino)
        return modo
    except ErrorOperacion:
        raise
    except OSError as e:
        if modo == "copiar" or (modo == "enlace_duro" and copiar_si_falla):
            try:
                if os.path.exists(destino):
                    os.remove(destino)  # no dejar copias a medias
            except OSError:
                pass
        raise _explicar(e, "completar la operación") from e


def borrar_vacias(carpeta: str, limite: str | None) -> None:
    if limite:
        _borrar_carpetas_vacias(carpeta, limite)


def _borrar_carpetas_vacias(carpeta: str, limite: str) -> None:
    limite = os.path.abspath(limite)
    carpeta = os.path.abspath(carpeta)
    while carpeta.startswith(limite + os.sep) and carpeta != limite:
        try:
            os.rmdir(carpeta)
        except OSError:
            return
        carpeta = os.path.dirname(carpeta)


def limpiar_restos(carpeta_item: str, carpeta_origen: str) -> list[str]:
    """Tras mover, borra restos pequeños (.nfo, .txt, muestras…) de la
    subcarpeta de la descarga y la elimina si queda vacía. Nunca toca la
    carpeta de origen principal ni archivos de vídeo grandes."""
    borrados: list[str] = []
    carpeta_item = os.path.abspath(carpeta_item)
    if carpeta_item == os.path.abspath(carpeta_origen) or not os.path.isdir(carpeta_item):
        return borrados
    for raiz, dirs, archivos in os.walk(carpeta_item, topdown=False):
        for nombre in archivos:
            ruta = os.path.join(raiz, nombre)
            ext = os.path.splitext(nombre)[1].lower()
            try:
                if os.path.islink(ruta):
                    continue
                tamano = os.path.getsize(ruta)
                es_muestra = "sample" in nombre.lower() or "muestra" in nombre.lower()
                if (ext in EXT_RESTOS and tamano <= MAX_RESTO) or (es_muestra and tamano <= 300 * 1024 * 1024):
                    os.remove(ruta)
                    borrados.append(ruta)
            except OSError:
                continue
        for d in dirs:
            try:
                os.rmdir(os.path.join(raiz, d))
            except OSError:
                pass
    _borrar_carpetas_vacias(carpeta_item, carpeta_origen)
    return borrados


def deshacer(origen: str, destino: str, modo: str, raiz_destino: str | None = None) -> None:
    """Revierte una operación anterior."""
    if modo in ("mover", "mover_y_enlazar"):
        if not os.path.lexists(destino):
            raise ErrorOperacion("El archivo ya no está en la biblioteca; no se puede deshacer.")
        if os.path.islink(origen):
            os.remove(origen)
        if os.path.lexists(origen):
            raise ErrorOperacion("Ya hay otro archivo en la ruta original.")
        os.makedirs(os.path.dirname(origen), exist_ok=True)
        try:
            shutil.move(destino, origen)
        except OSError as e:
            raise _explicar(e, "devolver el archivo") from e
    elif modo in ("enlace_duro", "copiar"):
        if not os.path.exists(origen):
            raise ErrorOperacion("El original ya no existe; borrar la copia de la biblioteca "
                                 "dejaría el contenido perdido, así que no se deshace.")
        if os.path.lexists(destino):
            os.remove(destino)
    elif modo == "enlace_simbolico":
        if os.path.islink(destino):
            os.remove(destino)
    else:
        raise ErrorOperacion(f"Modo desconocido: {modo}")
    if raiz_destino:
        _borrar_carpetas_vacias(os.path.dirname(destino), raiz_destino)
