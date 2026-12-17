"""Lo que sobra en Descargas: elementos que ningún torrent de Download Station necesita.

Se decide por elementos enteros (un archivo o una carpeta de primer nivel). Si un
torrent usa algo de una carpeta, esa carpeta no se ofrece. Al borrar se vuelve a
comprobar todo, y lo que se da por repetido se compara entero con la biblioteca.
"""
from __future__ import annotations

import logging
import os
import shutil
import time
import unicodedata

from . import operaciones
from .analizador import EXT_SUBTITULOS
from .compartiendo import NOMBRE as COMPARTIENDO
from .red import ErrorFuente
from .repetidos import huella

log = logging.getLogger("limpieza")
RECIENTE = 24 * 3600                  # puede ser algo que se acaba de añadir a mano
GRANDE = 50 * 1024 * 1024
RESTOS = {".nfo", ".txt", ".url", ".jpg", ".jpeg", ".png", ".sfv", ".md5", ".torrent", ".log", ".par2"} | EXT_SUBTITULOS


def _igualar(ruta: str) -> str:
    """Un mismo nombre puede escribirse de dos formas («é» en uno o en dos caracteres)."""
    return unicodedata.normalize("NFC", ruta)


class Limpieza:
    def __init__(self, motor):
        self.motor = motor
        self.recientes = 0            # lo que no se ofrece todavía, para contarlo en la web

    def _edad_minima(self) -> int:
        return max(RECIENTE, int(self.motor.config.get("ds_dias_minimos", 7) or 0) * 86400)

    def _origenes(self) -> list[str]:
        from .motor import dentro_de_raices
        return list(dict.fromkeys(os.path.abspath(t["origen"]) for t in self.motor.config.tareas()
                                  if t.get("origen") and os.path.isdir(t["origen"]) and dentro_de_raices(t["origen"])))

    def _sitios(self) -> list[str]:
        """Descargas y, dentro, Compartiendo: sus elementos se miran uno a uno."""
        return [s for o in self._origenes() for s in (o, os.path.join(o, COMPARTIENDO)) if os.path.isdir(s)]

    def _usados(self) -> tuple[set[str], set[int]]:
        """(rutas que usa algún torrent, tamaños de lo que les falta), en el estado que sean. Sin Download Station no se puede saber: se para."""
        ds = self.motor.gestor()
        if not ds.configurado:
            raise operaciones.ErrorOperacion("Conecta Download Station: sin él no se puede saber qué hace falta para compartir.")
        torrents, usados, perdidos = ds.torrents(fresco=True), set(), set()
        if not torrents:
            raise operaciones.ErrorOperacion("Download Station no enseña ningún torrent con esa cuenta. Por seguridad no se ofrece nada.")
        historial = self.motor.historial.origenes()
        from .motor import raices_permitidas
        for t in torrents:
            carpeta = self.motor.torrents.carpeta_local(t.carpeta, raices_permitidas())
            if not carpeta:                       # no se sabe dónde los tiene: se protege todo lo que ocupe lo mismo
                perdidos |= {n for _, n, _ in t.archivos}
            if carpeta:
                usados.add(_igualar(os.path.join(carpeta, t.titulo)))
            for ruta, tamano in self.motor.torrents.rutas(t, historial):
                usados.add(_igualar(ruta))
                if not os.path.exists(ruta):
                    perdidos.add(tamano)          # quizá está aquí mismo, con otro nombre
        return usados, perdidos

    def _biblioteca(self, origenes: list[str]) -> tuple[dict[tuple[int, int], str], dict[int, list[str]]]:
        from .motor import raices_permitidas
        inodos, tamanos = {}, {}
        for base in raices_permitidas():
            for raiz, dirs, archivos in os.walk(base):
                dirs[:] = [d for d in dirs if not d.startswith((".", "@", "#")) and os.path.join(raiz, d) not in origenes]
                for nombre in archivos:
                    ruta = os.path.join(raiz, nombre)
                    try:
                        st = os.lstat(ruta)
                    except OSError:
                        continue
                    if not os.path.islink(ruta) and st.st_size:
                        inodos[(st.st_dev, st.st_ino)] = ruta
                        if st.st_size >= GRANDE:
                            tamanos.setdefault(st.st_size, []).append(ruta)
        return inodos, tamanos

    @staticmethod
    def _archivos(ruta: str) -> list[str]:
        if os.path.islink(ruta) or not os.path.isdir(ruta):
            return [ruta]
        return [os.path.join(raiz, n) for raiz, dirs, archivos in os.walk(ruta)
                for n in [*archivos, *(d for d in dirs if os.path.islink(os.path.join(raiz, d)))]
                if "@eaDir" not in raiz.split(os.sep)]

    def _ver(self, ruta: str, usos: tuple[set[str], set[int]], inodos: dict, tamanos: dict) -> dict | None:
        """{ruta, tipo, libera, pares}, o None si hace falta o es demasiado reciente.

        tipo: «copia» (está en la biblioteca), «enlace», «restos» o «unica»."""
        archivos = self._archivos(ruta)
        usados, perdidos = usos
        if _igualar(ruta) in usados or any(_igualar(a) in usados for a in archivos) \
                or any(not os.path.islink(a) and os.path.getsize(a) in perdidos for a in archivos):
            return None
        libera, grandes, pares, tipos = 0, 0, {}, set()
        for a in archivos:
            st = os.lstat(a)
            edad = time.time() - max(st.st_mtime, st.st_ctime)
            suelto = not os.path.islink(a) and st.st_nlink == 1
            if edad < (self._edad_minima() if suelto or self._edad_minima() > RECIENTE else 0) and os.path.exists(a):
                self.recientes += 1       # quizá el tracker aún te pide compartirlo
                return None
            if os.path.islink(a):
                tipos.add("enlace")
                continue
            grandes += st.st_size
            igual = inodos.get((st.st_dev, st.st_ino))
            if not igual and st.st_size >= GRANDE and tamanos.get(st.st_size):
                mia = huella(a, st.st_size)
                igual = next((x for x in tamanos[st.st_size] if huella(x, st.st_size) == mia), None)
            if igual:
                tipos.add("copia")
                pares[a] = igual
            else:
                tipos.add("restos" if st.st_size < GRANDE and os.path.splitext(a)[1].lower() in RESTOS else "unica")
            libera += st.st_size if st.st_nlink == 1 else 0
        tipo = next((x for x in ("unica", "copia", "enlace", "restos") if x in tipos), "restos")
        return {"ruta": ruta, "nombre": os.path.basename(ruta), "carpeta": os.path.isdir(ruta) and not os.path.islink(ruta),
                "tipo": tipo, "tamano": grandes, "libera": libera, "pares": pares}

    def revisar(self) -> list[dict]:
        origenes, usados = self._origenes(), self._usados()
        inodos, tamanos = self._biblioteca(origenes)
        salida, self.recientes = [], 0
        for origen in self._sitios():
            for nombre in sorted(os.listdir(origen), key=str.lower):
                if nombre.startswith((".", "@", "#")) or nombre.endswith(".parcial") or origen in origenes and nombre == COMPARTIENDO:
                    continue
                try:
                    r = self._ver(os.path.join(origen, nombre), usados, inodos, tamanos)
                except OSError as e:
                    log.warning("No se puede revisar %s: %s", nombre, e.strerror)
                    continue
                if r:
                    salida.append(r)
        orden = ("copia", "enlace", "restos", "unica")
        return sorted(salida, key=lambda r: (orden.index(r["tipo"]), -r["tamano"]))

    def borrar(self, rutas: list[str], unicas: bool = False) -> None:
        """Borra lo elegido. Lo que es copia única solo se borra si se pide expresamente."""
        sitios = self._sitios()
        if not rutas or any(os.path.dirname(os.path.abspath(r)) not in sitios or os.path.abspath(r) in sitios for r in rutas):
            raise operaciones.ErrorOperacion("No has elegido nada, o algo no está en Descargas.")
        self.motor.repetidos.lanzar("limpiando", lambda: self._borrar(rutas, unicas))

    def _borrar(self, rutas: list[str], unicas: bool) -> None:
        rep, hechas, liberado, errores = self.motor.repetidos, 0, 0, []
        rep.resultado = None
        try:
            inodos, tamanos = self._biblioteca(self._origenes())
            for i, ruta in enumerate(rutas, 1):
                if rep.parado:
                    errores.append("Parado. Lo que quedaba no se ha tocado.")
                    break
                nombre = os.path.basename(ruta)
                rep.progreso = f"{i} de {len(rutas)} · {nombre}"
                try:
                    visto = self._ver(ruta, self._usados(), inodos, tamanos)
                    if not visto:
                        raise operaciones.ErrorOperacion("ahora lo usa un torrent o es reciente; no se ha tocado.")
                    if visto["tipo"] == "unica" and not unicas:
                        raise operaciones.ErrorOperacion("es la única copia; no se ha tocado.")
                    for a, b in visto["pares"].items():
                        if not os.path.samefile(a, b) and not rep.iguales(a, b) and not unicas:
                            raise operaciones.ErrorOperacion("no es idéntico al de la biblioteca; no se ha tocado.")
                    with self.motor._lock:
                        if visto["tipo"] in ("unica", "restos"):       # no está en ningún otro sitio: se puede recuperar
                            visto["libera"] = min(visto["libera"], self.motor.papelera.tirar(ruta, "Descargas"))
                        else:
                            shutil.rmtree(ruta) if visto["carpeta"] else os.remove(ruta)
                except (OSError, operaciones.ErrorOperacion) as e:
                    errores.append(f"{nombre}: {e.strerror if isinstance(e, OSError) else e}")
                    continue
                hechas, liberado = hechas + 1, liberado + visto["libera"]
                log.info("Quitado de Descargas (%s): %s", visto["tipo"], ruta)
        except ErrorFuente as e:
            errores.append(str(e))
        rep.resultado = {"hechas": hechas, "liberado": liberado, "errores": errores[:20]}
