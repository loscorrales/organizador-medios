"""Espacio libre de cada disco, contando lo que Download Station aún tiene que bajar."""
from __future__ import annotations

import html
import logging
import os

from .red import ErrorFuente

log = logging.getLogger("espacio")


def _montajes(raices: list[str], tabla: str = "/proc/self/mountinfo") -> list[str]:
    """Las carpetas montadas. «/volume1» a secas es del contenedor, no del NAS."""
    dentro = []
    try:
        with open(tabla, encoding="utf-8") as f:
            for linea in f:
                ruta = linea.split()[4].replace("\\040", " ")
                if any(ruta == r or ruta.startswith(r + os.sep) for r in raices):
                    dentro.append(ruta)
    except (OSError, IndexError):
        pass
    return sorted(set(dentro)) or [r for r in raices if os.path.isdir(r)]


class Espacio:
    def __init__(self, motor):
        self.motor = motor
        self._avisado: dict[str, str] = {}
        self.ultimo: list[dict] = []

    def discos(self) -> list[dict]:
        """[{nombre, ruta, total, libre, bajando, estado}]. estado: «», «poco» o «no_cabe»."""
        from .motor import raices_permitidas
        raices, discos = raices_permitidas(), []
        for ruta in _montajes(raices):
            try:
                s = os.statvfs(ruta)
            except OSError:
                continue
            if s.f_blocks:
                total, libre = s.f_blocks * s.f_frsize, s.f_bavail * s.f_frsize
                # Dos carpetas compartidas del mismo volumen tienen el mismo total y (salvo lo que baje entretanto) lo mismo libre.
                d = next((x for x in discos if x["total"] == total and abs(x["libre"] - libre) < 1024 ** 3), None)
                if not d:
                    d = {"nombres": [], "rutas": [], "total": total, "libre": libre, "bajando": 0}
                    discos.append(d)
                d["nombres"].append(os.path.basename(ruta) or ruta)
                d["rutas"].append(ruta)
        self._sumar_descargas(discos, raices)
        minimo = int(self.motor.config.get("espacio_minimo", 5) or 0)
        for d in discos:
            d["nombre"] = ", ".join(d.pop("nombres"))
            d["estado"] = "" if not minimo else "no_cabe" if d["bajando"] > d["libre"] else "poco" if d["libre"] * 100 < d["total"] * minimo else ""
        self.ultimo = sorted(discos, key=lambda d: d["rutas"])
        return self.ultimo

    def _sumar_descargas(self, discos: list[dict], raices: list[str]) -> None:
        ds = self.motor.download_station()
        if not ds.configurado:
            return
        try:
            torrents = ds.torrents()
        except ErrorFuente:
            return
        for t in torrents:
            if t.bajado_entero or t.tamano <= t.bajado:
                continue
            carpeta = self.motor.torrents.carpeta_local(t.carpeta, raices)
            suyo = max((d for d in discos if carpeta and any((carpeta + os.sep).startswith(r.rstrip(os.sep) + os.sep) for r in d["rutas"])),
                       key=lambda d: max(len(r) for r in d["rutas"]), default=None)
            if suyo:
                suyo["bajando"] += t.tamano - t.bajado

    @staticmethod
    def texto(d: dict) -> str:
        gb = lambda n: f"{n / 1024 ** 3:.0f} GB"  # noqa: E731
        if d["estado"] == "no_cabe":
            return f"{d['nombre']}: no cabe lo que se está bajando. Faltan por bajar {gb(d['bajando'])} y quedan {gb(d['libre'])} libres."
        return f"{d['nombre']}: quedan {gb(d['libre'])} libres ({d['libre'] * 100 / d['total']:.0f} %)."

    def revisar(self) -> list[str]:
        """Avisos nuevos: uno por disco, y otro si empeora. Se olvida cuando se recupera con holgura."""
        mensajes, minimo = [], int(self.motor.config.get("espacio_minimo", 5) or 0)
        for d in self.discos():
            clave, antes = d["rutas"][0], self._avisado.get(d["rutas"][0], "")
            if d["estado"] and d["estado"] != antes and antes != "no_cabe":
                mensajes.append(self.texto(d))
            if d["estado"]:
                self._avisado[clave] = d["estado"]
            elif d["libre"] * 100 >= d["total"] * (minimo + 1):
                self._avisado.pop(clave, None)
            elif antes == "no_cabe":
                self._avisado[clave] = "poco"
        for m in mensajes:
            log.warning("%s", m)
        return [html.escape(m) for m in mensajes]
