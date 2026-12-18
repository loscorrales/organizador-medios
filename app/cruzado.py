"""Cross-seed: compartir lo mismo en varios trackers sin ocupar más.

Si un torrent que ya compartes está también en otro de tus trackers, con los mismos archivos byte a byte, se añade
el de ese tracker usando los archivos que ya tienes. Antes de añadirlo se comprueban sus huellas: si no es idéntico,
no se toca. Opcional, y solo con dos trackers o más."""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time

from . import operaciones, resembrar
from .red import ErrorFuente

log = logging.getLogger("cruzado")
REPETIR = 14 * 86400          # cada pareja torrent-tracker se vuelve a mirar pasado este tiempo
POR_VUELTA = 40               # búsquedas por vuelta: los trackers piden ir despacio


def limpio(titulo: str) -> str:
    """«Dune.Part.Two.2024.2160p.UHD…mkv» → «Dune Part Two 2024»: lo que encuentra el buscador."""
    base = re.sub(r"\.(mkv|mp4|avi|iso|m2ts|ts)$", "", titulo, flags=re.I)
    base = re.sub(r"[._]+", " ", base)
    m = re.search(r"^(.*?\b(19|20)\d{2})\b", base)
    return " ".join((m[1] if m else re.split(r"[\[(]|\b(2160p|1080p|720p|S\d{2})", base, flags=re.I)[0]).split())[:80]


class Cruzado:
    def __init__(self, motor):
        self.motor = motor
        self.ruta = os.path.join(motor.config.carpeta, "cruzado.json")
        self._lock = threading.Lock()
        try:
            with open(self.ruta, encoding="utf-8") as f:
                d = json.load(f)
            self.mirados, self.encontrados = dict(d["mirados"]), list(d["encontrados"])
        except (OSError, ValueError, KeyError, TypeError):
            self.mirados, self.encontrados = {}, []
        self.ultima = 0.0

    def _guardar(self) -> None:
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"mirados": self.mirados, "encontrados": self.encontrados}, f, ensure_ascii=False)
        os.replace(self.ruta + ".tmp", self.ruta)

    @property
    def posible(self) -> bool:
        return len(self.motor.tracker().lista) >= 2 and self.motor.gestor().configurado

    def estado(self) -> dict:
        return {"activo": bool(self.motor.config.get("cruzado")), "auto": bool(self.motor.config.get("cruzado_auto")), "posible": self.posible, "encontrados": self.encontrados,
                "trackers": len(self.motor.tracker().lista)}

    # ---- buscar -------------------------------------------------------------------
    def buscar(self) -> None:
        if not self.posible:
            raise operaciones.ErrorOperacion("Hacen falta dos trackers en Ajustes y el gestor de torrents conectado.")
        self.motor.repetidos.lanzar("cruzando", self._buscar)

    def _buscar(self) -> None:
        rep, trackers, torres = self.motor.repetidos, self.motor.tracker(), self.motor.torrents
        rep.resultado, ahora, nuevos, preguntas = None, time.time(), 0, 0
        lista = [t for t in self.motor.gestor().torrents() if t.completo and t.tracker == "bien" and not t.sin_lista]
        ya = {(t.tamano, t.titulo) for t in lista}
        for i, t in enumerate(lista, 1):
            if rep.parado or preguntas >= POR_VUELTA:
                break
            suyo = (torres.tracker_de(t) or {}).get("id")
            tamanos = sorted(n for _, n, _ in t.archivos)
            for clave, nombre, tracker in trackers.lista:
                marca = f"{t.id}|{clave}"
                if clave == suyo or ahora - self.mirados.get(marca, 0) < REPETIR:
                    continue
                rep.progreso = f"{i} de {len(lista)} · {t.titulo[:50]}"
                preguntas += 1
                try:
                    hallados = tracker.buscar(name=limpio(t.titulo))
                except ErrorFuente as e:
                    log.info("%s", e)
                    continue
                self.mirados[marca] = ahora
                for r in hallados:
                    iguales = r["tamano"] == t.tamano and (not r["archivos"] or sorted(n for _, n in r["archivos"]) == tamanos)
                    if iguales and (r["tamano"], r["nombre"]) not in ya and not any(x["id"] == f"{clave}-{r['id']}" for x in self.encontrados):
                        self.encontrados.append({"id": f"{clave}-{r['id']}", "tracker": nombre, "nombre": r["nombre"], "torrent": t.titulo,
                                                 "tamano": t.tamano, "semillas": r["semillas"], "fecha": ahora})
                        nuevos += 1
        self.ultima = ahora
        with self._lock:
            self._guardar()
        rep.resultado = {"hechas": 0, "liberado": 0, "errores": [], "texto": f"{nuevos} nuevo{'' if nuevos == 1 else 's'} para compartir también en otro tracker"}

    # ---- añadir ---------------------------------------------------------------------
    def anadir(self, ids: list[str]) -> None:
        elegidos = [x for x in self.encontrados if x["id"] in set(ids)]
        if not elegidos:
            raise operaciones.ErrorOperacion("La lista ha cambiado. Vuelve a buscar.")
        self.motor.repetidos.lanzar("cruzando", lambda: self._anadir(elegidos))

    def _anadir(self, elegidos: list[dict]) -> int:
        rep, hechos, errores = self.motor.repetidos, 0, []
        rep.resultado = None
        carpetas = self.motor.torrents._carpetas()
        for i, x in enumerate(elegidos, 1):
            if rep.parado or not carpetas:
                break
            rep.progreso = f"{i} de {len(elegidos)} · {x['nombre'][:50]}"
            try:
                datos = self.motor.tracker().bajar(x["id"])
                if resembrar.Ficha(datos).total != x["tamano"]:
                    raise operaciones.ErrorOperacion("en el tracker ha cambiado")
                r = self.motor.torrents.resembrar(datos, carpetas[0], aplicar=True, cruzado=True, esperar=True)
                if not r.get("anadido", True):
                    raise operaciones.ErrorOperacion(r.get("aviso") or "no se pudo añadir")
                hechos += 1
                with self._lock:
                    self.encontrados = [y for y in self.encontrados if y["id"] != x["id"]]
                    self._guardar()
                log.info("Cross-seed: «%s» también en %s", x["nombre"], x["tracker"])
            except (ErrorFuente, operaciones.ErrorOperacion) as e:
                errores.append(f"{x['nombre'][:60]}: {e}")
        rep.resultado = {"hechas": hechos, "liberado": 0, "errores": errores, "texto": f"{hechos} añadido{'' if hechos == 1 else 's'}"}
        return hechos

    def descartar(self, ids: list[str]) -> None:
        with self._lock:
            self.encontrados = [x for x in self.encontrados if x["id"] not in set(ids)]
            self._guardar()

    def revisar(self, ahora: float) -> None:
        """Con la opción encendida, una vuelta cada noche. Con «automático», añade lo que encuentra."""
        config = self.motor.config
        if not config.get("cruzado") or not self.posible or self.motor.repetidos.fase or ahora - self.ultima < 20 * 3600 \
                or time.localtime(ahora).tm_hour != 5:
            return
        self.ultima = ahora
        try:
            self.motor.repetidos.lanzar("cruzando", lambda: (self._buscar(), config.get("cruzado_auto") and self.encontrados
                                                             and self._anadir(list(self.encontrados))))
        except operaciones.ErrorOperacion:
            pass
