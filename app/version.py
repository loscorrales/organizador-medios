"""Mira una vez al día en GitHub si hay una versión más nueva. Solo avisa: no actualiza nada."""
from __future__ import annotations

import logging
import re

from . import __version__
from .red import ErrorFuente, pedir

log = logging.getLogger("version")
URL = "https://raw.githubusercontent.com/loscorrales/organizador-medios/main/NOVEDADES.md"
CADA = 86400


def numeros(v: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", v)[:3])


def leer(texto: str, actual: str) -> dict | None:
    """Del NOVEDADES.md, lo posterior a `actual`: {version, cambios}."""
    version, cambios, ultima = "", [], ""
    for linea in texto.splitlines():
        if m := re.match(r"## (\d+\.\d+\.\d+)\s*$", linea):
            version = m[1]
            ultima = ultima or version
            if numeros(version) <= numeros(actual):
                break
        elif linea.startswith("- ") and version:
            cambios.append(linea[2:].strip()[:200])
    return {"version": ultima, "cambios": cambios[:8]} if ultima and numeros(ultima) > numeros(actual) else None


class Version:
    def __init__(self, config):
        self.config, self.nueva, self._mirado = config, None, 0.0

    def revisar(self, ahora: float) -> None:
        if not self.config.get("avisar_version", True):
            self.nueva = None
            return
        if ahora - self._mirado < CADA:
            return
        self._mirado = ahora
        try:
            self.nueva = leer(pedir("GitHub", URL).decode("utf-8", "replace"), __version__)
        except ErrorFuente as e:
            log.info("No se pudo mirar si hay versión nueva: %s", e)
