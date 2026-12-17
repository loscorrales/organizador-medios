"""Lista de deseos y temporadas completas. Solo trabaja con los trackers encendidos."""
from __future__ import annotations

import html
import json
import logging
import os
import re
import threading
import time
import uuid

from . import operaciones
from .analizador import analizar
from .comparar import normalizar
from .red import ErrorFuente
from .tracker import CALIDADES, Tracker

log = logging.getLogger("deseos")
CADA = 6 * 3600
MAXIMO = 200
SUELTOS = 3                           # capítulos sueltos de una temporada para que merezca la pena el pack


class Deseos:
    def __init__(self, motor):
        self.motor = motor
        self.ruta = os.path.join(motor.config.carpeta, "deseos.json")
        self._lock, self._mirado, self._hilo = threading.Lock(), 0.0, None
        try:
            with open(self.ruta, encoding="utf-8") as f:
                datos = json.load(f)
            self.lista, self.temporadas, self.ignoradas = list(datos["lista"]), list(datos["temporadas"]), set(datos["ignoradas"])
        except (OSError, ValueError, KeyError, TypeError):
            self.lista, self.temporadas, self.ignoradas = [], [], set()

    def _guardar(self) -> None:
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"lista": self.lista, "temporadas": self.temporadas, "ignoradas": sorted(self.ignoradas)}, f, ensure_ascii=False)
        os.replace(self.ruta + ".tmp", self.ruta)

    @property
    def activo(self) -> bool:
        return self.motor.config.modulos()["trackers"] and self.motor.tracker().configurado

    def estado(self) -> dict:
        return {"lista": self.lista, "temporadas": self.temporadas, "mirando": self._hilo is not None}

    def anadir(self, datos: dict) -> None:
        try:
            tmdb = int(datos.get("tmdb") or 0)
        except (TypeError, ValueError):
            tmdb = 0
        titulo, calidad = str(datos.get("titulo") or "").strip()[:200], str(datos.get("calidad") or "")
        if tmdb <= 0 or not titulo or calidad and calidad not in CALIDADES:
            raise operaciones.ErrorOperacion("Elige una película de la lista.")
        with self._lock:
            if any(d["tmdb"] == tmdb for d in self.lista):
                raise operaciones.ErrorOperacion("Ya está en tu lista.")
            if len(self.lista) >= MAXIMO:
                raise operaciones.ErrorOperacion("La lista está llena.")
            self.lista.append({"id": uuid.uuid4().hex[:10], "tmdb": tmdb, "titulo": titulo, "anio": str(datos.get("anio") or "")[:4], "calidad": calidad,
                               "castellano": datos.get("castellano") is not False, "bajar": datos.get("bajar") is True, "hallado": None, "fecha": time.time()})
            self._guardar()
        self._mirado = 0.0

    def quitar(self, id_: str) -> None:
        with self._lock:
            self.lista = [d for d in self.lista if d["id"] != id_]
            self.ignoradas |= {t["clave"] for t in self.temporadas if t["clave"] == id_}
            self.temporadas = [t for t in self.temporadas if t["clave"] != id_]
            self._guardar()

    # ---- mirar -------------------------------------------------------------
    def revisar(self, ahora: float) -> None:
        if not self.activo or self._hilo or ahora - self._mirado < CADA or not (self.lista or self.motor.config.get("temporadas_packs")):
            return
        self._mirado = ahora
        self._hilo = threading.Thread(target=self._trabajo, daemon=True, name="deseos")
        self._hilo.start()

    def _trabajo(self) -> None:
        try:
            mensajes = self.mirar() + (self.mirar_temporadas() if self.motor.config.get("temporadas_packs") else [])
            if mensajes:
                self.motor.novedades.enviar("⭐ <b>Lista de deseos</b>\n" + "\n".join(mensajes[:15]), tipo="deseos", breve="\n".join(mensajes[:15]))
        except Exception as e:  # noqa: BLE001 - se volverá a mirar dentro de unas horas
            log.warning("Lista de deseos: %s", e)
        finally:
            self._hilo = None

    def mirar(self) -> list[str]:
        mensajes = []
        for d in [x for x in self.lista if not x["hallado"]]:
            try:
                todos = self.motor.tracker().buscar(fresco=True, tmdbId=d["tmdb"])
            except ErrorFuente as e:
                log.info("%s", e)
                break
            buenos = Tracker.ordenar([t for t in todos if not t["serie"] and t["semillas"] and (not d["calidad"] or t["resolucion"] == d["calidad"])
                                      and (t["castellano"] or not d["castellano"])])
            if not buenos:
                continue
            t, hecho = buenos[0], "ya está en tu tracker"
            if d["bajar"]:
                try:
                    self.motor.coleccion.bajar(t["id"], t["tamano"])
                    hecho = "se está bajando"
                except (ErrorFuente, operaciones.ErrorOperacion) as e:
                    hecho = f"está en tu tracker, pero no se ha podido bajar: {e}"
            d["hallado"] = {k: t[k] for k in ("id", "nombre", "tamano", "semillas")} | {"bajado": hecho == "se está bajando"}
            mensajes.append(f"· {html.escape(d['titulo'])}: {html.escape(hecho)}")
        if mensajes:
            with self._lock:
                self._guardar()
        return mensajes

    def mirar_temporadas(self) -> list[str]:
        """Temporadas que tienes en capítulos sueltos y de las que ya hay pack."""
        grupos: dict[tuple, dict] = {}
        for t in self.motor.gestor().torrents():
            a = analizar(t.titulo, None)
            if a.tipo == "serie" and a.titulo and a.temporada and a.episodios and len(a.episodios) == 1:
                g = grupos.setdefault((normalizar(a.titulo), a.temporada), {"titulo": a.titulo, "analisis": a, "episodios": set()})
                g["episodios"].add(a.episodios[0])
        mensajes = []
        for (clave, n), g in grupos.items():
            id_ = f"{clave}-{n}"
            if len(g["episodios"]) < SUELTOS or id_ in self.ignoradas or any(t["clave"] == id_ for t in self.temporadas):
                continue
            ficha = self.motor.series.fichas.get(clave) or {}
            try:
                serie = ficha.get("id") or getattr(self.motor.tmdb().identificar(g["analisis"]), "id", None)
                lista = self.motor.tracker().buscar(fresco=True, tmdbId=serie, seasonNumber=n) if serie else []
            except ErrorFuente as e:
                log.info("%s", e)
                break
            packs = Tracker.ordenar([t for t in lista if t["serie"] and t["semillas"] and not re.search(r"S\d+[ ._]?E\d+", t["nombre"], re.I)])
            if packs:
                p = packs[0]
                self.temporadas.append({"clave": id_, "titulo": g["titulo"], "temporada": n, "sueltos": len(g["episodios"]), "id": p["id"], "nombre": p["nombre"],
                                        "tamano": p["tamano"], "semillas": p["semillas"]})
                mensajes.append(f"· {html.escape(g['titulo'])}: ya hay temporada {n} completa")
        if mensajes:
            with self._lock:
                self._guardar()
        return mensajes
