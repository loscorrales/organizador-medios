"""Papelera: lo que se quita de la biblioteca o de Descargas se puede recuperar durante unos días.

Cada cosa se queda en su mismo disco (es un cambio de nombre, inmediato), en una
carpeta oculta. El espacio se libera al vaciarla.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
import uuid

from . import operaciones

log = logging.getLogger("papelera")
CARPETA = ".papelera-organizador"     # con punto: ni Plex ni los recorridos de esta aplicación entran


class Papelera:
    def __init__(self, motor):
        self.motor = motor
        self.ruta = os.path.join(motor.config.carpeta, "papelera.json")
        self._lock = threading.RLock()
        try:
            with open(self.ruta, encoding="utf-8") as f:
                self.cosas = [c for c in json.load(f) if isinstance(c, dict) and c.get("sitio") and c.get("origen")]
        except (OSError, ValueError):
            self.cosas = []

    @property
    def dias(self) -> int:
        return int(self.motor.config.get("papelera_dias", 7) or 0)

    def _guardar(self) -> None:
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.cosas, f, ensure_ascii=False)
        os.replace(self.ruta + ".tmp", self.ruta)

    @staticmethod
    def _raiz(ruta: str) -> str:
        """La carpeta más alta del mismo disco dentro de lo permitido."""
        from .motor import dentro_de_raices
        actual = os.path.dirname(os.path.abspath(ruta))
        disco = os.lstat(ruta).st_dev
        while True:
            padre = os.path.dirname(actual)
            if padre == actual or not dentro_de_raices(padre) or os.stat(padre).st_dev != disco or not os.access(padre, os.W_OK):
                return actual
            actual = padre

    def tirar(self, ruta: str, motivo: str = "", origen: str = "") -> int:
        """Quita `ruta` de su sitio (`origen`: a dónde volvería, si no es ahí). Devuelve los bytes que ya se han liberado (0 si está en la papelera)."""
        carpeta = os.path.isdir(ruta) and not os.path.islink(ruta)
        tamano = sum(os.lstat(os.path.join(r, n)).st_size for r, _, a in os.walk(ruta) for n in a) if carpeta else os.lstat(ruta).st_size
        if os.path.islink(ruta):
            os.remove(ruta)
            return 0
        if not self.dias:
            shutil.rmtree(ruta) if carpeta else os.remove(ruta)
            self.motor.informe.borrado(tamano)
            return tamano
        id_ = uuid.uuid4().hex[:12]
        sitio = os.path.join(self._raiz(ruta), CARPETA, id_, os.path.basename(origen or ruta))
        os.makedirs(os.path.dirname(sitio), mode=0o700)
        with self._lock:
            # Se apunta antes de mover: si se corta la luz, se sabe dónde está.
            self.cosas.append({"id": id_, "origen": origen or ruta, "sitio": sitio, "fecha": time.time(), "tamano": tamano, "motivo": motivo})
            self._guardar()
            try:
                os.rename(ruta, sitio)
            except OSError:
                self.cosas.pop()
                self._guardar()
                os.rmdir(os.path.dirname(sitio))
                raise
        self.motor.informe.borrado(tamano)
        log.info("A la papelera: %s", origen or ruta)
        return 0

    def lista(self) -> list[dict]:
        with self._lock:
            vivas = [c for c in self.cosas if os.path.lexists(c["sitio"])]
        limite = self.dias * 86400
        return [{"id": c["id"], "nombre": os.path.basename(c["origen"]), "origen": c["origen"], "fecha": c["fecha"], "tamano": c["tamano"],
                 "motivo": c.get("motivo", ""), "queda": max(0, c["fecha"] + limite - time.time())} for c in sorted(vivas, key=lambda c: -c["fecha"])]

    def restaurar(self, id_: str) -> str:
        with self._lock:
            c = next((x for x in self.cosas if x["id"] == id_), None)
            if not c or not os.path.lexists(c["sitio"]):
                raise operaciones.ErrorOperacion("Ya no está en la papelera.")
            if os.path.lexists(c["origen"]):
                raise operaciones.ErrorOperacion("En su sitio ya hay otro archivo con ese nombre.")
            try:
                os.makedirs(os.path.dirname(c["origen"]), exist_ok=True)
                os.rename(c["sitio"], c["origen"])
            except OSError as e:
                raise operaciones._explicar(e, "recuperarlo") from e
            self._olvidar(c)
        log.info("Recuperado de la papelera: %s", c["origen"])
        return c["origen"]

    def _olvidar(self, c: dict) -> None:
        self.cosas.remove(c)
        self._guardar()
        for carpeta in (os.path.dirname(c["sitio"]), os.path.dirname(os.path.dirname(c["sitio"]))):
            try:
                os.rmdir(carpeta)
            except OSError:
                break

    def vaciar(self, ids: list[str] | None = None, antes_de: float | None = None) -> int:
        """Borra de verdad. `ids`: solo esos; `antes_de`: solo lo más antiguo."""
        liberado = 0
        with self._lock:
            for c in list(self.cosas):
                if ids is not None and c["id"] not in ids or antes_de is not None and c["fecha"] > antes_de:
                    continue
                if os.path.basename(os.path.dirname(os.path.dirname(c["sitio"]))) != CARPETA:
                    continue
                try:
                    if os.path.isdir(c["sitio"]):
                        shutil.rmtree(c["sitio"])
                    elif os.path.lexists(c["sitio"]):
                        os.remove(c["sitio"])
                except OSError as e:
                    log.warning("No se pudo vaciar %s: %s", os.path.basename(c["sitio"]), e.strerror)
                    continue
                liberado += c["tamano"]
                self._olvidar(c)
        return liberado

    def caducar(self, ahora: float) -> None:
        if self.dias and (n := self.vaciar(antes_de=ahora - self.dias * 86400)):
            self.motor.resumen.apuntar_vaciado(n)
            log.info("Papelera: %.1f GB liberados", n / 1e9)
