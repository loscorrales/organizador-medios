"""Guarda una copia de cada .torrent de Download Station, en /config/torrents.

Si se pierde la lista, se vuelven a añadir todos y siguen compartiendo con los
archivos que ya tienes. Llevan tu clave del tracker: no salen del NAS.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import threading
import time
import zipfile

from . import operaciones, resembrar
from .red import ErrorFuente

log = logging.getLogger("respaldo")
POR_PASADA = 25                       # cada 10 minutos, para no cargar el NAS
GUARDAR = 90 * 86400                  # los que ya no están en la lista


class Respaldo:
    def __init__(self, motor):
        self.motor = motor
        self.carpeta = os.path.join(motor.config.carpeta, "torrents")
        self.indice = os.path.join(self.carpeta, "indice.json")
        self._lock, self._fallos = threading.Lock(), {}
        try:
            with open(self.indice, encoding="utf-8") as f:
                self.fichas = dict(json.load(f))
        except (OSError, ValueError, TypeError):
            self.fichas = {}

    @staticmethod
    def clave(titulo: str, tamano: int) -> str:
        return hashlib.sha1(f"{titulo}\0{tamano}".encode("utf-8", "surrogatepass")).hexdigest()[:16]

    def _ruta(self, clave: str) -> str:
        return os.path.join(self.carpeta, clave + ".torrent")

    def _escribir(self, ruta: str, datos: bytes) -> None:
        os.makedirs(self.carpeta, mode=0o700, exist_ok=True)
        with open(os.open(ruta + ".tmp", os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "wb") as f:
            f.write(datos)
        os.replace(ruta + ".tmp", ruta)

    def _guardar(self) -> None:
        self._escribir(self.indice, json.dumps(self.fichas, ensure_ascii=False).encode())

    def revisar(self, ahora: float) -> int:
        """Copia los que falten y apunta cómo están los demás."""
        ds = self.motor.gestor()
        if not ds.configurado or not ds.da_torrent:
            return 0
        torrents, nuevos = ds.torrents(), 0
        if not torrents:
            return 0                              # lista vacía: justo lo que hay que poder recuperar
        with self._lock:
            for t in torrents:
                clave = self.clave(t.titulo, t.tamano)
                if not t.tamano or t.estado == "error" and t.sin_lista and clave not in self.fichas:
                    continue
                f = self.fichas.get(clave)
                if not f or not os.path.isfile(self._ruta(clave)):
                    if nuevos >= POR_PASADA or self._fallos.get(clave, 0) >= 3:
                        continue
                    try:
                        datos = ds.fuente(t.id)
                        resembrar.Ficha(datos)
                    except (ErrorFuente, resembrar.TorrentNoValido) as e:
                        self._fallos[clave] = self._fallos.get(clave, 0) + 1
                        log.info("Sin copia del .torrent de «%s»: %s", t.titulo, e)
                        continue
                    self._escribir(self._ruta(clave), datos)
                    nuevos += 1
                    f = self.fichas[clave] = {"titulo": t.titulo, "tamano": t.tamano}
                f.update(carpeta=t.carpeta, visto=ahora, entero=t.bajado_entero, borrado=t.tracker == "borrado",
                         compartido=t.compartido + self.motor.compartiendo.previos.get(t.titulo, 0))
            for clave in [c for c, f in self.fichas.items() if ahora - f.get("visto", ahora) > GUARDAR]:
                self._olvidar(clave)
            self._guardar()
        if nuevos:
            log.info("Copia de %s .torrent guardada", nuevos)
        return nuevos

    def _olvidar(self, clave: str) -> None:
        self.fichas.pop(clave, None)
        if os.path.exists(self._ruta(clave)):
            os.remove(self._ruta(clave))

    def olvidar(self, titulo: str) -> None:
        """Lo has quitado tú a propósito: no se ofrece volver a ponerlo."""
        with self._lock:
            for clave in [c for c, f in self.fichas.items() if f["titulo"] == titulo]:
                self._olvidar(clave)
            if self.fichas:
                self._guardar()

    def estado(self) -> dict:
        """{guardados, total, faltan: [los que tienen copia y ya no están en Download Station]}."""
        ds = self.motor.gestor()
        torrents = ds.torrents(fresco=True) if ds.configurado else []
        estan = {self.clave(t.titulo, t.tamano) for t in torrents}
        faltan = [{"clave": c, "titulo": f["titulo"], "tamano": f["tamano"], "visto": f.get("visto", 0)} for c, f in self.fichas.items()
                  if c not in estan and f.get("entero") and not f.get("borrado") and os.path.isfile(self._ruta(c))]
        return {"configurado": ds.configurado, "puede": ds.da_torrent, "guardados": len(estan & set(self.fichas)), "total": len(estan), "faltan": sorted(faltan, key=lambda x: x["titulo"].lower())}

    def zip(self) -> bytes:
        salida, usados = io.BytesIO(), set()
        with self._lock, zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
            for clave, f in self.fichas.items():
                if os.path.isfile(self._ruta(clave)):
                    nombre = f["titulo"].replace("/", "_")[:150]
                    nombre = f"{nombre} [{clave[:6]}]" if nombre in usados else nombre
                    usados.add(nombre)
                    z.write(self._ruta(clave), nombre + ".torrent")
        return salida.getvalue()

    # ---- volver a añadir -------------------------------------------------
    def lanzar(self, claves: list[str]) -> int:
        faltan = {x["clave"] for x in self.estado()["faltan"]}
        lista = [c for c in dict.fromkeys(claves) if c in faltan]
        if not lista:
            raise operaciones.ErrorOperacion("Esos torrents ya están en Download Station.")
        self.motor.repetidos.lanzar("compartiendo", lambda: self._todos(lista))
        return len(lista)

    def _todos(self, lista: list[str]) -> None:
        rep, hechos, errores = self.motor.repetidos, 0, []
        rep.resultado = None
        for i, clave in enumerate(lista, 1):
            f = self.fichas[clave]
            rep.progreso = f"{i} de {len(lista)} · {f['titulo']}"
            self.motor.peliculas._hueco_en_ds()
            if rep.parado:
                errores.append("Parado. Los demás siguen guardados.")
                break
            try:
                with open(self._ruta(clave), "rb") as a:
                    self._uno(a.read(), f)
                self.motor.compartiendo.apuntar_total(f["titulo"], int(f.get("compartido") or 0))
                hechos += 1
            except Exception as e:  # noqa: BLE001 - uno que falle no para a los demás
                errores.append(f"{f['titulo']}: {e.strerror if isinstance(e, OSError) else e}")
        rep.resultado = {"hechas": hechos, "liberado": 0, "errores": errores[:20], "texto": f"{hechos} de vuelta en Download Station"}

    def _uno(self, datos: bytes, f: dict) -> None:
        """Si sus archivos siguen en la misma carpeta, basta con añadirlo. Si no, se buscan en los discos."""
        from .motor import raices_permitidas
        v, ds, ficha = self.motor.torrents, self.motor.gestor(), resembrar.Ficha(datos)
        carpeta = v.carpeta_local(f.get("carpeta") or "", raices_permitidas())
        rutas = {i: os.path.join(carpeta, n) for i, (n, _, relleno) in enumerate(ficha.archivos) if not relleno} if carpeta else {}
        if rutas and all(v._bien(r, ficha.archivos[i][1]) and ficha.es(i, r, rutas) is not False for i, r in rutas.items()):
            antes = {t.id for t in ds.torrents(fresco=True)}
            ds.anadir(datos, v._destino_ds(carpeta) or f["carpeta"].strip("/"))
            threading.Thread(target=v.custodiar, args=(antes, ficha.nombre, ficha.total, ficha.total), daemon=True, name="custodia").start()
            return
        carpetas = [c for c in v._carpetas() if os.path.isdir(c)]
        suya = next((c for c in carpetas if carpeta and (carpeta == c or carpeta.startswith(c + os.sep))), carpetas[0] if carpetas else "")
        r = v.resembrar(datos, suya, True, "", "auto", esperar=True)
        if not r.get("anadido"):
            raise operaciones.ErrorOperacion(r.get("aviso") or "Download Station no lo ha aceptado.")
