"""Vigila los torrents de Download Station y rescata los que se quedaron sin archivo.

Un torrent solo comparte si cada archivo sigue en su ruta con su contenido
exacto. Aquí se calcula esa ruta, se busca el archivo en la biblioteca por su
tamaño exacto en bytes y se vuelve a enlazar. Nunca se borra ni se mueve nada.
"""
from __future__ import annotations

import logging
import os
import threading
import time

from . import enlaces, operaciones
from .analizador import EXT_AUDIO, EXT_SUBTITULOS, EXT_VIDEO
from .descargas import Indice, Torrent
from .red import ErrorFuente

log = logging.getLogger("torrents")
MINIMO_SEGURO = 20 * 1024 * 1024     # por debajo, el tamaño no basta para identificar un archivo
MAX_REINTENTOS = 3


class Vigilante:
    def __init__(self, motor):
        self.motor = motor
        self.estado: dict | None = None             # resumen para la portada
        self._previos: dict[str, str] = {}
        self._reintentos: dict[str, int] = {}
        self._avisados: set[str] = set()
        self._turno = threading.Lock()

    # ---- rutas -----------------------------------------------------------
    @staticmethod
    def carpeta_local(destino: str, raices: list[str]) -> str | None:
        """Download Station dice «Disco5/Descargas»; aquí es «/volume5/Disco5/Descargas»."""
        destino = destino.strip("/")
        if not destino or ".." in destino.split("/"):
            return None
        for raiz in raices:
            posibles = [os.path.join(raiz, destino)]
            if os.path.basename(raiz) == destino.split("/")[0]:
                posibles.append(os.path.join(os.path.dirname(raiz), destino))
            for p in posibles:
                if os.path.isdir(p):
                    return p
        return None

    def rutas(self, t: Torrent, conocidas: dict[tuple[str, int], list[str]] | None = None) -> list[tuple[str, int]]:
        """(ruta donde Download Station espera cada archivo, tamaño)."""
        from .motor import raices_permitidas
        carpeta = self.carpeta_local(t.carpeta, raices_permitidas())
        if not carpeta:
            return []
        salida = []
        for nombre, tamano, _ in t.archivos:
            if nombre.startswith("/") or ".." in nombre.split("/"):
                continue
            posibles = [os.path.join(carpeta, nombre), os.path.join(carpeta, t.titulo.replace("/", "_"), nombre)]
            ruta = next((p for p in posibles if os.path.lexists(p)), None)
            if not ruta:  # si lo movimos nosotros, el historial sabe dónde estaba
                antes = [o for o in (conocidas or {}).get((os.path.basename(nombre), tamano), [])
                         if o.startswith(carpeta + os.sep)]
                ruta = antes[0] if antes else None
            if not ruta:
                en_carpeta = len(t.archivos) > 1 and "/" not in nombre or os.path.isdir(posibles[1].rsplit("/", 1)[0])
                ruta = posibles[1] if en_carpeta else posibles[0]
            salida.append((ruta, tamano))
        return salida

    @staticmethod
    def _bien(ruta: str, tamano: int) -> bool:
        try:
            return os.path.getsize(ruta) == tamano
        except OSError:
            return False

    def _por_tamano(self, buscados: set[int]) -> dict[int, list[str]]:
        """Recorre las bibliotecas una sola vez, buscando esos tamaños."""
        from .configuracion import DESTINOS
        hallados: dict[int, list[str]] = {}
        bases = {t[c] for t in self.motor.config.tareas() for c in DESTINOS if t.get(c)}
        bases = [b for b in bases if not any(b != o and b.startswith(o + os.sep) for o in bases)]
        for base in bases if buscados else []:
            for raiz, dirs, archivos in os.walk(base):
                dirs[:] = [d for d in dirs if not d.startswith((".", "@", "#"))]
                for nombre in archivos:
                    if os.path.splitext(nombre)[1].lower() not in EXT_VIDEO | EXT_AUDIO | EXT_SUBTITULOS:
                        continue
                    ruta = os.path.join(raiz, nombre)
                    try:
                        st = os.lstat(ruta)
                    except OSError:
                        continue
                    if st.st_size in buscados and not os.path.islink(ruta):
                        hallados.setdefault(st.st_size, []).append(ruta)
        return hallados

    # ---- lista para la web -----------------------------------------------
    def lista(self, fresco: bool = True) -> dict:
        ds = self.motor.download_station()
        if not ds.configurado:
            return {"configurado": False}
        torrents = ds.torrents(fresco=fresco)
        historial = self.motor.historial.origenes()
        sin_ver = {t.id for t in torrents if not self.rutas(t)}
        faltan = {t.id: f for t in torrents if t.completo
                  if (f := [(r, n) for r, n in self.rutas(t, historial) if not self._bien(r, n)])}
        biblioteca = self._por_tamano({n for f in faltan.values() for _, n in f})
        grupos: dict[str, list] = {"descargando": [], "compartiendo": [], "problemas": []}
        for t in torrents:
            d = t.a_dict()
            d["visible"] = t.id not in sin_ver
            if t.id in faltan:
                d["faltan"] = [self._falta(r, n, historial, biblioteca) for r, n in faltan[t.id]]
                d["rescatable"] = any(f["candidatos"] for f in d["faltan"])
                grupos["problemas"].append(d)
            elif t.estado == "error" or (t.completo and t.estado in ("finished", "paused")):
                d["faltan"], d["rescatable"] = [], False
                grupos["problemas"].append(d)
            elif t.completo:
                grupos["compartiendo"].append(d)
            else:
                grupos["descargando"].append(d)
        self._resumir(grupos)
        return {"configurado": True, **grupos}

    def _falta(self, ruta: str, tamano: int, historial: dict, biblioteca: dict) -> dict:
        ext = os.path.splitext(ruta)[1].lower()
        mismos = [c for c in biblioteca.get(tamano, []) if os.path.splitext(c)[1].lower() == ext]
        # Lo que movió esta aplicación es seguro; lo demás, solo si es grande y no hay dudas.
        propio = [c for c in mismos if c in historial.get(("destinos", ruta), [])]
        seguro = bool(propio) or (len(mismos) == 1 and tamano >= MINIMO_SEGURO)
        return {"ruta": ruta, "nombre": os.path.basename(ruta), "tamano": tamano, "candidatos": propio or mismos[:8],
                "seguro": seguro}

    def _resumir(self, grupos: dict) -> None:
        self.estado = {"compartiendo": len(grupos["compartiendo"]), "descargando": len(grupos["descargando"]),
                       "parados": len(grupos["problemas"]), "visto": time.time()}

    # ---- rescate ---------------------------------------------------------
    def rescatar(self, id_: str, elegidos: dict[str, str] | None = None) -> dict:
        """Vuelve a enlazar lo que falta y reanuda el torrent. `elegidos`: ruta → archivo."""
        from .motor import ErrorTarea, dentro_de_raices
        if not self.motor._lock.acquire(blocking=False):
            raise ErrorTarea("Hay una tarea en marcha; espera a que termine.")
        try:
            t = next((x for x in self.lista()["problemas"] if x["id"] == id_), None)
            if not t:
                raise operaciones.ErrorOperacion("Ese torrent ya no tiene problemas.")
            hechos, pendientes = 0, []
            for f in t["faltan"]:
                archivo = (elegidos or {}).get(f["ruta"]) or (f["candidatos"][0] if f["seguro"] and f["candidatos"] else None)
                if not archivo or archivo not in f["candidatos"]:
                    pendientes.append(f["nombre"])
                    continue
                if not dentro_de_raices(f["ruta"]):
                    raise operaciones.ErrorOperacion("La carpeta de ese torrent está fuera de las permitidas.")
                if os.path.lexists(f["ruta"]) and not os.path.islink(f["ruta"]):
                    # Hay algo con otro tamaño (por ejemplo, una descarga a medias): no se pisa.
                    pendientes.append(f["nombre"])
                    continue
                modo = enlaces.reparar({"origen": f["ruta"], "destino": archivo,
                                        "accion": "enlace_duro" if enlaces.mismo_disco(f["ruta"], archivo) else "acceso_directo"})
                self.motor.historial.enlace_reparado(f["ruta"], archivo, modo, f["tamano"])
                hechos += 1
            reanudado, aviso = False, ""
            if not pendientes:
                try:
                    self.motor.download_station().reanudar([id_])
                    reanudado = True
                except ErrorFuente as e:
                    aviso = str(e)
            return {"hechos": hechos, "pendientes": pendientes, "reanudado": reanudado, "aviso": aviso}
        finally:
            self.motor._lock.release()

    def reanudar(self, ids: list[str]) -> None:
        """Solo los que tienen todos sus archivos: si falta alguno, volvería a descargarlo."""
        datos = self.lista()
        rotos = {t["id"] for t in datos["problemas"] if t["faltan"]}
        if {t["id"] for t in datos["problemas"] if not t["visible"]} & set(ids):
            raise operaciones.ErrorOperacion("Su carpeta no está montada en el contenedor y no se puede comprobar que tenga "
                                             "sus archivos. Compruébalo y reanúdalo desde Download Station.")
        if rotos & set(ids):
            raise operaciones.ErrorOperacion("A ese torrent le faltan archivos. Rescátalo primero.")
        self.motor.download_station().reanudar(ids)

    # ---- vigilancia automática -------------------------------------------
    def vigilar(self) -> list[str]:
        """Arregla lo seguro y devuelve los avisos nuevos."""
        if not self._turno.acquire(blocking=False):
            return []
        try:
            return self._vigilar()
        finally:
            self._turno.release()

    def _vigilar(self) -> list[str]:
        mensajes = []
        rotos = [p for p in self.motor.revisar_enlaces(solo_historial=True) if p["estado"] == "roto"]
        arreglables = [p["origen"] for p in rotos if p["accion"]]
        if arreglables:
            try:
                r = self.motor.reparar_enlaces(arreglables)
                log.info("Enlaces reparados solos: %s", r["hechos"])
            except Exception as e:  # noqa: BLE001 - hay otra tarea: se hará en la próxima vuelta
                log.info("Enlaces pendientes de reparar: %s", e)
        for p in rotos:
            if not p["accion"] and p["origen"] not in self._avisados:
                self._avisados.add(p["origen"])
                mensajes.append(f"«{os.path.basename(p['origen'])}» ya no lleva a ningún archivo. {p['motivo']}")
        ds = self.motor.download_station()
        if not ds.configurado:
            self.estado = None
            return mensajes
        try:
            datos = self.lista()
        except ErrorFuente as e:
            self.estado = {"error": str(e)}
            return mensajes
        nuestros = Indice(ds.torrents())
        propios = {t.id for (nombre, tamano) in self.motor.historial.origenes() if nombre != "destinos"
                   for t in nuestros.de(nombre, tamano)}
        reanudar = []
        for t in datos["problemas"]:
            antes, id_ = self._previos.get(t["id"]), t["id"]
            if t["estado"] == "error" and t["visible"] and not t["faltan"] and (id_ in propios or antes == "seeding") \
                    and self._reintentos.get(id_, 0) < MAX_REINTENTOS:
                self._reintentos[id_] = self._reintentos.get(id_, 0) + 1
                reanudar.append(id_)
            elif id_ not in self._avisados and antes == "seeding" and t["estado"] != "paused":
                self._avisados.add(id_)
                motivo = "le falta algún archivo en Descargas" if t["faltan"] else \
                    "Download Station lo da por terminado (revisa el límite de ratio o de tiempo en Ajustes → BT)" \
                    if t["estado"] == "finished" else f"error: {t['error'] or 'desconocido'}"
                mensajes.append(f"«{t['titulo']}» ha dejado de compartir: {motivo}.")
        for t in datos["compartiendo"]:
            self._reintentos.pop(t["id"], None)
            self._avisados.discard(t["id"])
        self._previos = {t["id"]: t["estado"] for g in ("compartiendo", "descargando", "problemas") for t in datos[g]}
        if reanudar:
            try:
                ds.reanudar(reanudar)
                log.info("Torrents reanudados: %s", len(reanudar))
            except ErrorFuente as e:
                log.warning("%s", e)
        return mensajes
