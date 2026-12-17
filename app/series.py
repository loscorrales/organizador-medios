"""Series: episodios que faltan y episodios repetidos."""
from __future__ import annotations

import datetime as dt
import json
import logging
import os

from . import mediainfo, operaciones
from .analizador import EXT_VIDEO, Analisis, analizar
from .coleccion import quitar_varias
from .comparar import normalizar
from .red import ErrorFuente
from .repetidos import _peor_nombre

log = logging.getLogger("series")
MINIMO = 20 * 1024 * 1024
CALIDADES = ("480p", "576p", "720p", "1080p", "2160p")


class Series:
    def __init__(self, motor):
        self.motor = motor
        self.ruta = os.path.join(motor.config.carpeta, "series.json")
        self.error = ""
        try:
            with open(self.ruta, encoding="utf-8") as f:
                datos = json.load(f)
            self.archivos, self.fichas, self.hecho = dict(datos["archivos"]), dict(datos["fichas"]), bool(datos["hecho"])
        except (OSError, ValueError, KeyError, TypeError):
            self.archivos, self.fichas, self.hecho = {}, {}, False

    def _guardar(self) -> None:
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"archivos": self.archivos, "fichas": self.fichas, "hecho": self.hecho}, f, ensure_ascii=False)
        os.replace(self.ruta + ".tmp", self.ruta)

    # ---- analizar --------------------------------------------------------
    def analizar(self) -> None:
        if not self.motor.tmdb().configurado:
            raise operaciones.ErrorOperacion("Falta la clave de TMDB (Ajustes).")
        self.motor.repetidos.lanzar("series", self._analizar)

    def _episodios(self) -> dict[str, dict]:
        from .motor import raices_permitidas
        fuera, salida = {os.path.abspath(t["origen"]) for t in self.motor.config.tareas() if t.get("origen")}, {}
        for base in raices_permitidas():
            for raiz, dirs, archivos in os.walk(base):
                dirs[:] = sorted(d for d in dirs if not d.startswith((".", "@", "#")) and os.path.join(raiz, d) not in fuera)
                for nombre in sorted(archivos):
                    ruta = os.path.join(raiz, nombre)
                    if os.path.splitext(nombre)[1].lower() not in EXT_VIDEO or os.path.islink(ruta):
                        continue
                    a = analizar(nombre, os.path.basename(raiz))
                    if a.tipo != "serie" or not a.titulo or not a.temporada or not a.episodios or a.absoluto is not None:
                        continue                    # los especiales y la numeración absoluta no se pueden comparar
                    try:
                        st = os.stat(ruta)
                    except OSError:
                        continue
                    if st.st_size >= MINIMO:
                        salida[ruta] = {"tamano": st.st_size, "titulo": a.titulo, "anio": a.anio, "temporada": a.temporada, "episodios": a.episodios}
        return salida

    def _analizar(self) -> None:
        rep, tmdb, self.error = self.motor.repetidos, self.motor.tmdb(), ""
        rep.resultado, rep.progreso = None, "Recorriendo los discos"
        self.archivos = self._episodios()
        hoy, fichas = dt.date.today().isoformat(), {}
        por_titulo: dict[str, set[int]] = {}
        ejemplo: dict[str, dict] = {}
        for a in self.archivos.values():
            clave = normalizar(a["titulo"])
            por_titulo.setdefault(clave, set()).add(a["temporada"])
            ejemplo.setdefault(clave, a)
        for i, (clave, temporadas) in enumerate(sorted(por_titulo.items()), 1):
            if rep.parado:
                break
            e = ejemplo[clave]
            rep.progreso = f"{i} de {len(por_titulo)} · {e['titulo']}"
            try:
                c = tmdb.identificar(Analisis("serie", e["titulo"], e["anio"]))
                if not c or c.confianza < int(self.motor.config.get("confianza_minima", 75)):
                    fichas[clave] = {"id": None, "titulo": e["titulo"]}
                    continue
                todas = [t for t in tmdb.temporadas(c.id) if t["fecha"] and t["fecha"] <= hoy]
                emitidos = {str(n): sorted(x["episodio"] for x in tmdb._temporada(c.id, n) if x["fecha"] and x["fecha"] <= hoy) for n in sorted(temporadas)}
                fichas[clave] = {"id": c.id, "titulo": c.titulo, "anio": c.anio, "emitidos": emitidos, "temporadas": [t["temporada"] for t in todas]}
            except ErrorFuente as x:
                self.error = str(x)
                if clave in self.fichas:
                    fichas[clave] = self.fichas[clave]
                if len(fichas) < i - 5:
                    break
        self.fichas, self.hecho = fichas, True
        self._leer_repetidos()
        self._guardar()
        rep.resultado = {"hechas": 0, "liberado": 0, "errores": [self.error] if self.error else [], "texto": "Series revisadas"}

    def _leer_repetidos(self) -> None:
        """La calidad solo hace falta para comparar: se lee de los episodios que están dos veces."""
        grupos: dict[tuple, list[str]] = {}
        for ruta, a in self.archivos.items():
            grupos.setdefault((normalizar(a["titulo"]), a["temporada"], *a["episodios"]), []).append(ruta)
        for rutas in grupos.values():
            for ruta in rutas if len(rutas) > 1 and not self.motor.repetidos.parado else ():
                self.motor.repetidos.progreso = os.path.basename(ruta)
                m = mediainfo.leer(ruta)
                self.archivos[ruta].update(minutos=m.get("minutos"), media={k: m.get(k) for k in (
                    "resolucion", "codec_video", "hdr", "codec_audio", "canales", "atmos", "idiomas_audio")})

    # ---- lo que se enseña ------------------------------------------------
    def estado(self) -> dict:
        ignorar, usos = self.motor.peliculas.ignorar, self.motor.peliculas._en_descargas()
        tengo: dict[str, dict[int, set[int]]] = {}
        copias: dict[tuple, dict[tuple, dict]] = {}
        for ruta, a in self.archivos.items():
            try:
                st = os.stat(ruta)
            except OSError:
                continue
            clave = normalizar(a["titulo"])
            tengo.setdefault(clave, {}).setdefault(a["temporada"], set()).update(a["episodios"])
            copias.setdefault((clave, a["temporada"], *a["episodios"]), {}).setdefault((st.st_dev, st.st_ino), {"ruta": ruta, "tamano": a["tamano"]})
        faltan = []
        for clave, temporadas in tengo.items():
            f = self.fichas.get(clave) or {}
            if not f.get("id") or f"t:{f['id']}" in ignorar:
                continue
            sueltos = [{"temporada": n, "episodios": e} for n in sorted(temporadas)
                       if (e := [x for x in f["emitidos"].get(str(n), []) if x not in temporadas[n]])]
            enteras = [n for n in f["temporadas"] if n not in temporadas]
            if sueltos or enteras:
                faltan.append({"clave": f"t:{f['id']}", "id": f["id"], "titulo": f["titulo"], "anio": f["anio"], "sueltos": sueltos, "enteras": enteras})
        repetidos = []
        for (clave, temporada, *eps), dentro in copias.items():
            if len(dentro) < 2:
                continue
            lista = sorted(dentro.values(), key=lambda c: (-c["tamano"], _peor_nombre(c["ruta"])))
            for c in lista:
                a = self.archivos[c["ruta"]]
                c.update(media=a.get("media") or {}, minutos=a.get("minutos"), torrent=bool(self.motor.peliculas._usan(c["ruta"], usos)))
            lista.sort(key=self._calidad, reverse=True)
            id_ = f"e:{clave}:{temporada}:{'-'.join(map(str, eps))}:" + "-".join(str(c["tamano"]) for c in lista)
            if id_ not in ignorar:
                tiempos = [c["minutos"] for c in lista if c["minutos"]]
                repetidos.append({"id": id_, "titulo": (self.fichas.get(clave) or {}).get("titulo") or self.archivos[lista[0]["ruta"]]["titulo"],
                                  "episodio": f"{temporada}x{'-'.join(f'{e:02d}' for e in eps)}", "copias": lista,
                                  "duraciones": bool(tiempos) and max(tiempos) - min(tiempos) > 4})
        faltan.sort(key=lambda x: (not x["sueltos"], x["titulo"]))
        repetidos.sort(key=lambda x: (x["titulo"], x["episodio"]))
        return {"hecho": self.hecho, "error": self.error, "total": len(tengo), "episodios": len(self.archivos), "faltan": faltan, "repetidos": repetidos,
                "sin_identificar": sorted(f["titulo"] for f in self.fichas.values() if not f.get("id")), "tracker": self.motor.tracker().configurado}

    def _calidad(self, c: dict) -> tuple:
        idioma, m = str(self.motor.config.get("idioma") or "es").split("-")[0].upper(), c["media"]
        idiomas = m.get("idiomas_audio") or []
        return not idiomas or idioma in idiomas, CALIDADES.index(m["resolucion"]) if m.get("resolucion") in CALIDADES else -1, bool(m.get("hdr")), c["tamano"]

    def simular(self, pedidos: list[dict]) -> list[dict]:
        return self.motor.peliculas.simular_quitar(self._trabajos(pedidos), self.archivos)

    def _trabajos(self, pedidos: list[dict]) -> list[tuple[str, str]]:
        """`pedidos`: [{id, conservar}]. De cada episodio se queda solo el elegido."""
        por_id, trabajos = {r["id"]: r for r in self.estado()["repetidos"]}, []
        for p in pedidos:
            rutas = [c["ruta"] for c in por_id.get(str(p.get("id")), {}).get("copias", [])]
            if p.get("conservar") not in rutas:
                raise operaciones.ErrorOperacion("La lista ha cambiado. Vuelve a analizar.")
            trabajos += [(p["conservar"], r) for r in rutas if r != p["conservar"]]
        if not trabajos:
            raise operaciones.ErrorOperacion("No has elegido nada.")
        return trabajos

    def quitar(self, pedidos: list[dict]) -> int:
        trabajos = self._trabajos(pedidos)

        def trabajo():
            quitar_varias(self.motor, trabajos, self.archivos, "Series")
            self._guardar()
        self.motor.repetidos.lanzar("quitando", trabajo)
        return len(trabajos)
