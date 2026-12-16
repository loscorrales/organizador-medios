"""Copias de seguridad de los ajustes, las tareas y el historial, en /config/copias."""
from __future__ import annotations

import io
import json
import logging
import os
import re
import sqlite3
import time
import zipfile

from . import __version__, operaciones

log = logging.getLogger("copias")
CADA = 7 * 86400
CUANTAS = 8
MAXIMO = 200 * 1024 * 1024            # descomprimido: un zip manipulado no puede llenar el disco
NOMBRE = re.compile(r"^\d{4}-\d\d-\d\d_\d{6}\.zip$")


class Copias:
    def __init__(self, motor):
        self.motor = motor
        self.carpeta = os.path.join(motor.config.carpeta, "copias")

    def lista(self) -> list[dict]:
        try:
            nombres = sorted((n for n in os.listdir(self.carpeta) if NOMBRE.match(n)), reverse=True)
        except OSError:
            return []
        return [{"nombre": n, "fecha": os.path.getmtime(r), "tamano": os.path.getsize(r)} for n in nombres
                if os.path.isfile(r := os.path.join(self.carpeta, n))]

    def ruta(self, nombre: str) -> str:
        if not NOMBRE.match(nombre) or not os.path.isfile(r := os.path.join(self.carpeta, nombre)):
            raise operaciones.ErrorOperacion("Esa copia no existe.")
        return r

    def crear(self) -> str:
        os.makedirs(self.carpeta, mode=0o700, exist_ok=True)
        momento = time.time()
        while os.path.exists(os.path.join(self.carpeta, nombre := time.strftime("%Y-%m-%d_%H%M%S.zip", time.localtime(momento)))):
            momento += 1
        base, zip_ = os.path.join(self.carpeta, ".historial.db"), os.path.join(self.carpeta, ".nueva")
        try:
            self.motor.historial.copiar_a(base)
            with open(zip_, "wb") as f:
                os.fchmod(f.fileno(), 0o600)      # dentro van las claves
                with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
                    z.writestr("version.txt", __version__)
                    z.writestr("ajustes.json", json.dumps(self.motor.config.exportar(), ensure_ascii=False, indent=2))
                    z.write(base, "historial.db")
                f.flush()
                os.fsync(f.fileno())
            os.replace(zip_, os.path.join(self.carpeta, nombre))
        finally:
            for r in (base, zip_):
                if os.path.exists(r):
                    os.remove(r)
        for vieja in self.lista()[CUANTAS:]:
            os.remove(os.path.join(self.carpeta, vieja["nombre"]))
        log.info("Copia de seguridad guardada: %s", nombre)
        return nombre

    def revisar(self, ahora: float) -> None:
        ultima = self.lista()
        if not ultima or ahora - ultima[0]["fecha"] >= CADA:
            self.crear()

    @staticmethod
    def _abrir(contenido: bytes) -> tuple[dict, bytes]:
        try:
            with zipfile.ZipFile(io.BytesIO(contenido)) as z:
                if sum(i.file_size for i in z.infolist()) > MAXIMO:
                    raise operaciones.ErrorOperacion("Esa copia es demasiado grande.")
                ajustes, historial = json.loads(z.read("ajustes.json")), z.read("historial.db")
        except (zipfile.BadZipFile, KeyError, ValueError, RuntimeError, NotImplementedError, EOFError) as e:
            raise operaciones.ErrorOperacion("Eso no es una copia de seguridad del organizador.") from e
        if not isinstance(ajustes, dict) or not isinstance(ajustes.get("tareas"), list) or not all(isinstance(t, dict) for t in ajustes["tareas"]):
            raise operaciones.ErrorOperacion("Eso no es una copia de seguridad del organizador.")
        return ajustes, historial

    def restaurar(self, contenido: bytes) -> str:
        """Vuelve a esa copia. Antes guarda lo que hay ahora, y devuelve cómo se llama."""
        ajustes, historial = self._abrir(contenido)
        base = os.path.join(self.carpeta, ".restaurar.db")
        if self.motor.en_curso or not self.motor._lock.acquire(timeout=5):
            raise operaciones.ErrorOperacion("Hay una tarea en marcha. Espera a que termine.")
        try:
            anterior = self.crear()
            with open(base, "wb") as f:
                f.write(historial)
            actuales = self.motor.config.exportar()
            self.motor.config.restaurar(ajustes)
            try:
                self.motor.historial.restaurar_de(base)
            except sqlite3.Error:
                self.motor.config.restaurar(actuales)
                raise
        except (TypeError, ValueError, AttributeError) as e:
            raise operaciones.ErrorOperacion("Los ajustes de esa copia no son válidos. No se ha cambiado nada.") from e
        except sqlite3.Error as e:
            raise operaciones.ErrorOperacion("El historial de esa copia está estropeado. No se ha cambiado nada.") from e
        finally:
            self.motor._lock.release()
            if os.path.exists(base):
                os.remove(base)
        log.info("Copia de seguridad restaurada. Lo que había antes está en %s", anterior)
        return anterior
