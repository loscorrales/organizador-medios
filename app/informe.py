"""Informe de cada mes, solo en la web: lo que ha entrado, lo que se ha borrado, el espacio y el ratio."""
from __future__ import annotations

import json
import logging
import os
import threading
import time

log = logging.getLogger("informe")
MESES = 36


def mes_de(ahora: float) -> str:
    return time.strftime("%Y-%m", time.localtime(ahora))


class Informe:
    def __init__(self, motor):
        self.motor = motor
        self.ruta = os.path.join(motor.config.carpeta, "informe.json")
        self._lock, self._dia = threading.Lock(), ""
        try:
            with open(self.ruta, encoding="utf-8") as f:
                self.meses = dict(json.load(f))
        except (OSError, ValueError, TypeError):
            self.meses = {}

    def _guardar(self) -> None:
        self.meses = dict(sorted(self.meses.items())[-MESES:])
        try:
            with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self.meses, f)
            os.replace(self.ruta + ".tmp", self.ruta)
        except OSError as e:
            log.info("Informe: %s", e.strerror)

    def borrado(self, tamano: int, cuantos: int = 1) -> None:
        """Lo que se quita de los discos, vaya a la papelera o no. En negativo, si se recupera."""
        with self._lock:
            m = self.meses.setdefault(mes_de(time.time()), {})
            m["borradas"], m["borrado"] = max(0, m.get("borradas", 0) + cuantos), max(0, m.get("borrado", 0) + tamano)
            self._guardar()

    def revisar(self, ahora: float) -> None:
        """Una foto al día: lo que queda libre y lo subido y bajado."""
        hoy = time.strftime("%Y-%m-%d", time.localtime(ahora))
        if hoy == self._dia:
            return
        self._dia = hoy
        libre = sum(d["libre"] for d in self.motor.espacio.discos())
        total = {"subido": 0, "bajado": 0}
        if self.motor.gestor().configurado and self.motor.config.modulos()["torrents"]:
            for t in self.motor.estadisticas.ahora().values():
                total = {k: total[k] + t[k] for k in total}
        with self._lock:
            m = self.meses.setdefault(mes_de(ahora), {})
            for k, v in (("libre", libre), *total.items()):
                m.setdefault(f"{k}_antes", v)
                m[k] = v
            self._guardar()

    def de(self, mes: str) -> dict:
        try:
            t = time.strptime(mes, "%Y-%m")
        except ValueError:
            mes = mes_de(time.time())
            t = time.strptime(mes, "%Y-%m")
        desde = time.mktime((t.tm_year, t.tm_mon, 1, 0, 0, 0, 0, 0, -1))
        hasta = time.mktime((t.tm_year, t.tm_mon + 1, 1, 0, 0, 0, 0, 0, -1))
        m, entrado = self.meses.get(mes, {}), self.motor.historial.entre(desde, hasta)
        bajado = m.get("bajado", 0)
        return {"mes": mes, "meses": sorted({*self.meses, *self.motor.historial.meses(), mes_de(time.time())}, reverse=True), "entrado": entrado,
                "anadidas": sum(x["cuantos"] for x in entrado), "anadido": sum(x["tamano"] for x in entrado),
                "borradas": m.get("borradas", 0), "borrado": m.get("borrado", 0), "libre": m.get("libre"),
                "cambio": m["libre"] - m["libre_antes"] if "libre" in m else None,
                "subido": max(0, m["subido"] - m["subido_antes"]) if "subido" in m else None,
                "ratio": round(m["subido"] / bajado, 2) if bajado else None, "ratio_antes": round(m["subido_antes"] / m["bajado_antes"], 2) if m.get("bajado_antes") else None,
                "ultimos": self.motor.historial.titulos_entre(desde, hasta)}
