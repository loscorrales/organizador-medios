"""Revisa lo que quedó en Descargas para que los torrents sigan compartiendo.

Un cliente como Download Station necesita encontrar cada archivo en su sitio
original. Aquí se buscan accesos directos rotos, perdidos o que conviene
cambiar por enlaces duros, que para el cliente son archivos normales.
"""
from __future__ import annotations

import logging
import os
from collections.abc import Callable

from . import operaciones
from .analizador import EXT_AUDIO, EXT_SUBTITULOS, EXT_VIDEO

log = logging.getLogger("enlaces")
EXTENSIONES = EXT_VIDEO | EXT_AUDIO | EXT_SUBTITULOS | {".lrc"}


def _mismo_disco(origen: str, destino: str) -> bool:
    carpeta = os.path.dirname(origen)
    while not os.path.isdir(carpeta) and carpeta != os.path.dirname(carpeta):
        carpeta = os.path.dirname(carpeta)
    try:
        return os.stat(carpeta).st_dev == os.stat(destino).st_dev
    except OSError:
        return False


def buscar_objetivo(enlace: str, raices: list[str]) -> str | None:
    """Adónde quería apuntar un acceso directo roto.

    Otro contenedor pudo crearlo con los discos montados en otra ruta: FileBot
    veía «/volume1/Peliculas/…» donde el NAS tiene «/volume5/Disco5/Peliculas/…».
    Solo se acepta si hay un único archivo posible."""
    partes = os.path.normpath(os.path.join(os.path.dirname(enlace), os.readlink(enlace))).strip("/").split("/")
    bases = set(raices)
    for raiz in raices:
        try:
            bases |= {os.path.join(raiz, d) for d in os.listdir(raiz) if not d.startswith(("@", "."))}
        except OSError:
            continue
    for i in range(len(partes) - 1):  # de lo más concreto a lo menos; nunca solo el nombre
        hallados = {os.path.realpath(r) for b in bases if os.path.isfile(r := os.path.join(b, *partes[i:]))}
        if hallados:
            return hallados.pop() if len(hallados) == 1 else None
    return None


def revisar(origenes: list[str], operaciones_hechas: list[dict], raices: list[str],
            permitido: Callable[[str], bool]) -> list[dict]:
    """Lista de problemas: {origen, destino, estado, accion, motivo}.

    estado: «roto», «falta» o «acceso_directo» (funciona, pero es más frágil).
    accion: «enlace_duro», «acceso_directo» o None si no se puede arreglar."""
    salida: dict[str, dict] = {}

    def anotar(origen: str, destino: str | None, estado: str, motivo: str = "") -> None:
        if destino and not permitido(destino):
            destino, motivo = None, "Apunta fuera de las carpetas permitidas."
        accion = None
        if destino:
            accion = "enlace_duro" if _mismo_disco(origen, destino) else "acceso_directo"
        if estado == "acceso_directo" and accion != "enlace_duro":
            return  # funciona y no se puede mejorar: no es un problema
        salida[origen] = {"origen": origen, "destino": destino, "estado": estado, "accion": accion, "motivo": motivo}

    for op in operaciones_hechas:
        pares = [(op["origen"], op["destino"], op["tamano"])]
        pares += [(p[0], p[1], None) for p in (op.get("extras") or {}).get("subtitulos", [])]
        for origen, destino, tamano in pares:
            if not destino or os.path.exists(origen) or not permitido(origen):
                continue
            estado = "roto" if os.path.islink(origen) else "falta"
            if not os.path.isfile(destino):
                anotar(origen, None, estado, "El archivo ya no está en la biblioteca.")
            elif tamano is not None and os.path.getsize(destino) != tamano:
                anotar(origen, None, estado, "El archivo de la biblioteca ha cambiado: ya no es el del torrent.")
            else:
                anotar(origen, destino, estado)
    for carpeta in origenes:
        for raiz, dirs, archivos in os.walk(carpeta):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "@eaDir")
            for nombre in sorted(archivos):
                ruta = os.path.join(raiz, nombre)
                if ruta in salida or not os.path.islink(ruta) \
                        or os.path.splitext(nombre)[1].lower() not in EXTENSIONES:
                    continue
                if os.path.isfile(ruta):
                    anotar(ruta, os.path.realpath(ruta), "acceso_directo")
                    continue
                objetivo = buscar_objetivo(ruta, raices)
                anotar(ruta, objetivo, "roto", "" if objetivo else "No se encuentra el archivo al que apuntaba.")
    return sorted(salida.values(), key=lambda p: (("roto", "falta", "acceso_directo").index(p["estado"]), p["origen"]))


def reparar(problema: dict) -> str:
    """Vuelve a poner el archivo en Descargas. Devuelve «enlace_duro» o «mover_y_enlazar»."""
    origen, destino = problema["origen"], problema["destino"]
    if os.path.lexists(origen) and not os.path.islink(origen):
        raise operaciones.ErrorOperacion("Ya hay un archivo normal en Descargas con ese nombre.")
    try:
        os.makedirs(os.path.dirname(origen), exist_ok=True)
        if problema["accion"] == "enlace_duro":
            try:
                operaciones.sustituir_por_enlace(origen, destino, duro=True)
                return "enlace_duro"
            except OSError as e:
                if e.errno not in operaciones.SIN_ENLACE_DURO:
                    raise
                if os.path.exists(origen):
                    raise operaciones.ErrorOperacion("Aquí no se pueden crear enlaces duros; el acceso directo "
                                                     "se queda como estaba.") from e
        operaciones.sustituir_por_enlace(origen, destino, duro=False)
        return "mover_y_enlazar"
    except OSError as e:
        raise operaciones._explicar(e, "reparar el enlace") from e
