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

from . import formatos, mediainfo, nombres, operaciones
from .analizador import EXT_VIDEO, analizar
from .comparar import Coincidencia, normalizar, parecido
from .red import ErrorFuente
from .repetidos import _peor_nombre

log = logging.getLogger("peliculas")
MINIMO = 50 * 1024 * 1024
CALIDADES = ("480p", "576p", "720p", "1080p", "2160p")
FORMATO = 2                          # cambia cuando cambian las reglas de identificación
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


class Peliculas:
    def __init__(self, motor):
        self.motor = motor
        self.ruta = os.path.join(motor.config.carpeta, "peliculas.json")
        self.error = ""
        try:
            with open(self.ruta, encoding="utf-8") as f:
                datos = json.load(f)
            self.archivos, self.ignorar, self.hecho = dict(datos["archivos"]), set(datos["ignorar"]), bool(datos["hecho"])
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
                        a = analizar(nombre, os.path.basename(raiz))
                        if a.tipo == "pelicula" and a.titulo and a.anio:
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
        datos = {"media": {c: media.get(c) for c in ("resolucion", "codec_video", "hdr", "codec_audio", "canales", "atmos", "idiomas_audio")},
                 "minutos": real and round(real), "descarga": os.path.basename(descarga), "titulo": info.titulo, "anio": info.anio,
                 "id": None, "oficial": None, "propuesta": None, "motivo": ""}
        etiqueta = str((media.get("etiquetas") or {}).get("titulo") or "")[:300]
        c = tmdb.identificar(info)
        if not c or c.confianza < int(self.motor.config.get("confianza_minima", 75)):
            return datos
        d = tmdb.detalle("pelicula", c.id)
        datos.update(id=c.id, titulo=d["titulo"], anio=d["anio"], oficial=d["minutos"])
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

    def estado(self) -> dict:
        usos, grupos, dudosas = self._en_descargas(), {}, []
        for ruta, a in self.archivos.items():
            try:
                st = os.stat(ruta)
            except OSError:
                continue
            dudosa = bool(a["motivo"]) and self._clave_nombre(a) not in self.ignorar
            if dudosa:
                dudosas.append({"ruta": ruta, "clave": self._clave_nombre(a), **{c: a[c] for c in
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
        dudosas.sort(key=lambda x: (not x["propuesta"], x["titulo"]))
        versiones.sort(key=lambda v: -sum(c["tamano"] for c in v["copias"][1:]))
        return {"hecho": self.hecho, "total": len(self.archivos), "nombres": dudosas, "versiones": versiones, "error": self.error}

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

    def dejar(self, clave: str) -> None:
        if not clave.startswith(("n:", "v:")) or len(clave) > 300:
            raise operaciones.ErrorOperacion("Petición no válida.")
        self.ignorar.add(clave)
        self._guardar()

    # ---- renombrar -------------------------------------------------------
    def _conocida(self, ruta: str) -> dict:
        from .motor import dentro_de_raices
        a = self.archivos.get(ruta)
        if not a or os.path.islink(ruta) or not os.path.isfile(ruta) or not dentro_de_raices(os.path.realpath(ruta)):
            raise operaciones.ErrorOperacion("La lista ha cambiado. Vuelve a analizar.")
        return a

    def _destino(self, ruta: str, d: dict) -> tuple[str, str]:
        """(carpeta de películas donde está, ruta con el nombre bueno)."""
        carpeta, nombre = os.path.split(ruta)
        info, suya = analizar(nombre), analizar(os.path.basename(carpeta))
        base = os.path.dirname(carpeta) if suya.anio and normalizar(suya.titulo) == normalizar(info.titulo) else carpeta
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
        try:
            if os.path.lexists(nueva):
                raise operaciones.ErrorOperacion(f"Ya existe «{os.path.basename(nueva)}».")
            subtitulos = [(s, operaciones.destino_acompanante(s, ruta, nueva)) for s in operaciones.acompanantes(ruta)]
            enlaces = {r: self.motor.repetidos._enlaces_a(r) for r in (ruta, *(s for s, _ in subtitulos))}
            os.makedirs(os.path.dirname(nueva), exist_ok=True)
            self._cambiar(ruta, nueva, enlaces[ruta])
            for s, t in subtitulos:
                if not os.path.lexists(t):
                    self._cambiar(s, t, enlaces[s])
            operaciones.borrar_vacias(os.path.dirname(ruta), base)
        except OSError as e:
            raise operaciones.ErrorOperacion(f"No se pudo renombrar: {e.strerror}.") from e
        finally:
            self.motor._lock.release()
        log.info("Renombrada: %s → %s", ruta, nueva)
        real = a["minutos"]
        self.archivos.pop(ruta)
        self.archivos[nueva] = {**a, "id": d["id"], "titulo": d["titulo"], "anio": d["anio"], "oficial": d["minutos"],
                                "propuesta": None, "motivo": ""}
        if encaja(real, d["minutos"]) is False:
            self.archivos[nueva]["motivo"] = f"Dura {real} min y la película, {d['minutos']}."
        self._guardar()
        self._avisar_plex([ruta, nueva])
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
    def quitar(self, pedidos: list[dict]) -> int:
        """`pedidos`: [{id, conservar}]. De cada película se queda solo la elegida."""
        por_id, trabajos = {v["id"]: v for v in self.estado()["versiones"]}, []
        for p in pedidos:
            rutas = [c["ruta"] for c in por_id.get(str(p.get("id")), {}).get("copias", [])]
            if p.get("conservar") not in rutas:
                raise operaciones.ErrorOperacion("La lista ha cambiado. Vuelve a analizar.")
            trabajos += [(p["conservar"], r) for r in rutas if r != p["conservar"]]
        if not trabajos:
            raise operaciones.ErrorOperacion("No has elegido nada.")
        self.motor.repetidos.lanzar("quitando", lambda: self._quitar(trabajos))
        return len(trabajos)

    def _quitar(self, trabajos: list[tuple[str, str]]) -> None:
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
            hechas, liberado, notas = hechas + 1, liberado + libre, notas + (not libre)
            log.info("Versión quitada: %s (queda %s)", sobra, conservar)
        if notas:
            errores.append(f"{notas} siguen en Descargas porque las usa un torrent: el espacio se libera cuando quites el torrent y limpies.")
        rep.resultado = {"hechas": hechas, "liberado": liberado, "errores": errores[:20]}
        self._guardar()
        if hechas and self.motor.config.get("aviso_torrents", True):
            self.motor.novedades.enviar(html.escape(f"🧹 {hechas} versiones quitadas · {liberado / 1e9:.0f} GB libres"))

    def _quitar_una(self, conservar: str, sobra: str) -> int:
        """Devuelve lo que libera: nada si un torrent la sigue usando desde Descargas."""
        a = self._conocida(sobra)
        self._conocida(conservar)
        if os.path.samefile(conservar, sobra):
            raise operaciones.ErrorOperacion("es el mismo archivo con dos nombres; no ocupa más.")
        otros = [r for r in self.archivos if r != sobra and os.path.isfile(r) and os.path.samefile(r, sobra)]    # más nombres suyos
        suyas = {os.path.abspath(r) for r in (sobra, *otros)}
        ds = self.motor.download_station()
        if ds.configurado and any(os.path.abspath(r) in suyas for t in ds.torrents() for r, _ in self.motor.torrents.rutas(t)):
            raise operaciones.ErrorOperacion("un torrent la comparte desde esa misma carpeta; no se ha tocado.")
        with self.motor._lock:
            st, enlaces = os.stat(sobra), [e for r in (sobra, *otros) for e in self.motor.repetidos._enlaces_a(r)]
            if st.st_size != a["tamano"]:
                raise operaciones.ErrorOperacion("ha cambiado; no se ha tocado.")
            if enlaces:
                # El torrent llega a ella por un acceso directo: pasa a ocupar su sitio en Descargas.
                if any(os.stat(os.path.dirname(e)).st_dev != st.st_dev for e in enlaces):
                    raise operaciones.ErrorOperacion("la usa un torrent y está en otro disco que Descargas; no se ha tocado.")
                os.replace(sobra, enlaces[0])
                for e in enlaces[1:]:
                    operaciones.sustituir_por_enlace(e, enlaces[0], duro=False)
            else:
                os.remove(sobra)
            for r in otros:
                os.remove(r)
                self.archivos.pop(r, None)
                self.motor.historial.cambiar_destino(r, conservar)
            carpeta = os.path.dirname(sobra)
            if carpeta != os.path.dirname(conservar) and not any(os.path.splitext(n)[1].lower() in EXT_VIDEO for n in os.listdir(carpeta)) \
                    and analizar(os.path.basename(carpeta)).anio:
                for s in operaciones.acompanantes(sobra):
                    if not self.motor.repetidos._enlaces_a(s):
                        os.remove(s)
                operaciones.borrar_vacias(carpeta, os.path.dirname(carpeta))
            self.motor.historial.cambiar_destino(sobra, conservar)
        self.archivos.pop(sobra, None)
        return 0 if enlaces or st.st_nlink > 1 + len(otros) else st.st_size
