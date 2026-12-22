"""Decide quién avisa de lo nuevo: el organizador al momento o Plex cuando ya se puede ver."""
from __future__ import annotations

import html
import json
import logging
import os
import threading
import time
import uuid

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
    "version": ("Versión nueva", "De esta app, con lo que trae", "ya"),
}
MODOS = ("ya", "manana", "preguntar", "no")
# Dónde tiene sentido preguntar: qué se pregunta.
PREGUNTAN = {
    "nuevo": "Si ya tenías otra versión, ¿la quito?",
    "dudas": "¿Qué es? Eliges entre los parecidos",
    "torrents": "¿Lo reanudo?",
    "version": "¿Actualizo?",
}
CANALES = ("novedades", "descargas")
CADUCA_BOTON = 7 * 86400
MAX_TEXTO = 3800
SEGUIDOS = 8                 # avisos por minuto; Telegram corta si llegan muchos de golpe, así que el resto va junto
JUNTAR = 20                  # segundos que se espera para reunirlos
CADUCA_AVISO = 86400


class Parado(str):
    """Un torrent que ha dejado de compartir: lleva su id para poder reanudarlo."""

    def __new__(cls, texto: str, tid: str = ""):
        o = super().__new__(cls, texto)
        o.tid = tid
        return o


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
        self.ruta_botones = os.path.join(motor.config.carpeta, "avisos-botones.json")
        try:
            with open(self.ruta_botones, encoding="utf-8") as f:
                self.acciones = {str(k): v for k, v in json.load(f).items() if isinstance(v, dict)}
        except (OSError, ValueError, AttributeError):
            self.acciones = {}

        self.ruta_cola = os.path.join(motor.config.carpeta, "avisos-cola.json")
        self._recientes: list[float] = []
        self._no_antes = 0.0
        self._enviando = threading.Lock()
        try:
            with open(self.ruta_cola, encoding="utf-8") as f:
                self.cola = [x for x in json.load(f) if isinstance(x, dict) and x.get("texto")]
        except (OSError, ValueError, TypeError):
            self.cola = []

    @property
    def puede(self) -> bool:
        return bool(self.config.get("telegram_token") and self.config.get("telegram_chat"))

    @staticmethod
    def modos(tipo: str) -> tuple[str, ...]:
        return tuple(m for m in MODOS if m != "preguntar" or tipo in PREGUNTAN)

    def modo(self, tipo: str) -> str:
        elegido = (self.config.get("avisos") or {}).get(tipo)
        if elegido is None and tipo == "dudas" and self.config.get("telegram_botones"):
            return "preguntar"                       # hasta la 2.28 se elegía aparte
        return elegido if elegido in self.modos(tipo) else TIPOS[tipo][2]

    def elegir(self, tipo: str, modo: str) -> None:
        self.config.actualizar({"avisos": {**(self.config.get("avisos") or {}), tipo: modo}})

    def siguiente(self, tipo: str) -> str:
        """Para cambiarlo desde Telegram: al momento → por la mañana → preguntar → nunca."""
        m = self.modos(tipo)
        self.elegir(tipo, m[(m.index(self.modo(tipo)) + 1) % len(m)])
        return self.modo(tipo)

    def canal(self, tipo: str) -> str:
        """Por qué bot sale: el de novedades (el del organizador) o el de descargas, si está conectado."""
        elegido = (self.config.get("avisos_bot") or {}).get(tipo)
        return "descargas" if elegido == "descargas" and self.motor.puente.conectado else "novedades"

    def pregunta(self, tipo: str) -> bool:
        return self.modo(tipo) == "preguntar" and (self.canal(tipo) == "descargas" or self.motor.botones.escucha)

    # ---- botones ---------------------------------------------------------------------------
    def _guardar_botones(self) -> None:
        try:
            with open(self.ruta_botones + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self.acciones, f, ensure_ascii=False)
            os.replace(self.ruta_botones + ".tmp", self.ruta_botones)
        except OSError as e:
            log.warning("No se pudieron guardar los botones: %s", e.strerror)

    def _registrar(self, botones) -> list[dict]:
        """[(texto, acción)] → [{id, texto}]. Las acciones se guardan aquí; al bot solo le llega el id."""
        ahora, salida = time.time(), []
        with self._lock:
            self.acciones = {k: v for k, v in self.acciones.items() if ahora - v.get("fecha", 0) < CADUCA_BOTON}
            for texto, accion in botones:
                id_ = uuid.uuid4().hex[:12]
                self.acciones[id_] = {**accion, "fecha": ahora}
                salida.append({"id": id_, "texto": str(texto)[:60]})
            self._guardar_botones()
        return salida

    def pulsar(self, id_: str) -> tuple[str, bool]:
        """Lo que hace un botón, venga del bot que venga. (qué contestar, si ya está resuelto)."""
        with self._lock:
            a = self.acciones.get(str(id_))
        if not a or a.get("hecha"):
            return "Eso ya está hecho o ha caducado.", True
        que = a.get("accion")
        try:
            if que == "nada":
                texto, final = "De acuerdo, no hago nada.", True
            elif que == "duda":
                texto, final = self.motor.botones.decidir(a)
            elif que == "reanudar":
                self.motor.gestor().reanudar([a["tid"]])
                texto, final = "▶️ Reanudado.", True
            elif que == "quitar":
                texto, final = self.motor.puente.quitar_copia(a), True
            elif que == "actualizar":
                texto, final = self.motor.actualizador.actualizar(), True
            else:
                texto, final = "Ese botón ya no sirve.", True
        except ErrorFuente as e:
            texto, final = str(e), False
        except Exception as e:  # noqa: BLE001 — un botón no puede tirar el bot
            texto, final = str(e) or "No se pudo.", False
        if final:
            with self._lock:
                if str(id_) in self.acciones:
                    self.acciones[str(id_)]["hecha"] = True
                    self._guardar_botones()
        return texto, final

    def _mandar(self, texto: str, foto, botones: list[dict] | None) -> None:
        pares = [(b["texto"], f"bt:{b['id']}") for b in botones] if botones and self.motor.botones.escucha else None
        avisos.telegram(self.config.get("telegram_token"), self.config.get("telegram_chat"), texto, foto, *([pares] if pares else []))

    def _telegram(self, texto: str, foto, botones: list[dict] | None) -> None:
        """Al momento, salvo que haya otros esperando o vayan demasiados seguidos: entonces, a la cola."""
        ahora = time.time()
        with self._lock:
            self._recientes = [x for x in self._recientes if ahora - x < 60]
            directo = not self.cola and len(self._recientes) < SEGUIDOS
            if directo:
                self._recientes.append(ahora)
        espera = JUNTAR
        if directo:
            try:
                return self._mandar(texto, foto, botones)
            except avisos.ErrorAviso as e:
                if not e.espera:
                    log.warning("Telegram: %s", e)
                    return None
                log.info("Telegram: %s Se reintentará en %s s.", e, e.espera)
                espera = e.espera
        with self._lock:
            if not self.cola or espera != JUNTAR:
                self._no_antes = max(self._no_antes, ahora + espera)
            self.cola.append({"texto": texto, "foto": foto if isinstance(foto, str) else None, "botones": botones, "fecha": ahora})
            self.cola = self.cola[-200:]
            self._guardar_cola()
        return None

    def _guardar_cola(self) -> None:
        try:
            with open(self.ruta_cola + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self.cola, f, ensure_ascii=False)
            os.replace(self.ruta_cola + ".tmp", self.ruta_cola)
        except OSError as e:
            log.warning("No se pudieron guardar los avisos en espera: %s", e.strerror)

    def _siguiente_lote(self) -> list[dict]:
        """El primero y los que quepan detrás en el mismo mensaje. Los que llevan botones van solos."""
        lote, largo = [], 0
        for x in self.cola:
            if lote and (x.get("botones") or lote[0].get("botones") or largo + len(x["texto"]) > MAX_TEXTO):
                break
            lote.append(x)
            largo += len(x["texto"]) + 10
        return lote

    def revisar_cola(self, ahora: float | None = None) -> int:
        """Envía lo que esperaba, varios en un mensaje. Nada sale de la cola hasta que Telegram lo acepta."""
        ahora = ahora or time.time()
        if not self.cola or ahora < self._no_antes or not self._enviando.acquire(blocking=False):
            return 0
        mensajes = 0
        try:
            with self._lock:
                self.cola = [x for x in self.cola if ahora - x.get("fecha", 0) < CADUCA_AVISO] if self.puede else []
                self._guardar_cola()
            while self.cola and mensajes < SEGUIDOS:
                with self._lock:
                    lote = self._siguiente_lote()
                try:
                    if len(lote) == 1:
                        self._mandar(lote[0]["texto"], lote[0].get("foto"), lote[0].get("botones"))
                    else:
                        self._mandar("\n\n· · ·\n\n".join(x["texto"] for x in lote), None, None)
                except avisos.ErrorAviso as e:
                    if e.espera:
                        self._no_antes = ahora + e.espera
                        log.info("Telegram: %s Se reintentará en %s s.", e, e.espera)
                        break
                    log.warning("Telegram: %s", e)
                mensajes += 1
                with self._lock:
                    self.cola = [x for x in self.cola if not any(x is y for y in lote)]
                    self._guardar_cola()
            else:
                if self.cola:
                    self._no_antes = ahora + 60
        finally:
            self._enviando.release()
        return mensajes

    def _de_noche(self, ahora: float) -> bool:
        if not self.config.get("avisos_silencio"):
            return False
        t, desde, hasta = time.localtime(ahora), _minutos(self.config.get("avisos_callar")), _minutos(self.config.get("avisos_hora"))
        es = t.tm_hour * 60 + t.tm_min
        return desde <= es < hasta if desde <= hasta else es >= desde or es < hasta

    def enviar(self, texto: str, foto: str | bytes | None = None, tipo: str = "", breve: str = "", ahora: float | None = None,
               botones=None, canal: str = "") -> None:
        """`tipo`: uno de TIPOS, para que mande lo que has elegido; sin él se envía siempre. `breve`: lo que se lee si va en el de la mañana.
        `botones`: [(texto, acción)], solo si para ese tipo has elegido «Preguntar». `canal`: obliga a usar un bot."""
        canal = canal or (self.canal(tipo) if tipo else "novedades")
        if not texto or canal == "novedades" and not self.puede:
            return
        modo = self.modo(tipo) if tipo else "ya"
        botones = botones if botones and modo == "preguntar" else None
        if modo == "no":
            return
        texto = texto.replace("Download Station", self.motor.nombre_gestor)
        if tipo and (modo == "manana" or self._de_noche(ahora or time.time())):
            with self._lock:
                self.manana.setdefault(tipo, []).append(breve or texto)
                self.manana[tipo] = self.manana[tipo][-200:]
                self._guardar_manana()
            return
        registrados = self._registrar(botones) if botones else None
        if canal == "descargas" and self.motor.puente.encolar(texto, foto, registrados):
            return
        if self.puede:
            self._telegram(texto, foto, registrados)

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
        for canal in CANALES:                         # uno por cada bot que tenga algo
            partes = ["☀️ <b>Buenos días. Esto es lo que ha pasado</b>"]
            for tipo in (x for x in TIPOS if todo.get(x) and self.canal(x) == canal):
                lista = list(dict.fromkeys(todo[tipo]))
                partes.append(f"\n<b>{TIPOS[tipo][0]}</b>\n" + "\n".join(lista[:12]) + (f"\ny {len(lista) - 12} más" if len(lista) > 12 else ""))
            if len(partes) == 1:
                continue
            texto = ""
            for p in partes:                         # un corte a medias rompería el formato
                if len(texto) + len(p) > MAX_TEXTO:
                    texto += "\n\nHay más en la web, en Historial."
                    break
                texto += "\n" * bool(texto) + p
            self.enviar(texto, canal=canal)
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
        if self.canal("nuevo") == "descargas":       # lo nuevo, por el bot de descargas: con sus botones si lo pidió él
            if self.motor.puente.recoger(grupo, avisos.ficha(grupo), foto or d.get("poster")):
                return
        else:                                        # por el de novedades, aunque se pidiera desde el bot de descargas
            self.motor.puente.callar(grupo)
        breve = "· " + html.escape(str(d.get("titulo") or grupo[0].get("nombre") or "")) + (f" · {n} episodios" if n > 1 else "")
        botones = []
        if self.modo("nuevo") == "preguntar":         # ¿tenías otra versión de esta película?
            botones = [(f"🗑 Quitar la de {texto}", {"accion": "quitar", "quitar": ruta, "queda": grupo[-1]["destino"]})
                       for ruta, texto in self.motor.puente.otras_copias(grupo)]
            botones += [("Quedarme con todas", {"accion": "nada"})] if botones else []
        self.enviar(avisos.ficha(grupo), foto or d.get("poster"), tipo="nuevo", breve=breve, botones=botones)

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
