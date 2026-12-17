"""Pantallas al momento: se enseña lo último que se sabe y se vuelve a calcular por detrás."""
from __future__ import annotations

import logging
import threading
import time

log = logging.getLogger("instantanea")


class Instantanea:
    """El último resultado de una función lenta. Solo hay un cálculo en marcha a la vez."""

    def __init__(self, calcular, vale: float):
        self.calcular, self.vale = calcular, vale
        self._lock = threading.Lock()
        self._valor, self._cuando, self._clave = None, 0.0, None
        self._epoca, self._hilo = 0, None

    def olvidar(self) -> None:
        """Algo ha cambiado: lo que se estaba calculando ya no sirve."""
        with self._lock:
            self._epoca += 1
            self._valor = None

    def _hacer(self, clave):
        with self._lock:
            epoca = self._epoca
        valor = self.calcular()
        with self._lock:
            if epoca == self._epoca:
                self._valor, self._cuando, self._clave = valor, time.monotonic(), clave
        return valor

    def _por_detras(self, clave) -> None:
        try:
            self._hacer(clave)
        except Exception as e:  # noqa: BLE001 - se volverá a intentar al pedirlo otra vez
            log.info("No se ha podido actualizar: %s", e)
            self.olvidar()                        # al pedirlo otra vez se verá el error, no datos viejos
        finally:
            with self._lock:
                self._hilo = None

    def dar(self, clave=None, esperar: bool = True) -> dict | None:
        """{…, actualizando}. `clave`: si cambia, lo guardado es de otra situación.

        Sin nada guardado se calcula ahora, o con `esperar=False` devuelve None y se calcula por detrás."""
        with self._lock:
            valor = self._valor if clave == self._clave else None
            viejo = time.monotonic() - self._cuando > self.vale
            lanzar = not self._hilo and (viejo if valor is not None else not esperar)
            if lanzar:
                self._hilo = threading.Thread(target=self._por_detras, args=(clave,), daemon=True, name="instantanea")
                self._hilo.start()
            trabajando = self._hilo is not None
        if valor is None:
            return {**self._hacer(clave), "actualizando": False} if esperar else None
        return {**valor, "actualizando": trabajando}
