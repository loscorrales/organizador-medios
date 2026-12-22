"""La conexión con un bot de descargas que vive en otro contenedor.

El bot pregunta y este contesta: si ya lo tienes, si cabe y cuándo está listo. La clave la crea el bot; aquí
solo se guarda su huella y solo sirve para /api/bot/. Si el bot no recoge un aviso, lo manda el organizador."""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
import secrets
import threading
import uuid

from . import operaciones
from .analizador import analizar
from .comparar import normalizar
from .red import ErrorFuente

log = logging.getLogger("puente")
VENTANA = 600            # lo que dura abierta la puerta para que un bot pida permiso
SIN_RECOGER = 600        # un aviso que el bot no recoge en este tiempo sale por el camino de siempre
VIVO = 300               # sin noticias del bot en este tiempo, se cuenta como apagado
CADUCA = 14 * 86400
MAXIMO = 200


def huella(clave: str) -> str:
    return hashlib.sha256(clave.encode()).hexdigest()


def codigo(clave: str) -> str:
    """Seis cifras que salen de la clave: si son las mismas en los dos sitios, es tu bot."""
    return f"{int(huella('codigo:' + clave)[:12], 16) % 1_000_000:06d}"


class Puente:
    def __init__(self, motor):
        self.motor, self.config = motor, motor.config
        self.ruta, self._lock = os.path.join(motor.config.carpeta, "puente.json"), threading.Lock()
        self.abierto, self.pide, self.visto = 0.0, None, 0.0
        try:
            with open(self.ruta, encoding="utf-8") as f:
                d = json.load(f)
            self.esperados, self.listos, self.ordenes = dict(d["esperados"]), list(d["listos"]), dict(d["ordenes"])
        except (OSError, ValueError, KeyError, TypeError):
            self.esperados, self.listos, self.ordenes = {}, [], {}

    def _guardar(self) -> None:
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"esperados": self.esperados, "listos": self.listos, "ordenes": self.ordenes}, f, ensure_ascii=False)
        os.replace(self.ruta + ".tmp", self.ruta)

    # ---- conectar --------------------------------------------------------------
    @property
    def conectado(self) -> bool:
        return bool(self.config.get("bot_huella"))

    def estado(self) -> dict:
        ahora = self.motor.reloj()
        pide = self.pide if self.pide and ahora < self.abierto else None
        return {"conectado": self.conectado, "nombre": self.config.get("bot_nombre"), "visto": self.visto, "abierto": ahora < self.abierto,
                "pide": {"codigo": pide["codigo"], "nombre": pide["nombre"]} if pide else None}

    def abrir(self) -> None:
        self.abierto, self.pide = self.motor.reloj() + VENTANA, None

    def emparejar(self, clave, nombre) -> dict:
        if not isinstance(clave, str) or not 32 <= len(clave) <= 200:
            raise operaciones.ErrorOperacion("Clave no válida.")
        if self.vale(clave):
            return {"conectado": True}
        if self.motor.reloj() >= self.abierto:
            raise operaciones.ErrorOperacion("Abre antes Ajustes → Conexiones → Bot de descargas en el organizador y pulsa «Conectar».")
        self.pide = {"huella": huella(clave), "codigo": codigo(clave), "nombre": str(nombre or "Bot")[:40]}
        return {"conectado": False, "codigo": self.pide["codigo"]}

    def permitir(self, cual) -> None:
        pide = self.pide
        if not pide or self.motor.reloj() >= self.abierto or pide["codigo"] != str(cual):
            raise operaciones.ErrorOperacion("Esa petición ha caducado. Vuelve a intentarlo.")
        self.config.actualizar({"bot_huella": pide["huella"], "bot_nombre": pide["nombre"]})
        self.pide, self.abierto, self.visto = None, 0.0, self.motor.reloj()

    def olvidar(self) -> None:
        self.config.actualizar({"bot_huella": "", "bot_nombre": ""})
        with self._lock:
            self.esperados, self.listos, self.ordenes = {}, [], {}
            self._guardar()

    def vale(self, clave: str) -> bool:
        buena = self.config.get("bot_huella")
        return bool(buena and clave) and secrets.compare_digest(huella(clave), buena)

    # ---- lo que pregunta ---------------------------------------------------------
    def consultar(self, d: dict) -> dict:
        """¿Lo tengo? ¿Cuánto sitio hay? `d`: nombre, tmdb y si es serie."""
        nombre = str(d.get("nombre") or "")[:300]
        info = analizar(nombre if nombre.lower().endswith(".mkv") else nombre + ".mkv")
        serie = bool(d.get("serie")) or info.tipo == "serie" or bool(re.search(r"\bS\d{2}\b", nombre))
        return {"tengo": self._series(nombre, info, d.get("tmdb")) if serie else self._peliculas(info, d.get("tmdb")), **self._hueco(serie)}

    def _disco(self, ruta: str) -> str:
        e = self.motor.espacio
        return (e.de(ruta, e.ultimo or e.discos()) or {}).get("nombre", "")

    def _copias(self, tmdb, info=None, menos: str = "") -> list[tuple[str, dict]]:
        id_, salida = str(tmdb or ""), []
        for ruta, a in list(self.motor.peliculas.archivos.items()):
            igual = str(a.get("id")) == id_ if id_ and a.get("id") else info and normalizar(a["titulo"]) == normalizar(info.titulo) and (not info.anio or not a["anio"] or abs(a["anio"] - info.anio) < 2)
            if igual and ruta != menos and os.path.isfile(ruta) and not (menos and os.path.isfile(menos) and os.path.samefile(ruta, menos)):
                salida.append((ruta, a))
        return salida

    def _texto(self, ruta: str, a: dict) -> str:
        m = a.get("media") or {}
        return " · ".join(filter(None, [m.get("resolucion"), m.get("hdr"), f"{a['tamano'] / 1024 ** 3:.0f} GB", self._disco(ruta)]))

    def _peliculas(self, info, tmdb) -> list[str]:
        return [self._texto(r, a) for r, a in self._copias(tmdb, info)][:4]

    def _series(self, nombre, info, tmdb) -> list[str]:
        s, titulo, temporada = self.motor.series, info.titulo, info.temporada
        entera = re.search(r"\b(?:S|T|temporada[ .]?)(\d{1,2})\b", nombre, re.I) if not info.episodios else None
        if entera:                                   # un pack: «Serie S02 2160p»
            titulo, temporada = entera.string[:entera.start()].replace(".", " ").split("(")[0], int(entera.group(1))
        claves = {normalizar(titulo)}
        claves |= {c for c, f in s.fichas.items() if tmdb and str(f.get("id")) == str(tmdb)}
        tengo: dict[int, set[int]] = {}
        for ruta, a in list(s.archivos.items()):
            if normalizar(a["titulo"]) in claves and os.path.isfile(ruta):
                tengo.setdefault(a["temporada"], set()).update(a["episodios"])
        if temporada is not None:
            tengo = {n: e for n, e in tengo.items() if n == temporada}
            if info.episodios:
                return [f"{info.temporada}x{'-'.join(f'{e:02d}' for e in info.episodios)}"] if set(info.episodios) <= tengo.get(info.temporada, set()) else []
        return [f"Temporada {n}: {len(e)} episodio{'' if len(e) == 1 else 's'}" for n, e in sorted(tengo.items())][:6]

    def _hueco(self, serie: bool) -> dict:
        """Lo que cabe de verdad: cuenta lo que ya se está bajando, en Descargas y en el disco de destino."""
        if not self.motor.config.modulos()["discos"]:
            return {"hueco": None, "disco": ""}
        e, tareas = self.motor.espacio, [t for t in self.config.tareas() if t.get("activa") and t.get("origen")]
        discos = e.discos()
        sitio = lambda d: max(0, d["libre"] - d["bajando"] - operaciones.RESERVA)  # noqa: E731
        for t in tareas:
            destinos = [t[c] for c in (("destino_series",) if serie else ("destino_peliculas", "destino_peliculas_4k")) if t.get(c)]
            if destinos and not serie and self.motor._elige_disco(t):
                destinos += [c["ruta"] for c in self.motor.mover.carpetas()]
            origen, suyos = e.de(t["origen"], discos), [d for r in destinos if (d := e.de(r, discos))]
            if origen and suyos:
                mejor = max(suyos, key=sitio)
                return {"hueco": min(sitio(origen), sitio(mejor)), "disco": mejor["nombre"]}
        return {"hueco": None, "disco": ""}

    # ---- avisar cuando esté listo ------------------------------------------------
    def seguir(self, nombre) -> bool:
        nombre = str(nombre or "").strip()[:300]
        if not nombre:
            return False
        with self._lock:
            self.esperados[nombre] = self.motor.reloj() + CADUCA
            self.esperados = dict(list(self.esperados.items())[-MAXIMO:])
            self._guardar()
        return True

    def _de_quien(self, grupo: list[dict]) -> str:
        ahora = self.motor.reloj()
        for h in grupo:
            partes = {x for p in str(h.get("origen") or "").split(os.sep) if p for x in (p, os.path.splitext(p)[0])}
            for nombre, hasta in self.esperados.items():
                if hasta > ahora and nombre in partes:
                    return nombre
        return ""

    def esperado(self, grupo: list[dict]) -> bool:
        return self.conectado and self.motor.reloj() - self.visto < VIVO and bool(self._de_quien(grupo))

    def recoger(self, grupo: list[dict], texto: str, foto) -> bool:
        """Lo pidió el bot y está despierto: se lo queda él para enseñarlo con sus botones."""
        if not self.esperado(grupo):
            return False
        h, ahora, botones = grupo[-1], self.motor.reloj(), []
        d = grupo[0]["detalle"]
        with self._lock:
            nombre = self._de_quien(grupo)
            if h["tipo"] == "pelicula" and d.get("fuente") == "tmdb" and d.get("id"):
                for ruta, a in self._copias(d["id"], menos=h["destino"])[:3]:
                    id_ = uuid.uuid4().hex[:12]
                    self.ordenes[id_] = {"quitar": ruta, "queda": h["destino"], "fecha": ahora}
                    botones.append({"id": id_, "texto": self._texto(ruta, a)})
            self.listos.append({"id": uuid.uuid4().hex[:12], "nombre": nombre, "texto": texto, "foto": foto.replace("/t/p/w154/", "/t/p/w500/") if isinstance(foto, str) else "",
                                "imagen": base64.b64encode(foto).decode() if isinstance(foto, bytes) else "", "otras": botones, "fecha": ahora})
            self.esperados[nombre] = min(self.esperados[nombre], ahora + 3600)        # un pack puede traer más de una temporada
            self._guardar()
        return True

    def callar(self, grupo: list[dict]) -> None:
        """Lo pidió el bot, pero has elegido que lo nuevo llegue por el bot de novedades: se le dice que ya está
        avisado, para que deje de esperarlo y no mande nada."""
        if not self.esperado(grupo):
            return
        ahora = self.motor.reloj()
        with self._lock:
            nombre = self._de_quien(grupo)
            self.listos.append({"id": uuid.uuid4().hex[:12], "nombre": nombre, "callar": True, "texto": "", "foto": "", "imagen": "", "otras": [], "fecha": ahora})
            self.listos = self.listos[-MAXIMO:]
            self.esperados[nombre] = min(self.esperados[nombre], ahora + 3600)
            self._guardar()

    def encolar(self, texto: str, foto, botones: list[dict] | None) -> bool:
        """Un aviso que has elegido recibir por el bot de descargas. False si el bot no está despierto."""
        if not self.conectado or self.motor.reloj() - self.visto >= VIVO:
            return False
        with self._lock:
            self.listos.append({"id": uuid.uuid4().hex[:12], "nombre": "", "texto": texto, "foto": foto.replace("/t/p/w154/", "/t/p/w500/") if isinstance(foto, str) else "",
                                "imagen": base64.b64encode(foto).decode() if isinstance(foto, bytes) else "", "otras": [], "botones": botones or [],
                                "fecha": self.motor.reloj()})
            self.listos = self.listos[-MAXIMO:]
            self._guardar()
        return True

    def otras_copias(self, grupo: list[dict]) -> list[tuple[str, str]]:
        """Las otras versiones que ya tenías de la película que acaba de llegar: [(ruta, cómo es)]."""
        h, d = grupo[-1], grupo[0]["detalle"]
        if h["tipo"] != "pelicula" or d.get("fuente") != "tmdb" or not d.get("id"):
            return []
        return [(ruta, self._texto(ruta, a)) for ruta, a in self._copias(d["id"], menos=h["destino"])[:3]]

    def novedades(self, recibidos) -> list[dict]:
        """Lo listo. No se olvida hasta que el bot confirma que lo ha enviado."""
        if recibidos:
            with self._lock:
                self.listos = [x for x in self.listos if x["id"] not in recibidos]
                self._guardar()
        return list(self.listos)

    def revisar(self, ahora: float) -> None:
        if not (self.listos or self.esperados or self.ordenes):
            return
        with self._lock:
            tarde = [x for x in self.listos if ahora - x["fecha"] > SIN_RECOGER]
            antes = len(self.esperados) + len(self.ordenes)
            self.listos = [x for x in self.listos if x not in tarde]
            self.esperados = {n: h for n, h in self.esperados.items() if h > ahora}
            self.ordenes = {i: o for i, o in self.ordenes.items() if ahora - o["fecha"] < 7 * 86400}
            if tarde or antes != len(self.esperados) + len(self.ordenes):
                self._guardar()
        for x in tarde:                              # el bot no lo ha recogido: sale por el bot de novedades
            self.motor.novedades.enviar(x["texto"], base64.b64decode(x["imagen"]) if x["imagen"] else x["foto"] or None,
                                        canal="novedades")

    # ---- quitar la otra versión ---------------------------------------------------
    def quitar(self, id_) -> str:
        with self._lock:
            o = self.ordenes.get(str(id_))
        if not o:
            raise operaciones.ErrorOperacion("Eso ya está hecho o ha caducado.")
        texto = self.quitar_copia(o)
        with self._lock:
            self.ordenes.pop(str(id_), None)
            self._guardar()
        return texto

    def quitar_copia(self, o: dict) -> str:
        """Quita de la biblioteca `o["quitar"]`, porque ya está `o["queda"]`. Su torrent sigue compartiendo."""
        p, fin, salida = self.motor.peliculas, threading.Event(), {}

        def trabajo():
            try:
                if not os.path.isfile(o["queda"]):
                    raise operaciones.ErrorOperacion("La nueva ya no está en su sitio. No he quitado nada.")
                conocidos = {**p.archivos, o["queda"]: {"tamano": os.path.getsize(o["queda"])}}
                libre = p._quitar_una(o["queda"], o["quitar"], conocidos, motivo="Desde el bot")
                for r in [r for r in p.archivos if r not in conocidos]:
                    p.archivos.pop(r)
                p._guardar()
                dias = self.motor.papelera.dias
                salida["texto"] = "Quitada de la biblioteca. Su torrent sigue compartiendo." if libre < 0 else f"A la papelera, {dias} días." if dias else "Borrada."
            except (OSError, ErrorFuente, operaciones.ErrorOperacion) as e:
                salida["error"] = str(e.strerror if isinstance(e, OSError) else e)
            finally:
                fin.set()
        self.motor.repetidos.lanzar("quitando", trabajo)
        if not fin.wait(25):
            return "La estoy quitando."
        if "error" in salida:
            raise operaciones.ErrorOperacion(salida["error"])
        return salida.get("texto", "Hecho.")

    # ---- elegir los avisos desde el bot ---------------------------------------------
    def avisos(self, tipo=None) -> list[dict]:
        from .novedades import TIPOS
        n = self.motor.novedades
        if tipo in TIPOS:
            n.siguiente(tipo)
        return [{"id": t, "nombre": x[0], "modo": n.modo(t), "bot": n.canal(t)} for t, x in TIPOS.items()]
