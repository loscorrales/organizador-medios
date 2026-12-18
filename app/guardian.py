"""Que nada se quede colgado sin que nadie se entere.

Si el planificador deja de latir, se apunta en el registro en qué estaba, se para y se pone otro en su sitio. Si
eso tampoco funciona, el contenedor se cierra y Docker lo vuelve a arrancar, que es mejor que una app parada en
silencio. También comprueba al arrancar y cada hora que todo está en su sitio."""
from __future__ import annotations

import logging
import os
import sys
import threading
import time
import traceback

log = logging.getLogger("guardian")
COLGADO = 15 * 60          # sin latir en este tiempo, el planificador se da por colgado
RELEVOS = 2                # después de tantos relevos sin éxito, se reinicia el contenedor
REVISAR_CADA = 3600


def pila(hilo: threading.Thread) -> str:
    marco = sys._current_frames().get(getattr(hilo, "ident", None) or -1)
    return "".join(traceback.format_stack(marco)[-6:]) if marco else ""


class Guardian(threading.Thread):
    def __init__(self, crear_planificador, motor, paso: float = 60, salir=os._exit):
        super().__init__(name="guardian", daemon=True)
        self.crear, self.motor, self.paso, self.salir = crear_planificador, motor, paso, salir
        self.planificador = crear_planificador()
        self.relevos, self._parar, self._revisado = 0, threading.Event(), 0.0

    def parar(self) -> None:
        self._parar.set()
        self.planificador.parar()

    def revisar(self, ahora: float | None = None) -> None:
        ahora = ahora or time.time()
        p = self.planificador
        if ahora - self._revisado >= REVISAR_CADA:
            self._revisado = ahora
            try:
                self.motor.salud.comprobar()
            except Exception:  # noqa: BLE001
                log.exception("No se pudo comprobar el estado")
        if p.is_alive() and ahora - p.latido < COLGADO:
            self.relevos = 0
            return
        if self.relevos >= RELEVOS:
            log.error("El planificador sigue sin responder. Reinicio el contenedor para que Docker lo arranque limpio.")
            logging.shutdown()
            self.salir(3)
            return
        self.relevos += 1
        donde = pila(p) if p.is_alive() else "se había parado"
        log.error("El planificador lleva %s minutos sin responder; pongo otro en su sitio. Estaba en:\n%s",
                  int((ahora - p.latido) // 60), donde)
        p.parar()
        self.planificador = self.crear()
        self.planificador.start()

    def run(self) -> None:
        self.planificador.start()
        while True:
            try:
                self.revisar()
            except Exception:  # noqa: BLE001 - el guardián nunca debe morir
                log.exception("Error en el guardián")
            if self._parar.wait(self.paso):
                return
