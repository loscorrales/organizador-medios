"""Comprobaciones de que todo está en su sitio: carpetas montadas y con permiso, espacio para los ajustes y el
gestor de torrents. Se hacen al arrancar y cada hora; lo que falle sale en Inicio, dicho claro."""
from __future__ import annotations

import logging
import os
import shutil
import tempfile

from .configuracion import DESTINOS
from .red import ErrorFuente

log = logging.getLogger("salud")
NOMBRES = {"origen": "Descargas", "destino_peliculas": "Películas", "destino_peliculas_4k": "Películas 4K", "destino_series": "Series",
           "destino_anime": "Anime", "destino_musica": "Música", "destino_iso": "Discos .iso"}


class Salud:
    def __init__(self, motor):
        self.motor, self.problemas = motor, []

    def _escribible(self, carpeta: str) -> bool:
        try:
            with tempfile.NamedTemporaryFile(dir=carpeta, prefix=".prueba-organizador-"):
                return True
        except OSError:
            return False

    def comprobar(self) -> list[dict]:
        from .motor import raices_permitidas
        problemas, config, vistos = [], self.motor.config, set()
        poner = lambda texto, ir="ajustes": problemas.append({"texto": texto, "ir": ir})  # noqa: E731
        if not self._escribible(config.carpeta):
            poner("No se pueden guardar los ajustes: la carpeta /config no tiene permiso de escritura")
        elif shutil.disk_usage(config.carpeta).free < 200 * 1024 ** 2:
            poner("Casi no queda sitio para los ajustes y el historial")
        if not any(os.path.isdir(r) and os.listdir(r) for r in raices_permitidas()):
            poner("No se ve ningún disco: revisa los volúmenes del contenedor")
        for t in config.tareas():
            if not t.get("activa", True):
                continue
            for campo in ("origen", *DESTINOS):
                ruta = t.get(campo)
                if not ruta or ruta in vistos:
                    continue
                vistos.add(ruta)
                nombre = f"«{t['nombre']}»: la carpeta de {NOMBRES.get(campo, campo)}"
                if not os.path.isdir(ruta):
                    poner(f"{nombre} no existe o el disco no está montado")
                elif not self._escribible(ruta):
                    poner(f"{nombre} no tiene permiso de escritura")
        ds = self.motor.gestor()
        if ds.configurado and config.modulos()["torrents"]:
            try:
                ds.torrents()
            except ErrorFuente as e:
                poner(str(e).rstrip(".") + " (" + self.motor.nombre_gestor + ")", "ajuste:gestor")
        nuevos = [p["texto"] for p in problemas if p["texto"] not in {x["texto"] for x in self.problemas}]
        for texto in nuevos:
            log.warning("Comprobación: %s", texto)
        if self.problemas and not problemas:
            log.info("Comprobación: todo en orden otra vez")
        self.problemas = problemas
        return problemas
