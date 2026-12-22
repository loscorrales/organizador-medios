"""Escanea las carpetas, propone el destino de cada archivo y lo aplica."""
from __future__ import annotations

import functools
import glob
import hashlib
import logging
import os
import re
import threading
import time
from dataclasses import replace

from . import audiolibros, comics, libros, enlaces, formatos, mediainfo, musica, nombres, operaciones, subtitulos
from .analizador import EXT_AUDIO, EXT_INCOMPLETOS, EXT_ISO, EXT_VIDEO, Analisis, analizar, es_extra
from .comparar import Coincidencia
from .configuracion import DESTINOS, Configuracion
from .botones import Botones
from .coleccion import Coleccion
from .compartiendo import NOMBRE as COMPARTIENDO, Compartiendo
from .aprendido import Aprendido
from .arreglar import Arreglar
from .casa import Casa
from .deseos import Deseos
from .enbloque import EnBloque
from .ocultas import Ocultas
from .ritmo import Ritmo
from .copias import Copias
from .descargas import DownloadStation, Indice
from .espacio import Espacio
from .fuentes import OMDb, AniDB, Fuente, TVDB, TVmaze, titulo_util
from .gestores import GESTORES, Gestor, deducir_rutas
from .historial import Historial
from .mover import Mover
from .novedades import Novedades
from .papelera import Papelera
from .plex import Plex
from .puente import Puente
from .salud import Salud
from .cruzado import Cruzado
from .reglas import Reglas
from .lectores import Lectores
from .estadisticas import Estadisticas
from .limpieza import Limpieza
from .red import ErrorFuente
from .peliculas import Peliculas
from .repetidos import Repetidos
from .respaldo import Respaldo
from .revincular import Revincular
from .resumen import ResumenSemanal
from .series import Series
from .tmdb import TMDB
from .torrents import Vigilante
from .actualizar import Actualizador
from .reetiquetar import Reetiquetar
from .mudanza import Mudanza
from .informe import Informe
from .version import Version
from .tracker import Tracker, Trackers

log = logging.getLogger("motor")


SISTEMA = ("/proc", "/sys", "/dev", "/etc", "/tmp", "/run", "/var", "/usr", "/opt", "/root", "/boot", "/lib")


@functools.lru_cache(maxsize=4)
def carpetas_montadas(tabla: str = "/proc/self/mountinfo") -> tuple[str, ...]:
    """Las que has montado en el contenedor, se llamen como se llamen, menos las del sistema y la de ajustes."""
    fuera, salida = (*SISTEMA, os.environ.get("CONFIG_DIR", "/config").rstrip("/")), set()
    try:
        with open(tabla, encoding="utf-8") as f:
            for campos in (linea.split() for linea in f):
                ruta = campos[4].encode().decode("unicode_escape").encode("latin-1").decode("utf-8", "replace") if len(campos) > 4 else "/"
                if ruta != "/" and not any(ruta == x or ruta.startswith(x + "/") for x in fuera) and os.path.isdir(ruta):
                    salida.add(ruta)
    except (OSError, ValueError):
        pass
    return tuple(sorted(r for r in salida if not any(r.startswith(o + "/") for o in salida)))


def raices_permitidas() -> list[str]:
    """Carpetas que la aplicación puede tocar."""
    valor = os.environ.get("RAICES", "").strip()
    if valor:
        raices = [r.strip() for r in valor.split(",") if r.strip()]
    else:
        raices = sorted(d for d in glob.glob("/volume*") if os.path.isdir(d)) \
            or (list(carpetas_montadas()) if os.path.exists("/.dockerenv") or os.path.exists("/run/.containerenv") else []) or ["/medios"]
    return [os.path.abspath(r) for r in raices]


def dentro(ruta: str, carpeta: str) -> bool:
    if not ruta or not carpeta:
        return False
    ruta, carpeta = os.path.abspath(ruta), os.path.abspath(carpeta)
    return ruta == carpeta or ruta.startswith(carpeta.rstrip(os.sep) + os.sep)


def dentro_de_raices(ruta: str) -> bool:
    return any(dentro(ruta, r) for r in raices_permitidas())


class ErrorTarea(Exception):
    pass


# Lo que se lee o se escucha: su carpeta en la tarea.
PAPEL = {"libro": "destino_libros", "audiolibro": "destino_audiolibros", "comic": "destino_comics"}


class Motor:
    def __init__(self, config: Configuracion, historial: Historial):
        self.config = config
        self.historial = historial
        self._lock = threading.Lock()
        self.movido = 0.0             # cuándo se movió algo por última vez, para comprobar que sigue compartiéndose
        self.en_curso: dict | None = None
        self._revisar_avisados: set[str] = set()
        self._servicios: dict[str, tuple[tuple, object]] = {}
        self.parando = threading.Event()
        self.torrents = Vigilante(self)
        self.repetidos = Repetidos(self)
        self.limpieza = Limpieza(self)
        self.novedades = Novedades(self)
        self.peliculas = Peliculas(self)
        self.espacio = Espacio(self)
        self.copias = Copias(self)
        self.papelera = Papelera(self)
        self.mover = Mover(self)
        self.compartiendo = Compartiendo(self)
        self.ocultas = Ocultas(self)
        self.reloj = time.time
        self.aprendido, self.enbloque, self.arreglar = Aprendido(self), EnBloque(self), Arreglar(self)
        self.casa, self.deseos, self.ritmo = Casa(self), Deseos(self), Ritmo(self)
        self.coleccion = Coleccion(self)
        self.series = Series(self)
        self.resumen = ResumenSemanal(self)
        self.botones = Botones(self)
        self.respaldo = Respaldo(self)
        self.revincular = Revincular(self)
        self.version = Version(config)
        self.actualizador = Actualizador(self)
        self.reetiquetar = Reetiquetar(self)
        self.mudanza = Mudanza(self)
        self.informe = Informe(self)
        self._audiolibros: dict[tuple[str, str], libros.Libro] = {}
        self.puente = Puente(self)
        self.salud = Salud(self)
        self.cruzado = Cruzado(self)
        self.reglas = Reglas(self)
        self.lectores = Lectores(self)
        self.estadisticas = Estadisticas(self)
        self._discos: tuple[float, list, list, dict] = (-1e9, [], [], {})

    # ---- fuentes ---------------------------------------------------------
    def _servicio(self, clase, *claves: str, **extra):
        """Conserva cada servicio (con su caché) mientras no cambien sus ajustes."""
        valores = tuple(self.config.get(c, "") for c in claves)
        guardado = self._servicios.get(clase.__name__)
        if not guardado or guardado[0] != valores:
            guardado = (valores, clase(*valores, **extra))
            self._servicios[clase.__name__] = guardado
        return guardado[1]

    def tmdb(self) -> TMDB:
        return self._servicio(TMDB, "tmdb_clave", "idioma")

    def fuente(self, nombre: str) -> Fuente:
        if nombre == "tvdb":
            return self._servicio(TVDB, "tvdb_clave", "tvdb_pin", "idioma", "orden_tvdb")
        if nombre == "tvmaze":
            return self._servicio(TVmaze, "idioma")
        if nombre == "omdb":
            return self._servicio(OMDb, "omdb_clave", "idioma")
        if nombre == "anidb":
            return self._servicio(AniDB, "anidb_cliente", "anidb_version", "idioma",
                                  carpeta=os.path.join(self.config.carpeta, "anidb"))
        return self.tmdb()

    def acoustid(self) -> musica.AcoustID:
        return self._servicio(musica.AcoustID, "acoustid_clave", "acoustid_usuario")

    def musicbrainz(self) -> musica.MusicBrainz:
        return self._servicio(musica.MusicBrainz)

    def opensubtitles(self) -> subtitulos.OpenSubtitles:
        return self._servicio(subtitulos.OpenSubtitles, "opensubtitles_clave", "opensubtitles_usuario",
                              "opensubtitles_contrasena")

    def plex(self) -> Plex:
        return self._servicio(Plex, "plex_url", "plex_token", "plex_cliente")

    @property
    def cual_gestor(self) -> str:
        """El elegido en Ajustes; vacío si ninguno."""
        return self.config.get("gestor") or ("ds" if self.config.get("ds_url") else "")

    def gestor(self) -> DownloadStation | Gestor:
        """El programa que descarga los torrents: Download Station u otro, con el mismo trato."""
        cual = self.cual_gestor
        if cual in GESTORES and cual != "ds":
            g = self._servicio(GESTORES[cual][0], "gestor_url", "gestor_usuario", "gestor_contrasena", "gestor_rutas", "gestor_sin_verificar")
            operaciones.vigilante_de_enlaces = g.seguiria
            return g
        operaciones.vigilante_de_enlaces = None
        if cual != "ds":
            return DownloadStation("", "", "")
        return self._servicio(DownloadStation, "ds_url", "ds_usuario", "ds_contrasena", "ds_dispositivo", "ds_sin_verificar")

    @property
    def nombre_gestor(self) -> str:
        cual = self.cual_gestor
        return GESTORES[cual][0].servicio if cual in GESTORES else "tu gestor de torrents"

    def aprender_rutas(self) -> None:
        """Si al conectarlo estaba vacío, sus carpetas se averiguan en cuanto tiene torrents."""
        g, cual = self.gestor(), self.cual_gestor
        if not g.absoluto or not g.configurado or self.config.get("gestor_rutas"):
            return
        raices = raices_permitidas()
        if any(t.bajado_entero and not self.torrents.carpeta_local(t.carpeta, raices) for t in g.torrents()):
            otro = GESTORES[cual][0](*(self.config.get(c) for c in ("gestor_url", "gestor_usuario", "gestor_contrasena")), [], self.config.get("gestor_sin_verificar"))
            pares, _ = deducir_rutas(otro, list(dict.fromkeys([*self.torrents._carpetas(), *raices])))
            if pares:
                log.info("Carpetas de %s: %s", g.servicio, ", ".join(" = ".join(p) for p in pares))
                self.config.actualizar({"gestor_rutas": pares})

    def cambiar_gestor(self, ajustes: dict) -> None:
        """Guarda otro gestor y olvida lo que se sabía del anterior."""
        if self.espacio.pausadas:
            try:
                self.gestor().reanudar(self.espacio.pausadas)      # no se deja nada a medias en el que se abandona
            except ErrorFuente as e:
                log.warning("%s", e)
        self.config.actualizar(ajustes)
        self.espacio.pausadas, self.espacio.respetar = [], []
        self.espacio._guardar()
        self.torrents = Vigilante(self)

    def tracker(self) -> Trackers:
        lista = self.config.get("trackers", []) if self.config.modulos()["trackers"] else []
        guardado = self._servicios.get("trackers")
        if not guardado or guardado[0] != lista:
            guardado = (lista, Trackers([(t["id"], t["nombre"], Tracker(t["url"], t["token"])) for t in lista]))
            self._servicios["trackers"] = guardado
        return guardado[1]

    def indice_torrents(self) -> tuple[Indice | None, str]:
        """(qué torrent usa cada archivo, error si Download Station no contesta)."""
        ds = self.gestor()
        if not ds.configurado:
            return None, ""
        try:
            return Indice(ds.torrents()), ""
        except ErrorFuente as e:
            log.warning("%s", e)
            return None, str(e)

    def fuentes_para(self, info: Analisis) -> list[Fuente]:
        """La fuente elegida y, si se ha pedido, las demás configuradas como respaldo."""
        ajuste = "fuente_anime" if info.anime else "fuente_series" if info.tipo == "serie" else "fuente_peliculas"
        elegidas = [self.config.get(ajuste, "tmdb")]
        if self.config.get("probar_otras_fuentes"):
            elegidas += [n for n in ("tmdb", "tvdb", *(("anidb",) if info.anime else ()), "tvmaze", "omdb")
                         if n not in elegidas]
        fuentes = [self.fuente(n) for n in elegidas]
        fuentes = [f for f in fuentes if info.tipo in f.tipos]
        return fuentes[:1] + [f for f in fuentes[1:] if f.configurado]

    def media(self, ruta: str) -> dict:
        return mediainfo.leer(ruta) if self.config.get("leer_mediainfo", True) else {}

    # ---- pausar todo -----------------------------------------------------
    @property
    def pausado_hasta(self) -> float:
        """Hasta cuándo no se hace nada automático; 0 si no está en pausa. Los torrents siguen compartiendo."""
        hasta = float(self.config.get("pausa_hasta") or 0)
        return hasta if hasta > time.time() else 0.0

    # ---- utilidades ------------------------------------------------------

    def validar_tarea(self, tarea: dict) -> None:
        if not tarea.get("origen"):
            raise ErrorTarea("Falta la carpeta de origen (dónde están las descargas).")
        for campo, texto in {"origen": "de origen", **DESTINOS}.items():
            ruta = tarea.get(campo)
            if ruta and not dentro_de_raices(ruta):
                raise ErrorTarea(f"La carpeta {texto} está fuera de las carpetas permitidas "
                                 f"({', '.join(raices_permitidas())}).")
        if not any(tarea.get(c) for c in DESTINOS):
            raise ErrorTarea("Indica al menos una carpeta de destino.")
        for campo in DESTINOS:
            if tarea.get(campo) and (dentro(tarea[campo], tarea["origen"]) or dentro(tarea["origen"], tarea[campo])):
                raise ErrorTarea("El origen y el destino no pueden estar uno dentro del otro.")

    @staticmethod
    def _base_destino(tarea: dict, info: Analisis) -> str:
        if info.tipo == "musica":
            return tarea.get("destino_musica") or ""
        if info.tipo in PAPEL:
            return tarea.get(PAPEL[info.tipo]) or ""
        if info.tipo == "serie":
            return (info.anime and tarea.get("destino_anime")) or tarea.get("destino_series") or ""
        if info.es_4k and tarea.get("destino_peliculas_4k"):
            return tarea["destino_peliculas_4k"]
        return tarea.get("destino_peliculas") or ""

    def _elige_disco(self, tarea: dict) -> bool:
        return bool(tarea.get("elegir_disco") and self.config.modulos()["discos"])

    def _mejor_disco(self, tarea: dict, base: str, ruta_en, tamano: int) -> str:
        """Entre las carpetas de películas que ya usas, la del disco con más sitio. Si ya está en alguna, esa."""
        cuando, carpetas, discos, reservado = self._discos
        if time.monotonic() - cuando > 60:
            carpetas, discos, reservado = self.mover.carpetas(), self.espacio.discos(), {}
            self._discos = (time.monotonic(), carpetas, discos, reservado)
        es4k = base == tarea.get("destino_peliculas_4k") or self.mover.parece_4k(base)
        opciones = [base, *(c["ruta"] for c in carpetas if c["cuatrok"] == es4k and c["ruta"] != base)]
        ya = next((b for b in opciones if os.path.lexists(ruta_en(b))), None)
        if ya:
            return ya
        clave = ruta_en(base)
        if clave in reservado:                            # ya se decidió hace un momento, al enseñar qué haría
            return reservado[clave][0]
        if tarea.get("modo") == "enlace_duro":           # no se puede enlazar entre discos: solo el suyo
            opciones = [b for b in opciones if b == base or operaciones.admite_enlace(tarea["origen"], b)]
        con_disco = [(b, d) for b in opciones if (d := self.espacio.de(b, discos))]
        if not con_disco:
            return base
        sitio = lambda d: d["libre"] - d["bajando"] - sum(t for _, n, t in reservado.values() if n == d["nombre"])  # noqa: E731
        mejor, d = max(con_disco, key=lambda x: sitio(x[1]))       # a igualdad, la de la tarea: va la primera
        reservado[clave] = (mejor, d["nombre"], tamano)
        return mejor

    def _bases(self, tarea: dict) -> list[str]:
        """Carpetas en las que esta tarea puede dejar archivos."""
        bases = [tarea[c] for c in DESTINOS if tarea.get(c)]
        return bases + ([c["ruta"] for c in self.mover.carpetas()] if self._elige_disco(tarea) else [])

    # ---- escaneo ---------------------------------------------------------
    def archivos_candidatos(self, tarea: dict) -> tuple[list[tuple[str, int]], list[dict]]:
        """Devuelve (archivos listos, archivos que aún se están descargando)."""
        origen = tarea["origen"]
        if not os.path.isdir(origen):
            raise ErrorTarea(f"La carpeta de origen no existe: {origen}")
        minimo = int(tarea.get("tamano_minimo_mb") or 0) * 1024 * 1024
        espera = int(tarea.get("espera_minutos") or 0) * 60
        ahora = time.time()
        listos, esperando = [], []
        ignorados = set(self.config.get("descargas_ignoradas") or [])
        torrents, _ = self.indice_torrents()
        for raiz, dirs, archivos in os.walk(origen):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "@eaDir" and not (raiz == origen and d == COMPARTIENDO))
            hay_incompletos = any(os.path.splitext(a)[1].lower() in EXT_INCOMPLETOS for a in archivos)
            for nombre in sorted(archivos):
                ruta = os.path.join(raiz, nombre)
                ext = os.path.splitext(nombre)[1].lower()
                if nombre.startswith("."):
                    continue
                es_audio = ext in EXT_AUDIO and bool(tarea.get("destino_musica"))
                es_iso = ext == EXT_ISO and bool(tarea.get("destino_iso"))
                es_libro = bool(tarea.get("destino_libros")) and ext not in EXT_VIDEO | EXT_AUDIO and not os.path.islink(ruta) \
                    and bool(libros.es_libro(ruta, nombre))
                es_comic = ext in comics.EXT_COMIC and bool(tarea.get("destino_comics"))
                if ext == audiolibros.EXT_PROPIA:
                    es_audio = bool(tarea.get("destino_audiolibros"))
                quiza_libro = not es_audio and ext in EXT_AUDIO and ext != audiolibros.EXT_PROPIA and bool(tarea.get("destino_audiolibros"))
                es_audio = es_audio or es_libro or es_comic or quiza_libro   # como la música: pequeños, sin mínimo de tamaño
                if (ext not in EXT_VIDEO and not es_audio and not es_iso) or os.path.islink(ruta):
                    continue
                try:
                    st = os.stat(ruta)
                except OSError:
                    continue
                if not es_audio and st.st_size < minimo:
                    continue
                if not es_audio and es_extra(ruta, origen):
                    continue
                if not es_audio and ("sample" in nombre.lower() or "muestra" in nombre.lower()) and st.st_size < 300 * 1024 * 1024:
                    continue
                if self.historial.ya_procesado(ruta, st.st_size) or f"{ruta}|{st.st_size}" in ignorados:
                    continue
                if (ahora - st.st_mtime) < espera or hay_incompletos \
                        or (torrents and torrents.descargando(ruta, st.st_size)):
                    esperando.append({"origen": ruta, "nombre": nombre, "tamano": st.st_size})
                    continue
                if quiza_libro and not self._es_audiolibro(ruta):    # se mira al final: hay que abrirlo
                    continue
                listos.append((ruta, st.st_size))
        return listos, esperando

    def preparar_audio(self, tarea: dict, ruta: str, tamano: int, forzar: dict | None, tipo: str) -> dict:
        """Cuando dices tú si es música o un audiolibro."""
        return self.preparar(tarea, ruta, tamano, forzar, audio=tipo)

    def preparar(self, tarea: dict, ruta: str, tamano: int, forzar: dict | None = None, audio: str = "") -> dict:
        """Calcula qué es el archivo y dónde quedaría.

        `forzar` permite corregir a mano: {"tipo", "id", "fuente", "temporada",
        "episodio"}; en música, {"artista", "album", "titulo", "pista", "anio"}.
        """
        carpeta = os.path.dirname(ruta)
        carpeta_nombre = os.path.basename(carpeta) if os.path.abspath(carpeta) != os.path.abspath(tarea["origen"]) else None
        nombre = os.path.basename(ruta)
        item = {
            "id": hashlib.sha1(ruta.encode("utf-8", "surrogateescape")).hexdigest()[:12],
            "origen": ruta,
            "nombre": nombre,
            "carpeta": os.path.relpath(carpeta, tarea["origen"]) if carpeta != tarea["origen"] else "",
            "tamano": tamano,
            "analisis": None,
            "coincidencia": None,
            "titulo_episodio": None,
            "destino": None,
            "estado": "revisar",
            "motivo": "",
        }
        ext_real = os.path.splitext(nombre)[1].lower()
        if ext_real in comics.EXT_COMIC:
            return self._preparar_comic(tarea, item, ext_real, carpeta_nombre, forzar)
        if audio == "audiolibro" or not audio and (ext_real == audiolibros.EXT_PROPIA or ext_real in EXT_AUDIO and tarea.get("destino_audiolibros")
                                                    and self._es_audiolibro(ruta)):
            return self._preparar_audiolibro(tarea, item, ext_real, forzar)
        if ext_real in EXT_AUDIO:
            return self._preparar_musica(tarea, item, forzar)
        if tarea.get("destino_libros") and os.path.splitext(nombre)[1].lower() not in EXT_VIDEO and (ext_libro := libros.es_libro(ruta, nombre)):
            return self._preparar_libro(tarea, item, ext_libro, forzar)

        info = analizar(nombre, carpeta_nombre, bool(tarea.get("solo_anime")))
        leido = [info.titulo, info.anio]
        coincidencia, fuente, detalle = self._identificar(info, item, forzar)
        if coincidencia and coincidencia.anime and tarea.get("destino_anime"):
            info.anime = True
        if not info.resolucion and info.tipo == "pelicula" and tarea.get("destino_peliculas_4k"):
            info.resolucion = self.media(ruta).get("resolucion")
        item["analisis"] = info.a_dict()

        if (forzar or {}).get("id") and coincidencia:
            item["aprender"] = [leido, coincidencia.a_dict()]
        titulo, anio = info.titulo, info.anio
        if coincidencia:
            item["coincidencia"] = coincidencia.a_dict()
            titulo, anio = coincidencia.titulo, coincidencia.anio
        if not titulo:
            item.update(estado="error", motivo="No se ha podido sacar un título del nombre del archivo.")
            return item
        iso = os.path.splitext(nombre)[1].lower() == EXT_ISO
        base = tarea.get("destino_iso") if iso else self._base_destino(tarea, info)
        if not base:
            que = "series" if info.tipo == "serie" else "películas"
            item.update(estado="sin_destino", motivo=f"Esta tarea no tiene carpeta para {que}.")
            return item

        clase = "anime" if info.anime else info.tipo
        try:
            formato = formatos.Formato(self.config.get(f"formato_{clase}"))
            episodio, dudoso = self._episodio(info, coincidencia, fuente, formato.variables)
            item["analisis"] = info.a_dict()
            item["titulo_episodio"] = episodio.get("titulo")
            datos = self._datos_nombre(ruta, info, titulo, anio, coincidencia, fuente, detalle, episodio)
            partes, ext = formato.aplicar(datos), os.path.splitext(nombre)[1]
            if info.tipo == "pelicula" and not iso and self._elige_disco(tarea):
                base = self._mejor_disco(tarea, base, lambda b: nombres.ruta(b, partes, ext), tamano)
            item["destino"] = nombres.ruta(base, partes, ext)
        except formatos.ErrorFormato as e:
            item.update(estado="error", motivo=f"Formato de nombre: {e}")
            return item
        if coincidencia and info.tipo == "pelicula" and not forzar and not dudoso:
            dudoso = self._sospecha(nombre, info, coincidencia)
        return self._decidir(tarea, item, coincidencia and coincidencia.confianza, dudoso)

    @staticmethod
    def _sospecha(nombre: str, info, c) -> str:
        """Lo que la puntuación no ve: otro año, o un título que es solo un número («2016 DOLBY ATMOS DEMO DISC» no es «2016»)."""
        if info.anio and c.anio and abs(info.anio - c.anio) > 1:
            return f"El año del archivo ({info.anio}) no es el de la ficha ({c.anio}). Compruébalo."
        palabras = re.findall(r"[^\W\d_]{3,}", os.path.splitext(nombre)[0].split("(")[0].split("[")[0])
        if re.fullmatch(r"\d+", str(c.titulo).strip()) and len(palabras) >= 2:
            return "El título es solo un número y el archivo dice más. Compruébalo."
        return ""

    def _identificar(self, info: Analisis, item: dict, forzar: dict | None):
        """Devuelve (coincidencia, fuente, función que da el detalle)."""
        if forzar:
            if forzar.get("tipo") in ("pelicula", "serie"):
                info.tipo = forzar["tipo"]
            if info.tipo == "serie":
                if forzar.get("temporada") is not None:
                    info.temporada = int(forzar["temporada"])
                if forzar.get("episodio") is not None:
                    info.episodios = [int(forzar["episodio"])]
                    info.absoluto = info.fecha = None
            id_ = forzar.get("id") or forzar.get("tmdb_id")
            if id_:
                fuente = self.fuente(forzar.get("fuente") or "tmdb")
                try:
                    d = fuente.detalle(info.tipo, id_)
                except ErrorFuente as e:
                    item["motivo"] = str(e)
                    return None, None, dict
                info.anime = info.tipo == "serie" and (info.anime or bool(d.get("anime")))
                return Coincidencia(id_, fuente.nombre, info.tipo, d["titulo"], d["anio"], 100, d["poster"],
                                    d["titulo_original"], bool(d.get("anime"))), fuente, lambda: d
        if not info.titulo:
            return None, None, dict
        sabido = self.aprendido.buscar(info.tipo, info.titulo, info.anio)
        if sabido and not forzar:
            c, fuente, detalle = self._identificar(info, item, {"tipo": sabido["tipo"], "id": sabido["id"], "fuente": sabido["fuente"]})
            if c:
                return c, fuente, detalle
            item["motivo"] = ""               # esa fuente no contesta: como si no se supiera
        minima = int(self.config.get("confianza_minima", 75))
        mejor, mejor_fuente, motivo, configuradas = None, None, "", 0
        for fuente in self.fuentes_para(info):
            if not fuente.configurado:
                motivo = f"Sin comprobar: falta la clave de {fuente.servicio} en Ajustes."
                continue
            configuradas += 1
            try:
                c = fuente.identificar(info)
            except ErrorFuente as e:
                motivo = str(e)
                continue
            if c and (not mejor or c.confianza > mejor.confianza):
                mejor, mejor_fuente = c, fuente
            if mejor and mejor.confianza >= minima:
                break
        if not mejor:
            item["motivo"] = motivo or ("No se encontró en ninguna fuente; revisa el título." if configuradas > 1
                                        else "No se encontró; revisa el título o prueba otra fuente.")
            return None, None, dict

        guardado: dict = {}

        def detalle() -> dict:
            if not guardado:
                try:
                    guardado.update(mejor_fuente.detalle(info.tipo, mejor.id))
                except ErrorFuente as e:
                    log.warning("%s", e)
                    guardado["error"] = True
            return guardado
        return mejor, mejor_fuente, detalle

    def _episodio(self, info: Analisis, coincidencia, fuente, variables: set[str]) -> tuple[dict, str]:
        """Completa temporada y episodio. Devuelve (datos del episodio, motivo de duda)."""
        if info.tipo != "serie":
            return {}, ""
        sin_numero = info.absoluto is not None or bool(info.fecha)
        renumera = fuente is not None and (fuente.nombre == "anidb"
                                           or (fuente.nombre == "tvdb" and fuente.orden != "official"))
        datos: dict = {}
        duda = ""
        if coincidencia and (sin_numero or renumera or variables & {"t", "d", "absoluto"}):
            try:
                if sin_numero:
                    datos = fuente.episodio(coincidencia.id, absoluto=info.absoluto, fecha=info.fecha) or {}
                else:
                    numeros = info.episodios or [1]
                    hallados = [fuente.episodio(coincidencia.id, temporada=info.temporada or 0, episodio=n)
                                for n in (numeros if renumera else numeros[:1])]
                    datos = hallados[0] or {}
                    if renumera and all(hallados):
                        info.temporada = datos["temporada"]
                        info.episodios = [h["episodio"] for h in hallados]
                    elif renumera:
                        duda = f"{fuente.servicio} no tiene ese episodio. Compruébalo."
            except ErrorFuente as e:
                log.warning("%s", e)
                duda = str(e) if sin_numero or renumera else ""
        if sin_numero:
            if datos:
                info.temporada, info.episodios = datos["temporada"], [datos["episodio"]]
            else:
                que = f"del {info.fecha}" if info.fecha else f"número {info.absoluto}"
                duda = duda or f"No se sabe a qué temporada pertenece el episodio {que}."
                info.temporada, info.episodios = 1, [info.absoluto or 1]
        if info.temporada is None:
            info.temporada = 1 if not info.episodios else 0
        info.episodios = info.episodios or [1]
        return {"titulo": titulo_util(datos.get("titulo")) if len(info.episodios) == 1 else None,
                "fecha": datos.get("fecha") or info.fecha, "absoluto": datos.get("absoluto") or info.absoluto}, duda

    def _datos_nombre(self, ruta: str, info: Analisis, titulo: str, anio: int | None, coincidencia, fuente,
                      detalle, episodio: dict) -> dict:
        """Valores para el formato. Lo que cuesta obtener se calcula solo si se usa."""
        media = lambda clave: lambda: self.media(ruta).get(clave)  # noqa: E731
        unir = lambda clave: lambda: "+".join(self.media(ruta).get(clave) or [])  # noqa: E731
        ficha = lambda clave: lambda: detalle().get(clave)  # noqa: E731
        identificador = lambda f: coincidencia.id if coincidencia and coincidencia.fuente == f else None  # noqa: E731
        base, ext = os.path.splitext(os.path.basename(ruta))
        datos = {
            "n": titulo, "y": anio, "ny": f"{titulo} ({anio})" if anio else titulo,
            "original": coincidencia.titulo_original if coincidencia else None,
            "vf": lambda: self.media(ruta).get("resolucion") or info.resolucion,
            "vc": media("codec_video"), "hdr": media("hdr"), "bits": media("bits"), "ac": media("codec_audio"),
            "canales": media("canales"), "atmos": media("atmos"), "audios": unir("idiomas_audio"),
            "subs": unir("idiomas_subtitulos"), "minutos": media("minutos"),
            "source": info.origen_video, "group": info.grupo, "genero": ficha("genero"), "coleccion": ficha("coleccion"),
            "id": coincidencia.id if coincidencia else None, "tmdbid": identificador("tmdb"),
            "tvdbid": identificador("tvdb"), "imdbid": ficha("imdb_id"), "fn": base, "ext": ext[1:].lower(),
        }
        if info.tipo == "serie":
            t, eps = info.temporada or 0, info.episodios or [1]
            ultimo = f"-E{eps[-1]:02d}" if len(eps) > 1 else ""
            datos.update({
                "s": t, "e": eps[0], "s00": f"{t:02d}", "e00": f"{eps[0]:02d}",
                "s00e00": f"S{t:02d}E{eps[0]:02d}{ultimo}", "sxe": f"{t}x{eps[0]:02d}" + (f"-{eps[-1]:02d}" if ultimo else ""),
                "t": episodio.get("titulo"), "d": episodio.get("fecha"), "absoluto": episodio.get("absoluto"),
                "carpeta_temporada": f"{self.config.get('carpeta_temporada') or 'Temporada'} {t:02d}" if t else "Especiales",
            })
        return datos

    def _preparar_musica(self, tarea: dict, item: dict, forzar: dict | None) -> dict:
        ruta = item["origen"]
        item["analisis"] = Analisis("musica").a_dict()
        media = self.media(ruta)
        if forzar:
            c = musica.desde_nombre(ruta, media.get("etiquetas"))
            for campo in ("artista", "album", "titulo"):
                if campo in forzar:
                    setattr(c, campo, str(forzar[campo] or "").strip())
            for campo in ("pista", "anio"):
                if campo in forzar:
                    setattr(c, campo, int(forzar[campo]) if forzar[campo] else None)
            c.artista_album, c.confianza, c.fuente, aviso = c.artista, 100, "a mano", ""
        else:
            c, aviso = musica.identificar(ruta, media.get("etiquetas"), self.acoustid(), self.musicbrainz(),
                                          self.config.get("fuente_musica", "acoustid"))
        item["analisis"].update(titulo=c.titulo, anio=c.anio)
        item["coincidencia"] = {**c.a_dict(), "titulo": f"{c.artista} - {c.titulo}" if c.artista else c.titulo,
                                "cancion": c.titulo, "id": None, "tipo": "musica", "poster": None}
        item["motivo"] = aviso
        if not tarea.get("destino_musica"):
            item.update(estado="sin_destino", motivo="Esta tarea no tiene carpeta para música.")
            return item
        if not c.titulo:
            item.update(estado="error", motivo="No se ha podido sacar el título de la canción.")
            return item
        base, ext = os.path.splitext(item["nombre"])
        artista = c.artista_album or c.artista or "Artista desconocido"
        datos = {"n": artista, "artist": c.artista or artista, "album": c.album or "Sin álbum", "t": c.titulo,
                 "y": c.anio, "ny": f"{artista} ({c.anio})" if c.anio else artista, "pi": c.pista, "disco": c.disco,
                 "genero": c.genero, "ac": media.get("codec_audio"), "canales": media.get("canales"),
                 "fn": base, "ext": ext[1:].lower()}
        try:
            partes = formatos.Formato(self.config.get("formato_musica")).aplicar(datos)
        except formatos.ErrorFormato as e:
            item.update(estado="error", motivo=f"Formato de nombre: {e}")
            return item
        item["destino"] = nombres.ruta(tarea["destino_musica"], partes, ext)
        return self._decidir(tarea, item, c.confianza if c.album else min(c.confianza, 60),
                             "" if c.album else "No se sabe de qué álbum es.")

    def _preparar_libro(self, tarea: dict, item: dict, ext: str, forzar: dict | None) -> dict:
        b = libros.identificar(item["origen"], item["nombre"], ext)
        b.isbn = libros.isbn_de(item["origen"]) if ext == ".epub" else ""
        if not forzar and self.config.get("libros_internet", True) and (b.confianza < 100 or not b.anio or b.isbn):
            b = self.fuentes_libros().completar(b, b.isbn)
        if forzar:
            for campo in ("autor", "titulo", "serie"):
                if campo in forzar:
                    setattr(b, campo, str(forzar[campo] or "").strip())
            b.confianza, b.fuente = 100, "a mano"
        item["analisis"] = Analisis("libro", titulo=b.titulo, anio=b.anio).a_dict()
        item["coincidencia"] = {**b.a_dict(), "titulo": f"{b.autor} - {b.titulo}" if b.autor else b.titulo, "id": None, "tipo": "libro", "poster": None}
        if not b.titulo:
            item.update(estado="error", motivo="No se ha podido sacar el título del libro.")
            return item
        datos = {"autor": b.autor or "Autor desconocido", "n": b.titulo, "serie": b.serie or None, "numero": int(float(b.numero)) if b.numero and float(b.numero).is_integer() else b.numero or None,
                 "y": b.anio, "editorial": b.editorial or None, "isbn": b.isbn or None, "fn": os.path.splitext(item["nombre"])[0], "ext": ext[1:]}
        try:
            partes = formatos.Formato(self.config.get("formato_libro") or formatos.PREDETERMINADOS["libro"]).aplicar(datos)
        except formatos.ErrorFormato as e:
            item.update(estado="error", motivo=f"Formato de nombre: {e}")
            return item
        item["destino"] = nombres.ruta(tarea["destino_libros"], partes, ext)
        return self._decidir(tarea, item, b.confianza, "" if b.autor else "No se sabe quién lo escribió. Compruébalo.")

    def _es_audiolibro(self, ruta: str) -> bool:
        return audiolibros.es(ruta, lambda: self.media(ruta).get("etiquetas"))

    @staticmethod
    def _numero(texto):
        """Para el formato: entero si lo es («3» → 3, así se puede rellenar con ceros)."""
        if not texto:
            return None
        try:
            n = float(texto)
        except ValueError:
            return texto
        return int(n) if n.is_integer() else texto

    def _con_formato(self, tarea: dict, item: dict, tipo: str, datos: dict, ext: str, confianza: int, duda: str = "") -> dict:
        campo = PAPEL[tipo]
        if not tarea.get(campo):
            item.update(estado="sin_destino", motivo=f"Esta tarea no tiene carpeta {DESTINOS[campo]}.")
            return item
        try:
            partes = formatos.Formato(self.config.get(f"formato_{tipo}") or formatos.PREDETERMINADOS[tipo]).aplicar(datos)
        except formatos.ErrorFormato as e:
            item.update(estado="error", motivo=f"Formato de nombre: {e}")
            return item
        item["destino"] = nombres.ruta(tarea[campo], partes, ext)
        return self._decidir(tarea, item, confianza, duda)

    def _preparar_audiolibro(self, tarea: dict, item: dict, ext: str, forzar: dict | None) -> dict:
        b, parte, disco = audiolibros.identificar(item["origen"], self.media(item["origen"]).get("etiquetas"), tarea["origen"])
        if forzar:
            for campo in ("autor", "titulo", "serie"):
                if campo in forzar:
                    setattr(b, campo, str(forzar[campo] or "").strip())
            b.confianza, b.fuente = 100, "a mano"
        elif self.config.get("libros_internet", True) and b.titulo and (b.confianza < 90 or not b.anio):
            clave = (b.autor, b.titulo)                      # todas las partes son el mismo libro: se pregunta una vez
            if clave not in self._audiolibros:
                if len(self._audiolibros) > 500:
                    self._audiolibros.clear()
                self._audiolibros[clave] = self.fuentes_libros().completar(replace(b))
            b = replace(self._audiolibros[clave])
        item["analisis"] = Analisis("audiolibro", titulo=b.titulo, anio=b.anio).a_dict()
        item["coincidencia"] = {**b.a_dict(), "libro": b.titulo, "titulo": f"{b.autor} - {b.titulo}" if b.autor else b.titulo, "id": None, "tipo": "audiolibro", "poster": None}
        if not b.titulo:
            item.update(estado="error", motivo="No se ha podido sacar el título del audiolibro.")
            return item
        datos = {"autor": b.autor or "Autor desconocido", "n": b.titulo, "serie": b.serie or None, "numero": self._numero(b.numero), "y": b.anio,
                 "editorial": b.editorial or None, "parte": parte, "disco": disco, "fn": os.path.splitext(item["nombre"])[0], "ext": ext[1:]}
        return self._con_formato(tarea, item, "audiolibro", datos, ext, b.confianza, "" if b.autor else "No se sabe quién lo escribió. Compruébalo.")

    def _preparar_comic(self, tarea: dict, item: dict, ext: str, carpeta: str | None, forzar: dict | None) -> dict:
        c = comics.identificar(item["origen"], item["nombre"], carpeta)
        if forzar:
            for campo in ("serie", "numero", "tomo", "autor"):
                if campo in forzar:
                    setattr(c, campo, str(forzar[campo] or "").strip())
            c.confianza, c.fuente = 100, "a mano"
        item["analisis"] = Analisis("comic", titulo=c.serie, anio=c.anio).a_dict()
        rotulo = c.serie + (f" · tomo {c.tomo}" if c.tomo else "") + (f" · n.º {c.numero}" if c.numero else "")
        item["coincidencia"] = {**c.a_dict(), "titulo": rotulo, "id": None, "tipo": "comic", "poster": None}
        if not c.serie:
            item.update(estado="error", motivo="No se ha podido sacar la serie del cómic.")
            return item
        datos = {"n": c.serie, "serie": c.serie, "numero": self._numero(c.numero), "tomo": self._numero(c.tomo), "t": c.titulo or None, "autor": c.autor or None,
                 "y": c.anio, "editorial": c.editorial or None, "fn": os.path.splitext(item["nombre"])[0], "ext": ext[1:]}
        return self._con_formato(tarea, item, "comic", datos, ext, c.confianza, "" if c.numero or c.tomo or c.anio else "No dice qué número es. Compruébalo.")

    def _libros_nuevos(self, rutas: list[str]):
        """Avisa a los lectores y deja buscada la portada de cada libro nuevo, para que la web la tenga al momento."""
        self.lectores.avisar(rutas)
        for ruta in rutas:
            try:
                self.lectores.portada(ruta)
            except Exception:  # noqa: BLE001 — una portada que no sale no es un error
                pass

    def fuentes_libros(self) -> libros.Fuentes:
        clave = self.config.get("isbndb_clave", "")
        guardado = self._servicios.get("libros")
        if not guardado or guardado[0] != clave:
            guardado = (clave, libros.Fuentes(clave))
            self._servicios["libros"] = guardado
        return guardado[1]

    def _decidir(self, tarea: dict, item: dict, confianza: int | None, duda: str = "") -> dict:
        """Estado final: listo, revisar o ya existe."""
        if os.path.lexists(item["destino"]):
            if tarea.get("si_existe") == "renombrar":
                item["destino"] = nombres.ruta_libre(item["destino"])
            else:
                ya = operaciones.ocupa_doble(item["origen"], item["destino"]) is False
                item.update(estado="existe", enlazado=ya,
                            motivo="Ya está ordenado." if ya else "Ya está en la biblioteca con ese nombre.")
                return item
        if confianza is None:
            return item
        if duda:
            item.update(estado="revisar", motivo=duda)
        elif confianza >= int(self.config.get("confianza_minima", 75)):
            item.update(estado="listo", motivo="")
        else:
            item.update(estado="revisar",
                        motivo=item["motivo"] or f"Coincidencia dudosa ({confianza} %). Compruébala.")
        return item

    def vista_previa(self, tarea: dict) -> dict:
        self.validar_tarea(tarea)
        listos, esperando = self.archivos_candidatos(tarea)
        items = [self.preparar(tarea, ruta, tamano) for ruta, tamano in listos]
        self._resolver_duplicados(tarea, items)
        return {"items": items, "esperando": esperando, "avisos": self.avisos_fuentes(tarea) + self.avisos_seeding(tarea)}

    def avisos_seeding(self, tarea: dict) -> list[str]:
        """Lo que conviene saber antes de tocar torrents."""
        if tarea.get("modo") == "mover":
            if self.gestor().configurado:
                return ["Los archivos que use un torrent se enlazarán en vez de moverse, para no dejar de compartir."]
            return ["Esta tarea está en «Solo mover»: los torrents dejarán de compartirse."]
        if tarea.get("modo") == "enlace_duro":
            no = [texto for campo, texto in DESTINOS.items()
                  if tarea.get(campo) and operaciones.admite_enlace(tarea["origen"], tarea[campo]) is False]
            if no:
                que = {"copiar": "se copiará y ocupará el doble", "mover_y_enlazar": "se moverá, dejando un acceso directo"} \
                    .get(tarea.get("si_no_enlace"), "no se hará nada")
                return [f"No se puede hacer enlace duro con la carpeta {', '.join(no)} (otro disco o carpeta compartida): {que}."]
        return []

    def probar_enlaces(self, origen: str, destinos: dict[str, str]) -> list[dict]:
        """Prueba real, con las carpetas de una tarea, de que los torrents podrán seguir compartiendo."""
        if not dentro_de_raices(origen) or not os.path.isdir(origen):
            raise ErrorTarea("Elige primero la carpeta de Descargas.")
        salida = []
        for campo, texto in DESTINOS.items():
            destino = destinos.get(campo)
            if not destino:
                continue
            if not dentro_de_raices(destino) or not os.path.isdir(destino):
                raise ErrorTarea(f"No existe la carpeta {texto}.")
            salida.append({"carpeta": texto.removeprefix("de ").capitalize(), **operaciones.probar_enlaces(origen, destino)})
        if not salida:
            raise ErrorTarea("Elige al menos una carpeta de destino.")
        return salida

    def _modo_seguro(self, tarea: dict, origen: str, tamano: int, torrents: Indice | None, error: str) -> tuple[str, str]:
        """(modo, qué hacer si no hay enlace duro). Un archivo de un torrent nunca se quita de su sitio."""
        modo, alternativa = tarea.get("modo", "mover"), tarea.get("si_no_enlace", "error")
        if modo != "mover":
            return modo, alternativa
        if error:
            raise operaciones.ErrorOperacion("Download Station no responde y no se sabe si algún torrent usa este archivo; "
                                             "se intentará más tarde.")
        if torrents and torrents.de(origen, tamano):
            return "enlace_duro", "mover_y_enlazar"
        return modo, alternativa

    def avisos_fuentes(self, tarea: dict | None = None) -> list[str]:
        """Fuentes elegidas a las que les falta la clave."""
        faltan = {}
        for info, destinos in ((Analisis("pelicula"), ("destino_peliculas", "destino_peliculas_4k")),
                               (Analisis("serie"), ("destino_series",)),
                               (Analisis("serie", anime=True), ("destino_anime",))):
            if tarea and not any(tarea.get(d) for d in destinos):
                continue
            for f in self.fuentes_para(info)[:1]:
                if not f.configurado:
                    faltan[f.servicio] = None
        return [f"Añade tu clave de {f} en Ajustes para que los títulos se identifiquen solos." for f in faltan]

    @staticmethod
    def _resolver_duplicados(tarea: dict, items: list[dict]) -> None:
        vistos: set[str] = set()
        for item in items:
            destino = item.get("destino")
            if not destino or item["estado"] not in ("listo", "revisar"):
                continue
            if destino in vistos:
                if tarea.get("si_existe") == "renombrar":
                    raiz, ext = os.path.splitext(destino)
                    n = 2
                    while f"{raiz} ({n}){ext}" in vistos or os.path.lexists(f"{raiz} ({n}){ext}"):
                        n += 1
                    item["destino"] = f"{raiz} ({n}){ext}"
                else:
                    item.update(estado="existe", motivo="Otro archivo de esta lista va al mismo sitio.")
                    continue
            vistos.add(item["destino"])

    # ---- aplicar -----------------------------------------------------------
    def _aprender(self, item: dict) -> None:
        """Lo corregiste a mano y ya está en su sitio: la próxima vez no hará falta."""
        try:
            (titulo, anio), c = item["aprender"]
            self.aprendido.aprender(str(c["tipo"]), str(titulo or ""), anio, c)
        except (KeyError, TypeError, ValueError, OSError):
            pass

    # ---- qué hacer con lo que ya existe o no está claro -------------------------------
    @staticmethod
    def edicion(nombre: str, destino: str) -> str:
        """«… [V. Cine] [UHDRemux 2160p] …» → «Película (2003) {edition-V. Cine}.mkv»: Plex las junta como versiones."""
        tecnico = re.compile(r"\d{3,4}p|remux|web|blu|hdr|dv|atmos|dts|x26|hevc|avc|proper|repack|\bes\b|subs|\d\.\d|custom|full", re.I)
        etiqueta = next((x.strip() for x in re.findall(r"\[([^\]]{2,25})\]", nombre) if not tecnico.search(x)), "")
        if not etiqueta:
            res = re.search(r"\b(2160p|1080p|720p)\b", nombre)
            etiqueta = res[1] if res else "Otra versión"
        etiqueta = re.sub(r"[{}/\\:]", "", etiqueta)
        raiz, ext = os.path.splitext(destino)
        return nombres.ruta_libre(f"{raiz} {{edition-{etiqueta}}}{ext}")

    def decidir(self, tarea: dict, origen: str, accion: str) -> dict:
        """Para la vista previa: «ocultar», «las_dos», «sustituir», «eliminar» o «nombre_original»."""
        if not dentro(origen, tarea["origen"]) or not os.path.isfile(origen) or os.path.islink(origen):
            raise operaciones.ErrorOperacion("Ese archivo ya no está en Descargas.")
        tamano = os.path.getsize(origen)
        if accion == "ocultar":
            self.config.actualizar({"descargas_ignoradas": [*(self.config.get("descargas_ignoradas") or []), f"{origen}|{tamano}"][-3000:]})
            return {"quitado": True, "texto": "No volverá a salir."}
        item = self.preparar(tarea, origen, tamano)
        if accion == "eliminar":
            torrents, error = self.indice_torrents()
            if error or torrents is None and self.gestor().configurado:
                raise operaciones.ErrorOperacion("No se puede saber si un torrent lo usa: el gestor no contesta. No se ha tocado.")
            if torrents and torrents.de(origen, tamano):
                raise operaciones.ErrorOperacion("Lo está compartiendo un torrent. Quítalo antes en Torrents → Dejar de compartir.")
            self.papelera.tirar(origen, "Desde «Qué haría»")
            return {"quitado": True, "texto": f"A la papelera ({self.papelera.dias} días)." if self.papelera.dias else "Borrado."}
        if accion == "nombre_original":
            if not item.get("destino"):
                raise operaciones.ErrorOperacion(item.get("motivo") or "Esta tarea no tiene carpeta para esto.")
            tipo = (item.get("analisis") or {}).get("tipo")
            base = tarea.get("destino_iso") if origen.lower().endswith(EXT_ISO) else tarea.get(PAPEL[tipo]) if tipo in PAPEL \
                else self._base_destino(tarea, Analisis(**item["analisis"]))
            item["destino"] = nombres.ruta_libre(os.path.join(base, item["nombre"]))
            item.update(estado="listo", motivo="Con su nombre de siempre.")
            return item
        if accion in ("las_dos", "sustituir"):
            if item["estado"] != "existe" or item.get("enlazado"):
                raise operaciones.ErrorOperacion("Ya no choca con otro archivo. Vuelve a mirar.")
            viejo = item["destino"]
            item["destino"] = self.edicion(item["nombre"], viejo)
            item.update(estado="listo", motivo="Se guarda como otra versión: Plex las enseña juntas.")
            if accion == "las_dos":
                return item
            hecho = self.aplicar(tarea, [item], "manual")
            if not hecho["hechos"]:
                raise operaciones.ErrorOperacion("; ".join(hecho.get("errores_detalle") or []) or "No se ha podido ordenar.")
            libre = self.peliculas._quitar_una(item["destino"], viejo, {viejo: {"tamano": os.path.getsize(viejo)}, item["destino"]: {"tamano": tamano}}, "Sustituida")
            self.peliculas.archivos.pop(viejo, None)
            return {"quitado": True, "texto": "Sustituida. La anterior sigue compartiendo en Descargas." if libre < 0 else "Sustituida. La anterior está en la papelera."}
        raise operaciones.ErrorOperacion("Acción no válida.")

    def _validar_item(self, tarea: dict, item: dict) -> None:
        origen, destino = item.get("origen"), item.get("destino")
        if not origen or not destino:
            raise operaciones.ErrorOperacion("Faltan datos del archivo.")
        if not dentro(origen, tarea["origen"]):
            raise operaciones.ErrorOperacion("El archivo no está en la carpeta de origen de la tarea.")
        if not any(dentro(destino, b) for b in self._bases(tarea)):
            raise operaciones.ErrorOperacion("El destino está fuera de las carpetas de la tarea.")
        # Un acceso directo a una carpeta no puede llevar fuera de los discos permitidos.
        raices = [os.path.realpath(r) for r in raices_permitidas()]
        if not all(any(dentro(os.path.realpath(os.path.dirname(ruta)), r) for r in raices) for ruta in (origen, destino)):
            raise operaciones.ErrorOperacion("Esa carpeta lleva fuera de los discos permitidos.")

    def aplicar(self, tarea: dict, items: list[dict], disparo: str = "manual", extra: dict | None = None) -> dict:
        if not self._lock.acquire(blocking=False):
            raise ErrorTarea("Ya hay otra tarea en marcha; espera a que termine.")
        try:
            return self._aplicar(tarea, items, disparo, extra or {})
        finally:
            self.en_curso = None
            self._lock.release()

    def _aplicar(self, tarea: dict, items: list[dict], disparo: str, extra: dict) -> dict:
        self.en_curso = {"tarea": tarea["nombre"], "inicio": time.time(), "total": len(items), "hechos": 0}
        id_ejec = self.historial.empezar_ejecucion(tarea["id"], disparo)
        resumen = {"hechos": 0, "errores": 0, "revisar": 0, "existen": 0, "esperando": 0,
                   "hechos_titulos": [], "errores_detalle": []}
        for clave, valor in extra.items():
            resumen[clave] = resumen.get(clave, 0) + valor
        carpetas_a_limpiar: set[str] = set()
        novedades: list[dict] = []
        torrents, error_ds = self.indice_torrents()
        for item in items:
            if self.parando.is_set():
                break
            modo = tarea.get("modo", "mover")
            titulo = self._titulo_legible(item)
            try:
                self._validar_item(tarea, item)
                destino = item["destino"]
                if os.path.lexists(destino):
                    if tarea.get("si_existe") == "renombrar":
                        destino = nombres.ruta_libre(destino)
                    else:
                        resumen["existen"] += 1
                        continue
                lados = operaciones.acompanantes(item["origen"])
                tamano = os.path.getsize(item["origen"])
                if torrents and torrents.descargando(item["origen"], tamano):
                    raise operaciones.ErrorOperacion("Download Station aún lo está descargando o verificando.")
                modo, alternativa = self._modo_seguro(tarea, item["origen"], tamano, torrents, error_ds)
                modo_real = operaciones.aplicar(item["origen"], destino, modo, alternativa)
                if modo_real != "mover" and not operaciones.comprobar_descarga(item["origen"], tamano):
                    operaciones.deshacer(item["origen"], destino, modo_real)
                    raise operaciones.ErrorOperacion("El torrent se habría quedado sin su archivo; se ha dejado como estaba.")
                hechos_subs = []
                for sub in lados:
                    destino_sub = operaciones.destino_acompanante(sub, item["origen"], destino)
                    try:
                        # También forman parte del torrent: se tratan igual que el vídeo.
                        hechos_subs.append([sub, destino_sub, operaciones.aplicar(sub, destino_sub, modo_real, "copiar")])
                    except operaciones.ErrorOperacion as e:
                        log.warning("Subtítulo %s: %s", sub, e)
                info = Analisis(**item["analisis"])
                mensajes = []
                if modo_real != modo:
                    mensajes.append("El enlace duro no era posible: " + (
                        "copiado." if modo_real == "copiar" else "movido, con acceso directo en Descargas."))
                bajados = []
                if tarea.get("descargar_subtitulos") and info.tipo not in ("musica", *PAPEL):
                    bajados, avisos_sub = self.bajar_subtitulos(destino, info, item.get("coincidencia") or {})
                    mensajes += avisos_sub
                    resumen["subtitulos"] = resumen.get("subtitulos", 0) + len(bajados)
                base = max((b for b in self._bases(tarea) if dentro(destino, b)), key=len, default=self._base_destino(tarea, info))
                self.historial.registrar(
                    tarea=tarea, origen=item["origen"], destino=destino, modo=modo_real,
                    tipo=item["analisis"]["tipo"], titulo=titulo, tamano=tamano, estado="hecho",
                    mensaje=" ".join(mensajes),
                    extras={"subtitulos": hechos_subs, "base": base, "bajados": bajados,
                            "analisis": item["analisis"], "coincidencia": item.get("coincidencia")})
                resumen["hechos"] += 1
                resumen["hechos_titulos"].append(titulo)
                self.movido = time.time()
                self._aprender(item)
                novedades.append(self._novedad(item, info, destino, modo_real, tamano, titulo))
                if modo_real == "mover" and tarea.get("limpiar_restos", True):
                    carpetas_a_limpiar.add(os.path.dirname(item["origen"]))
                log.info("[%s] %s → %s (%s)", tarea["nombre"], item["origen"], destino, modo_real)
            except operaciones.ErrorOperacion as e:
                resumen["errores"] += 1
                resumen["errores_detalle"].append(f"{item.get('nombre', titulo)}: {e}")
                self.historial.registrar(tarea=tarea, origen=item.get("origen", ""), destino=item.get("destino"),
                                         modo=modo, tipo=item.get("analisis", {}).get("tipo"), titulo=titulo,
                                         tamano=item.get("tamano"), estado="error", mensaje=str(e))
                log.warning("[%s] %s: %s", tarea["nombre"], item.get("origen"), e)
            if self.en_curso:
                self.en_curso["hechos"] += 1
        for carpeta in carpetas_a_limpiar:
            operaciones.limpiar_restos(carpeta, tarea["origen"],
                                       (lambda r, n: bool(torrents.de(r, n))) if torrents else (lambda r, n: False))
        libros_nuevos = [n["destino"] for n in novedades if n.get("tipo") in PAPEL and n.get("destino")]
        if libros_nuevos:
            threading.Thread(target=self._libros_nuevos, args=(libros_nuevos,), daemon=True, name="lectores").start()
        try:
            self.novedades.de_tarea(tarea, resumen, novedades)
        except Exception:  # noqa: BLE001 - un aviso nunca debe estropear el resultado
            log.exception("No se pudo avisar")
        self.historial.terminar_ejecucion(id_ejec, resumen)
        return resumen

    def bajar_subtitulos(self, video: str, info: Analisis, coincidencia: dict) -> tuple[list[str], list[str]]:
        """Un fallo aquí nunca estropea el movimiento: solo se avisa."""
        datos = {"titulo": coincidencia.get("titulo_original") or coincidencia.get("titulo") or info.titulo,
                 "anio": coincidencia.get("anio") if info.tipo == "pelicula" else None,
                 "tmdb_id": coincidencia.get("id") if coincidencia.get("fuente") == "tmdb" else None}
        if info.tipo == "serie":
            datos.update(temporada=info.temporada, episodio=(info.episodios or [1])[0])
        try:
            return subtitulos.completar(video, datos, self.opensubtitles(),
                                        subtitulos.idiomas(self.config.get("subtitulos_idiomas", "es")),
                                        self.config.get("subtitulos_solo_exactos", True),
                                        self.media(video).get("idiomas_subtitulos"))
        except (ErrorFuente, OSError) as e:
            return [], [f"Subtítulos: {e}"]

    def subtitulos_de(self, id_operacion: int) -> dict:
        """Busca subtítulos para algo que ya está en la biblioteca."""
        op = self.historial.operacion(id_operacion)
        if not op or op["estado"] != "hecho" or op["tipo"] in ("musica", *PAPEL) or not os.path.isfile(op["destino"] or ""):
            raise operaciones.ErrorOperacion("Ese vídeo ya no está en la biblioteca.")
        if not dentro_de_raices(op["destino"]):
            raise operaciones.ErrorOperacion("Ese vídeo está fuera de las carpetas permitidas.")
        extras = op.get("extras") or {}
        info = Analisis(**extras["analisis"]) if extras.get("analisis") else analizar(os.path.basename(op["destino"]))
        creados, avisos_sub = self.bajar_subtitulos(op["destino"], info, extras.get("coincidencia") or {})
        if creados:
            extras["bajados"] = [*extras.get("bajados", []), *creados]
            self.historial.guardar_extras(id_operacion, extras)
        return {"creados": [os.path.basename(c) for c in creados], "avisos": avisos_sub}

    @staticmethod
    def _titulo_legible(item: dict) -> str:
        a = item.get("analisis") or {}
        c = item.get("coincidencia") or {}
        titulo = c.get("titulo") or a.get("titulo") or item.get("nombre", "")
        anio = c.get("anio") or a.get("anio")
        texto = f"{titulo} ({anio})" if anio else titulo
        if a.get("tipo") == "serie" and a.get("episodios"):
            texto += f" T{a.get('temporada') or 0}E{a['episodios'][0]:02d}"
        return texto

    def _novedad(self, item: dict, info: Analisis, destino: str, modo: str, tamano: int, titulo: str) -> dict:
        """Datos de la ficha del aviso. Si la fuente falla, se queda con lo que ya se sabe."""
        c = item.get("coincidencia") or {}
        detalle = {k: c.get(k) for k in ("id", "fuente", "tipo", "titulo", "anio", "poster", "genero")}
        detalle["titulo"] = (c.get("artista_album") + " · " + c["album"] if c.get("artista_album") and c.get("album") else None) \
            if info.tipo == "musica" else detalle["titulo"]
        detalle["titulo"] = detalle["titulo"] or info.titulo or titulo
        if c.get("id") and info.tipo not in ("musica", *PAPEL) and (self.config.get("telegram_token") and self.config.get("aviso_ficha", True) or self.puente.conectado):
            try:
                detalle.update({k: v for k, v in self.fuente(c.get("fuente")).detalle(info.tipo, c["id"]).items() if v})
            except (ErrorFuente, ValueError) as e:
                log.info("Aviso sin ficha completa: %s", e)
        media = {k: v for k, v in self.media(destino).items() if k != "etiquetas"}
        return {"tipo": info.tipo, "nombre": titulo, "detalle": detalle, "temporada": info.temporada, "episodios": info.episodios,
                "titulo_episodio": item.get("titulo_episodio"), "cancion": c.get("cancion"), "media": media,
                "resolucion": info.resolucion, "origen_video": info.origen_video, "tamano": tamano, "modo": modo,
                "origen": item.get("origen"), "destino": destino}

    def ejecutar(self, tarea: dict, disparo: str = "manual") -> dict:
        """Escanea y aplica lo que sea seguro (o todo lo identificado si la
        tarea no exige seguridad)."""
        previa = self.vista_previa(tarea)
        aplicables, revisar, existen, nuevos, dudosos = [], 0, 0, 0, []
        for item in previa["items"]:
            if item["estado"] == "listo" or (item["estado"] == "revisar" and item.get("destino")
                                             and not tarea.get("solo_seguros", True)):
                aplicables.append(item)
            elif item["estado"] == "revisar":
                revisar += 1
                if item["origen"] not in self._revisar_avisados:
                    self._revisar_avisados.add(item["origen"])
                    nuevos += 1
                    dudosos.append(item)
            elif item["estado"] == "existe" and item.get("enlazado"):
                # Se cortó justo entre enlazar y apuntarlo: se apunta ahora.
                self.historial.enlace_reparado(item["origen"], item["destino"], "enlace_duro", item["tamano"])
            elif item["estado"] == "existe":
                existen += 1
        resumen = self.aplicar(tarea, aplicables, disparo,
                               {"revisar": revisar, "revisar_nuevos": nuevos, "existen": existen,
                                "esperando": len(previa["esperando"])})
        self.botones.preguntar(tarea, dudosos)
        return resumen

    # ---- seguir compartiendo ---------------------------------------------
    def revisar_enlaces(self, solo_historial: bool = False) -> list[dict]:
        origenes = [] if solo_historial else [t["origen"] for t in self.config.tareas() if os.path.isdir(t["origen"]) and dentro_de_raices(t["origen"])]
        olvidados = set(self.config.get("enlaces_olvidados") or [])
        return [p for p in enlaces.revisar(list(dict.fromkeys(origenes)), self.historial.con_enlace(), raices_permitidas(), dentro_de_raices)
                if not (p["origen"] in olvidados and p["estado"] == "falta")]

    def olvidar_enlaces(self, origenes: list[str]) -> int:
        """«Lo borré yo»: lo que ya no está ni en Descargas ni en la biblioteca deja de salir como problema."""
        sin_remedio = {p["origen"] for p in self.revisar_enlaces(solo_historial=True) if p["estado"] == "falta" and not p["destino"]}
        nuevos = [o for o in origenes if o in sin_remedio]
        if nuevos:
            self.config.actualizar({"enlaces_olvidados": [*(self.config.get("enlaces_olvidados") or []), *nuevos][-5000:]})
        return len(nuevos)

    def reparar_enlaces(self, origenes: list[str], forma: str = "auto", progreso=lambda texto: None) -> dict:
        """Repara solo lo pedido, y solo si sigue siendo un problema. `forma`: como en `torrents.FORMAS`."""
        if not self._lock.acquire(blocking=False):
            raise ErrorTarea("Hay una tarea en marcha; espera a que termine.")
        try:
            pedidos, hechos, errores = set(origenes), 0, []
            for p in self.revisar_enlaces():
                if p["origen"] not in pedidos or not p["accion"]:
                    continue
                progreso(os.path.basename(p["origen"]))
                try:
                    if forma == "auto":
                        modo = enlaces.reparar(p)
                    else:
                        self.torrents._vincular(p["origen"], p["destino"], forma, os.path.getsize(p["destino"]))
                        hechos += 1
                        continue
                except operaciones.ErrorOperacion as e:
                    errores.append(f"{os.path.basename(p['origen'])}: {e}")
                    continue
                self.historial.enlace_reparado(p["origen"], p["destino"], modo, os.path.getsize(p["destino"]))
                log.info("Enlace reparado: %s → %s (%s)", p["origen"], p["destino"], modo)
                hechos += 1
            return {"hechos": hechos, "errores": errores}
        finally:
            self._lock.release()

    def deshacer(self, id_operacion: int) -> dict:
        if not self._lock.acquire(blocking=False):
            raise operaciones.ErrorOperacion("Espera a que termine la tarea en marcha.")
        try:
            return self._deshacer(id_operacion)
        finally:
            self._lock.release()

    def _deshacer(self, id_operacion: int) -> dict:
        op = self.historial.operacion(id_operacion)
        if not op:
            raise operaciones.ErrorOperacion("No existe esa operación.")
        if op["estado"] != "hecho":
            raise operaciones.ErrorOperacion("Esta operación no se puede deshacer.")
        extras = op.get("extras") or {}
        operaciones.deshacer(op["origen"], op["destino"], op["modo"], extras.get("base"))
        for origen_sub, destino_sub, *resto in extras.get("subtitulos", []):
            # Hasta la versión 2.0 no se guardaba el modo y se movían sin enlace.
            modo_sub = resto[0] if resto else "mover" if op["modo"] == "mover_y_enlazar" else op["modo"]
            try:
                operaciones.deshacer(origen_sub, destino_sub, modo_sub, extras.get("base"))
            except operaciones.ErrorOperacion as e:
                log.warning("Subtítulo %s: %s", destino_sub, e)
        for bajado in extras.get("bajados", []):
            if os.path.isfile(bajado) and dentro_de_raices(bajado):
                os.remove(bajado)
        operaciones.borrar_vacias(os.path.dirname(op["destino"]), extras.get("base"))
        self.historial.marcar_deshecho(id_operacion)
        return self.historial.operacion(id_operacion)
