"""Ajustes y tareas, guardados en /config/ajustes.json."""
from __future__ import annotations

import copy
import json
import os
import threading
import time
import uuid

DIR_CONFIG = os.environ.get("CONFIG_DIR", "/config")

AJUSTES_INICIALES = {
    "tmdb_clave": "",
    "idioma": "es-ES",
    "contrasena": "",            # hash PBKDF2; vacío = falta configurarla
    "telegram_token": "",
    "telegram_chat": "",
    "plex_url": "",
    "plex_token": "",
    "incluir_calidad": True,
    "incluir_titulo_episodio": True,
    "carpeta_temporada": "Temporada",
    "confianza_minima": 75,
    "tareas": [],
}

TAREA_INICIAL = {
    "nombre": "Nueva tarea",
    "activa": True,
    "origen": "",
    "destino_peliculas": "",
    "destino_peliculas_4k": "",
    "destino_series": "",
    "modo": "mover",
    "copiar_si_falla": False,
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
            self._datos.update(guardado)
            self._datos["tareas"] = [self._completar_tarea(t) for t in self._datos.get("tareas", [])]

    @staticmethod
    def _completar_tarea(tarea: dict) -> dict:
        completa = copy.deepcopy(TAREA_INICIAL)
        programacion = {**completa["programacion"], **(tarea.get("programacion") or {})}
        completa.update(tarea)
        completa["programacion"] = programacion
        completa.setdefault("id", uuid.uuid4().hex[:10])
        completa.setdefault("creada", time.time())
        return completa

    def _guardar(self) -> None:
        temporal = self.ruta + ".tmp"
        with open(temporal, "w", encoding="utf-8") as f:
            json.dump(self._datos, f, ensure_ascii=False, indent=2)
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
        for secreto in ("tmdb_clave", "telegram_token", "plex_token"):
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
            tarea = self._completar_tarea({k: v for k, v in tarea.items() if k in TAREA_INICIAL or k in ("id", "creada")})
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
