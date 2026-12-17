"""Vídeos repetidos en la biblioteca: los encuentra y quita los que sobran.

Dos nombres del mismo archivo (enlaces duros) no son una repetición: no ocupan
más. Antes de borrar, cada copia se compara entera con la que se queda.
"""
from __future__ import annotations

import hashlib
import html
import logging
import os
import re
import threading

from . import operaciones
from .analizador import EXT_VIDEO
from .red import ErrorFuente

log = logging.getLogger("repetidos")
MINIMO = 50 * 1024 * 1024
MUESTRAS, TROZO = 40, 256 * 1024
BLOQUE = 8 * 1024 * 1024


def huella(ruta: str, tamano: int) -> str:
    h = hashlib.sha1(usedforsecurity=False)
    with open(ruta, "rb") as f:
        for i in range(MUESTRAS):
            f.seek(max(0, tamano - TROZO) * i // (MUESTRAS - 1))
            h.update(f.read(TROZO))
    return h.hexdigest()


def _peor_nombre(ruta: str) -> tuple:
    """Para ordenar: primero el nombre limpio. «Película.1.mkv» es el que dejó otro programa al no poder pisarla."""
    return bool(re.search(r"[.]\d[.]\w+$", ruta)), len(os.path.basename(ruta)), ruta


class Repetidos:
    def __init__(self, motor):
        self.motor = motor
        self.grupos: list[dict] = []
        self.buscado = False
        self.fase = ""                # «buscando», «borrando», «limpiando» o nada
        self.progreso = ""
        self.resultado: dict | None = None
        self._turno = threading.Lock()
        self._parar = threading.Event()

    def estado(self) -> dict:
        return {"fase": self.fase, "progreso": self.progreso, "buscado": self.buscado,
                "grupos": [g for g in self.grupos if f"r:{g['id']}" not in self.motor.peliculas.ignorar],
                "resultado": self.resultado}

    def lanzar(self, fase: str, trabajo) -> None:
        if not self._turno.acquire(blocking=False):
            raise operaciones.ErrorOperacion("Ya hay una búsqueda o una limpieza en marcha.")
        self.fase, self.progreso = fase, ""
        self._parar.clear()

        def correr():
            try:
                trabajo()
            except Exception:  # noqa: BLE001 - que no se quede «en marcha» para siempre
                log.exception("Repetidas")
                self.resultado = {"hechas": 0, "liberado": 0, "errores": ["Error inesperado. Mira el registro."]}
            finally:
                if self.resultado is not None:
                    self.resultado["fase"] = fase      # para enseñarlo solo en su apartado
                self.fase = self.progreso = ""
                self._turno.release()
        threading.Thread(target=correr, daemon=True, name="repetidos").start()

    @property
    def parado(self) -> bool:
        return self._parar.is_set()

    def parar(self) -> None:
        self._parar.set()

    # ---- buscar ----------------------------------------------------------
    def buscar(self) -> None:
        self.lanzar("buscando", self._buscar)

    def _buscar(self) -> None:
        from .motor import raices_permitidas
        self.resultado = None
        origenes = {os.path.abspath(t["origen"]) for t in self.motor.config.tareas() if t.get("origen")}
        por_tamano: dict[int, dict[tuple, str]] = {}
        for base in raices_permitidas():
            for raiz, dirs, archivos in os.walk(base):
                if self._parar.is_set():
                    return
                self.progreso = os.path.basename(raiz)
                dirs[:] = [d for d in dirs if not d.startswith((".", "@", "#")) and os.path.join(raiz, d) not in origenes]
                for nombre in archivos:
                    if os.path.splitext(nombre)[1].lower() not in EXT_VIDEO | {".iso"}:
                        continue
                    ruta = os.path.join(raiz, nombre)
                    try:
                        st = os.lstat(ruta)
                    except OSError:
                        continue
                    if st.st_size >= MINIMO and not os.path.islink(ruta):
                        copias, clave = por_tamano.setdefault(st.st_size, {}), (st.st_dev, st.st_ino)
                        if clave not in copias or _peor_nombre(ruta) < _peor_nombre(copias[clave]):
                            copias[clave] = ruta
        grupos = []
        for tamano, copias in por_tamano.items():
            if len(copias) < 2:
                continue
            iguales: dict[str, list[str]] = {}
            for c in copias.values():
                if self._parar.is_set():
                    return
                self.progreso = os.path.basename(c)
                try:
                    iguales.setdefault(huella(c, tamano), []).append(c)
                except OSError as e:
                    log.warning("No se puede leer %s: %s", c, e.strerror)
            for clave, lista in iguales.items():
                if len(lista) > 1:
                    grupos.append({"id": f"{tamano}-{clave[:12]}", "tamano": tamano, "copias": sorted(lista, key=_peor_nombre)})
        self.grupos = sorted(grupos, key=lambda g: -g["tamano"] * (len(g["copias"]) - 1))
        self.buscado = True

    # ---- borrar ----------------------------------------------------------
    def borrar(self, pedidos: list[dict]) -> int:
        """`pedidos`: [{id, conservar, carpeta}]. Se quitan las demás copias y, si hay carpeta, la que queda se lleva allí."""
        por_id = {g["id"]: g for g in self.grupos}
        trabajos, mudanzas = [], []
        for p in pedidos:
            g = por_id.get(str(p.get("id")))
            if not g or p.get("conservar") not in g["copias"]:
                raise operaciones.ErrorOperacion("La lista ha cambiado. Vuelve a buscar.")
            trabajos += [(g["id"], p["conservar"], c) for c in g["copias"] if c != p["conservar"]]
            if p.get("carpeta"):
                mudanzas.append((p["conservar"], os.path.abspath(str(p["carpeta"]))))
        if not trabajos:
            raise operaciones.ErrorOperacion("No has elegido nada.")
        self.lanzar("borrando", lambda: self._borrar(trabajos, mudanzas))
        return len(trabajos)

    def _borrar(self, trabajos: list[tuple[str, str, str]], mudanzas: list[tuple[str, str]] = ()) -> None:
        hechas, liberado, errores = 0, 0, []
        self.resultado = None
        for i, (id_, conservar, sobra) in enumerate(trabajos, 1):
            if self._parar.is_set():
                errores.append("Parado. Lo que quedaba no se ha tocado.")
                break
            self.progreso = f"{i} de {len(trabajos)} · {os.path.basename(sobra)}"
            try:
                tamano = self.quitar_copia(conservar, sobra)
            except (OSError, operaciones.ErrorOperacion) as e:
                errores.append(f"{os.path.basename(sobra)}: {e.strerror if isinstance(e, OSError) else e}")
                continue
            hechas, liberado = hechas + 1, liberado + tamano
            for g in self.grupos:
                if g["id"] == id_:
                    g["copias"] = [c for c in g["copias"] if c != sobra]
            log.info("Repetida quitada: %s (queda %s)", sobra, conservar)
        self.grupos = [g for g in self.grupos if len(g["copias"]) > 1]
        for ruta, carpeta in mudanzas if not self._parar.is_set() else ():
            self.progreso = f"Moviendo {os.path.basename(ruta)}"
            try:
                self.motor.mover.una(ruta, carpeta)
            except (OSError, ErrorFuente, operaciones.ErrorOperacion) as e:
                errores.append(f"{os.path.basename(ruta)}: {e.strerror if isinstance(e, OSError) else e}")
        texto = f"{hechas} quitada{'' if hechas == 1 else 's'}" + (" · en la papelera" if hechas and self.motor.papelera.dias else f" · {liberado / 1e9:.0f} GB libres")
        self.resultado = {"hechas": hechas, "liberado": liberado, "errores": errores[:20], "texto": texto}
        if hechas and self.motor.config.get("aviso_torrents", True):
            self.motor.novedades.enviar(html.escape(f"🧹 Repetidas: {texto}"))

    def iguales(self, a: str, b: str) -> bool:
        with open(a, "rb") as x, open(b, "rb") as y:
            while True:
                if self._parar.is_set():
                    raise operaciones.ErrorOperacion("parado antes de terminar de comparar; no se ha tocado.")
                p, q = x.read(BLOQUE), y.read(BLOQUE)
                if p != q:
                    return False
                if not p:
                    return True

    def quitar_copia(self, conservar: str, sobra: str) -> int:
        """Quita `sobra` si es idéntica a `conservar`. Los torrents que la usaban siguen teniendo su archivo."""
        from .motor import dentro_de_raices
        for r in (conservar, sobra):
            if os.path.islink(r) or not os.path.isfile(r) or not dentro_de_raices(os.path.realpath(r)):
                raise operaciones.ErrorOperacion("ya no está donde estaba.")
        if os.path.samefile(conservar, sobra):
            raise operaciones.ErrorOperacion("es el mismo archivo con dos nombres; no ocupa más.")
        antes = [os.stat(r) for r in (conservar, sobra)]
        if antes[0].st_size != antes[1].st_size or not self.iguales(conservar, sobra):
            raise operaciones.ErrorOperacion("no son idénticas; no se ha tocado.")
        with self.motor._lock:       # que ninguna tarea mueva nada justo ahora
            ahora = [os.stat(r) for r in (conservar, sobra)]
            if [(s.st_size, s.st_mtime_ns, s.st_ino) for s in antes] != [(s.st_size, s.st_mtime_ns, s.st_ino) for s in ahora]:
                raise operaciones.ErrorOperacion("ha cambiado mientras se comparaba; no se ha tocado.")
            for enlace in self._enlaces_a(sobra):
                operaciones.sustituir_por_enlace(enlace, conservar, duro=False)
            # Si la copia que sobra es la que usa el torrent (enlace duro), se queda ella con el nombre bueno:
            # así se libera el espacio de la otra y el torrent ni se entera.
            papelera, libre = self.motor.papelera, 0
            if ahora[1].st_nlink > 1 and ahora[0].st_nlink == 1 and ahora[0].st_dev == ahora[1].st_dev:
                vieja = f"{conservar}.{os.getpid()}.vieja"
                os.link(conservar, vieja)                 # así `conservar` nunca deja de existir
                try:
                    os.replace(sobra, conservar)
                except OSError:
                    os.remove(vieja)
                    raise
                try:
                    libre = papelera.tirar(vieja, "Repetidas", origen=sobra)
                except OSError:
                    os.remove(vieja)                      # queda otra idéntica: no hace falta guardarla
                    libre = antes[0].st_size
            elif ahora[1].st_nlink > 1:
                os.remove(sobra)                          # sigue en Descargas con su otro nombre
            else:
                libre = papelera.tirar(sobra, "Repetidas")
            self.motor.historial.cambiar_destino(sobra, conservar)
        return libre

    def _enlaces_a(self, ruta: str) -> list[str]:
        real, hallados = os.path.realpath(ruta), []
        for t in self.motor.config.tareas():
            for raiz, _, archivos in os.walk(t.get("origen") or ""):
                hallados += [e for n in archivos if os.path.islink(e := os.path.join(raiz, n)) and os.path.realpath(e) == real]
        return hallados
