"""Opción: guardar lo ya ordenado en «Descargas/Compartiendo», para que Descargas quede despejada.

Download Station no sabe cambiar de carpeta un torrent terminado, así que se
quita la tarea y se añade otra vez con su mismo .torrent y la carpeta nueva. Va
de uno en uno: hasta que uno no vuelve a compartir no se toca el siguiente, y si
algo no sale como debe, se para y avisa.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid

from . import operaciones, resembrar
from .analizador import EXT_AUDIO, EXT_VIDEO
from .red import ErrorFuente
from .torrents import COMPARTIENDO as NOMBRE

log = logging.getLogger("compartiendo")


class Compartiendo:
    PAUSA = 4

    def __init__(self, motor):
        self.motor = motor
        self.ruta = os.path.join(motor.config.carpeta, "compartiendo.json")
        self.en_curso = ""
        try:
            with open(self.ruta, encoding="utf-8") as f:
                datos = json.load(f)
            self.previos, self.error = dict(datos.get("previos") or {}), str(datos.get("error") or "")
            self.subidos = dict(datos.get("subidos") or {})
        except (OSError, ValueError, AttributeError):
            self.previos, self.error, self.subidos = {}, "", {}

    @property
    def activo(self) -> bool:
        return self.motor.config.get("enlaces_en", "descargas") == "compartiendo"

    def _guardar(self) -> None:
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"previos": self.previos, "error": self.error, "subidos": self.subidos}, f, ensure_ascii=False)
        os.replace(self.ruta + ".tmp", self.ruta)

    def apuntar(self, titulo: str, segundos: int) -> None:
        """Al volver a añadir un torrent, Download Station empieza a contar de cero: se recuerda lo que llevaba."""
        self.previos[titulo] = self.previos.get(titulo, 0) + segundos
        self._guardar()

    def apuntar_total(self, titulo: str, segundos: int) -> None:
        """Lo que llevaba en total, al recuperarlo de una copia."""
        self.previos[titulo] = max(self.previos.get(titulo, 0), segundos)
        self._guardar()

    def apuntar_subido(self, titulo: str, cuanto: int) -> None:
        """Lo subido en otro gestor: cuenta para el ratio que pide el tracker."""
        self.subidos[titulo] = max(self.subidos.get(titulo, 0), cuanto)
        self._guardar()

    def apuntar_menos(self, titulo: str, segundos: int, subido: int) -> None:
        self.previos[titulo], self.subidos[titulo] = min(self.previos.get(titulo, 0), segundos), min(self.subidos.get(titulo, 0), subido)
        self._guardar()

    def olvidar_subido(self, titulo: str) -> None:
        if self.subidos.pop(titulo, None) is not None:
            self._guardar()

    def reintentar(self) -> None:
        self.error = ""
        self._guardar()

    def carpeta(self, descargas: str) -> str:
        """Dónde va lo que se vincula ahora."""
        if not self.activo:
            return descargas
        destino = os.path.join(descargas, NOMBRE)
        os.makedirs(destino, exist_ok=True)
        return destino

    def _parar(self, mensaje: str) -> None:
        self.error = mensaje
        self._guardar()
        log.warning("Compartiendo: %s", mensaje)
        self.motor.novedades.enviar("⚠️ <b>Compartiendo</b>\n" + mensaje.replace("&", "&amp;").replace("<", "&lt;")
                                    + "\nNo se moverá ningún torrent más hasta que lo revises en Ajustes.", tipo="torrents")

    def pendientes(self) -> list:
        """Torrents ya ordenados que siguen sueltos en Descargas."""
        from .motor import raices_permitidas
        vigilante, historial = self.motor.torrents, self.motor.historial.origenes()
        origenes, salida = {os.path.abspath(c) for c in vigilante._carpetas()}, []
        for t in self.motor.gestor().torrents():
            carpeta = vigilante.carpeta_local(t.carpeta, raices_permitidas())
            if t.estado != "seeding" or t.sin_lista or not carpeta or os.path.abspath(carpeta) not in origenes:
                continue
            rutas = vigilante.rutas(t, historial)
            medios = [(r, n) for r, n in rutas if os.path.splitext(r)[1].lower() in EXT_VIDEO | EXT_AUDIO]
            if rutas and medios and all(vigilante._bien(r, n) for r, n in rutas) \
                    and all(os.path.islink(r) or self.motor.historial.ya_procesado(r, n) for r, n in medios):
                salida.append(t)
        return salida

    def simular(self) -> list[dict]:
        """Qué torrents pasarían a la carpeta, sin tocar nada."""
        ds, salida = self.motor.gestor(), []
        for t in self.pendientes():
            linea = {"nombre": t.titulo, "texto": f"Pasa a {NOMBRE} · Download Station lo verifica entero ({t.tamano / 1024 ** 3:.0f} GB)", "problema": ""}
            try:
                if resembrar.Ficha(ds.fuente(t.id)).nombre != t.titulo:
                    linea["problema"] = "no se reconoce cómo está guardado; se quedaría donde está."
            except (ErrorFuente, resembrar.TorrentNoValido) as e:
                linea["problema"] = str(e)
            salida.append(linea)
        return salida

    def avanzar(self) -> None:
        """Pasa el siguiente, si el anterior ya comparte y Download Station no está verificando nada."""
        if not self.activo or not self.motor.gestor().da_torrent or self.error or self.en_curso or self.motor.en_curso:
            return
        if any(t.estado == "hash_checking" for t in self.motor.gestor().torrents(fresco=True)):
            return
        siguiente = next(iter(self.pendientes()), None)
        if siguiente:
            self.pasar(siguiente)

    def pasar(self, t) -> None:
        from .motor import raices_permitidas
        ds, vigilante = self.motor.gestor(), self.motor.torrents
        datos = ds.fuente(t.id)
        try:
            ficha = resembrar.Ficha(datos)
        except resembrar.TorrentNoValido as e:
            return self._parar(f"«{t.titulo}»: {e}")
        if not self.motor._lock.acquire(blocking=False):
            return None
        hechos: list[tuple[str, str]] = []
        copia = os.path.join(self.motor.config.carpeta, f"pendiente-{uuid.uuid4().hex[:8]}.torrent")
        try:
            vieja = vigilante.carpeta_local(t.carpeta, raices_permitidas())
            nueva = self.carpeta(vieja)
            destino = vigilante._destino_ds(nueva)
            rutas = [(os.path.join(vieja, n), os.path.join(nueva, n)) for n, _, relleno in ficha.archivos if not relleno]
            if not destino or ficha.nombre != t.titulo or not all(os.path.isfile(a) for a, _ in rutas):
                return self._parar(f"«{t.titulo}»: no se reconoce cómo está guardado. No se ha tocado.")
            if any(os.path.lexists(b) for _, b in rutas):
                return self._parar(f"«{t.titulo}»: en {NOMBRE} ya hay algo con ese nombre. No se ha tocado.")
            with open(os.open(copia, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "wb") as f:
                f.write(datos)
            self.en_curso = t.titulo
            ds.quitar(t.id)
            time.sleep(self.PAUSA)
            try:
                for a, b in rutas:
                    self._llevar(a, b)
                    hechos.append((a, b))
                antes = {x.id for x in ds.torrents(fresco=True)}
                ds.anadir(datos, destino)
            except (OSError, ErrorFuente, operaciones.ErrorOperacion) as e:
                for a, b in reversed(hechos):
                    self._llevar(b, a)
                if not all(os.path.isfile(a) for a, _ in rutas):      # añadirla ahora la volvería a descargar
                    return self._parar(f"«{t.titulo}»: Download Station ha borrado archivos al quitar la tarea. Tu biblioteca está bien. Su "
                                       f".torrent está en la carpeta de ajustes: {os.path.basename(copia)}.")
                ds.anadir(datos, vigilante._destino_ds(vieja) or t.carpeta.strip("/"))       # como estaba
                os.remove(copia)
                return self._parar(f"«{t.titulo}»: {e}. Se ha dejado como estaba.")
            for a, b in rutas:
                self.motor.historial.cambiar_origen(a, b)
            for carpeta in {os.path.dirname(a) for a, _ in rutas}:
                operaciones.borrar_vacias(carpeta, vieja)
            self.apuntar(t.titulo, t.compartido)
            os.remove(copia)
            log.info("%s: %s", NOMBRE, t.titulo)
        except (OSError, ErrorFuente) as e:
            resto = f" Su .torrent está en la carpeta de ajustes: {os.path.basename(copia)}." if os.path.exists(copia) else ""
            return self._parar(f"«{t.titulo}»: {e}.{resto}")
        finally:
            self.motor._lock.release()
            if self.error:
                self.en_curso = ""
        threading.Thread(target=self._esperar, args=(antes, ficha), daemon=True, name="compartiendo").start()
        return None

    def _esperar(self, antes: set[str], ficha) -> None:
        try:
            como = self.motor.torrents.custodiar(antes, ficha.nombre, ficha.total, ficha.total)
            if como not in ("compartiendo", "casi"):
                self._parar(f"«{ficha.nombre}» no ha vuelto a compartir después de pasarlo a {NOMBRE}.")
        finally:
            self.en_curso = ""

    @staticmethod
    def _llevar(a: str, b: str) -> None:
        """Cambia de sitio un archivo o un acceso directo (que se rehace: su ruta es relativa)."""
        os.makedirs(os.path.dirname(b), exist_ok=True)
        if os.path.islink(a):
            real = os.path.realpath(a)
            operaciones.sustituir_por_enlace(b, real, duro=False)
            os.remove(a)
        else:
            os.rename(a, b)
