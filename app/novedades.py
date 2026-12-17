"""Decide quién avisa de lo nuevo: el organizador al momento o Plex cuando ya se puede ver."""
from __future__ import annotations

import html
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
# Qué se puede avisar: (nombre, explicación, cómo viene de serie). «ya», «manana» (todo junto) o «no».
TIPOS = {
    "nuevo": ("Lo nuevo", "Cada título, con su carátula", "ya"),
    "dudas": ("Dudas y errores", "Lo que no se ha podido ordenar solo", "ya"),
    "torrents": ("Torrents parados", "Uno deja de compartir y no se arregla solo", "ya"),
    "arreglos": ("Lo que arregla sola", "Accesos directos rehechos, torrents reanudados", "no"),
    "borrados": ("Borrados del tracker", "Y si hay otro igual", "manana"),
    "subida": ("Subida parada", "Hay gente pidiendo y no sube nada", "ya"),
    "espacio": ("Espacio en disco", "Queda poco o algo no cabe", "ya"),
    "limpieza": ("Limpieza y mudanzas", "Versiones y repetidas quitadas, películas movidas", "manana"),
    "deseos": ("Lista de deseos", "Ya está lo que querías", "ya"),
    "semanal": ("Resumen de la semana", "Los lunes a las 9", "ya"),
}
MODOS = ("ya", "manana", "no")
MAX_TEXTO = 3800


class Arreglo(str):
    """Un mensaje de algo que la aplicación ya ha resuelto sola."""


class Borrado(str):
    """Un mensaje de un torrent que el tracker ha quitado."""


def _minutos(texto) -> int:
    try:
        h, m = (int(x) for x in str(texto).split(":")[:2])
        return h % 24 * 60 + m % 60
    except ValueError:
        return 9 * 60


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
        self.ruta_manana = os.path.join(motor.config.carpeta, "avisos-manana.json")
        try:
            with open(self.ruta_manana, encoding="utf-8") as f:
                datos = json.load(f)
            self.manana, self.enviado = {str(t): [str(x) for x in l] for t, l in datos["avisos"].items() if t in TIPOS}, str(datos["enviado"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.manana, self.enviado = {}, ""

    @property
    def puede(self) -> bool:
        return bool(self.config.get("telegram_token") and self.config.get("telegram_chat"))

    def modo(self, tipo: str) -> str:
        elegido = (self.config.get("avisos") or {}).get(tipo)
        return elegido if elegido in MODOS else TIPOS[tipo][2]

    def elegir(self, tipo: str, modo: str) -> None:
        self.config.actualizar({"avisos": {**(self.config.get("avisos") or {}), tipo: modo}})

    def _de_noche(self, ahora: float) -> bool:
        if not self.config.get("avisos_silencio"):
            return False
        t, desde, hasta = time.localtime(ahora), _minutos(self.config.get("avisos_callar")), _minutos(self.config.get("avisos_hora"))
        es = t.tm_hour * 60 + t.tm_min
        return desde <= es < hasta if desde <= hasta else es >= desde or es < hasta

    def enviar(self, texto: str, foto: str | bytes | None = None, tipo: str = "", breve: str = "", ahora: float | None = None) -> None:
        """`tipo`: uno de TIPOS, para que mande lo que has elegido; sin él se envía siempre. `breve`: lo que se lee si va en el de la mañana."""
        if not self.puede or not texto:
            return
        modo = self.modo(tipo) if tipo else "ya"
        if modo == "no":
            return
        texto = texto.replace("Download Station", self.motor.nombre_gestor)
        if tipo and (modo == "manana" or self._de_noche(ahora or time.time())):
            with self._lock:
                self.manana.setdefault(tipo, []).append(breve or texto)
                self.manana[tipo] = self.manana[tipo][-200:]
                self._guardar_manana()
            return
        try:
            avisos.telegram(self.config.get("telegram_token"), self.config.get("telegram_chat"), texto, foto)
        except avisos.ErrorAviso as e:
            log.warning("Telegram: %s", e)

    def _guardar_manana(self) -> None:
        try:
            with open(self.ruta_manana + ".tmp", "w", encoding="utf-8") as f:
                json.dump({"enviado": self.enviado, "avisos": self.manana}, f, ensure_ascii=False)
            os.replace(self.ruta_manana + ".tmp", self.ruta_manana)
        except OSError as e:
            log.warning("No se pudieron guardar los avisos de mañana: %s", e.strerror)

    def revisar_manana(self, ahora: float) -> bool:
        """Todo lo aplazado, en un solo mensaje al día."""
        t = time.localtime(ahora)
        hoy = time.strftime("%Y-%m-%d", t)
        if not self.manana or self.enviado == hoy or not _minutos(self.config.get("avisos_hora")) <= t.tm_hour * 60 + t.tm_min:
            return False
        with self._lock:
            todo, self.manana, self.enviado = self.manana, {}, hoy
            self._guardar_manana()
        partes = ["☀️ <b>Buenos días. Esto es lo que ha pasado</b>"]
        for tipo in (x for x in TIPOS if todo.get(x)):
            lista = list(dict.fromkeys(todo[tipo]))
            partes.append(f"\n<b>{TIPOS[tipo][0]}</b>\n" + "\n".join(lista[:12]) + (f"\ny {len(lista) - 12} más" if len(lista) > 12 else ""))
        texto = ""
        for p in partes:                             # un corte a medias rompería el formato
            if len(texto) + len(p) > MAX_TEXTO:
                texto += "\n\nHay más en la web, en Historial."
                break
            texto += "\n" * bool(texto) + p
        self.enviar(texto)
        return True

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
        por_plex = self.config.get("quien_avisa") == "plex" and plex.configurado and tarea.get("actualizar_plex")
        suyos = [g for g in avisos.agrupar(hechos) if self.motor.puente.esperado(g)] if hechos else []
        for g in suyos:                              # lo pidió por el bot: se le contesta siempre
            if por_plex:
                with self._lock:
                    self.pendientes.append({"desde": time.time(), "hechos": g})
                    self._guardar()
            else:
                self.ficha(g)
        hechos = [h for h in hechos if not any(h is x for g in suyos for x in g)]
        if not tarea.get("notificar") or not self.puede:
            return
        quien = self.config.get("quien_avisa", "organizador")
        sueltos = []
        if quien != "nadie" and self.modo("nuevo") != "no" and hechos:
            grupos = avisos.agrupar(hechos)
            if not self.config.get("aviso_ficha", True):
                sueltos = [h["nombre"] for h in hechos]
            elif por_plex:
                with self._lock:
                    self.pendientes += [{"desde": time.time(), "hechos": g} for g in grupos]
                    self._guardar()
            else:
                for g in grupos[:avisos.MAX_FICHAS]:
                    self.ficha(g)
                sueltos = [h["nombre"] for g in grupos[avisos.MAX_FICHAS:] for h in g]
        if sueltos:
            self.enviar(avisos.resumen_telegram(tarea["nombre"], {}, sueltos), tipo="nuevo")
        self.enviar(avisos.resumen_telegram(tarea["nombre"], resumen, []), tipo="dudas")

    def ficha(self, grupo: list[dict], foto: bytes | None = None) -> None:
        d, n = grupo[0]["detalle"], len(grupo)
        if self.motor.puente.recoger(grupo, avisos.ficha(grupo), foto or d.get("poster")):
            return
        breve = "· " + html.escape(str(d.get("titulo") or grupo[0].get("nombre") or "")) + (f" · {n} episodios" if n > 1 else "")
        self.enviar(avisos.ficha(grupo), foto or d.get("poster"), tipo="nuevo", breve=breve)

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
