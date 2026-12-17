"""Las acciones sobre el disco: mover, enlazar, copiar y deshacer."""
from __future__ import annotations

import errno
import logging
import os
import shutil
import uuid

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
# Errores que significan «aquí no se puede hacer un enlace duro».
SIN_ENLACE_DURO = {errno.EXDEV, errno.EPERM, errno.EOPNOTSUPP, errno.ENOSYS, errno.EMLINK}
MAX_RESTO = 20 * 1024 * 1024
RESERVA = 512 * 1024 * 1024      # no se llena el disco hasta el final


class ErrorOperacion(Exception):
    """Error con un mensaje pensado para mostrarse tal cual al usuario."""


def _explicar(e: OSError, accion: str) -> ErrorOperacion:
    if e.errno == errno.EXDEV:
        return ErrorOperacion(
            "Origen y destino están en discos (o carpetas montadas) distintos y los enlaces duros "
            "solo funcionan dentro del mismo disco. En la tarea puedes elegir qué hacer en ese caso.")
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


def texto_enlace(origen: str, destino: str) -> str:
    """Contenido del acceso directo que se deja en `origen`.

    Dentro de la misma carpeta compartida (/volume2/Datos) va en relativo: así
    funciona aunque otro programa vea el disco en otra ruta."""
    origen, destino = os.path.abspath(origen), os.path.abspath(destino)
    comun = os.path.commonpath([origen, destino])
    if len([p for p in comun.split(os.sep) if p]) >= 2:
        return os.path.relpath(os.path.realpath(destino), os.path.realpath(os.path.dirname(origen)))
    return destino


def montaje_coincide(ruta: str, tabla: str = "/proc/self/mountinfo") -> bool | None:
    """¿La carpeta se llama igual dentro del contenedor que en el NAS? None si no se puede saber.

    Con «/volume2/Datos:/volume1», un acceso directo a «/volume1/…» no existe para Download Station."""
    try:
        with open(tabla, encoding="utf-8") as f:
            filas = [linea.split() for linea in f]
    except OSError:
        return None
    ruta = os.path.realpath(ruta)
    mejor = ("", "")
    for campos in filas:
        if len(campos) < 5:
            continue
        raiz, punto = (c.replace("\\040", " ") for c in campos[3:5])
        if (ruta == punto or ruta.startswith(punto.rstrip("/") + "/")) and len(punto) >= len(mejor[1]):
            mejor = (raiz, punto)
    raiz, punto = mejor
    if raiz in ("", "/") or punto == "/":
        return None
    return os.path.basename(raiz) == os.path.basename(punto)


vigilante_de_enlaces = None       # (enlace, archivo) → si el gestor de torrents lo seguiría; lo pone el motor


def sustituir_por_enlace(origen: str, destino: str, duro: bool) -> None:
    """Pone en `origen` un enlace a `destino` sin que falte el archivo en ningún momento."""
    temporal = os.path.join(os.path.dirname(origen), f".organizador-{uuid.uuid4().hex[:8]}")
    if duro:
        os.link(destino, temporal)
    else:
        texto = texto_enlace(origen, destino)
        if vigilante_de_enlaces and not vigilante_de_enlaces(os.path.abspath(origen), destino):
            raise OSError(errno.EINVAL, "el gestor de torrents no ve la biblioteca y el acceso directo no le serviría; usa enlaces duros o "
                                        "monta en su contenedor la misma carpeta")
        if os.path.isabs(texto) and montaje_coincide(destino) is False:
            raise OSError(errno.EINVAL, "el disco tiene otra ruta en el NAS y el acceso directo no le serviría a "
                                        "Download Station; en el stack, las dos rutas del volumen deben ser iguales")
        os.symlink(texto, temporal)
    try:
        if not os.path.samefile(temporal, destino):
            raise OSError(errno.ENOENT, "el enlace no lleva al archivo")
        os.replace(temporal, origen)
    finally:
        if os.path.lexists(temporal):
            os.remove(temporal)


def copiar_seguro(origen: str, destino: str) -> None:
    """Copia a un nombre provisional y lo cambia al final: nunca queda un vídeo a medias con su nombre bueno."""
    tamano = os.path.getsize(origen)
    if shutil.disk_usage(os.path.dirname(destino)).free < tamano + RESERVA:
        raise OSError(errno.ENOSPC, "no queda espacio")
    parcial = destino + ".parcial"
    try:
        shutil.copy2(origen, parcial)
        with open(parcial, "rb") as f:
            os.fsync(f.fileno())
        if os.path.getsize(parcial) != tamano or os.path.getsize(origen) != tamano:
            raise OSError(errno.EIO, "la copia no coincide con el original")
        os.rename(parcial, destino)
    finally:
        if os.path.lexists(parcial):
            os.remove(parcial)


def _mover(origen: str, destino: str) -> None:
    try:
        os.rename(origen, destino)
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
        copiar_seguro(origen, destino)
        os.remove(origen)


def _mover_y_enlazar(origen: str, destino: str) -> None:
    """Primero el archivo en la biblioteca, luego el enlace. Si algo falla, todo queda como estaba."""
    renombrado = False
    try:
        os.link(origen, destino)
    except OSError as e:
        if e.errno not in SIN_ENLACE_DURO:
            raise
        try:
            os.rename(origen, destino)
            renombrado = True
        except OSError as e2:
            if e2.errno != errno.EXDEV:
                raise
            copiar_seguro(origen, destino)
    try:
        sustituir_por_enlace(origen, destino, duro=False)
    except OSError as e:
        if renombrado:
            os.rename(destino, origen)
        else:
            os.remove(destino)
        raise ErrorOperacion("No se pudo dejar el acceso directo en Descargas, así que no se ha movido nada: "
                             f"el torrent habría dejado de compartirse ({e.strerror or e}).") from e


def aplicar(origen: str, destino: str, modo: str, si_no_enlace: str = "error") -> str:
    """Ejecuta la operación y devuelve el modo realmente usado.

    `si_no_enlace`: qué hacer si el enlace duro no es posible («error»,
    «copiar» o «mover_y_enlazar»)."""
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
        if modo == "mover":
            _mover(origen, destino)
            return modo
        if modo == "mover_y_enlazar":
            _mover_y_enlazar(origen, destino)
            return modo
        if modo == "enlace_duro":
            try:
                os.link(origen, destino)
                return modo
            except OSError as e:
                if e.errno not in SIN_ENLACE_DURO or si_no_enlace == "error":
                    raise
                if si_no_enlace == "mover_y_enlazar":
                    _mover_y_enlazar(origen, destino)
                    return "mover_y_enlazar"
                copiar_seguro(origen, destino)
                return "copiar"
        if modo == "copiar":
            copiar_seguro(origen, destino)
            return modo
        os.symlink(os.path.abspath(origen), destino)
        return modo
    except ErrorOperacion:
        raise
    except OSError as e:
        raise _explicar(e, "completar la operación") from e


def comprobar_descarga(origen: str, tamano: int) -> bool:
    """El cliente de torrents sigue encontrando el archivo entero en su sitio."""
    try:
        with open(origen, "rb") as f:
            f.read(1)
        return os.path.getsize(origen) == tamano
    except OSError:
        return False


def ocupa_doble(origen: str, destino: str) -> bool | None:
    """None si ya no están los dos."""
    try:
        return not os.path.samefile(origen, destino)
    except OSError:
        return None


def admite_enlace(origen: str, destino: str) -> bool | None:
    """Prueba de verdad si entre dos carpetas se puede hacer un enlace duro. None si no se puede saber."""
    if not (os.path.isdir(origen) and os.path.isdir(destino)):
        return None
    nombre = f".organizador-{uuid.uuid4().hex[:8]}"
    a, b = os.path.join(origen, nombre), os.path.join(destino, nombre)
    try:
        with open(a, "xb"):
            pass
        os.link(a, b)
        return True
    except OSError as e:
        return False if e.errno in SIN_ENLACE_DURO else None
    finally:
        for r in (a, b):
            try:
                os.remove(r)
            except OSError:
                pass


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


def limpiar_restos(carpeta_item: str, carpeta_origen: str, protegido=lambda ruta, tamano: False) -> list[str]:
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
                if protegido(ruta, tamano):
                    continue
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


def _devolver(destino: str, origen: str) -> None:
    """El archivo sustituye a su acceso directo de una vez: el torrent nunca lo echa en falta."""
    try:
        os.replace(destino, origen)
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
        provisional = os.path.join(os.path.dirname(origen), f".organizador-{uuid.uuid4().hex[:8]}")
        copiar_seguro(destino, provisional)
        os.replace(provisional, origen)
        os.remove(destino)


def probar_enlaces(origen: str, destino: str) -> dict:
    """Crea un archivo de prueba, lo enlaza de las dos formas, lo lee y lo borra todo."""
    r: dict = {"duro": None, "simbolico": None, "motivo": ""}
    marca = f".organizador-{uuid.uuid4().hex[:8]}"
    a, b = os.path.join(origen, marca), os.path.join(destino, marca)
    contenido = os.urandom(64 * 1024)
    try:
        for modo, clave in (("enlace_duro", "duro"), ("mover_y_enlazar", "simbolico")):
            with open(a, "wb") as f:
                f.write(contenido)
            try:
                aplicar(a, b, modo)
                with open(a, "rb") as f:
                    r[clave] = f.read() == contenido and (modo != "enlace_duro" or os.path.samefile(a, b))
            except ErrorOperacion as e:
                r[clave] = False
                if clave == "simbolico":
                    r["motivo"] = str(e)
            finally:
                for x in (a, b):
                    if os.path.lexists(x):
                        os.remove(x)
    except OSError as e:
        r["motivo"] = str(_explicar(e, "escribir en esas carpetas"))
    return r


def deshacer(origen: str, destino: str, modo: str, raiz_destino: str | None = None) -> None:
    """Revierte una operación anterior."""
    if modo in ("mover", "mover_y_enlazar"):
        if not os.path.lexists(destino):
            raise ErrorOperacion("El archivo ya no está en la biblioteca; no se puede deshacer.")
        if os.path.lexists(origen) and not os.path.islink(origen):
            raise ErrorOperacion("Ya hay otro archivo en la ruta original.")
        os.makedirs(os.path.dirname(origen), exist_ok=True)
        try:
            _devolver(destino, origen)
        except OSError as e:
            raise _explicar(e, "devolver el archivo") from e
    elif modo in ("enlace_duro", "copiar"):
        if not os.path.exists(origen):
            raise ErrorOperacion("El original ya no existe; borrar la copia de la biblioteca "
                                 "dejaría el contenido perdido, así que no se deshace.")
        if os.path.exists(destino):
            # Un acceso directo a la biblioteca o una descarga a medias no son una copia de seguridad.
            if os.path.islink(origen) and os.path.realpath(origen) == os.path.realpath(destino) \
                    or os.path.getsize(origen) != os.path.getsize(destino):
                raise ErrorOperacion("En Descargas no está el archivo completo; el de la biblioteca es el único bueno "
                                     "y no se borra.")
        if os.path.lexists(destino):
            os.remove(destino)
    elif modo == "enlace_simbolico":
        if os.path.islink(destino):
            os.remove(destino)
    else:
        raise ErrorOperacion(f"Modo desconocido: {modo}")
    if raiz_destino:
        _borrar_carpetas_vacias(os.path.dirname(destino), raiz_destino)
