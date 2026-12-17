"""Películas con el nombre equivocado y películas de las que hay varias versiones.

La duración real del archivo se compara con la de su ficha en TMDB, y el nombre
con el que se descargó, con el que tiene ahora. Solo propone: renombrar y quitar
lo decide una persona. Ningún torrent se queda sin su archivo.
"""
from __future__ import annotations

import html
import json
import logging
import os
import re
import shutil
import time

from . import formatos, mediainfo, nombres, operaciones
from .analizador import EXT_VIDEO, analizar
from .comparar import Coincidencia, normalizar, parecido
from .red import ErrorFuente
from .repetidos import _peor_nombre

log = logging.getLogger("peliculas")
MINIMO = 50 * 1024 * 1024
CALIDADES = ("480p", "576p", "720p", "1080p", "2160p")
_TEMPORADA = re.compile(r"(?i)(?:^|\W)(?:(?:temporada|season)\W*\d{1,2}|\d{1,2}\W{0,2}(?:ª|a|º)?\W*temporada|s\d{1,2})(?:\W|$)")
FORMATO = 2                          # cambia cuando cambian las reglas de identificación
VALE_COTEJO = 14 * 86400              # no se vuelve a preguntar al tracker por lo mismo
PAUSA_DS = 20
HORA_REGLAS = 4
FRECUENTE = 25                       # cada cuántas películas se guarda lo analizado


def encaja(real: float | None, oficial: int | None) -> bool | None:
    """¿Puede durar eso? Admite créditos recortados y los 25 fotogramas europeos (un 4 % más corta)."""
    if not real or not oficial or oficial < 20:
        return None
    margen = max(5, oficial * .05)
    return min(abs(real - oficial), abs(real * 25 / 24 - oficial)) <= margen


def misma(a: dict, b: dict) -> bool:
    """¿Son dos versiones de la misma película? Que TMDB diga el mismo id no basta: también han de cuadrar el nombre y el año."""
    x, y = (analizar(os.path.basename(c["ruta"]), os.path.basename(os.path.dirname(c["ruta"]))) for c in (a, b))
    if x.anio and y.anio and abs(x.anio - y.anio) > 1 or _numeros(x.titulo) != _numeros(y.titulo):
        return False
    if parecido(x.titulo, y.titulo) >= .85:
        return True
    # Con nombres distintos («Richard Jewell» y «El caso de Richard Jewell») solo si además duran lo mismo.
    return bool(a["minutos"] and b["minutos"] and abs(a["minutos"] - b["minutos"]) <= 1)


def _numeros(titulo: str) -> list[str]:
    return re.findall(r"\b(?:\d+|[ivx]{2,})\b", normalizar(titulo))


def es_pelicula(ruta: str) -> bool:
    """Por su nombre, y porque no está en la carpeta de una temporada."""
    carpeta = os.path.basename(os.path.dirname(ruta))
    a = analizar(os.path.basename(ruta), carpeta)
    return a.tipo == "pelicula" and bool(a.titulo and a.anio) and not _TEMPORADA.search(carpeta)


class Peliculas:
    def __init__(self, motor):
        self.motor = motor
        self.ruta = os.path.join(motor.config.carpeta, "peliculas.json")
        self.error = ""
        self._regla = ("", "")
        try:
            with open(self.ruta, encoding="utf-8") as f:
                datos = json.load(f)
            self.archivos, self.ignorar, self.hecho = {r: a for r, a in datos["archivos"].items() if es_pelicula(r)}, set(datos["ignorar"]), bool(datos["hecho"])
            if datos.get("formato") != FORMATO:      # identificadas con reglas antiguas: se repite, sin volver a leer los vídeos
                for a in self.archivos.values():
                    a.update(id=None, propuesta=None, motivo="")
                self.hecho = False
        except (OSError, ValueError, KeyError, TypeError):
            self.archivos, self.ignorar, self.hecho = {}, set(), False

    def _guardar(self) -> None:
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"formato": FORMATO, "archivos": self.archivos, "ignorar": sorted(self.ignorar), "hecho": self.hecho}, f, ensure_ascii=False)
        os.replace(self.ruta + ".tmp", self.ruta)

    # ---- analizar --------------------------------------------------------
    def analizar(self) -> None:
        if not self.motor.tmdb().configurado:
            raise operaciones.ErrorOperacion("Falta la clave de TMDB (Ajustes). Sin ella no se sabe cuánto dura cada película.")
        self.motor.repetidos.lanzar("analizando", self._analizar)

    def _videos(self) -> list[str]:
        from .motor import raices_permitidas
        tareas = self.motor.config.tareas()
        fuera = {os.path.abspath(t[c]) for t in tareas for c in ("origen", "destino_series", "destino_anime", "destino_musica") if t.get(c)}
        salida = []
        for base in raices_permitidas():
            for raiz, dirs, archivos in os.walk(base):
                dirs[:] = sorted(d for d in dirs if not d.startswith((".", "@", "#")) and os.path.join(raiz, d) not in fuera)
                for nombre in sorted(archivos):
                    ruta = os.path.join(raiz, nombre)
                    if os.path.splitext(nombre)[1].lower() in EXT_VIDEO and not os.path.islink(ruta) and self._peso(ruta) >= MINIMO:
                        if es_pelicula(ruta):
                            salida.append(ruta)
        return salida

    @staticmethod
    def _peso(ruta: str) -> int:
        try:
            return os.path.getsize(ruta)
        except OSError:
            return 0

    def _en_descargas(self) -> dict:
        """Quién usa cada archivo desde Descargas: {(disco, inodo) o ruta real: [rutas en Descargas]}."""
        usos: dict = {}
        for t in self.motor.config.tareas():
            for raiz, _, archivos in os.walk(t.get("origen") or ""):
                for nombre in archivos:
                    ruta = os.path.join(raiz, nombre)
                    if os.path.splitext(nombre)[1].lower() not in EXT_VIDEO:
                        continue
                    try:
                        st = os.lstat(ruta)
                    except OSError:
                        continue
                    clave = os.path.realpath(ruta) if os.path.islink(ruta) else (st.st_dev, st.st_ino)
                    if ruta not in usos.setdefault(clave, []):
                        usos[clave].append(ruta)
        return usos

    @staticmethod
    def _usan(ruta: str, usos: dict) -> list[str]:
        st = os.stat(ruta)
        return [*usos.get((st.st_dev, st.st_ino), []), *usos.get(os.path.realpath(ruta), [])]

    def _analizar(self) -> None:
        rep, self.error = self.motor.repetidos, ""
        rep.resultado = None
        videos, usos = self._videos(), self._en_descargas()
        origen_de = self.motor.historial.descargado_como()
        self.archivos = {r: a for r, a in self.archivos.items() if r in set(videos)}
        fallos = 0
        for i, ruta in enumerate(videos, 1):
            if rep.parado:
                break
            rep.progreso = f"{i} de {len(videos)} · {os.path.basename(ruta)}"
            try:
                st = os.stat(ruta)
                antes = self.archivos.get(ruta)
                if antes and (antes["tamano"], antes["fecha"]) == (st.st_size, st.st_mtime_ns) and antes.get("id"):
                    continue
                descarga = next(iter(self._usan(ruta, usos)), None) or origen_de.get(ruta) or ""
                self.archivos[ruta] = {"tamano": st.st_size, "fecha": st.st_mtime_ns, **self._ficha(ruta, descarga, antes if antes and (antes["tamano"], antes["fecha"]) == (st.st_size, st.st_mtime_ns) else None)}
            except ErrorFuente as e:
                self.error, fallos = str(e), fallos + 1
                if fallos >= 5:              # sin internet o con la clave caducada no tiene sentido seguir
                    break
            except OSError as e:
                log.warning("No se puede leer %s: %s", os.path.basename(ruta), e.strerror)
            if i % FRECUENTE == 0:
                self._guardar()
        else:
            self.hecho = True
        self.hecho = self.hecho or bool(self.archivos)
        self._guardar()

    def _ficha(self, ruta: str, descarga: str, antes: dict | None = None) -> dict:
        tmdb = self.motor.tmdb()
        media = {**antes["media"], "segundos": antes["minutos"] * 60} if antes and antes["minutos"] else mediainfo.leer(ruta)
        info = analizar(os.path.basename(ruta), os.path.basename(os.path.dirname(ruta)))
        real = media["segundos"] / 60 if media.get("segundos") else None
        datos = {"media": {c: media.get(c) for c in ("resolucion", "codec_video", "hdr", "codec_audio", "canales", "atmos", "idiomas_audio", "idiomas_subtitulos")},
                 "minutos": real and round(real), "descarga": os.path.basename(descarga), "leida": bool(media), "titulo": info.titulo, "anio": info.anio,
                 "id": None, "oficial": None, "propuesta": None, "motivo": ""}
        if antes:
            datos["leida"] = antes.get("leida", True)
            datos.update({c: antes[c] for c in ("tracker", "mejor", "cotejado") if c in antes})
        etiqueta = str((media.get("etiquetas") or {}).get("titulo") or "")[:300]
        c = tmdb.identificar(info)
        if not c or c.confianza < int(self.motor.config.get("confianza_minima", 75)):
            return datos
        d = tmdb.detalle("pelicula", c.id)
        datos.update(id=c.id, titulo=d["titulo"], anio=d["anio"], oficial=d["minutos"], saga=d.get("saga"))
        self._juzgar(datos, real, d, descarga, etiqueta)
        return datos

    def _juzgar(self, datos: dict, real: float | None, d: dict, descarga: str, etiqueta: str) -> None:
        tmdb, bien = self.motor.tmdb(), encaja(real, d["minutos"])
        ficha = lambda x: {k: x[k] for k in ("id", "titulo", "anio", "poster", "minutos")}  # noqa: E731
        for nombre in (descarga, etiqueta if bien is False else ""):
            a = analizar(os.path.basename(nombre), os.path.basename(os.path.dirname(nombre))) if nombre else None
            if not a or a.tipo != "pelicula" or not a.titulo \
                    or max(parecido(a.titulo, t or "") for t in (d["titulo"], d["titulo_original"])) >= .75:
                continue
            c = tmdb.identificar(a)
            if not c or c.id == d["id"] or c.confianza < int(self.motor.config.get("confianza_minima", 75)):
                continue
            otra = tmdb.detalle("pelicula", c.id)
            if bien is True and encaja(real, otra["minutos"]) is False:
                continue                     # el nombre de la descarga engaña: la duración confirma el actual
            datos.update(propuesta=ficha(otra), motivo=f"Se descargó como «{a.titulo}»." if nombre == descarga else f"Por dentro dice que es «{a.titulo}».")
            return
        if bien is not False:
            return
        datos["motivo"] = f"Dura {round(real)} min y la película, {d['minutos']}."
        if real > d["minutos"]:
            datos["motivo"] += " Puede ser una versión extendida."
        for r in tmdb.buscar("pelicula", datos["titulo"])[:6]:
            if r["id"] != d["id"] and parecido(r["titulo"], datos["titulo"]) >= .85:
                otra = tmdb.detalle("pelicula", r["id"])
                if encaja(real, otra["minutos"]) and abs(real - d["minutos"]) > d["minutos"] * .12:
                    datos["propuesta"] = ficha(otra)
                    return
        if abs(real - d["minutos"]) <= d["minutos"] * .18:
            datos["motivo"] = ""             # el nombre y el año cuadran: será otro montaje, no otra película

    # ---- lo que se enseña ------------------------------------------------
    @staticmethod
    def _clave(a: dict) -> str:
        return str(a["id"] or f"{normalizar(a['titulo'])}|{a['anio']}")

    def _clave_nombre(self, a: dict) -> str:
        return f"n:{a['tamano']}:{a['id']}"

    @staticmethod
    def base(ruta: str) -> str:
        """La carpeta de películas en la que está, sin contar la propia de la película."""
        carpeta = os.path.dirname(ruta)
        info, suya = analizar(os.path.basename(ruta)), analizar(os.path.basename(carpeta))
        return os.path.dirname(carpeta) if suya.anio and normalizar(suya.titulo) == normalizar(info.titulo) else carpeta

    def compartida_ahi(self, rutas: list[str]) -> bool:
        """¿Algún torrent la comparte desde la propia biblioteca? Entonces no se puede mover ni quitar."""
        ds, suyas = self.motor.gestor(), {os.path.abspath(r) for r in rutas}
        if not ds.configurado:
            return False
        from .motor import raices_permitidas
        v, raices = self.motor.torrents, raices_permitidas()
        medidas = {(os.path.basename(r), os.path.getsize(r)) for r in suyas if os.path.isfile(r)}
        return any(os.path.abspath(r) in suyas for t in ds.torrents() for r, _ in v.rutas(t)) \
            or any((os.path.basename(n), s) in medidas for t in ds.torrents() if not v.carpeta_local(t.carpeta, raices) for n, s, _ in t.archivos)

    def _con_torrent(self) -> set[int] | None:
        """Tamaños de todo lo que hay en Download Station; None si no se puede saber."""
        ds = self.motor.gestor()
        if not ds.configurado:
            return None
        try:
            return {n for t in ds.torrents() for _, n, _ in t.archivos}
        except ErrorFuente:
            return None

    def _poca_calidad(self, a: dict) -> bool:
        idioma, m = str(self.motor.config.get("idioma") or "es").split("-")[0].upper(), a["media"]
        return m.get("resolucion") in CALIDADES[:3] or bool(m.get("idiomas_audio")) and idioma not in m["idiomas_audio"]

    def estado(self) -> dict:
        usos, grupos, dudosas = self._en_descargas(), {}, []
        carpetas, tamanos = self.motor.mover.carpetas(), self._con_torrent()
        es4k = {c["ruta"] for c in carpetas if c["cuatrok"]}
        cuatrok, sin_torrent, mejorar, vistos = [], [], [], set()
        for ruta, a in self.archivos.items():
            try:
                st = os.stat(ruta)
            except OSError:
                continue
            corta = {"ruta": ruta, "titulo": a["titulo"], "anio": a["anio"], "tamano": a["tamano"], "media": a["media"]}
            resolucion, base = a["media"].get("resolucion"), self.base(ruta)
            if resolucion and (resolucion == "2160p") != (base in es4k) and f"c:{a['tamano']}" not in self.ignorar:
                cuatrok.append({**corta, "es4k": resolucion == "2160p", "clave": f"c:{a['tamano']}",
                                "destino": self.motor.mover.propuesta(ruta, resolucion == "2160p", carpetas)})
            if (st.st_dev, st.st_ino) not in vistos:
                vistos.add((st.st_dev, st.st_ino))
                if tamanos is not None and a["tamano"] not in tamanos:
                    sin_torrent.append({**corta, "tracker": a.get("tracker"), "cotejado": a.get("cotejado")})
                if self._poca_calidad(a):
                    mejorar.append({**corta, "mejor": a.get("mejor"), "cotejado": a.get("cotejado")})
            dudosa = bool(a["motivo"]) and self._clave_nombre(a) not in self.ignorar
            if dudosa:
                dudosas.append({"ruta": ruta, "clave": self._clave_nombre(a), "no_se": "d" + self._clave_nombre(a)[1:] in self.ignorar,
                                "confirmado": bool(a.get("confirmado")), **{c: a[c] for c in
                                ("titulo", "anio", "motivo", "propuesta", "descarga", "minutos", "oficial", "tamano")}})
            grupos.setdefault(self._clave(a), {}).setdefault((st.st_dev, st.st_ino), {
                "ruta": ruta, "tamano": a["tamano"], "minutos": a["minutos"], "dudosa": dudosa, "media": a["media"],
                "titulo": a["titulo"], "anio": a["anio"], "torrent": bool(self._usan(ruta, usos))})
        versiones = []
        for clave, copias in ((c, p) for c, todas in grupos.items() for p in self._separar(list(todas.values()))):
            copias = sorted(sorted(copias, key=lambda c: _peor_nombre(c["ruta"])), key=self._calidad, reverse=True)
            id_ = f"v:{clave}:" + "-".join(str(c["tamano"]) for c in copias)
            if len(copias) > 1 and id_ not in self.ignorar:
                tiempos = [c["minutos"] for c in copias if c["minutos"]]
                versiones.append({"id": id_, "titulo": copias[0]["titulo"], "anio": copias[0]["anio"], "copias": copias,
                                  "duraciones": bool(tiempos) and max(tiempos) - min(tiempos) > max(5, max(tiempos) * .06)})
        for v in versiones:
            for c in v["copias"]:
                c["destino"] = self.motor.mover.propuesta(c["ruta"], c["media"].get("resolucion") == "2160p", carpetas)
                c["base"] = self.base(c["ruta"])
            v["criterio"] = self._segun_criterio(v)
        sin_torrent.sort(key=lambda x: (not x["tracker"], x["titulo"]))
        mejorar.sort(key=lambda x: (not x["mejor"], x["titulo"]))
        dudosas.sort(key=lambda x: (x["no_se"], not x["confirmado"], not x["propuesta"], x["titulo"]))
        versiones.sort(key=lambda v: -sum(c["tamano"] for c in v["copias"][1:]))
        return {"hecho": self.hecho, "total": len(self.archivos), "nombres": dudosas, "versiones": versiones, "error": self.error,
                "cuatrok": sorted(cuatrok, key=lambda x: (not x["es4k"], x["titulo"])), "sin_torrent": sin_torrent, "mejorar": mejorar,
                "criterio": self.motor.config.get("criterio_versiones"), "carpetas": [c["ruta"] for c in carpetas], "tracker": self.motor.tracker().configurado}

    @staticmethod
    def _separar(copias: list[dict]) -> list[list[dict]]:
        """Parte un grupo en los que de verdad son la misma película: cada copia ha de cuadrar con todas las demás."""
        partes: list[list[dict]] = []
        for c in copias:
            suya = next((p for p in partes if all(misma(c, x) for x in p)), None)
            if suya is None:
                partes.append([c])
            else:
                suya.append(c)
        return partes

    def _calidad(self, c: dict) -> tuple:
        """La mejor primero: la que tiene tu idioma, luego resolución, HDR y tamaño."""
        idioma, m = str(self.motor.config.get("idioma") or "es").split("-")[0].upper(), c["media"]
        idiomas = m.get("idiomas_audio") or []
        resolucion = CALIDADES.index(m["resolucion"]) if m.get("resolucion") in CALIDADES else -1
        return not c["dudosa"], not idiomas or idioma in idiomas, resolucion, bool(m.get("hdr")), c["tamano"]

    def _segun_criterio(self, v: dict) -> dict:
        """Qué haría tu criterio con cada copia: {acciones: {ruta: acción}, duda}. Con una duda no propone nada."""
        regla, copias = self.motor.config.get("criterio_versiones"), v["copias"]
        idioma = str(self.motor.config.get("idioma") or "es").split("-")[0].upper()
        duda = "Duran distinto." if v["duraciones"] else "Puede que alguna sea otra película." if any(c["dudosa"] for c in copias) \
            else "No se sabe la calidad de alguna." if any(c["media"].get("resolucion") not in CALIDADES for c in copias) \
            else "No se sabe el idioma de alguna." if regla["idioma"] and not all(c["media"].get("idiomas_audio") for c in copias) else ""
        if duda:
            return {"acciones": {}, "duda": duda}
        buenas = [c for c in copias if idioma in c["media"]["idiomas_audio"]] if regla["idioma"] else []
        buenas = buenas or copias

        def nota(c: dict) -> tuple:
            m = c["media"]
            return (m["resolucion"] == regla["prefiero"], CALIDADES.index(m["resolucion"]), bool(m.get("hdr")),
                    c["tamano"] if regla["tamano"] == "grande" else -c["tamano"])
        es4k = [c for c in buenas if c["media"]["resolucion"] == "2160p"]
        otras = [c for c in buenas if c["media"]["resolucion"] != "2160p"]
        quedan = [max(g, key=nota) for g in ((es4k, otras) if regla["quedan"] == "dos" else (buenas,)) if g]
        if regla["torrents"]:
            quedan += [c for c in copias if c["torrent"] and c not in quedan]
        # Si se guardan la 4K y otra, cada una a su carpeta; si no, la que queda no se mueve.
        separar = regla["quedan"] == "dos" and len(quedan) > 1
        return {"acciones": {c["ruta"]: "quitar" if c not in quedan else c["destino"] if separar and c["destino"] and c["destino"] != c["base"] else "dejar"
                             for c in copias}, "duda": ""}

    def dejar(self, clave: str) -> None:
        if not clave.startswith(("n:", "v:", "r:", "c:", "d:", "s:", "i:", "o:", "t:", "e:")) or len(clave) > 300:
            raise operaciones.ErrorOperacion("Petición no válida.")
        self.ignorar.add(clave)
        self._guardar()

    # ---- renombrar -------------------------------------------------------
    def _conocida(self, ruta: str, conocidos: dict | None = None) -> dict:
        from .motor import dentro_de_raices
        a = (self.archivos if conocidos is None else conocidos).get(ruta)
        if not a or os.path.islink(ruta) or not os.path.isfile(ruta) or not dentro_de_raices(os.path.realpath(ruta)):
            raise operaciones.ErrorOperacion("La lista ha cambiado. Vuelve a analizar.")
        return a

    def _destino(self, ruta: str, d: dict) -> tuple[str, str]:
        """(carpeta de películas donde está, ruta con el nombre bueno)."""
        nombre, base = os.path.basename(ruta), self.base(ruta)
        info = analizar(nombre)
        c = Coincidencia(d["id"], "tmdb", "pelicula", d["titulo"], d["anio"], 100, d["poster"], d["titulo_original"])
        info.tipo = "pelicula"
        datos = self.motor._datos_nombre(ruta, info, d["titulo"], d["anio"], c, self.motor.tmdb(), lambda: d, {})
        try:
            partes = formatos.Formato(self.motor.config.get("formato_pelicula")).aplicar(datos)
        except formatos.ErrorFormato as e:
            raise operaciones.ErrorOperacion(f"Formato de nombre: {e}") from e
        return base, nombres.ruta(base, partes, os.path.splitext(nombre)[1])

    def renombrar(self, ruta: str, id_: int) -> str:
        """Le pone el nombre bueno. Los accesos directos de Descargas pasan a apuntar al sitio nuevo."""
        a = self._conocida(ruta)
        d = self.motor.tmdb().detalle("pelicula", id_)
        base, nueva = self._destino(ruta, d)
        if os.path.abspath(nueva) == os.path.abspath(ruta):
            raise operaciones.ErrorOperacion("Ya se llama así.")
        if not self.motor._lock.acquire(timeout=5):
            raise operaciones.ErrorOperacion("Hay una tarea moviendo archivos. Prueba en un momento.")
        self.motor._lock.release()
        if os.path.lexists(nueva):
            raise operaciones.ErrorOperacion(f"Ya existe «{os.path.basename(nueva)}».")
        try:
            self.motor.mover._trasladar(ruta, nueva, base)
        except OSError as e:
            raise operaciones.ErrorOperacion(f"No se pudo renombrar: {e.strerror}.") from e
        self.motor.historial.anotar_cambio("renombrada", ruta, nueva, a["tamano"])
        log.info("Renombrada: %s → %s", ruta, nueva)
        descarga = analizar(os.path.basename(a.get("descarga") or ruta))
        self.motor.aprendido.aprender("pelicula", descarga.titulo, descarga.anio, {"id": d["id"], "fuente": "tmdb", "titulo": d["titulo"], "anio": d["anio"]})
        real = a["minutos"]
        self.archivos.pop(nueva, None)
        self.archivos[nueva] = {**a, "id": d["id"], "titulo": d["titulo"], "anio": d["anio"], "oficial": d["minutos"],
                                "saga": d.get("saga"), "propuesta": None, "motivo": ""}
        for c in ("confirmado", "tracker", "mejor", "cotejado"):
            self.archivos[nueva].pop(c, None)
        if not a.get("confirmado") and encaja(real, d["minutos"]) is False:
            self.archivos[nueva]["motivo"] = f"Dura {real} min y la película, {d['minutos']}."
        self._guardar()
        return nueva

    def _cambiar(self, antes: str, ahora: str, enlaces: list[str]) -> None:
        """Con los dos nombres a la vez mientras se cambian los accesos directos: al torrent nunca le falta su archivo."""
        try:
            os.link(antes, ahora)
            dos = True
        except OSError:
            os.rename(antes, ahora)
            dos = False
        try:
            for e in enlaces:
                operaciones.sustituir_por_enlace(e, ahora, duro=False)
        except OSError:
            if dos:                          # se deja todo como estaba
                for e in enlaces:
                    operaciones.sustituir_por_enlace(e, antes, duro=False)
                os.remove(ahora)
            else:
                os.rename(ahora, antes)
                for e in enlaces:
                    operaciones.sustituir_por_enlace(e, antes, duro=False)
            raise
        if dos:
            os.remove(antes)
        self.motor.historial.cambiar_destino(antes, ahora)

    def _avisar_plex(self, rutas: list[str]) -> None:
        plex = self.motor.plex()
        if plex.configurado and any(t.get("actualizar_plex") for t in self.motor.config.tareas()):
            try:
                plex.actualizar([(r, "pelicula") for r in rutas])
            except ErrorFuente as e:
                log.warning("%s", e)

    # ---- quitar versiones ------------------------------------------------
    def simular(self, pedidos: list[dict]) -> list[dict]:
        trabajos, mudanzas, _ = self._acciones(pedidos)
        return self.simular_quitar(trabajos) + self.motor.mover.simular([{"ruta": r, "carpeta": c} for r, c in mudanzas], {s for _, s in trabajos})

    def quitar(self, pedidos: list[dict]) -> int:
        trabajos, mudanzas, claves = self._acciones(pedidos)
        self.motor.repetidos.lanzar("quitando", lambda: self._quitar(trabajos, mudanzas, claves))
        return len(trabajos) + len(mudanzas)

    def _acciones(self, pedidos: list[dict]) -> tuple[list, list, list]:
        """`pedidos`: [{id, acciones: {ruta: "dejar" | "quitar" | carpeta a la que llevarla}}]."""
        por_id, trabajos, mudanzas, claves = {v["id"]: v for v in self.estado()["versiones"]}, [], [], []
        for p in pedidos:
            rutas = [c["ruta"] for c in por_id.get(str(p.get("id")), {}).get("copias", [])]
            acciones = p.get("acciones")
            if not isinstance(acciones, dict) or not rutas or set(acciones) != set(rutas):
                raise operaciones.ErrorOperacion("La lista ha cambiado. Vuelve a analizar.")
            quedan = [r for r in rutas if acciones[r] != "quitar"]
            if not quedan:
                raise operaciones.ErrorOperacion("De cada película tiene que quedar al menos una.")
            trabajos += [(quedan[0], r) for r in rutas if acciones[r] == "quitar"]
            mudanzas += [(r, os.path.abspath(str(acciones[r]))) for r in quedan if acciones[r] != "dejar"
                         and os.path.realpath(str(acciones[r])) != os.path.realpath(self.base(r))]
            if len(quedan) == len(rutas):
                claves.append(str(p["id"]))          # quiere guardarlas todas: no se vuelve a preguntar
        if not trabajos and not mudanzas and not claves:
            raise operaciones.ErrorOperacion("No has elegido nada.")
        return trabajos, mudanzas, claves

    def _quitar(self, trabajos: list[tuple[str, str]], mudanzas: list[tuple[str, str]] = (), claves: list[str] = ()) -> None:
        rep, hechas, liberado, errores, notas = self.motor.repetidos, 0, 0, [], 0
        rep.resultado = None
        for i, (conservar, sobra) in enumerate(trabajos, 1):
            if rep.parado:
                errores.append("Parado. Lo que quedaba no se ha tocado.")
                break
            nombre = os.path.basename(sobra)
            rep.progreso = f"{i} de {len(trabajos)} · {nombre}"
            try:
                libre = self._quitar_una(conservar, sobra)
            except (OSError, ErrorFuente, operaciones.ErrorOperacion) as e:
                errores.append(f"{nombre}: {e.strerror if isinstance(e, OSError) else e}")
                continue
            hechas, liberado, notas = hechas + 1, liberado + max(0, libre), notas + (libre < 0)
            log.info("Versión quitada: %s (queda %s)", sobra, conservar)
        if notas:
            errores.append(f"{notas} siguen en Descargas porque las usa un torrent: el espacio se libera cuando quites el torrent y limpies.")
        movidas = 0
        for ruta, carpeta in mudanzas if not rep.parado else ():
            rep.progreso = f"Moviendo {os.path.basename(ruta)}"
            try:
                self.motor.mover.una(ruta, carpeta)
                movidas += 1
            except (OSError, ErrorFuente, operaciones.ErrorOperacion) as e:
                errores.append(f"{os.path.basename(ruta)}: {e.strerror if isinstance(e, OSError) else e}")
        self.ignorar.update(claves)
        papelera = hechas - notas if self.motor.papelera.dias else 0
        texto = " · ".join(x for x in (f"{hechas} quitada{'' if hechas == 1 else 's'}" if hechas else "", f"{movidas} movida{'' if movidas == 1 else 's'}" if movidas else "",
                                       f"{papelera} en la papelera" if papelera else "", f"{liberado / 1e9:.0f} GB libres" if liberado else "") if x) or "Guardado"
        rep.resultado = {"hechas": hechas, "liberado": liberado, "errores": errores[:20], "texto": texto}
        self._guardar()
        if hechas:
            self.motor.novedades.enviar(html.escape(f"🧹 Versiones: {texto}"), tipo="limpieza")

    @staticmethod
    def _a_descargas(st: os.stat_result, enlaces: list[str]) -> None:
        if any(os.stat(os.path.dirname(e)).st_dev != st.st_dev for e in enlaces):
            raise operaciones.ErrorOperacion("la usa un torrent y está en otro disco que Descargas; no se ha tocado.")

    def _plan_quitar(self, conservar: str | None, sobra: str, conocidos: dict) -> tuple[dict, list[str]]:
        """Lo que se comprueba antes de quitar: (ficha, otros nombres del mismo archivo)."""
        a = self._conocida(sobra, conocidos)
        if conservar:
            self._conocida(conservar, conocidos)
            if os.path.samefile(conservar, sobra):
                raise operaciones.ErrorOperacion("es el mismo archivo con dos nombres; no ocupa más.")
        otros = [r for r in conocidos if r != sobra and os.path.isfile(r) and os.path.samefile(r, sobra)]
        if self.compartida_ahi([sobra, *otros]):
            raise operaciones.ErrorOperacion("un torrent la comparte desde esa misma carpeta; no se ha tocado.")
        return a, otros

    def simular_quitar(self, trabajos: list[tuple[str | None, str]], conocidos: dict | None = None) -> list[dict]:
        """Qué haría con cada una, sin tocar nada: [{nombre, texto, problema}]."""
        conocidos, salida = self.archivos if conocidos is None else conocidos, []
        fin = f"Va a la papelera {self.motor.papelera.dias} días" if self.motor.papelera.dias else "Se borra en el momento"
        for conservar, sobra in trabajos:
            linea = {"nombre": os.path.basename(sobra), "texto": "", "problema": ""}
            try:
                a, otros = self._plan_quitar(conservar, sobra, conocidos)
                st, enlaces = os.stat(sobra), [e for r in (sobra, *otros) for e in self.motor.repetidos._enlaces_a(r)]
                self._a_descargas(st, enlaces)
                gb = f"{a['tamano'] / 1024 ** 3:.1f} GB".replace(".", ",")
                linea["texto"] = f"{gb} · pasa a Descargas y el torrent sigue compartiendo; aún no libera espacio" if enlaces else \
                    f"{gb} · sigue en Descargas para el torrent; aún no libera espacio" if st.st_nlink > 1 + len(otros) else f"{gb} · {fin.lower()}"
                if conservar:
                    linea["texto"] += f" · se queda {os.sep.join(conservar.split(os.sep)[2:])}"
            except (OSError, ErrorFuente, operaciones.ErrorOperacion) as e:
                linea["problema"] = str(e.strerror if isinstance(e, OSError) else e)
            salida.append(linea)
        return salida

    def _quitar_una(self, conservar: str | None, sobra: str, conocidos: dict | None = None, motivo: str = "Versiones") -> int:
        """Devuelve lo que libera ya: 0 si va a la papelera y -1 si un torrent la sigue usando desde Descargas.

        `conservar`: la que queda en su lugar, si la hay. `conocidos`: {ruta: {tamano}} si no son películas."""
        conocidos = self.archivos if conocidos is None else conocidos
        a, otros = self._plan_quitar(conservar, sobra, conocidos)
        with self.motor._lock:
            en_uso, libre = os.stat(sobra).st_nlink > 1 + len(otros), 0
            st, enlaces = os.stat(sobra), [e for r in (sobra, *otros) for e in self.motor.repetidos._enlaces_a(r)]
            if st.st_size != a["tamano"]:
                raise operaciones.ErrorOperacion("ha cambiado; no se ha tocado.")
            self._a_descargas(st, enlaces)
            if enlaces:
                # El torrent llega a ella por un acceso directo: pasa a ocupar su sitio en Descargas.
                os.replace(sobra, enlaces[0])
                for e in enlaces[1:]:
                    operaciones.sustituir_por_enlace(e, enlaces[0], duro=False)
            elif en_uso:
                os.remove(sobra)                     # en Descargas sigue el mismo archivo, con su otro nombre
            else:
                libre = self.motor.papelera.tirar(sobra, motivo)
            for r in otros:
                os.remove(r)
                conocidos.pop(r, None)
                if conservar:
                    self.motor.historial.cambiar_destino(r, conservar)
            carpeta = os.path.dirname(sobra)
            if (not conservar or carpeta != os.path.dirname(conservar)) and not any(os.path.splitext(n)[1].lower() in EXT_VIDEO for n in os.listdir(carpeta)) \
                    and analizar(os.path.basename(carpeta)).anio:
                for s in operaciones.acompanantes(sobra):
                    if not self.motor.repetidos._enlaces_a(s):
                        self.motor.papelera.tirar(s, motivo)
                operaciones.borrar_vacias(carpeta, os.path.dirname(carpeta))
            if conservar:
                self.motor.historial.cambiar_destino(sobra, conservar)
        conocidos.pop(sobra, None)
        return -1 if enlaces or en_uso else libre

    # ---- tracker ---------------------------------------------------------
    def cotejar(self) -> None:
        """Busca en el tracker el .torrent de lo que no se comparte y mejores versiones de lo que está en baja calidad."""
        if not self.motor.tracker().configurado:
            raise operaciones.ErrorOperacion("Conecta tu tracker en Ajustes.")
        if not self.archivos:
            raise operaciones.ErrorOperacion("Analiza primero tus películas.")
        self.motor.repetidos.lanzar("cotejando", self._cotejar)

    def _cotejar(self) -> None:
        rep, tracker, tamanos = self.motor.repetidos, self.motor.tracker(), self._con_torrent() or set()
        rep.resultado, self.error, errores, hallados, fallos = None, "", [], 0, 0
        ahora = time.time()
        lista = [(r, a) for r, a in self.archivos.items() if os.path.isfile(r) and ahora - (a.get("cotejado") or 0) > VALE_COTEJO
                 and (a["tamano"] not in tamanos or self._poca_calidad(a))]
        for i, (ruta, a) in enumerate(lista, 1):
            if rep.parado:
                errores.append("Parado. Al volver a buscar sigue por donde iba.")
                break
            rep.progreso = f"{i} de {len(lista)} · {os.path.basename(ruta)}"
            try:
                todos = tracker.buscar(tmdbId=a["id"]) if a["id"] else tracker.buscar(name=a["titulo"])
                todos = [t for t in todos if not a["id"] or not t["tmdb"] or t["tmdb"] == a["id"]]
            except ErrorFuente as e:
                fallos += 1
                if fallos >= 3 or e.codigo in (401, 403):
                    errores.append(str(e))
                    break
                continue
            corto = lambda t: t and {k: t[k] for k in ("id", "nombre", "tamano", "resolucion", "semillas", "url")}  # noqa: E731
            a["cotejado"], a["tracker"] = ahora, corto(tracker.con_tamano(todos, a["tamano"])) if a["tamano"] not in tamanos else None
            a["mejor"] = corto(self._mejor(a, todos)) if self._poca_calidad(a) else None
            hallados += bool(a["tracker"])
            if i % FRECUENTE == 0:
                self._guardar()
        self._guardar()
        rep.resultado = {"hechas": hallados, "liberado": 0, "errores": errores, "texto": f"{hallados} hallada{'' if hallados == 1 else 's'} en el tracker"}

    def _mejor(self, a: dict, todos: list[dict]) -> dict | None:
        """La mejor en castellano, con semillas y más resolución (o con el idioma que falta)."""
        m, espanol = a["media"], str(self.motor.config.get("idioma") or "es").startswith("es")
        suya = CALIDADES.index(m["resolucion"]) if m.get("resolucion") in CALIDADES else -1
        sin_idioma = bool(m.get("idiomas_audio")) and espanol and "ES" not in m["idiomas_audio"]
        nivel = lambda t: CALIDADES.index(t["resolucion"]) if t["resolucion"] in CALIDADES else -1  # noqa: E731
        buenas = [t for t in todos if t["semillas"] and (t["castellano"] or not espanol) and (nivel(t) > suya or sin_idioma and nivel(t) >= suya)]
        return max(buenas, key=lambda t: (min(nivel(t), 3), -t["tamano"]), default=None)

    def compartir(self, rutas: list[str], forma: str) -> int:
        """Descarga el .torrent de cada una, comprueba su contenido, la vincula y la añade a Download Station."""
        from .torrents import FORMAS
        lista = [r for r in rutas if (self.archivos.get(r) or {}).get("tracker")]
        if not lista or forma not in FORMAS:
            raise operaciones.ErrorOperacion("No has elegido nada.")
        self.motor.repetidos.lanzar("compartiendo", lambda: self._compartir(lista, forma))
        return len(lista)

    def _compartir(self, lista: list[str], forma: str) -> None:
        rep, hechas, errores = self.motor.repetidos, 0, []
        rep.resultado = None
        carpetas = [c for c in self.motor.torrents._carpetas() if os.path.isdir(c)]
        for i, ruta in enumerate(lista, 1):
            nombre = os.path.basename(ruta)
            rep.progreso = f"{i} de {len(lista)} · {nombre}"
            self._hueco_en_ds()
            if rep.parado:
                errores.append("Parado. Lo que quedaba no se ha tocado.")
                break
            try:
                self._conocida(ruta)
                carpeta = next((c for c in carpetas if os.stat(c).st_dev == os.stat(ruta).st_dev), carpetas[0] if carpetas else "")
                r = self.motor.torrents.resembrar(self.motor.tracker().bajar(self.archivos[ruta]["tracker"]["id"]), carpeta, True, ruta, forma, esperar=True)
                if not r.get("anadido"):
                    raise operaciones.ErrorOperacion(r.get("aviso") or "Download Station no lo ha aceptado.")
                hechas += 1
                self.archivos[ruta]["tracker"] = None
            except Exception as e:  # noqa: BLE001 - uno que falle no para a los demás
                errores.append(f"{nombre}: {e}")
        self._guardar()
        rep.resultado = {"hechas": hechas, "liberado": 0, "errores": errores[:20], "texto": f"{hechas} añadida{'' if hechas == 1 else 's'} a Download Station"}

    def _hueco_en_ds(self) -> None:
        """Cada uno se verifica entero: no se añaden más de tres a la vez para no ahogar el NAS."""
        rep, ds, fin = self.motor.repetidos, self.motor.gestor(), time.monotonic() + 6 * 3600
        while not rep.parado and time.monotonic() < fin:
            try:
                if sum(t.estado == "hash_checking" for t in ds.torrents(fresco=True)) < 3:
                    return
            except ErrorFuente:
                pass
            time.sleep(PAUSA_DS)

    def bajar_mejor(self, ruta: str) -> str:
        """Descarga la versión mejor que se encontró. La actual no se toca."""
        mejor = (self.archivos.get(ruta) or {}).get("mejor")
        carpetas = [c for c in self.motor.torrents._carpetas() if os.path.isdir(c)]
        if not mejor or not carpetas:
            raise operaciones.ErrorOperacion("La lista ha cambiado. Vuelve a buscar.")
        carpeta = max(carpetas, key=lambda c: shutil.disk_usage(c).free)
        self.motor.mover._cabe(carpeta, mejor["tamano"])
        destino = self.motor.torrents._destino_ds(carpeta)
        if not destino:
            raise operaciones.ErrorOperacion("No se puede saber cómo se llama Descargas en Download Station.")
        self.motor.gestor().anadir(self.motor.tracker().bajar(mejor["id"]), destino)
        self.archivos[ruta]["mejor"] = None
        self._guardar()
        return mejor["nombre"]

    def rastrear(self, rutas: list[str]) -> int:
        """Para los nombres dudosos: si el tracker tiene un archivo de esos bytes exactos, dice qué película es."""
        if not self.motor.tracker().configurado:
            raise operaciones.ErrorOperacion("Conecta tu tracker en Ajustes.")
        lista = [r for r in rutas if r in self.archivos]
        if not lista:
            raise operaciones.ErrorOperacion("La lista ha cambiado. Vuelve a analizar.")
        self.motor.repetidos.lanzar("rastreando", lambda: self._rastrear(lista))
        return len(lista)

    def _rastrear(self, lista: list[str]) -> None:
        rep, tracker, tmdb, hallados, errores = self.motor.repetidos, self.motor.tracker(), self.motor.tmdb(), 0, []
        rep.resultado = None
        for i, ruta in enumerate(lista, 1):
            if rep.parado:
                break
            rep.progreso, a = f"{i} de {len(lista)} · {os.path.basename(ruta)}", self.archivos[ruta]
            etiqueta = str((mediainfo.leer(ruta).get("etiquetas") or {}).get("titulo") or "")
            intentos = [{"file_name": os.path.splitext(a["descarga"])[0]} if a["descarga"] else None, {"tmdbId": a["propuesta"]["id"]} if a["propuesta"] else None,
                        {"tmdbId": a["id"]} if a["id"] else None, {"name": analizar(etiqueta).titulo} if etiqueta else None, {"name": a["titulo"]}]
            try:
                t = next((x for f in intentos if f and all(f.values()) and (x := tracker.con_tamano(tracker.buscar(**f), a["tamano"]))), None)
                if not t or not t["tmdb"]:
                    continue
                hallados += 1
                if t["tmdb"] == a["id"]:
                    a.update(motivo="", propuesta=None)          # el tracker confirma el nombre que tiene
                else:
                    d = tmdb.detalle("pelicula", t["tmdb"])
                    a.update(propuesta={k: d[k] for k in ("id", "titulo", "anio", "poster", "minutos")}, confirmado=True,
                             motivo=f"En el tracker, este archivo exacto es «{d['titulo']} ({d['anio']})».")
            except ErrorFuente as e:
                errores.append(str(e))
                if len(errores) >= 3 or e.codigo in (401, 403):
                    break
        self._guardar()
        rep.resultado = {"hechas": hallados, "liberado": 0, "errores": list(dict.fromkeys(errores)), "texto": f"{hallados} de {len(lista)} reconocidas por el tracker"}

    # ---- reglas ----------------------------------------------------------
    def _regla_versiones(self) -> int:
        """Quita la versión peor según tu criterio. Lo dudoso no se toca, y lo que usa un torrent vuelve a Descargas y se sigue compartiendo."""
        if not self.motor.config.get("regla_versiones"):
            return 0
        pedidos = [{"id": v["id"], "acciones": v["criterio"]["acciones"]} for v in self.estado()["versiones"]
                   if not v["criterio"]["duda"] and "quitar" in v["criterio"]["acciones"].values()]
        if pedidos:
            log.info("Versiones peores que se quitan: %s", self.quitar(pedidos))
        return len(pedidos)

    def reglas(self, ahora: float) -> None:
        """De madrugada: analizar lo nuevo y llevar las 4K a su carpeta, sin salir de su disco."""
        config, rep = self.motor.config, self.motor.repetidos
        hoy = time.strftime("%Y-%m-%d", time.localtime(ahora))
        if rep.fase or not (config.get("regla_4k") or config.get("regla_analizar") or config.get("regla_versiones")):
            return
        if self._regla == ("analizada", hoy):
            self._regla = ("hecha", hoy)
            if config.get("regla_4k"):
                pedidos = [{"ruta": c["ruta"], "carpeta": c["destino"]} for c in self.estado()["cuatrok"]
                           if c["es4k"] and c["destino"] and os.stat(c["destino"]).st_dev == os.stat(c["ruta"]).st_dev]
                if pedidos:
                    self.motor.mover.lanzar(pedidos)
                    return
            self._regla_versiones()
        elif self._regla[1] != hoy and time.localtime(ahora).tm_hour == HORA_REGLAS and self.motor.tmdb().configurado:
            self._regla = ("analizada", hoy)
            self.analizar()
