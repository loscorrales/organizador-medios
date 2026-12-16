"""Ajustes y tareas, guardados en /config/ajustes.json."""
from __future__ import annotations

import copy
import json
import os
import threading
import time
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
    "carpeta_temporada": "Temporada",
    "confianza_minima": 75,
    "tareas": [],
}

SECRETOS = ("tmdb_clave", "tvdb_clave", "tvdb_pin", "omdb_clave", "acoustid_clave", "acoustid_usuario",
            "opensubtitles_clave", "opensubtitles_contrasena", "telegram_token", "plex_token")
DESTINOS = {"destino_peliculas": "de películas", "destino_peliculas_4k": "de películas 4K",
            "destino_series": "de series", "destino_anime": "de anime", "destino_musica": "de música"}

TAREA_INICIAL = {
    "nombre": "Nueva tarea",
    "activa": True,
    "origen": "",
    "destino_peliculas": "",
    "destino_peliculas_4k": "",
    "destino_series": "",
    "destino_anime": "",
    "destino_musica": "",
    "solo_anime": False,         # todo lo que hay en el origen es anime
    "descargar_subtitulos": False,
    "modo": "mover",
    "si_no_enlace": "error",     # enlace duro imposible: «error», «copiar» o «mover_y_enlazar»
    "programacion": {"tipo": "manual", "hora": "03:00", "cada": 15, "unidad": "minutos", "dias": []},
    "espera_minutos": 10,
    "tamano_minimo_mb": 50,
    "solo_seguros": True,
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
            with open(self.ruta, encoding="utf-8") as f:
                guardado = json.load(f)
            self._datos.update(self._migrar(guardado))
            self._datos["tareas"] = [self._completar_tarea(t) for t in self._datos.get("tareas", [])]

    @staticmethod
    def _migrar(guardado: dict) -> dict:
        """La versión 1 tenía dos casillas en lugar de formatos: los nombres no deben cambiar."""
        calidad = guardado.pop("incluir_calidad", True)
        titulo = guardado.pop("incluir_titulo_episodio", True)
        if "formato_pelicula" not in guardado and not calidad:
            guardado["formato_pelicula"] = "{ny}/{ny}"
        if "formato_serie" not in guardado and not titulo:
            guardado["formato_serie"] = guardado["formato_anime"] = "{ny}/{carpeta_temporada}/{ny} - {s00e00}"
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
            json.dump(self._datos, f, ensure_ascii=False, indent=2)
        os.chmod(temporal, 0o600)    # contiene claves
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

    def poner_contrasena(self, hash_: str) -> None:
        with self._lock:
            self._datos["contrasena"] = hash_
            self._guardar()

    def publicos(self) -> dict:
        """Ajustes sin secretos completos, para mostrarlos en la web."""
        with self._lock:
            d = {k: copy.deepcopy(v) for k, v in self._datos.items() if k not in ("tareas", "contrasena")}
        for secreto in SECRETOS:
            d[secreto + "_puesta"] = bool(d.get(secreto))
            d[secreto] = ""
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
