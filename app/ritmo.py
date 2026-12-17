"""Velocidad de subida según la hora y según si alguien está viendo Plex. Solo con Download Station."""
from __future__ import annotations

import logging
import time

from .red import ErrorFuente

log = logging.getLogger("ritmo")
CADA = 60


def _minutos(texto: str) -> int:
    try:
        h, m = (int(x) for x in str(texto).split(":")[:2])
        return h % 24 * 60 + m % 60
    except ValueError:
        return 0


class Ritmo:
    def __init__(self, motor):
        self.motor = motor
        self._mirado = 0.0
        self.aplicado: int | None = None          # KB/s puestos por última vez; 0 = sin límite
        self.motivo = ""
        self.error = ""

    def _toca(self, ahora: float) -> tuple[int, str]:
        c, t = self.motor.config, time.localtime(ahora)
        kb = lambda clave: int(float(c.get(clave) or 0) * 1000)  # noqa: E731
        if kb("ritmo_plex") and self._viendo():
            return kb("ritmo_plex"), "alguien está viendo Plex"
        desde, hasta, es = _minutos(c.get("ritmo_desde")), _minutos(c.get("ritmo_hasta")), t.tm_hour * 60 + t.tm_min
        noche = desde <= es < hasta if desde <= hasta else es >= desde or es < hasta
        return (kb("ritmo_noche"), "de noche") if noche else (kb("ritmo_dia"), "de día")

    def _viendo(self) -> bool:
        plex = self.motor.plex()
        try:
            return plex.configurado and plex.viendo() > 0
        except ErrorFuente:
            return False

    def revisar(self, ahora: float) -> None:
        ds = self.motor.gestor()
        if not self.motor.config.get("ritmo_activo") or ds.absoluto or not ds.configurado:
            self.aplicado = None
            return
        if ahora - self._mirado < CADA:
            return
        self._mirado = ahora
        kb, motivo = self._toca(ahora)
        if kb == self.aplicado:
            return
        if not ds.limitar_subida(kb):
            if not self.error:
                self.error = "Esa cuenta de DSM no puede cambiar la velocidad: tiene que ser administradora."
                log.warning("%s", self.error)
            return
        self.aplicado, self.motivo, self.error = kb, motivo, ""
        log.info("Subida: %s (%s)", f"{kb / 1000:g} MB/s" if kb else "sin límite", motivo)
