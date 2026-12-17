"""«Arréglalo todo»: hace lo que es seguro y, de lo demás, dice qué falta por decidir.

Nada de lo que hace borra un vídeo: rehace accesos directos, reanuda torrents y quita carpetas sin nada dentro."""
from __future__ import annotations

import logging

from . import operaciones
from .red import ErrorFuente

log = logging.getLogger("arreglar")


class Arreglar:
    def __init__(self, motor):
        self.motor = motor
        self.hecho: list[str] = []
        self.fallos: list[str] = []
        self.cuando = 0.0

    def lanzar(self) -> None:
        self.motor.repetidos.lanzar("arreglando", self._hacer)

    def _hacer(self) -> None:
        m, rep = self.motor, self.motor.repetidos
        rep.resultado, self.hecho, self.fallos = None, [], []
        for texto, paso in (("Accesos directos", self._enlaces), ("Torrents parados", self._torrents), ("Carpetas vacías", self._vacias),
                            ("Carpetas que parecen vacías", self._ocultas), ("Copias de los .torrent", self._copias), ("Ajustes del gestor", self._ajustes)):
            if rep.parado:
                break
            rep.progreso = texto
            try:
                self.hecho += [x for x in paso() if x]
            except (OSError, ErrorFuente, operaciones.ErrorOperacion) as e:
                self.fallos.append(f"{texto}: {e.strerror if isinstance(e, OSError) else e}")
            except Exception as e:  # noqa: BLE001 - un paso que falle no para a los demás
                log.exception("Arreglar: %s", texto)
                self.fallos.append(f"{texto}: {type(e).__name__}")
        self.cuando = m.reloj()
        rep.resultado = {"hechas": len(self.hecho), "liberado": 0, "errores": self.fallos, "texto": "Hecho" if self.hecho else "Todo estaba bien"}

    def _enlaces(self) -> list[str]:
        malos = [p["origen"] for p in self.motor.revisar_enlaces() if p["accion"] and p["estado"] == "roto"]
        n = self.motor.reparar_enlaces(malos)["hechos"] if malos else 0
        return [f"{n} acceso{'' if n == 1 else 's'} directo{'' if n == 1 else 's'} reparado{'' if n == 1 else 's'}"] if n else []

    def _torrents(self) -> list[str]:
        if not self.motor.gestor().configurado or not self.motor.config.modulos()["torrents"]:
            return []
        return list(self.motor.torrents.vigilar())

    def _vacias(self) -> list[str]:
        if not self.motor.gestor().configurado:
            return []
        n = self.motor.limpieza.borrar_vacias()
        return [f"{n} carpeta{'' if n == 1 else 's'} vacía{'' if n == 1 else 's'} quitada{'' if n == 1 else 's'} de Descargas"] if n else []

    def _ocultas(self) -> list[str]:
        n = self.motor.ocultas.avanzar() if self.motor.gestor().configurado else 0
        return [f"{n} carpeta{'' if n == 1 else 's'} de accesos directos, oculta{'' if n == 1 else 's'}"] if n else []

    def _copias(self) -> list[str]:
        n = self.motor.respaldo.revisar(self.motor.reloj())
        return [f"{n} .torrent guardado{'' if n == 1 else 's'}"] if n else []

    def _ajustes(self) -> list[str]:
        self.fallos += self.motor.torrents.revisar_gestor()
        return []
