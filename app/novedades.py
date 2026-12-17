"""Decide quién avisa de lo nuevo: el organizador al momento o Plex cuando ya se puede ver."""
from __future__ import annotations

import json
import logging
import os
import threading
import time

from . import avisos
from .red import ErrorFuente

log = logging.getLogger("novedades")
ESPERA_PLEX = 45 * 60        # si Plex no lo muestra en este tiempo, se avisa igualmente
CADA = 60


class Novedades:
    def __init__(self, motor):
        self.motor, self.config = motor, motor.config
        self.ruta = os.path.join(motor.config.carpeta, "avisos-pendientes.json")
        self._lock = threading.Lock()
        self._ultima = 0.0
        try:
            with open(self.ruta, encoding="utf-8") as f:
                self.pendientes = [p for p in json.load(f) if isinstance(p, dict) and p.get("hechos")]
        except (OSError, ValueError):
            self.pendientes = []

    @property
    def puede(self) -> bool:
        return bool(self.config.get("telegram_token") and self.config.get("telegram_chat"))

    def enviar(self, texto: str, foto: str | bytes | None = None) -> None:
        if not self.puede or not texto:
            return
        texto = texto.replace("Download Station", self.motor.nombre_gestor)
        try:
            avisos.telegram(self.config.get("telegram_token"), self.config.get("telegram_chat"), texto, foto)
        except avisos.ErrorAviso as e:
            log.warning("Telegram: %s", e)

    def _guardar(self) -> None:
        try:
            with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self.pendientes, f, ensure_ascii=False)
            os.replace(self.ruta + ".tmp", self.ruta)
        except OSError as e:
            log.warning("No se pudieron guardar los avisos pendientes: %s", e.strerror)

    def de_tarea(self, tarea: dict, resumen: dict, hechos: list[dict]) -> None:
        plex = self.motor.plex()
        if hechos and tarea.get("actualizar_plex") and plex.configurado:
            try:
                plex.actualizar([(h["destino"], h["tipo"]) for h in hechos])
            except ErrorFuente as e:
                log.warning("%s", e)
        if not tarea.get("notificar") or not self.puede:
            return
        quien = self.config.get("quien_avisa", "organizador")
        sueltos = []
        if quien != "nadie" and hechos:
            grupos = avisos.agrupar(hechos)
            if not self.config.get("aviso_ficha", True):
                sueltos = [h["nombre"] for h in hechos]
            elif quien == "plex" and plex.configurado and tarea.get("actualizar_plex"):
                with self._lock:
                    self.pendientes += [{"desde": time.time(), "hechos": g} for g in grupos]
                    self._guardar()
            else:
                for g in grupos[:avisos.MAX_FICHAS]:
                    self.ficha(g)
                sueltos = [h["nombre"] for g in grupos[avisos.MAX_FICHAS:] for h in g]
        self.enviar(avisos.resumen_telegram(tarea["nombre"], resumen, sueltos))

    def ficha(self, grupo: list[dict], foto: bytes | None = None) -> None:
        self.enviar(avisos.ficha(grupo), foto or grupo[0]["detalle"].get("poster"))

    def revisar_plex(self, ahora: float | None = None) -> int:
        """Envía lo que Plex ya muestra. Devuelve cuántos avisos han salido."""
        ahora = ahora or time.time()
        if not self.pendientes or ahora - self._ultima < CADA:
            return 0
        self._ultima = ahora
        with self._lock:
            lista = list(self.pendientes)
        plex, enviados = self.motor.plex(), []
        for p in lista:
            h, visto, foto = p["hechos"][-1], None, None
            try:
                visto = plex.buscar_archivo(os.path.basename(h["destino"]), h["tipo"])
            except ErrorFuente as e:
                log.info("%s", e)
            if not visto and ahora - p["desde"] < ESPERA_PLEX:
                continue
            if visto:
                # Manda lo que enseña Plex; lo que no tenga, se completa con lo que ya se sabía.
                d = {**p["hechos"][0]["detalle"], **{k: v for k, v in visto["detalle"].items() if v}}
                p["hechos"][0]["detalle"], p["hechos"][0]["en_plex"] = d, True
                foto = plex.caratula(visto["caratula"]) if visto.get("caratula") else None
            enviados.append(p)
            self.ficha(p["hechos"], foto)
        if enviados:
            with self._lock:
                self.pendientes = [p for p in self.pendientes if p not in enviados]
                self._guardar()
        return len(enviados)
