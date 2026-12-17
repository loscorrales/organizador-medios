"""Recuerda tus correcciones: si dices qué es un título, los siguientes con ese nombre ya no preguntan."""
from __future__ import annotations

import json
import os
import threading

from .comparar import normalizar

MAXIMO = 1000


class Aprendido:
    def __init__(self, motor):
        self.ruta, self._lock = os.path.join(motor.config.carpeta, "aprendido.json"), threading.Lock()
        try:
            with open(self.ruta, encoding="utf-8") as f:
                self.casos = {str(k): dict(v) for k, v in json.load(f).items()}
        except (OSError, ValueError, TypeError, AttributeError):
            self.casos = {}

    @staticmethod
    def _clave(tipo: str, titulo: str, anio) -> str:
        """De una película cuenta también el año; las series lo llevan unas veces sí y otras no."""
        return f"{tipo}:{normalizar(titulo)}" + (f":{anio}" if tipo == "pelicula" and anio else "")

    def _guardar(self) -> None:
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.casos, f, ensure_ascii=False)
        os.replace(self.ruta + ".tmp", self.ruta)

    def aprender(self, tipo: str, titulo: str, anio, caso: dict) -> None:
        if not titulo or not normalizar(titulo) or not caso.get("id"):
            return
        with self._lock:
            clave = self._clave(tipo, titulo, anio)
            self.casos.pop(clave, None)
            self.casos[clave] = {"leido": titulo, "tipo": tipo, **{k: caso.get(k) for k in ("id", "fuente", "titulo", "anio")}}
            self.casos = dict(list(self.casos.items())[-MAXIMO:])
            self._guardar()

    def buscar(self, tipo: str, titulo: str, anio) -> dict | None:
        return self.casos.get(self._clave(tipo, titulo, anio)) if titulo else None

    def lista(self) -> list[dict]:
        return [{"clave": k, **v} for k, v in reversed(self.casos.items())]

    def olvidar(self, clave: str) -> None:
        with self._lock:
            if self.casos.pop(clave, None):
                self._guardar()
