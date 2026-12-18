"""Recorrer los discos sin volver a mirar lo que no ha cambiado.

De cada carpeta se recuerda lo que tenía. Si su fecha de modificación es la misma, se aprovecha sin preguntar al
disco por cada archivo: en una biblioteca grande, la segunda vuelta es muchas veces más rápida y los discos
apenas trabajan. Las carpetas de Descargas se miran siempre enteras, porque ahí los archivos crecen."""
from __future__ import annotations

import os
import threading

MAX_CARPETAS = 200_000
_cache: dict[str, tuple[int, list[tuple[str, bool, bool, int, int, int]]]] = {}
_lock = threading.Lock()
estadistica = {"vistas": 0, "aprovechadas": 0}


def _entradas(carpeta: str, sin_cache: bool) -> list[tuple[str, bool, bool, int, int, int]]:
    """[(nombre, es_carpeta, es_enlace, tamaño, dispositivo, inodo)]"""
    try:
        marca = os.stat(carpeta).st_mtime_ns
    except OSError:
        return []
    if not sin_cache:
        with _lock:
            previo = _cache.get(carpeta)
        if previo and previo[0] == marca:
            estadistica["aprovechadas"] += 1
            return previo[1]
    salida = []
    try:
        with os.scandir(carpeta) as it:
            for e in it:
                try:
                    enlace = e.is_symlink()
                    es_dir = e.is_dir(follow_symlinks=False)
                    st = e.stat(follow_symlinks=False) if not es_dir else None
                except OSError:
                    continue
                salida.append((e.name, es_dir, enlace, st.st_size if st else 0, st.st_dev if st else 0, st.st_ino if st else 0))
    except OSError:
        return []
    estadistica["vistas"] += 1
    if not sin_cache:
        with _lock:
            if len(_cache) > MAX_CARPETAS:
                _cache.clear()
            _cache[carpeta] = (marca, salida)
    return salida


def archivos(base: str, extensiones: set[str] | None = None, saltar=lambda carpeta: False, siempre: tuple[str, ...] = (), parar=None):
    """Recorre `base` y da (ruta, tamaño, dispositivo, inodo) de cada archivo normal (no accesos directos).

    Se saltan las carpetas que empiezan por «.», «@» o «#». `siempre`: prefijos que no se aprovechan nunca."""
    pendientes = [os.path.abspath(base)]
    while pendientes:
        carpeta = pendientes.pop()
        if parar and parar():
            return
        sin_cache = any(carpeta == p or carpeta.startswith(p.rstrip(os.sep) + os.sep) for p in siempre)
        for nombre, es_dir, enlace, tamano, dev, ino in _entradas(carpeta, sin_cache):
            ruta = os.path.join(carpeta, nombre)
            if es_dir:
                if not enlace and not nombre.startswith((".", "@", "#")) and not saltar(ruta):
                    pendientes.append(ruta)
            elif not enlace and (extensiones is None or os.path.splitext(nombre)[1].lower() in extensiones):
                yield ruta, tamano, dev, ino


def olvidar() -> None:
    with _lock:
        _cache.clear()
