"""Ratio por tracker y lo subido cada semana. Una foto al día de lo que llevan subido tus torrents."""
from __future__ import annotations

import datetime
import json
import os
import threading
import urllib.parse

from .red import ErrorFuente

DIAS = 200


class Estadisticas:
    def __init__(self, motor):
        self.motor = motor
        self.ruta = os.path.join(motor.config.carpeta, "estadisticas.json")
        self._lock = threading.Lock()
        try:
            with open(self.ruta, encoding="utf-8") as f:
                self.dias = dict(json.load(f))
        except (OSError, ValueError, TypeError):
            self.dias = {}

    def _de(self, t) -> str:
        suyo = self.motor.torrents.tracker_de(t)
        if suyo:
            return suyo["nombre"]
        maquinas = sorted(t.maquinas)
        return ".".join(maquinas[0].split(".")[-2:]) if maquinas else "Sin tracker"

    def ahora(self) -> dict:
        """{tracker: {subido, bajado, torrents}} de lo que hay ahora en el gestor."""
        salida: dict[str, dict] = {}
        for t in self.motor.gestor().torrents():
            x = salida.setdefault(self._de(t), {"subido": 0, "bajado": 0, "torrents": 0})
            x["subido"] += t.subido
            x["bajado"] += min(t.bajado, t.tamano) if t.tamano else t.bajado
            x["torrents"] += 1
        return salida

    def revisar(self, ahora: float) -> None:
        hoy = datetime.date.fromtimestamp(ahora).isoformat()
        if hoy in self.dias or not self.motor.gestor().configurado:
            return
        try:
            foto = self.ahora()
        except ErrorFuente:
            return
        with self._lock:
            self.dias[hoy] = {k: v["subido"] for k, v in foto.items()}
            self.dias = dict(sorted(self.dias.items())[-DIAS:])
            with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self.dias, f)
            os.replace(self.ruta + ".tmp", self.ruta)

    def resumen(self) -> dict:
        try:
            foto = self.ahora()
        except ErrorFuente as e:
            return {"error": str(e), "trackers": [], "semanas": []}
        trackers = [{"nombre": k, **v, "ratio": round(v["subido"] / v["bajado"], 2) if v["bajado"] else None}
                    for k, v in sorted(foto.items(), key=lambda x: -x[1]["subido"])]
        # Lo subido cada semana: la diferencia entre la última foto de una semana y la de la anterior.
        por_semana: dict[str, int] = {}
        for dia, valores in sorted(self.dias.items()):
            a, s, _ = datetime.date.fromisoformat(dia).isocalendar()
            por_semana[f"{a}-{s:02d}"] = sum(valores.values())
        claves = sorted(por_semana)
        semanas = [{"semana": k, "subido": max(0, por_semana[k] - por_semana[claves[i - 1]])} for i, k in enumerate(claves) if i][-12:]
        return {"trackers": trackers, "semanas": semanas, "desde": min(self.dias) if self.dias else None}
