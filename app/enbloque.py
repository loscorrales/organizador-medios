"""Poner a toda la biblioteca el nombre que sale de tu formato, viendo antes cómo quedaría."""
from __future__ import annotations

import logging
import os

from . import formatos, nombres, operaciones
from .analizador import Analisis, analizar
from .comparar import Coincidencia, normalizar
from .red import ErrorFuente

log = logging.getLogger("enbloque")


class EnBloque:
    def __init__(self, motor):
        self.motor = motor
        self.cambios: list[dict] = []        # [{ruta, nueva, grupo, tipo, base}]
        self.saltados = 0
        self.mirado = False
        self.ultimo: list[int] = []          # los del último cambio, para deshacerlo entero

    # ---- calcular ------------------------------------------------------------
    def mirar(self) -> None:
        if not self.motor.tmdb().configurado:
            raise operaciones.ErrorOperacion("Falta la clave de TMDB (Ajustes).")
        if not self.motor.peliculas.archivos and not self.motor.series.archivos:
            raise operaciones.ErrorOperacion("Analiza antes tus películas (Archivos → Versiones) o tus series (Biblioteca → Series).")
        self.motor.repetidos.lanzar("nombrando", self._mirar)

    def _mirar(self) -> None:
        m, rep = self.motor, self.motor.repetidos
        rep.resultado, self.cambios, self.saltados = None, [], 0
        trabajos = [(r, self._pelicula, a) for r, a in m.peliculas.archivos.items() if a.get("id") and not a.get("motivo")] \
            + [(r, self._episodio, a) for r, a in m.series.archivos.items()]
        self.saltados = len(m.peliculas.archivos) + len(m.series.archivos) - len(trabajos)
        salida, vistos = [], set()
        for i, (ruta, calcular, a) in enumerate(trabajos, 1):
            if rep.parado:
                break
            rep.progreso = f"{i} de {len(trabajos)}"
            if not os.path.isfile(ruta):
                continue
            try:
                c = calcular(ruta, a)
            except (ErrorFuente, operaciones.ErrorOperacion, formatos.ErrorFormato, OSError) as e:
                log.info("%s: %s", os.path.basename(ruta), e)
                c = None
            if not c:
                self.saltados += 1
            elif os.path.abspath(c["nueva"]) != os.path.abspath(ruta):
                c["choca"] = c["nueva"] in vistos or os.path.lexists(c["nueva"])
                vistos.add(c["nueva"])
                salida.append(c)
        self.cambios, self.mirado = salida, True
        n = len(salida)
        rep.resultado = {"hechas": 0, "liberado": 0, "errores": [], "texto": f"{n} nombre{'' if n == 1 else 's'} cambiaría{'' if n == 1 else 'n'}" if n else "Todo tiene ya tu formato"}

    def _pelicula(self, ruta: str, a: dict) -> dict:
        p = self.motor.peliculas
        base, nueva = p._destino(ruta, self.motor.tmdb().detalle("pelicula", a["id"]))
        return {"ruta": ruta, "nueva": nueva, "grupo": "Películas", "tipo": "pelicula", "base": base}

    def _episodio(self, ruta: str, a: dict) -> dict | None:
        ficha = self.motor.series.fichas.get(normalizar(a["titulo"])) or {}
        bases = [t[c] for t in self.motor.config.tareas() for c in ("destino_series", "destino_anime") if t.get(c) and ruta.startswith(t[c].rstrip(os.sep) + os.sep)]
        if not ficha.get("id") or not bases:
            return None                       # sin identificar, o en una carpeta que no es de series: no se toca
        base, tmdb = max(bases, key=len), self.motor.tmdb()
        anime = any(t.get("destino_anime") == base for t in self.motor.config.tareas())
        ep = tmdb.episodio(ficha["id"], a["temporada"], a["episodios"][0])
        if not ep:
            return None
        info = analizar(os.path.basename(ruta))
        info = Analisis(**{**info.a_dict(), "tipo": "serie", "temporada": a["temporada"], "episodios": a["episodios"], "anime": anime})
        c = Coincidencia(ficha["id"], "tmdb", "serie", ficha["titulo"], ficha.get("anio"), 100, None, None, anime)
        datos = self.motor._datos_nombre(ruta, info, ficha["titulo"], ficha.get("anio"), c, tmdb, lambda: tmdb.detalle("serie", ficha["id"]), ep)
        partes = formatos.Formato(self.motor.config.get("formato_anime" if anime else "formato_serie")).aplicar(datos)
        return {"ruta": ruta, "nueva": nombres.ruta(base, partes, os.path.splitext(ruta)[1]), "grupo": ficha["titulo"], "tipo": "serie", "base": base}

    def estado(self) -> dict:
        grupos: dict[tuple, dict] = {}
        for c in self.cambios:
            g = grupos.setdefault((c["tipo"], c["grupo"]), {"tipo": c["tipo"], "nombre": c["grupo"], "cambios": []})
            g["cambios"].append({"ruta": c["ruta"], "antes": os.path.relpath(c["ruta"], c["base"]), "ahora": os.path.relpath(c["nueva"], c["base"]), "choca": c["choca"]})
        return {"mirado": self.mirado, "saltados": self.saltados, "deshacer": len(self.ultimo),
                "grupos": sorted(grupos.values(), key=lambda g: (g["tipo"] != "pelicula", g["nombre"].lower()))}

    # ---- aplicar ---------------------------------------------------------------
    def aplicar(self, rutas: list[str]) -> int:
        elegidas = set(rutas)
        lista = [c for c in self.cambios if c["ruta"] in elegidas and not c["choca"]]
        if not lista:
            raise operaciones.ErrorOperacion("No has elegido nada que se pueda cambiar.")
        self.motor.repetidos.lanzar("renombrando", lambda: self._aplicar(lista))
        return len(lista)

    def _aplicar(self, lista: list[dict]) -> None:
        m, rep, errores, hechas, tocadas = self.motor, self.motor.repetidos, [], set(), []
        rep.resultado, self.ultimo = None, []
        for i, c in enumerate(lista, 1):
            nombre = os.path.basename(c["ruta"])
            if rep.parado:
                errores.append("Parado. Lo que quedaba no se ha tocado.")
                break
            rep.progreso = f"{i} de {len(lista)} · {nombre}"
            try:
                tamano = os.path.getsize(c["ruta"])
                m.mover._plan_ruta(c["ruta"], c["nueva"], c["base"], tamano)
                m.mover._trasladar(c["ruta"], c["nueva"], c["base"], c["base"], plex=False)
            except (OSError, ErrorFuente, operaciones.ErrorOperacion) as e:
                errores.append(f"{nombre}: {e.strerror if isinstance(e, OSError) else e}")
                continue
            if c["ruta"] in m.series.archivos:
                m.series.archivos[c["nueva"]] = m.series.archivos.pop(c["ruta"])
            self.ultimo.append(m.historial.anotar_cambio("renombrada", c["ruta"], c["nueva"], tamano))
            hechas.add(c["ruta"])
            tocadas.append((c["nueva"], c["tipo"]))
        self.cambios = [c for c in self.cambios if c["ruta"] not in hechas]
        m.peliculas._guardar()
        m.series._guardar()
        self._plex(tocadas)
        n = len(hechas)
        rep.resultado = {"hechas": n, "liberado": 0, "errores": errores[:20], "texto": f"{n} renombrado{'' if n == 1 else 's'}. Los torrents siguen compartiendo"}

    def _plex(self, tocadas: list[tuple[str, str]]) -> None:
        """Un aviso por carpeta y no uno por archivo: con cientos de capítulos Plex no daría abasto."""
        plex = self.motor.plex()
        if plex.configurado and tocadas and any(t.get("actualizar_plex") for t in self.motor.config.tareas()):
            try:
                plex.actualizar(list({os.path.dirname(r): (r, t) for r, t in tocadas}.values()))
            except ErrorFuente as e:
                log.warning("%s", e)

    def deshacer(self) -> int:
        """Deja como estaban todos los del último cambio en bloque."""
        ids = list(reversed(self.ultimo))
        if not ids:
            raise operaciones.ErrorOperacion("No hay nada que deshacer.")

        def trabajo():
            rep, hechos, errores = self.motor.repetidos, 0, []
            rep.resultado = None
            for i, id_ in enumerate(ids, 1):
                rep.progreso = f"{i} de {len(ids)}"
                c = self.motor.historial.cambio(id_)
                if rep.parado or not c or c["deshecho_en"]:
                    continue
                try:
                    if os.path.lexists(c["antes"]) or not os.path.isfile(c["ahora"]):
                        raise operaciones.ErrorOperacion("ya no está donde se dejó.")
                    carpeta = os.path.dirname(c["antes"])
                    while not os.path.isdir(carpeta):
                        carpeta = os.path.dirname(carpeta)
                    self.motor.mover._trasladar(c["ahora"], c["antes"], carpeta, None, plex=False)
                    if c["ahora"] in self.motor.series.archivos:
                        self.motor.series.archivos[c["antes"]] = self.motor.series.archivos.pop(c["ahora"])
                    self.motor.historial.cambio_deshecho(id_)
                    hechos += 1
                except (OSError, ErrorFuente, operaciones.ErrorOperacion) as e:
                    errores.append(f"{os.path.basename(c['ahora'])}: {e.strerror if isinstance(e, OSError) else e}")
            self.motor.peliculas._guardar()
            self.motor.series._guardar()
            self.ultimo, self.cambios, self.mirado = [], [], False
            rep.resultado = {"hechas": hechos, "liberado": 0, "errores": errores[:20], "texto": f"{hechos} como estaban"}
        self.motor.repetidos.lanzar("renombrando", trabajo)
        return len(ids)
