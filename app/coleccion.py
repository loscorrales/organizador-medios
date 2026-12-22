"""Lo que dice el conjunto de tus películas: sagas a medias, archivos dañados, sin castellano y lo que nadie ve."""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import shutil
import time

from . import mediainfo, operaciones, resembrar
from .red import ErrorFuente

log = logging.getLogger("coleccion")
UN_ANIO = 365 * 86400
VALE_SAGA = 30 * 86400


class Coleccion:
    def __init__(self, motor):
        self.motor = motor
        self.ruta = os.path.join(motor.config.carpeta, "coleccion.json")
        try:
            with open(self.ruta, encoding="utf-8") as f:
                datos = json.load(f)
            self.sagas, self.danados, self.revisados, self.olvidadas = datos["sagas"], datos["danados"], datos["revisados"], datos["olvidadas"]
        except (OSError, ValueError, KeyError, TypeError):
            self.sagas, self.danados, self.revisados, self.olvidadas = {}, [], None, None

    def _guardar(self) -> None:
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"sagas": self.sagas, "danados": self.danados, "revisados": self.revisados, "olvidadas": self.olvidadas}, f, ensure_ascii=False)
        os.replace(self.ruta + ".tmp", self.ruta)

    def _peliculas(self) -> dict[str, dict]:
        a = {r: x for r, x in self.motor.peliculas.archivos.items() if os.path.isfile(r)}
        if not a:
            raise operaciones.ErrorOperacion("Analiza primero tus películas en «Versiones».")
        return a

    # ---- sagas -----------------------------------------------------------
    def buscar_sagas(self) -> None:
        pelis = self._peliculas()
        self.motor.repetidos.lanzar("sagas", lambda: self._sagas(pelis))

    def _sagas(self, pelis: dict[str, dict]) -> None:
        rep, tmdb, ahora = self.motor.repetidos, self.motor.tmdb(), time.time()
        rep.resultado, errores = None, []
        try:
            for i, (ruta, a) in enumerate(pelis.items(), 1):
                if rep.parado:
                    break
                if a["id"] and "saga" not in a:              # analizada antes de que se mirasen las sagas
                    rep.progreso = f"{i} de {len(pelis)} · {os.path.basename(ruta)}"
                    a["saga"] = tmdb.detalle("pelicula", a["id"]).get("saga")
            ids = {a["saga"] for a in pelis.values() if a.get("saga")}
            for id_ in ids:
                if rep.parado:
                    break
                if ahora - (self.sagas.get(str(id_)) or {}).get("visto", 0) > VALE_SAGA:
                    rep.progreso = f"Saga {len(self.sagas) + 1} de {len(ids)}"
                    self.sagas[str(id_)] = {**tmdb.coleccion(id_), "visto": ahora}
        except ErrorFuente as e:
            errores.append(str(e))
        self.motor.peliculas._guardar()
        self._guardar()
        rep.resultado = {"hechas": 0, "liberado": 0, "errores": errores, "texto": "Sagas revisadas"}

    def sagas_incompletas(self) -> list[dict]:
        hoy, tengo = dt.date.today().isoformat(), {}
        for a in self.motor.peliculas.archivos.values():
            if a.get("saga"):
                tengo.setdefault(str(a["saga"]), set()).add(a["id"])
        salida = []
        for id_, ids in tengo.items():
            s = self.sagas.get(id_)
            estrenadas = [p for p in (s or {}).get("partes", []) if p["fecha"] and p["fecha"] <= hoy]
            faltan = [p for p in estrenadas if p["id"] not in ids]
            if faltan and f"s:{id_}" not in self.motor.peliculas.ignorar:
                salida.append({"clave": f"s:{id_}", "nombre": s["nombre"], "tengo": [p for p in estrenadas if p["id"] in ids], "faltan": faltan})
        return sorted(salida, key=lambda s: (len(s["faltan"]), s["nombre"]))

    # ---- dañados ---------------------------------------------------------
    def buscar_danados(self) -> None:
        pelis = self._peliculas()
        self.motor.repetidos.lanzar("revisando", lambda: self._danados(pelis))

    def _danados(self, pelis: dict[str, dict]) -> None:
        """Sin abrir el vídeo entero: que se pueda leer, que dure lo que debe y que cuadre con su .torrent."""
        rep, malos, mirados = self.motor.repetidos, {}, 0
        rep.resultado, errores = None, []
        for ruta, a in pelis.items():
            real, oficial = a["minutos"], a["oficial"]
            if mediainfo.disponible() and not real and not mediainfo.leer(ruta).get("segundos"):
                malos[ruta] = "No se puede leer: está dañado o no es un vídeo."
            elif real and oficial and oficial >= 40 and real < oficial * .7:
                malos[ruta] = f"Dura {real} min y debería durar {oficial}: parece cortado."
        vigilante, ds = self.motor.torrents, self.motor.gestor()
        if ds.configurado:
            try:
                lista = [t for t in ds.torrents() if t.bajado_entero and not t.sin_lista]
                for i, t in enumerate(lista, 1):
                    if rep.parado:
                        errores.append("Parado antes de terminar.")
                        break
                    rep.progreso = f"{i} de {len(lista)} · {t.titulo}"
                    mirados += self._con_torrent(t, vigilante, ds, malos)
            except ErrorFuente as e:
                errores.append(str(e))
        self.danados = [{"ruta": r, "nombre": os.path.basename(r), "motivo": m, "tamano": os.path.getsize(r)} for r, m in malos.items() if os.path.isfile(r)]
        self.revisados = {"peliculas": len(pelis), "torrents": mirados, "fecha": time.time()}
        self._guardar()
        n = len(self.danados)
        rep.resultado = {"hechas": n, "liberado": 0, "errores": errores, "texto": f"{n} dañado{'' if n == 1 else 's'}" if n else "Ninguno dañado"}

    @staticmethod
    def _con_torrent(t, vigilante, ds, malos: dict[str, str]) -> int:
        rutas = vigilante.rutas(t)
        if not rutas or not all(os.path.isfile(r) for r, _ in rutas):
            return 0                                   # eso ya sale en «Sin vincular»
        try:
            ficha = resembrar.Ficha(ds.fuente(t.id))
        except (ErrorFuente, resembrar.TorrentNoValido):
            return 0
        por_nombre = {(os.path.basename(r), n): r for r, n in rutas}
        mapa = {i: por_nombre[(os.path.basename(n), tam)] for i, (n, tam, relleno) in enumerate(ficha.archivos)
                if not relleno and (os.path.basename(n), tam) in por_nombre}
        for i, r in mapa.items():
            if ficha.archivos[i][1] >= 1024 * 1024 and ficha.es(i, r, mapa) is False:
                malos[os.path.realpath(r)] = "No coincide con su .torrent: está dañado o se ha modificado."
        return 1

    # ---- sin castellano --------------------------------------------------
    def sin_idioma(self) -> dict:
        """Películas sin audio en tu idioma, separadas en las que tienen subtítulos y las que no."""
        idioma, p = str(self.motor.config.get("idioma") or "es").split("-")[0].upper(), self.motor.peliculas
        con, sin, pendientes = [], [], 0
        luego, ahora = self.motor.config.get("idioma_luego") or {}, time.time()
        for ruta, a in p.archivos.items():
            audio = a["media"].get("idiomas_audio") or []
            if not audio or idioma in audio or f"i:{a['tamano']}" in p.ignorar or luego.get(f"i:{a['tamano']}", 0) > ahora or not os.path.isfile(ruta):
                continue
            textos = a["media"].get("idiomas_subtitulos")
            if textos is None:
                pendientes += 1
            aparte = any(x.rsplit(".", 2)[-2].lower() in (idioma.lower(), "spa", "cas") for x in operaciones.acompanantes(ruta) if x.count(".") > 1)
            (con if idioma in (textos or []) or aparte else sin).append({
                "ruta": ruta, "clave": f"i:{a['tamano']}", "titulo": a["titulo"], "anio": a["anio"], "tamano": a["tamano"], "audio": audio,
                "subtitulos": textos or [], "mejor": a.get("mejor"), "sin_leer": textos is None})
        orden = lambda x: (not x["mejor"], x["titulo"])  # noqa: E731
        return {"sin": sorted(sin, key=orden), "con": sorted(con, key=orden), "pendientes": pendientes}

    def leer_subtitulos(self) -> None:
        """Los analizados con versiones anteriores no tienen apuntados sus subtítulos."""
        pelis, idioma = self._peliculas(), str(self.motor.config.get("idioma") or "es").split("-")[0].upper()
        lista = [(r, a) for r, a in pelis.items() if a["media"].get("idiomas_subtitulos") is None and a["media"].get("idiomas_audio")
                 and idioma not in a["media"]["idiomas_audio"]]

        def trabajo():
            rep = self.motor.repetidos
            rep.resultado = None
            for i, (ruta, a) in enumerate(lista, 1):
                if rep.parado:
                    break
                rep.progreso = f"{i} de {len(lista)} · {os.path.basename(ruta)}"
                a["media"]["idiomas_subtitulos"] = mediainfo.leer(ruta).get("idiomas_subtitulos") or []
            self.motor.peliculas._guardar()
            rep.resultado = {"hechas": 0, "liberado": 0, "errores": [], "texto": "Subtítulos leídos"}
        self.motor.repetidos.lanzar("subtitulos", trabajo)

    # ---- lo que nadie ve -------------------------------------------------
    def buscar_olvidadas(self) -> None:
        plex, pelis = self.motor.plex(), self._peliculas()
        if not plex.configurado:
            raise operaciones.ErrorOperacion("Conecta Plex en Ajustes: es quien sabe lo que se ha visto.")

        def trabajo():
            rep = self.motor.repetidos
            rep.resultado, rep.progreso = None, "Preguntando a Plex"
            por_archivo = {(os.path.basename(r), a["tamano"]): r for r, a in pelis.items()}
            try:
                lista = plex.sin_ver(time.time() - UN_ANIO)
            except ErrorFuente as e:
                rep.resultado = {"hechas": 0, "liberado": 0, "errores": [str(e)], "texto": "Plex no ha contestado"}
                return
            self.olvidadas = [{"ruta": por_archivo[x], "titulo": m["titulo"], "anio": m["anio"], "desde": m["desde"], "tamano": x[1]}
                              for m in lista for x in m["archivos"] if x in por_archivo]
            self._guardar()
            rep.resultado = {"hechas": 0, "liberado": 0, "errores": [], "texto": f"{len(self.olvidadas)} sin ver"}
        self.motor.repetidos.lanzar("olvidadas", trabajo)

    def olvidadas_ahora(self) -> list[dict] | None:
        if self.olvidadas is None:
            return None
        p = self.motor.peliculas
        usos = p._en_descargas()
        return sorted(({**o, "clave": f"o:{o['tamano']}", "torrent": bool(p._usan(o["ruta"], usos))} for o in self.olvidadas
                       if o["ruta"] in p.archivos and os.path.isfile(o["ruta"]) and f"o:{o['tamano']}" not in p.ignorar), key=lambda o: -o["tamano"])

    def simular(self, rutas: list[str]) -> list[dict]:
        return self.motor.peliculas.simular_quitar([(None, r) for r in dict.fromkeys(rutas)])

    def quitar(self, rutas: list[str]) -> int:
        """Quita películas enteras (a la papelera). Las que usa un torrent se quedan en Descargas."""
        lista = [r for r in dict.fromkeys(rutas) if r in self.motor.peliculas.archivos]
        if not lista:
            raise operaciones.ErrorOperacion("La lista ha cambiado. Vuelve a buscar.")
        self.motor.repetidos.lanzar("quitando", lambda: quitar_varias(self.motor, [(None, r) for r in lista], None, "Películas"))
        return len(lista)

    # ---- tracker ---------------------------------------------------------
    def opciones(self, tipo: str, tmdb: int, temporada: int | None = None) -> list[dict]:
        """Lo que hay en el tracker de una película o temporada, lo mejor en tu idioma primero."""
        categoria = {"seasonNumber": temporada} if tipo == "serie" and temporada else {}
        lista = [t for t in self.motor.tracker().buscar(tmdbId=tmdb, **categoria) if t["tmdb"] in (0, tmdb)]
        lista.sort(key=lambda t: (t["castellano"], bool(t["semillas"]), t["resolucion"], t["semillas"]), reverse=True)
        return [{k: t[k] for k in ("id", "nombre", "tamano", "resolucion", "semillas", "castellano", "freeleech")} for t in lista[:40]]

    def buscar_torrents(self, texto: str) -> dict:
        """Busca en el tracker un título, un enlace suyo o uno de IMDb o TMDB, y dice qué tienes ya."""
        lista = self.motor.tracker().encontrar(texto)
        ds = self.motor.gestor()
        puestos = {t.tamano for t in ds.torrents()} if ds.configurado else set()
        mias: dict[int, list[str]] = {}
        for ruta, a in list(self.motor.peliculas.archivos.items()):
            if a.get("id") and os.path.exists(ruta):
                mias.setdefault(a["id"], []).append(a["media"].get("resolucion") or "?")
        campos = ("id", "nombre", "tamano", "resolucion", "semillas", "castellano", "freeleech", "tipo", "categoria", "poster", "url", "fecha", "serie", "tracker")
        return {"torrents": [{**{k: t.get(k, "") for k in campos}, "puesto": t["tamano"] in puestos,
                              "tengo": [] if t["serie"] else sorted(set(mias.get(t["tmdb"], [])))} for t in lista]}

    def bajar(self, id_: str, tamano: int) -> str:
        return self.anadir(self.motor.tracker().bajar(id_), tamano)

    def _destino(self, tamano: int) -> str:
        """La carpeta de Descargas con más sitio, como la escribe Download Station."""
        carpetas = [c for c in self.motor.torrents._carpetas() if os.path.isdir(c)]
        if not carpetas:
            raise operaciones.ErrorOperacion("No hay ninguna tarea con carpeta de Descargas.")
        carpeta = max(carpetas, key=lambda c: shutil.disk_usage(c).free)
        self.motor.mover._cabe(carpeta, tamano)
        destino = self.motor.torrents._destino_ds(carpeta)
        if not destino:
            raise operaciones.ErrorOperacion("No se puede saber cómo se llama Descargas en Download Station. Escríbelo en Ajustes → Conexiones → Gestor de torrents → Más opciones.")
        return destino

    def anadir(self, datos: bytes, tamano: int = 0) -> str:
        """Pone a bajar un .torrent y devuelve su nombre."""
        try:
            ficha = resembrar.Ficha(datos)
        except resembrar.TorrentNoValido as e:
            raise operaciones.ErrorOperacion(str(e)) from e
        ds = self.motor.gestor()
        if any(t.titulo == ficha.nombre and t.tamano == ficha.total for t in ds.torrents(fresco=True)):
            raise operaciones.ErrorOperacion(f"«{ficha.nombre}» ya está en Download Station.")
        ds.anadir(datos, self._destino(max(tamano, ficha.total)))
        return ficha.nombre


def quitar_varias(motor, trabajos: list[tuple[str | None, str]], conocidos: dict | None, motivo: str) -> None:
    """[(la que queda o None, la que se quita)]. Común a películas sueltas y episodios repetidos."""
    rep, hechas, liberado, en_uso, errores = motor.repetidos, 0, 0, 0, []
    rep.resultado = None
    for i, (conservar, sobra) in enumerate(trabajos, 1):
        if rep.parado:
            errores.append("Parado. Lo que quedaba no se ha tocado.")
            break
        rep.progreso = f"{i} de {len(trabajos)} · {os.path.basename(sobra)}"
        try:
            libre = motor.peliculas._quitar_una(conservar, sobra, conocidos, motivo)
        except (OSError, ErrorFuente, operaciones.ErrorOperacion) as e:
            errores.append(f"{os.path.basename(sobra)}: {e.strerror if isinstance(e, OSError) else e}")
            continue
        hechas, liberado, en_uso = hechas + 1, liberado + max(0, libre), en_uso + (libre < 0)
        log.info("Quitado de la biblioteca (%s): %s", motivo, sobra)
    if en_uso:
        errores.append(f"{en_uso} siguen en Descargas porque las usa un torrent: ese espacio aún no se libera.")
    motor.peliculas._guardar()
    papelera = hechas - en_uso if motor.papelera.dias else 0
    texto = f"{hechas} quitado{'' if hechas == 1 else 's'}" + (f" · {papelera} en la papelera" if papelera else "") + (f" · {liberado / 1e9:.0f} GB libres" if liberado else "")
    rep.resultado = {"hechas": hechas, "liberado": liberado, "errores": errores[:20], "texto": texto}
