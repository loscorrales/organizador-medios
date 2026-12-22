"""Ajustes y tareas, guardados en /config/ajustes.json."""
from __future__ import annotations

import copy
import json
import logging
import os
import threading
import time
import urllib.parse
import uuid

from .formatos import PREDETERMINADOS

DIR_CONFIG = os.environ.get("CONFIG_DIR", "/config")

AJUSTES_INICIALES = {
    "tmdb_clave": "",
    "idioma": "es-ES",
    "contrasena": "",            # hash PBKDF2; vacío = falta configurarla
    "telegram_token": "",
    "telegram_chat": "",
    "plex_url": "",
    "plex_token": "",
    "plex_cliente": "",          # identifica esta instalación ante Plex
    "gestor": "",                # cuál de GESTORES descarga los torrents; los ajustes de Synology son los ds_*
    "gestor_url": "",
    "gestor_usuario": "",
    "gestor_contrasena": "",
    "gestor_rutas": [],          # [[como llama él a una carpeta, como se llama aquí]]
    "gestor_sin_verificar": False,
    "ds_url": "",
    "ds_usuario": "",
    "ds_contrasena": "",
    "ds_dispositivo": "",        # recuerda la verificación en dos pasos
    "ds_sin_verificar": False,
    "ds_recargar_solo": True,    # vuelve a cargar los torrents atascados sin preguntar
    "ocultar_carpetas": False,   # en Descargas, las que solo tienen accesos directos pasan a .enlaces
    "ds_dias_minimos": 7,        # lo que exige el tracker que compartas cada torrent; 0 = nada
    "ds_ratio_minimo": 0,        # o hasta este ratio: el que lo alcanza ya no cuenta como H&R; 0 = solo el tiempo
    "telegram_botones": False,   # elegir desde Telegram lo que no se identifica; necesita un bot solo para esto
    "avisar_version": True,
    "pausar_sin_sitio": True,    # pausa las últimas descargas si no van a caber en su disco
    "papelera_dias": 7,          # lo quitado se puede recuperar durante estos días; 0 = se borra en el momento
    "criterio_versiones": {"quedan": "una", "prefiero": "2160p", "tamano": "grande", "idioma": True, "torrents": False},
    "enlaces_en": "descargas",   # «descargas» o «compartiendo»: dónde se queda lo ya ordenado
    "aviso_semanal": True,       # resumen por Telegram los lunes
    "regla_analizar": False,     # analizar las películas nuevas cada noche
    "regla_4k": False,           # llevar cada noche las 4K a su carpeta del mismo disco
    # Interruptores generales. Lo apagado ni trabaja solo ni sale en los menús.
    "ritmo_activo": False,       # la subida de Download Station, según la hora; en MB/s y 0 = sin límite
    "ritmo_dia": 10,
    "ritmo_noche": 0,
    "ritmo_desde": "01:00",      # la noche
    "ritmo_hasta": "08:00",
    "ritmo_plex": 5,             # mientras alguien ve Plex; aquí 0 = no cambiar nada
    "regla_versiones": False,    # quitar cada noche la versión peor, según tu criterio
    "temporadas_packs": False,   # avisar de las temporadas completas que tienes en capítulos sueltos
    "familia": False,            # la página de lo último que ha llegado, sin contraseña
    "familia_clave": "",         # su dirección, que no se puede adivinar
    "bot_huella": "",            # la del bot de descargas conectado; la clave solo la tiene él
    "bot_nombre": "",
    "enlaces_olvidados": [],
    "descargas_ignoradas": [],   # «no volver a mostrar» en la vista previa: «ruta|tamaño»
    "cruzado": False,            # cross-seed: lo mismo también en tus otros trackers
    "cruzado_auto": False,
    "reglas_limpieza": [],    # «lo borré yo»: ya no salen como problema
    "vista_avanzada": False,     # Torrents y Archivos con todo a la vista
    "modo_lite": False,          # solo ordenar y renombrar, como si lo demás estuviera apagado
    "usar_ordenar": True,        # las tareas programadas
    "usar_torrents": True,       # vigilar y arreglar lo de Download Station; protegerlo se hace siempre
    "usar_archivos": True,       # el menú Archivos
    "usar_registro": False,      # el Registro en el menú, además de en Ajustes
    "archivos_avanzado": False,  # repetidas, versiones, nombres, series…
    "usar_discos": True,         # espacio libre, pausar lo que no cabe, repartir
    "usar_trackers": False,
    "trackers": [],              # [{id, nombre, url, token, dias}]: los que quieras, con UNIT3D
    "espacio_minimo": 5,         # avisar si a un disco le queda menos de este tanto por ciento; 0 = no avisar
    "quien_avisa": "organizador",  # «organizador», «plex» o «nadie»
    "aviso_ficha": True,
    "aviso_torrents": True,      # hasta la 2.23; ahora cada tipo se elige en «avisos»
    "avisos": {},                # {tipo: «ya», «manana» o «no»}; lo que no esté, como en novedades.TIPOS
    "avisos_hora": "09:00",      # cuándo llega lo de «por la mañana»
    "avisos_bot": {},            # {tipo: «novedades» o «descargas»}: por qué bot llega cada aviso
    "version_avisada": "",
    "pausa_hasta": 0,            # nada automático hasta esa hora
    "https_activo": False,
    "https_obligatorio": False,
    "dos_pasos_secreto": "",
    "dos_pasos_repuesto": [],    # huellas de los códigos de repuesto
    "portainer_url": "",
    "portainer_clave": "",
    "portainer_stack": "organizador-medios",
    "portainer_bot": "",         # el stack del bot de descargas, para actualizarlo a la vez
    "avisos_silencio": False,    # de noche no llega nada: se junta con lo de la mañana
    "avisos_callar": "23:00",
    "extras": [],                # partes opcionales que se enseñan en la web
    # Otras fuentes, todas opcionales
    "tvdb_clave": "",
    "tvdb_pin": "",
    "omdb_clave": "",
    "anidb_cliente": "",
    "anidb_version": "1",
    "acoustid_clave": "",
    "acoustid_usuario": "",
    "opensubtitles_clave": "",
    "opensubtitles_usuario": "",
    "opensubtitles_contrasena": "",
    "fuente_peliculas": "tmdb",
    "fuente_series": "tmdb",
    "fuente_anime": "tmdb",
    "fuente_musica": "acoustid",
    "orden_tvdb": "official",    # «official», «dvd» o «absolute»
    "probar_otras_fuentes": False,
    "subtitulos_idiomas": "es",
    "subtitulos_solo_exactos": True,
    "leer_mediainfo": True,
    # Nombres
    "formato_pelicula": PREDETERMINADOS["pelicula"],
    "formato_serie": PREDETERMINADOS["serie"],
    "formato_anime": PREDETERMINADOS["anime"],
    "formato_musica": PREDETERMINADOS["musica"],
    "formato_libro": PREDETERMINADOS["libro"],
    "formato_audiolibro": PREDETERMINADOS["audiolibro"],
    "formato_comic": PREDETERMINADOS["comic"],
    "abs_url": "",               # Audiobookshelf
    "abs_clave": "",
    "libros_internet": True,     # Open Library y Google Books completan lo que no dice el epub
    "isbndb_clave": "",
    "kavita_url": "", "kavita_clave": "", "komga_url": "", "komga_clave": "",
    "cwa_carpeta": "",
    "idioma_luego": {},          # «ahora no» en Sin castellano: clave → hasta cuándo           # carpeta de importación de Calibre-Web Automated
    "smtp_servidor": "", "smtp_puerto": 587, "smtp_usuario": "", "smtp_contrasena": "", "smtp_remitente": "", "lector_correo": "",
    "carpeta_temporada": "Temporada",
    "confianza_minima": 75,
    "tareas": [],
}

log = logging.getLogger("ajustes")
SECRETOS = ("tmdb_clave", "tvdb_clave", "tvdb_pin", "omdb_clave", "acoustid_clave", "acoustid_usuario",
            "opensubtitles_clave", "opensubtitles_contrasena", "isbndb_clave", "kavita_clave", "komga_clave", "abs_clave", "smtp_contrasena", "portainer_clave", "dos_pasos_secreto", "dos_pasos_repuesto", "telegram_token", "plex_token", "ds_contrasena", "ds_dispositivo", "gestor_contrasena")
MODULOS = {"ordenar": "usar_ordenar", "torrents": "usar_torrents", "ficheros": "usar_archivos", "archivos": "archivos_avanzado", "discos": "usar_discos", "trackers": "usar_trackers", "registro": "usar_registro"}
EXTRAS = ("4k", "iso", "libros", "audiolibros", "comics", "anime", "musica", "subtitulos", "fuentes")
DESTINOS = {"destino_peliculas": "de películas", "destino_peliculas_4k": "de películas 4K",
            "destino_series": "de series", "destino_anime": "de anime", "destino_musica": "de música", "destino_iso": "de discos ISO",
            "destino_libros": "de libros", "destino_audiolibros": "de audiolibros", "destino_comics": "de cómics"}

TAREA_INICIAL = {
    "nombre": "Nueva tarea",
    "activa": True,
    "origen": "",
    "destino_peliculas": "",
    "destino_peliculas_4k": "",
    "destino_series": "",
    "destino_anime": "",
    "destino_musica": "",
    "destino_iso": "",           # los .iso de películas y series: Plex no los reproduce
    "destino_libros": "",        # epub, mobi, azw3…: «Autor/Título.epub»
    "destino_audiolibros": "",   # .m4b y carpetas de .mp3
    "destino_comics": "",        # .cbz y .cbr
    "solo_anime": False,         # todo lo que hay en el origen es anime
    "descargar_subtitulos": False,
    "modo": "mover",
    "si_no_enlace": "error",     # enlace duro imposible: «error», «copiar» o «mover_y_enlazar»
    "programacion": {"tipo": "manual", "hora": "03:00", "cada": 15, "unidad": "minutos", "dias": []},
    "espera_minutos": 10,
    "tamano_minimo_mb": 50,
    "solo_seguros": True,
    "elegir_disco": False,       # cada película, a la carpeta de películas del disco con más sitio
    "si_existe": "saltar",       # «saltar» o «renombrar»
    "limpiar_restos": True,
    "notificar": True,
    "actualizar_plex": True,
}


class Configuracion:
    def __init__(self, carpeta: str = DIR_CONFIG):
        self.carpeta = carpeta
        self.ruta = os.path.join(carpeta, "ajustes.json")
        self._lock = threading.RLock()
        os.makedirs(carpeta, exist_ok=True)
        self._datos = copy.deepcopy(AJUSTES_INICIALES)
        if os.path.exists(self.ruta):
            guardado = self._leer()
            self._datos.update(self._migrar(guardado))
            self._datos["tareas"] = [self._completar_tarea(t) for t in self._datos.get("tareas", [])]

    def _leer(self) -> dict:
        """Si los ajustes se estropean, se usa la copia anterior antes que perderlo todo."""
        for ruta in (self.ruta, self.ruta + ".anterior"):
            try:
                with open(ruta, encoding="utf-8") as f:
                    datos = json.load(f)
                if isinstance(datos, dict):
                    return datos
            except FileNotFoundError:
                continue
            except (OSError, ValueError) as e:
                log.error("No se puede leer %s (%s).", os.path.basename(ruta), type(e).__name__)
        # Sin ajustes válidos no se arranca de cero: la web quedaría abierta, sin contraseña.
        raise SystemExit(f"Los ajustes de {self.ruta} están estropeados. Corrígelos o bórralos para empezar de nuevo.")

    @staticmethod
    def _migrar(guardado: dict) -> dict:
        """La versión 1 tenía dos casillas en lugar de formatos: los nombres no deben cambiar."""
        calidad = guardado.pop("incluir_calidad", True)
        titulo = guardado.pop("incluir_titulo_episodio", True)
        if "formato_pelicula" not in guardado and not calidad:
            guardado["formato_pelicula"] = "{ny}/{ny}"
        if "formato_serie" not in guardado and not titulo:
            guardado["formato_serie"] = guardado["formato_anime"] = "{ny}/{carpeta_temporada}/{ny} - {s00e00}"
        url, token = guardado.pop("tracker_url", ""), guardado.pop("tracker_token", "")      # hasta la 2.16 solo había uno
        if url and not guardado.get("trackers"):
            guardado["trackers"] = [{"id": "t1", "nombre": urllib.parse.urlsplit(url).hostname or url, "url": url, "token": token, "dias": None}]
        if "avisos" not in guardado and guardado.get("aviso_torrents") is False:
            guardado["avisos"] = {t: "no" for t in ("torrents", "arreglos", "limpieza")}
        if guardado.get("telegram_botones") and "dudas" not in (guardado.get("avisos") or {}):      # hasta la 2.28 era aparte
            guardado["avisos"] = {**(guardado.get("avisos") or {}), "dudas": "preguntar"}
        if "avisos" not in guardado and guardado.get("aviso_semanal") is False:
            guardado["avisos"] = {"semanal": "no"}
        if guardado.get("trackers") and "usar_trackers" not in guardado:      # quien ya lo usaba lo sigue usando
            guardado["usar_trackers"] = True
        if "extras" not in guardado:  # hasta la 2.1 se enseñaba todo: se queda a la vista lo que se usa
            usa = lambda *campos: any(t.get(c) for t in guardado.get("tareas", []) for c in campos)  # noqa: E731
            otras = any(guardado.get(c) for c in ("tvdb_clave", "omdb_clave", "anidb_cliente", "probar_otras_fuentes")) \
                or any(guardado.get(c, "tmdb") != "tmdb" for c in ("fuente_peliculas", "fuente_series", "fuente_anime"))
            guardado["extras"] = [e for e, si in (("4k", usa("destino_peliculas_4k")), ("anime", usa("destino_anime", "solo_anime")),
                                                  ("musica", usa("destino_musica")), ("subtitulos", usa("descargar_subtitulos")),
                                                  ("fuentes", otras)) if si]
        return guardado

    @staticmethod
    def _completar_tarea(tarea: dict) -> dict:
        completa = copy.deepcopy(TAREA_INICIAL)
        programacion = {**completa["programacion"], **(tarea.get("programacion") or {})}
        if "si_no_enlace" not in tarea and tarea.get("copiar_si_falla"):  # versión 2.0
            completa["si_no_enlace"] = "copiar"
        completa.update(tarea)
        completa.pop("copiar_si_falla", None)
        completa["programacion"] = programacion
        completa.setdefault("id", uuid.uuid4().hex[:10])
        completa.setdefault("creada", time.time())
        return completa

    def _guardar(self) -> None:
        temporal = self.ruta + ".tmp"
        with open(temporal, "w", encoding="utf-8") as f:
            os.fchmod(f.fileno(), 0o600)    # contiene claves
            json.dump(self._datos, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        if os.path.exists(self.ruta):
            os.replace(self.ruta, self.ruta + ".anterior")
        os.replace(temporal, self.ruta)

    def get(self, clave: str, defecto=None):
        with self._lock:
            return copy.deepcopy(self._datos.get(clave, defecto))

    def actualizar(self, cambios: dict) -> None:
        with self._lock:
            for clave, valor in cambios.items():
                if clave in AJUSTES_INICIALES and clave not in ("tareas", "contrasena"):
                    self._datos[clave] = valor
            self._guardar()

    def modulos(self) -> dict[str, bool]:
        lite = self.get("modo_lite")
        return {"lite": bool(lite), **{n: bool(self.get(c)) and (not lite or n == "ordenar") for n, c in MODULOS.items()}}

    def exportar(self) -> dict:
        """Todo, claves incluidas, menos la contraseña de la web."""
        with self._lock:
            return {k: copy.deepcopy(v) for k, v in self._datos.items() if k != "contrasena"}

    def restaurar(self, datos: dict) -> None:
        """Cambia todos los ajustes por los de una copia. La contraseña de la web sigue siendo la actual."""
        nuevos = {**copy.deepcopy(AJUSTES_INICIALES), **{k: v for k, v in self._migrar(dict(datos)).items() if k in AJUSTES_INICIALES}}
        nuevos["tareas"] = [self._completar_tarea(t) for t in nuevos["tareas"]]
        with self._lock:
            nuevos["contrasena"] = self._datos.get("contrasena", "")
            self._datos = nuevos
            self._guardar()

    def poner_contrasena(self, hash_: str, solo_si_falta: bool = False) -> bool:
        with self._lock:
            if solo_si_falta and self._datos.get("contrasena"):
                return False
            self._datos["contrasena"] = hash_
            self._guardar()
            return True

    def publicos(self) -> dict:
        """Ajustes sin secretos completos, para mostrarlos en la web."""
        with self._lock:
            d = {k: copy.deepcopy(v) for k, v in self._datos.items() if k not in ("tareas", "contrasena", "plex_cliente", "bot_huella", "enlaces_olvidados", "descargas_ignoradas", "idioma_luego")}
        for secreto in SECRETOS:
            d[secreto + "_puesta"] = bool(d.get(secreto))
            d[secreto] = ""
        d["trackers"] = [{**{k: v for k, v in t.items() if k != "token"}, "token_puesta": bool(t.get("token"))} for t in d["trackers"]]
        return d

    # ---- Tareas -------------------------------------------------------
    def tareas(self) -> list[dict]:
        with self._lock:
            return copy.deepcopy(self._datos["tareas"])

    def tarea(self, id_: str) -> dict | None:
        return next((t for t in self.tareas() if t["id"] == id_), None)

    def guardar_tarea(self, tarea: dict) -> dict:
        with self._lock:
            tarea = self._completar_tarea({k: v for k, v in tarea.items() if k in TAREA_INICIAL or k in ("id", "creada", "copiar_si_falla")})
            lista = self._datos["tareas"]
            for i, t in enumerate(lista):
                if t["id"] == tarea["id"]:
                    tarea["creada"] = t.get("creada", tarea["creada"])
                    lista[i] = tarea
                    break
            else:
                lista.append(tarea)
            self._guardar()
            return copy.deepcopy(tarea)

    def borrar_tarea(self, id_: str) -> bool:
        with self._lock:
            antes = len(self._datos["tareas"])
            self._datos["tareas"] = [t for t in self._datos["tareas"] if t["id"] != id_]
            self._guardar()
            return len(self._datos["tareas"]) != antes
