"""Vigila los torrents de Download Station y rescata los que se quedaron sin archivo.

Un torrent solo comparte si cada archivo sigue en su ruta con su contenido
exacto. Aquí se calcula esa ruta, se busca el archivo en la biblioteca por su
tamaño exacto en bytes y se vuelve a enlazar. Nunca se borra ni se mueve nada.
"""
from __future__ import annotations

import html
import logging
import os
import stat
import threading
import time
import urllib.parse
import uuid

from . import recorrido, enlaces, ocultas, operaciones, resembrar
from .analizador import EXT_AUDIO, EXT_SUBTITULOS, EXT_VIDEO, analizar
from .comparar import normalizar
from .descargas import Indice, Torrent
from .novedades import Arreglo, Borrado, Parado
from .red import ErrorFuente

log = logging.getLogger("torrents")
COMPARTIENDO = "Compartiendo"
MINIMO_SEGURO = 20 * 1024 * 1024     # por debajo, el tamaño no basta para identificar un archivo
MAX_REINTENTOS = 3
INDICE_VALE = 1800                   # segundos que se aprovecha el recorrido de todos los discos (repetirlo cuesta poco)
SIN_SUBIR = 6 * 3600
TOPE_REHACER = 120                   # segundos por vuelta
MAX_RECARGAS = 2                     # por torrent: si vuelve a atascarse, lo decide una persona
MINIMO_SOLTAR = 3 * 86400            # aunque no se haya indicado el tiempo del tracker
MUCHAS_SEMILLAS = 10
FORMAS = ("auto", "enlace_duro", "acceso_directo", "copiar")


class Vigilante:
    PAUSA_RECARGA = 4

    def __init__(self, motor):
        self.motor = motor
        self.estado: dict | None = None             # resumen para la portada
        self._previos: dict[str, str] = {}
        self._reintentos: dict[str, int] = {}
        self._avisados: set[str] = set()
        self._en_riesgo: dict[str, int] = {}
        self._perdidos: set[str] = set()
        self._discos: tuple[float, dict[int, list[str]]] = (0, {})
        self._titulos: tuple[float, dict[tuple, str]] = (-1, {})
        self._arreglados: set[str] = set()
        self._recargas: dict[str, int] = {}
        self._consultas = 0
        self._subido: tuple[int, float, bool] = (-1, 0.0, False)   # (total, desde cuándo, si ya se ha dicho)
        self._vistos: dict[str, str] | None = None  # estado de cada uno en el último vistazo
        self.avisos_gestor: list[str] = []
        self._sin_arreglo: set[str] = set()         # borrados cuyo archivo no es seguro: lo decide una persona
        self._terminados: set[str] = set()          # «finalizados» que ya se han reanudado una vez
        self._trackers: dict[str, str] = {}
        self._fichas: dict[str, resembrar.Ficha | None] = {}
        self._fuera: tuple[float, list[str]] = (0, [])
        self.proceso = ""                           # copia en marcha o cómo acabó la última
        self._notas: dict[str, str] = {}            # id → lo que hay que contar en la lista
        self._turno = threading.Lock()

    # ---- rutas -----------------------------------------------------------
    @staticmethod
    def carpeta_local(destino: str, raices: list[str]) -> str | None:
        """Download Station dice «Datos/Descargas»; aquí es «/volume2/Datos/Descargas»."""
        if os.path.isabs(destino) and ".." not in destino.split("/") and os.path.isdir(destino) \
                and any(destino == r or destino.startswith(r.rstrip(os.sep) + os.sep) for r in raices):
            return destino.rstrip("/") or "/"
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
                en_carpeta = not nombre.startswith(t.titulo + "/") if "/" in nombre else \
                    len(t.archivos) > 1 or os.path.isdir(posibles[1].rsplit("/", 1)[0])
                ruta = posibles[1] if en_carpeta else posibles[0]
            salida.append((ruta, tamano))
        return salida

    @staticmethod
    def _bien(ruta: str, tamano: int) -> bool:
        try:
            return os.path.getsize(ruta) == tamano
        except OSError:
            return False

    def _por_tamano(self, buscados: set[int], todo: bool = False, ademas: str = "") -> dict[int, list[str]]:
        """Recorre las bibliotecas una sola vez, buscando esos tamaños. `todo`: también Descargas y cualquier extensión."""
        from .configuracion import DESTINOS
        hallados: dict[int, list[str]] = {}
        campos = (*DESTINOS, "origen") if todo else DESTINOS
        bases = {t[c] for t in self.motor.config.tareas() for c in campos if t.get(c)} | ({ademas} if ademas else set())
        bases = [b for b in bases if not any(b != o and b.startswith(o + os.sep) for o in bases)]
        for base in bases if buscados else []:
            for raiz, dirs, archivos in os.walk(base):
                dirs[:] = [d for d in dirs if not d.startswith((".", "@", "#"))]
                for nombre in archivos:
                    if not todo and os.path.splitext(nombre)[1].lower() not in EXT_VIDEO | EXT_AUDIO | EXT_SUBTITULOS | {".iso"}:
                        continue
                    ruta = os.path.join(raiz, nombre)
                    try:
                        st = os.lstat(ruta)
                    except OSError:
                        continue
                    if st.st_size in buscados and not os.path.islink(ruta):
                        hallados.setdefault(st.st_size, []).append(ruta)
        return hallados

    def _en_discos(self, buscados: set[int]) -> dict[int, list[str]]:
        """Busca en todos los discos montados: la película pudo acabar en otro, fuera de las carpetas de las tareas."""
        from .motor import raices_permitidas
        if not buscados:
            return {}
        if not self._discos[0] or time.monotonic() - self._discos[0] > INDICE_VALE:
            indice: dict[int, list[str]] = {}
            vistos: dict[tuple[int, int], str] = {}
            descargas = tuple(os.path.abspath(c) + os.sep for c in self._carpetas())
            for base in raices_permitidas():
                for ruta, tamano, dev, ino in recorrido.archivos(base, EXT_VIDEO | EXT_AUDIO | {".iso"}, siempre=descargas):
                    if tamano < MINIMO_SEGURO:
                        continue
                    # Con enlaces duros es un solo archivo: se prefiere su nombre de la biblioteca.
                    otro, lista = vistos.get((dev, ino)), indice.setdefault(tamano, [])
                    if not otro:
                        lista.append(ruta)
                    elif otro.startswith(descargas) and not ruta.startswith(descargas):
                        lista[lista.index(otro)] = ruta
                    else:
                        continue
                    vistos[(dev, ino)] = ruta
            self._discos = (time.monotonic(), indice)
        return {n: r for n in buscados if (r := [x for x in self._discos[1].get(n, []) if self._bien(x, n)])}

    def _falta_alguno(self, t: Torrent, historial: dict) -> list[tuple[str, int]]:
        rutas = self.rutas(t, historial)
        if t.sin_lista and rutas and os.path.isdir(rutas[0][0]):
            return []      # es una carpeta y no se sabe qué debería contener: no se inventa nada
        return [(r, n) for r, n in rutas if not self._bien(r, n)]

    # ---- lista para la web -----------------------------------------------
    def lista(self, fresco: bool = True, buscar: bool = False) -> dict:
        """`buscar`: recorre otra vez todos los discos en lugar de usar el último recorrido."""
        if buscar:
            self._discos = (0, {})
        ds = self.motor.gestor()
        if not ds.configurado:
            return {"configurado": False}
        torrents = ds.torrents(fresco=fresco)
        historial = self.motor.historial.origenes()
        sin_ver = {t.id for t in torrents if not self.rutas(t)}
        faltan = {t.id: f for t in torrents if t.bajado_entero
                  if (f := self._falta_alguno(t, historial))}
        tamanos = {n for f in faltan.values() for _, n in f}
        biblioteca = self._por_tamano(tamanos)
        biblioteca |= self._en_discos(tamanos - set(biblioteca))
        muertos = {n for t in torrents if t.tracker == "borrado" for _, n, _ in t.archivos}
        discos = self._en_discos(tamanos | muertos)
        grupos: dict[str, list] = {"descargando": [], "compartiendo": [], "problemas": []}
        for t in torrents:
            d = t.a_dict()
            d["visible"] = t.id not in sin_ver
            d["nota"] = self._notas.get(t.id, "")
            d["repetido"] = t.repetido
            d["eliminable"] = t.tracker == "borrado"
            d["pendiente"] = self.pendiente(t)
            if t.id in faltan:
                d["faltan"] = [self._falta(r, n, historial, biblioteca) for r, n in faltan[t.id]]
                d["rescatable"] = any(f["candidatos"] for f in d["faltan"])
                d["eliminable"] = d["eliminable"] or d["visible"] and not d["rescatable"]
                grupos["problemas"].append(d)
            elif t.tracker == "borrado":
                d["faltan"], d["rescatable"] = [], False
                grupos["problemas"].append(d)
            elif t.estado == "error" or (t.completo and t.estado in ("finished", "paused")):
                d["faltan"], d["rescatable"] = [], False
                grupos["problemas"].append(d)
            elif t.completo:
                self._notas.pop(t.id, None)
                grupos["compartiendo"].append(d)
            else:
                grupos["descargando"].append(d)
            if "faltan" in d and (d["faltan"] or t.tracker == "borrado"):
                d["archivo"] = self._situacion(t, d, historial, discos)
                if t.tracker == "borrado":
                    d["rescatable"] = False        # enlazarlo no sirve: el tracker no lo admite
        self._resumir(grupos)
        return {"configurado": True, **grupos, "carpetas": self._carpetas(), "proceso": self.proceso, "fuera": self._sin_montar()}

    def tracker_de(self, t: Torrent) -> dict | None:
        """Cuál de tus trackers es. El que anuncia suele ser otra máquina del mismo dominio."""
        dominio = lambda m: ".".join(m.lower().split(".")[-2:])  # noqa: E731
        suyos = {dominio(m) for m in t.maquinas}
        return next((x for x in self.motor.config.get("trackers", []) if dominio(urllib.parse.urlsplit(x["url"]).hostname or "") in suyos), None)

    def minimos(self, t: Torrent) -> tuple[int, float]:
        """(días, ratio) que exige su tracker para no contar como H&R. El de cada tracker manda sobre el general."""
        suyo = self.tracker_de(t) or {}
        c = self.motor.config
        dias = suyo["dias"] if suyo.get("dias") is not None else c.get("ds_dias_minimos", 7)
        ratio = suyo["ratio"] if suyo.get("ratio") is not None else c.get("ds_ratio_minimo", 0)
        return int(dias or 0), float(ratio or 0)

    def pendiente(self, t: Torrent) -> int:
        """Segundos que faltan para cumplir el tiempo mínimo del tracker (protección contra H&R).
        Nada si ya lo ha borrado el tracker o si ha llegado al ratio que le libra."""
        dias, ratio = self.minimos(t)
        if t.tracker == "borrado" or not t.bajado_entero or (ratio and t.tamano and (t.subido + self.motor.compartiendo.subidos.get(t.titulo, 0)) / t.tamano >= ratio):
            return 0
        llevaba = self.motor.compartiendo.previos.get(t.titulo, 0)
        return max(0, dias * 86400 - t.compartido - llevaba)

    def _situacion(self, t: Torrent, d: dict, historial: dict, discos: dict[int, list[str]]) -> dict:
        """¿Tienes el archivo de ese torrent? {estado, donde}, para decidir con conocimiento si quitarlo.

        estado: «tienes», «descargas» (solo ahí), «dudoso», «parte», «otra» (versión), «no», «medias» o «sin_ver»."""
        if not t.bajado_entero:
            return {"estado": "medias", "donde": ""}
        if not d["visible"]:
            return {"estado": "sin_ver", "donde": ""}
        rutas = self.rutas(t, historial)
        if t.sin_lista and os.path.isdir(rutas[0][0]):
            return {"estado": "descargas", "donde": rutas[0][0]}
        rutas = [x for x in rutas if x[1] >= MINIMO_SEGURO] or rutas       # lo que importa es el vídeo, no el .nfo
        faltan, sitios, dudas = {f["ruta"]: f for f in d["faltan"]}, [], False
        for ruta, tamano in rutas:
            if self._bien(ruta, tamano):
                real = os.path.realpath(ruta)      # con un enlace duro se enseña su nombre de la biblioteca
                sitios.append(next((x for x in discos.get(tamano, []) if os.path.samefile(x, real)), real))
            elif ruta in faltan and faltan[ruta]["candidatos"]:
                sitios.append(faltan[ruta]["candidatos"][0])
                dudas = dudas or not faltan[ruta]["seguro"]
        if not sitios:
            otra = self._por_titulo(t.titulo)
            return {"estado": "otra" if otra else "no", "donde": otra}
        donde = sitios[0] if len(rutas) == 1 else os.path.dirname(sitios[0])
        if len(sitios) < len(rutas):
            return {"estado": "parte", "donde": donde}
        carpetas = tuple(os.path.realpath(c) + os.sep for c in self._carpetas())
        solo_descargas = any(s.startswith(carpetas) for s in sitios)
        return {"estado": "dudoso" if dudas else "descargas" if solo_descargas else "tienes", "donde": donde}

    @staticmethod
    def _clave_titulo(nombre: str) -> tuple | None:
        a = analizar(nombre)
        if a.tipo == "serie":
            return (normalizar(a.titulo), a.temporada, *a.episodios) if a.titulo and a.episodios else None
        return (normalizar(a.titulo), a.anio) if a.titulo and a.anio else None

    def _por_titulo(self, titulo: str) -> str:
        """Otra versión de lo mismo: coincide el título y el año (o el episodio), aunque no el archivo."""
        if self._titulos[0] != self._discos[0]:
            nombres = {}
            for ruta in (r for lista in self._discos[1].values() for r in lista):
                if clave := self._clave_titulo(os.path.basename(ruta)):
                    nombres.setdefault(clave, ruta)
            self._titulos = (self._discos[0], nombres)
        ruta = self._titulos[1].get(self._clave_titulo(titulo), "")
        return ruta if ruta and os.path.exists(ruta) else ""

    def _sin_montar(self) -> list[str]:
        """Carpetas compartidas del NAS en las que no se puede buscar."""
        if not self._fuera[0] or time.monotonic() - self._fuera[0] > 3600:
            try:
                fuera = [r for r in self.motor.gestor().compartidas() if not os.path.isdir(r)]
            except ErrorFuente:
                fuera = []
            self._fuera = (time.monotonic(), fuera)
        return self._fuera[1]

    def _contenido(self, id_: str, ruta: str, archivo: str) -> bool | None:
        """¿`archivo` es el que el torrent espera en `ruta`? Con las huellas de su .torrent; None si no se puede saber."""
        if self.motor.historial.intacto(ruta, archivo, os.path.getsize(archivo)):
            return True
        if id_ not in self._fichas:
            if len(self._fichas) > 300:
                self._fichas.clear()
            try:
                self._fichas[id_] = resembrar.Ficha(self.motor.gestor().fuente(id_))
            except (ErrorFuente, resembrar.TorrentNoValido):
                self._fichas[id_] = None
        ficha = self._fichas[id_]
        if not ficha:
            return None
        tamano = os.path.getsize(archivo)
        for i, (nombre, n, relleno) in enumerate(ficha.archivos):
            if not relleno and n == tamano and os.path.basename(nombre) == os.path.basename(ruta):
                return ficha.es(i, archivo, {})
        return None

    def quitar(self, ids: list[str]) -> dict:
        """Quita de Download Station los torrents que ya no tienen archivo o que el tracker ha borrado."""
        datos, hechos, errores = {t["id"]: t for t in self.lista()["problemas"]}, 0, []
        ds = self.motor.gestor()
        rutas = {t.id: self.rutas(t) for t in ds.torrents()}
        for id_ in ids:
            t = datos.get(id_)
            if not t or not t["eliminable"]:
                errores.append(f"{t['titulo'] if t else 'Un torrent'}: ya no hace falta quitarlo.")
                continue
            if t["pendiente"]:
                errores.append(f"{t['titulo']}: aún no ha cumplido el tiempo mínimo de tu tracker.")
                continue
            try:
                ds.quitar(id_)
            except ErrorFuente as e:
                errores.append(f"{t['titulo']}: {e}")
                continue
            hechos += 1
            self.motor.compartiendo.previos.pop(t["titulo"], None)
            self.motor.respaldo.olvidar(t["titulo"])
            log.info("Quitado de Download Station: %s", t["titulo"])
            for ruta, _ in rutas.get(id_, []):     # el acceso directo que no lleva a ningún sitio tampoco sirve ya
                if os.path.islink(ruta) and not os.path.exists(ruta):
                    try:
                        os.remove(ruta)
                    except OSError as e:
                        log.warning("No se pudo quitar %s: %s", ruta, e.strerror)
        return {"hechos": hechos, "errores": errores[:20]}

    def ayuda_ratio(self) -> dict:
        """Cuáles te suben el ratio (los piden y sois pocos) y cuáles ya no aportan: han cumplido, nadie los pide y sobran semillas."""
        mantener, sobran, unicas = [], [], 0
        for t in self.motor.gestor().torrents():
            if t.estado != "seeding" or t.tracker != "bien" or not t.tamano:
                continue
            semillas, piden = t.semillas or 0, max(0, t.piden)
            x = {"id": t.id, "titulo": t.titulo, "tamano": t.tamano, "semillas": t.semillas, "piden": piden, "ratio": round(t.subido / t.tamano, 2)}
            unicas += t.semillas is not None and semillas <= 1
            if piden and semillas <= 20 or t.semillas is not None and semillas <= 1:
                mantener.append({**x, "puntos": round((piden + (.5 if semillas <= 1 else 0)) / max(1, semillas) * min(4, t.tamano / 1e10 + .5), 3)})
            elif not piden and semillas >= MUCHAS_SEMILLAS and not self.pendiente(t):
                sobran.append({**x, "libera": self._libera(t)})
        return {"mantener": sorted(mantener, key=lambda x: -x["puntos"])[:30], "sobran": sorted(sobran, key=lambda x: (-x["libera"], -x["tamano"]))[:30], "total_sobran": len(sobran), "unicas": unicas,
                "libera": sum(x["libera"] for x in sobran)}

    def _libera(self, t: Torrent) -> int:
        """Lo que de verdad ganarías: un acceso directo o un enlace duro a la biblioteca no ocupa nada."""
        total = 0
        for ruta, _ in self.rutas(t):
            try:
                e = os.lstat(ruta)
            except OSError:
                continue
            total += e.st_size if stat.S_ISREG(e.st_mode) and e.st_nlink == 1 else 0
        return total

    # ---- dejar de compartir ----------------------------------------------
    def soltables(self) -> list[dict]:
        """Los que ya han cumplido, han devuelto lo que bajaron y tienen muchas semillas: nadie los echará en falta."""
        salida = []
        for t in self.motor.gestor().torrents(fresco=True):
            llevaba = t.compartido + self.motor.compartiendo.previos.get(t.titulo, 0)
            if t.estado != "seeding" or t.tracker != "bien" or self.pendiente(t) or llevaba < MINIMO_SOLTAR or not t.tamano \
                    or t.subido < t.tamano or (t.semillas or 0) < MUCHAS_SEMILLAS:
                continue
            salida.append({"id": t.id, "titulo": t.titulo, "tamano": t.tamano, "ratio": round(t.subido / t.tamano, 2), "semillas": t.semillas,
                           "dias": llevaba // 86400, "libera": self._libera(t)})
        return sorted(salida, key=lambda x: (-x["libera"], -x["semillas"]))

    def soltar(self, ids: list[str]) -> dict:
        """Los quita de Download Station y borra sus accesos directos de Descargas. Los archivos no se tocan."""
        buenos, ds, hechos, errores = {x["id"]: x for x in self.soltables()}, self.motor.gestor(), 0, []
        rutas = {t.id: self.rutas(t) for t in ds.torrents()}
        for id_ in ids:
            x = buenos.get(id_)
            if not x:
                errores.append("Uno ya no cumple las condiciones; no se ha quitado.")
                continue
            try:
                ds.quitar(id_)
            except ErrorFuente as e:
                errores.append(f"{x['titulo']}: {e}")
                continue
            hechos += 1
            self.motor.compartiendo.previos.pop(x["titulo"], None)
            self.motor.respaldo.olvidar(x["titulo"])
            log.info("Deja de compartirse: %s", x["titulo"])
            for ruta, _ in rutas.get(id_, []):
                try:
                    if os.path.islink(ruta):
                        os.remove(ruta)
                        operaciones.borrar_vacias(os.path.dirname(ruta), next((c for c in self._carpetas() if ruta.startswith(c + os.sep)), None))
                except OSError as e:
                    log.warning("No se pudo quitar %s: %s", ruta, e.strerror)
        return {"hechos": hechos, "errores": errores[:20]}

    def _carpetas(self) -> list[str]:
        return list(dict.fromkeys(t["origen"] for t in self.motor.config.tareas() if t.get("origen")))

    # ---- volver a compartir ----------------------------------------------
    def _vincular(self, ruta: str, archivo: str, forma: str, tamano: int) -> None:
        """Pone en `ruta` (donde lo espera el torrent) el archivo de la biblioteca, de la forma elegida."""
        if forma not in FORMAS:
            raise operaciones.ErrorOperacion("Elige cómo vincularlo.")
        if forma == "auto":
            modo = enlaces.reparar({"origen": ruta, "destino": archivo,
                                    "accion": "enlace_duro" if enlaces.mismo_disco(ruta, archivo) else "acceso_directo"})
        else:
            modo = {"acceso_directo": "mover_y_enlazar"}.get(forma, forma)
            if os.path.lexists(ruta) and not os.path.islink(ruta):
                raise operaciones.ErrorOperacion("Ya hay un archivo normal en Descargas con ese nombre.")
            try:
                os.makedirs(os.path.dirname(ruta), exist_ok=True)
                if forma == "copiar":
                    operaciones.copiar_seguro(archivo, ruta)
                else:
                    operaciones.sustituir_por_enlace(ruta, archivo, duro=forma == "enlace_duro")
            except OSError as e:
                if forma == "enlace_duro" and e.errno in operaciones.SIN_ENLACE_DURO:
                    raise operaciones.ErrorOperacion("No se puede crear un enlace duro: están en discos o carpetas compartidas "
                                                     "distintos. Elige acceso directo o copia.") from e
                raise operaciones._explicar(e, "vincular el archivo") from e
        self.motor.historial.enlace_reparado(ruta, archivo, modo, tamano)

    def _hacer(self, nombre: str, forma: str, trabajo, esperar: bool = False) -> dict:
        """Los enlaces son inmediatos; una copia puede tardar mucho y sigue en segundo plano."""
        from .motor import ErrorTarea
        # En una tanda se espera el turno: si no, se saltaría los que coincidan con una tarea programada.
        if not self.motor._lock.acquire(timeout=1800 if esperar else 0):
            raise ErrorTarea("Hay una tarea en marcha; espera a que termine.")
        if forma != "copiar" or esperar:
            try:
                return trabajo()
            finally:
                self.motor._lock.release()

        def copiar():
            try:
                r = trabajo()
                self.proceso = f"«{nombre}»: {r['aviso']}" if r.get("aviso") else ""
            except Exception as e:  # noqa: BLE001 - se cuenta en la web
                log.warning("Copia: %s", e)
                self.proceso = f"«{nombre}»: {e}"
            finally:
                self.motor._lock.release()
        self.proceso = f"Copiando «{nombre}» a Descargas. Se compartirá al terminar."
        threading.Thread(target=copiar, daemon=True, name="copia").start()
        return {"en_curso": True}

    @staticmethod
    def _archivo_elegido(ruta: str) -> str:
        from .motor import dentro_de_raices
        ruta = os.path.realpath(ruta)
        if not dentro_de_raices(ruta) or not os.path.exists(ruta):
            raise operaciones.ErrorOperacion("Ese archivo no existe o está fuera de las carpetas permitidas.")
        return ruta

    def _destino_ds(self, carpeta: str) -> str | None:
        """«/volume2/Datos/Descargas» → «Datos/Descargas», como lo escribe Download Station."""
        from .motor import raices_permitidas
        raices = raices_permitidas()
        g = self.motor.gestor()
        if g.absoluto:                        # sin nada que lo confirme no se adivina: descargaría en otro sitio
            return carpeta if g.rutas or any(self.carpeta_local(t.carpeta, raices) for t in g.torrents()) else None
        if os.path.basename(carpeta) == COMPARTIENDO and (encima := self._destino_ds(os.path.dirname(carpeta))):
            return f"{encima}/{COMPARTIENDO}"       # la carpeta es nueva: se sabe por la de Descargas
        for t in self.motor.gestor().torrents():
            if t.carpeta and self.carpeta_local(t.carpeta, raices) == carpeta:
                return t.carpeta.strip("/")
        for raiz in raices:
            if carpeta == raiz or carpeta.startswith(raiz + os.sep):
                for base in (os.path.dirname(raiz), raiz):
                    destino = os.path.relpath(carpeta, base)
                    if destino != "." and base != "/" and self.carpeta_local(destino, raices) == carpeta:
                        return destino
        return None

    def resembrar(self, datos: bytes, carpeta: str, aplicar: bool = False, buscar_en: str = "",
                  forma: str = "auto", esperar: bool = False, cruzado: bool = False) -> dict:
        """Busca en el NAS los archivos de un .torrent; con `aplicar`, los vincula y lo añade a Download Station.

        `buscar_en`: un archivo o una carpeta elegidos a mano. También se comprueban con las huellas."""
        from .motor import dentro_de_raices
        if forma not in FORMAS:
            raise operaciones.ErrorOperacion("Elige cómo vincularlo.")
        ficha = resembrar.Ficha(datos)
        carpeta = os.path.abspath(carpeta)
        if carpeta not in self._carpetas() or not dentro_de_raices(carpeta) or not os.path.isdir(carpeta):
            raise operaciones.ErrorOperacion("Elige la carpeta de Descargas de una de tus tareas.")
        carpeta = self.motor.compartiendo.carpeta(carpeta)
        ds = self.motor.gestor()
        tamanos = sorted(n for _, n, r in ficha.archivos if not r)
        for t in [] if cruzado else ds.torrents(fresco=True):      # en cross-seed, el otro es justo el que se aprovecha
            if t.titulo == ficha.nombre or sorted(a[1] for a in t.archivos) == tamanos and t.tamano == ficha.total:
                raise operaciones.ErrorOperacion("Ese torrent ya está en Download Station. Búscalo en la lista: si le falta "
                                                 "el archivo, vincúlalo en Archivos → Sin vincular; si está parado, «Reanudar».")
        elegido = self._archivo_elegido(buscar_en) if buscar_en else ""
        es_archivo = os.path.isfile(elegido)
        if es_archivo and os.path.getsize(elegido) not in tamanos:
            raise operaciones.ErrorOperacion("Ese archivo no es el del torrent: no ocupa lo mismo.")
        hallados = self._por_tamano({n for n in tamanos if n}, todo=True, ademas="" if es_archivo else elegido)
        hallados |= self._en_discos(set(tamanos) - set(hallados))
        if es_archivo:
            hallados[os.path.getsize(elegido)] = [elegido] if len(tamanos) == 1 else \
                [elegido, *(x for x in hallados.get(os.path.getsize(elegido), []) if x != elegido)]
        rutas, distintos = ficha.emparejar(hallados)
        faltan = [i for i, (_, n, relleno) in enumerate(ficha.archivos) if i not in rutas and n and not relleno]
        sin = sum(ficha.archivos[i][1] for i in faltan)
        ocupados = [ficha.archivos[i][0] for i in rutas if self._ocupado(os.path.join(carpeta, ficha.archivos[i][0]), rutas[i])]
        ocupados += [ficha.archivos[i][0] for i in faltan if os.path.lexists(os.path.join(carpeta, ficha.archivos[i][0]))]
        motivo = ""
        if not rutas:
            motivo = "El archivo está, pero no es igual que el del torrent: es otra versión o se ha modificado." if distintos \
                else "No está en tus carpetas. Si lo tienes en otro sitio, elígelo tú."
        elif sin > resembrar.MAX_FALTA:
            motivo = "Falta una parte y Download Station la volvería a descargar."
        elif ocupados:
            motivo = f"En Descargas ya hay otro archivo llamado «{os.path.basename(ocupados[0])}»."
        r = {"nombre": ficha.nombre, "tamano": ficha.total, "posible": not motivo, "motivo": motivo, "falta": sin,
             "duro": all(enlaces.mismo_disco(os.path.join(carpeta, ficha.archivos[i][0]), a) for i, a in rutas.items()),
             "archivos": [{"nombre": os.path.basename(n), "tamano": t, "encontrado": rutas.get(i),
                           "distinto": i in distintos} for i, (n, t, relleno) in enumerate(ficha.archivos) if not relleno][:300]}
        if not aplicar:
            return r
        if motivo:
            raise operaciones.ErrorOperacion(motivo)
        destino = self._destino_ds(carpeta)
        if not destino:
            raise operaciones.ErrorOperacion("No se puede saber cómo se llama esa carpeta en Download Station. Escríbelo en Ajustes → Conexiones → Gestor de torrents → Más opciones.")

        def trabajo() -> dict:
            for i, archivo in rutas.items():
                ruta = os.path.join(carpeta, ficha.archivos[i][0])
                if not dentro_de_raices(os.path.realpath(os.path.dirname(ruta))):
                    raise operaciones.ErrorOperacion("La ruta de ese torrent sale de las carpetas permitidas.")
                if os.path.exists(ruta):
                    continue
                self._vincular(ruta, archivo, forma, ficha.archivos[i][1])
            try:
                antes = {t.id for t in ds.torrents(fresco=True)}
                ds.anadir(datos, destino)
            except ErrorFuente as e:
                return {"anadido": False, "aviso": f"{e} Los archivos ya están en su sitio: añade el .torrent a mano en "
                                                   f"Download Station con destino «{destino}»."}
            threading.Thread(target=self.custodiar, args=(antes, ficha.nombre, ficha.total, ficha.total - sin), daemon=True,
                             name="custodia").start()
            return {"anadido": True, "aviso": ""}
        return {**r, **self._hacer(ficha.nombre, forma, trabajo, esperar)}

    def recargar(self, id_: str) -> dict:
        """Para un torrent atascado con sus archivos bien: quita la tarea y la añade otra vez con su propio .torrent."""
        from .motor import ErrorTarea, raices_permitidas
        if not self.motor._lock.acquire(blocking=False):
            raise ErrorTarea("Hay una tarea en marcha; espera a que termine.")
        try:
            ds = self.motor.gestor()
            t = next((x for x in ds.torrents(fresco=True) if x.id == id_), None)
            if not t or t.estado not in ("error", "finished"):
                raise operaciones.ErrorOperacion("Ese torrent ya no está parado.")
            datos = ds.fuente(id_)
            ficha = resembrar.Ficha(datos)
            carpeta = self.carpeta_local(t.carpeta, raices_permitidas())
            if not carpeta or ficha.nombre != t.titulo:
                raise operaciones.ErrorOperacion("No se puede comprobar ese torrent: su carpeta o su nombre no coinciden.")
            rutas = {i: os.path.join(carpeta, n) for i, (n, _, relleno) in enumerate(ficha.archivos) if not relleno}
            if not all(self._bien(r, ficha.archivos[i][1]) and ficha.es(i, r, rutas) is not False for i, r in rutas.items()):
                raise operaciones.ErrorOperacion("Sus archivos no están completos en Descargas. No se ha tocado nada.")
            # Copia hasta que vuelva a estar en la lista: sin ella no se podría repetir.
            copia = os.path.join(self.motor.config.carpeta, f"pendiente-{uuid.uuid4().hex[:8]}.torrent")
            with open(os.open(copia, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "wb") as f:
                f.write(datos)
            ds.quitar(id_)
            time.sleep(self.PAUSA_RECARGA)
            if not all(os.path.isfile(r) for r in rutas.values()):
                raise operaciones.ErrorOperacion("Download Station ha borrado archivos al quitar la tarea. Usa «Volver a compartir» "
                                                 f"con {os.path.basename(copia)}, que está en la carpeta de ajustes.")
            antes = {x.id for x in ds.torrents(fresco=True)}
            try:
                ds.anadir(datos, self._destino_ds(carpeta) or t.carpeta.strip("/"))
            except ErrorFuente as e:
                raise operaciones.ErrorOperacion(f"{e} La tarea ya se ha quitado; añádela con {os.path.basename(copia)}, que está "
                                                 "en la carpeta de ajustes.") from e
            os.remove(copia)
            self.motor.compartiendo.apuntar(t.titulo, t.compartido)   # la tarea nueva cuenta desde cero
            threading.Thread(target=self.custodiar, args=(antes, ficha.nombre, ficha.total, ficha.total), daemon=True,
                             name="custodia").start()
            return {"ok": True}
        finally:
            self.motor._lock.release()

    @staticmethod
    def _ocupado(ruta: str, archivo: str) -> bool:
        return os.path.lexists(ruta) and not (os.path.exists(ruta) and os.path.samefile(ruta, archivo))

    def custodiar(self, antes: set[str], nombre: str, total: int, tenemos: int, pausa: float = 2, limite: float = 6 * 3600) -> str:
        """Mientras Download Station lo verifica: si se pone a descargar lo que ya está, lo pausa.

        Descargarlo otra vez gastaría ratio y escribiría sobre el archivo de la biblioteca."""
        ds, fin, sospechas = self.motor.gestor(), time.monotonic() + limite, 0
        while time.monotonic() < fin:
            try:
                t = next((x for x in ds.torrents(fresco=True) if x.id not in antes
                          and (x.titulo == nombre or x.tamano == total)), None)
                if t and t.estado in ("seeding", "finished"):
                    self._notas.pop(t.id, None)
                    return "compartiendo"
                if t and t.estado == "downloading":
                    if t.bajado >= tenemos * 0.97:
                        return "casi"                     # solo le faltan extras pequeños
                    sospechas += 1
                    if sospechas >= 2 or t.bajado or t.velocidad:
                        ds.pausar([t.id])
                        self._notas[t.id] = ("En pausa para no gastar ratio: Download Station no ha reconocido los archivos y "
                                             "los estaba descargando otra vez.")
                        self.motor.novedades.enviar("⚠️ <b>Torrents</b>\n" + html.escape(f"«{nombre}»: {self._notas[t.id]}"), tipo="torrents")
                        return "pausado"
                else:
                    sospechas = 0
            except ErrorFuente as e:
                log.warning("%s", e)
            time.sleep(pausa)
        return "sin saber"

    def _falta(self, ruta: str, tamano: int, historial: dict, biblioteca: dict) -> dict:
        ext = os.path.splitext(ruta)[1].lower()
        mismos = [c for c in biblioteca.get(tamano, []) if os.path.splitext(c)[1].lower() == ext]
        # Lo que movió esta aplicación es seguro; lo demás, solo si es grande y no hay dudas.
        propio = [c for c in mismos if c in historial.get(("destinos", ruta), [])]
        seguro = bool(propio) or (len(mismos) == 1 and tamano >= MINIMO_SEGURO)
        return {"ruta": ruta, "nombre": os.path.basename(ruta), "tamano": tamano, "candidatos": propio or mismos[:8],
                "seguro": seguro, "propio": bool(propio)}

    def _resumir(self, grupos: dict) -> None:
        self.estado = {"sin_archivo": sum(bool(t["faltan"] or t["tracker"] == "borrado") for t in grupos["problemas"]),
                       "compartiendo": len(grupos["compartiendo"]), "descargando": len(grupos["descargando"]),
                       "parados": len(grupos["problemas"]), "visto": time.time()}

    # ---- rescate ---------------------------------------------------------
    def rescatar_todos(self) -> dict:
        """Los que no ofrecen dudas, con una sola consulta a Download Station."""
        lista = [t for t in self.lista()["problemas"] if t["rescatable"] and all(f["seguro"] for f in t["faltan"])]
        hechos, errores = 0, []
        for t in lista:
            try:
                r = self.rescatar(t["id"], t=t)
                hechos += not r["pendientes"]
                if r["aviso"]:
                    errores.append(f"{t['titulo']}: {r['aviso']}")
            except operaciones.ErrorOperacion as e:
                errores.append(f"{t['titulo']}: {e}")
        return {"hechos": hechos, "total": len(lista), "errores": errores[:20]}

    def rescatar(self, id_: str, elegidos: dict[str, str] | None = None, forma: str = "auto", t: dict | None = None,
                 esperar: bool = False) -> dict:
        """Vuelve a vincular lo que falta y reanuda el torrent. `elegidos`: ruta → archivo, aunque no sea candidato."""
        from .motor import dentro_de_raices
        t = t or next((x for x in self.lista()["problemas"] if x["id"] == id_), None)
        if not t:
            raise operaciones.ErrorOperacion("Ese torrent ya no tiene problemas.")
        for f in t["faltan"]:
            a = (elegidos or {}).get(f["ruta"])
            if a and a not in f["candidatos"]:
                a = self._archivo_elegido(str(a))
                if not self._bien(a, f["tamano"]):
                    raise operaciones.ErrorOperacion(f"El archivo elegido no ocupa lo mismo que «{f['nombre']}»: no es el del torrent.")
                f["candidatos"] = [a]
                elegidos = {**(elegidos or {}), f["ruta"]: a}

        def trabajo() -> dict:
            hechos, pendientes = 0, []
            for f in t["faltan"]:
                archivo = (elegidos or {}).get(f["ruta"]) or (f["candidatos"][0] if f["seguro"] and f["candidatos"] else None)
                if archivo and archivo in f["candidatos"] and self._contenido(id_, f["ruta"], archivo) is False:
                    if elegidos:
                        raise operaciones.ErrorOperacion(f"«{os.path.basename(archivo)}» ocupa lo mismo, pero es otra versión.")
                    archivo = None
                if not archivo:       # varios con el mismo tamaño: las huellas del .torrent dicen cuál es
                    archivo = next((c for c in f["candidatos"] if self._contenido(id_, f["ruta"], c)), None)
                if not archivo or archivo not in f["candidatos"]:
                    pendientes.append(f["nombre"])
                    continue
                if not dentro_de_raices(f["ruta"]):
                    raise operaciones.ErrorOperacion("La carpeta de ese torrent está fuera de las permitidas.")
                if os.path.lexists(f["ruta"]) and not os.path.islink(f["ruta"]):
                    # Hay algo con otro tamaño (por ejemplo, una descarga a medias): no se pisa.
                    pendientes.append(f["nombre"])
                    continue
                self._vincular(f["ruta"], archivo, forma, f["tamano"])
                hechos += 1
            reanudado, aviso = False, ""
            # Si para Download Station nunca dejó de compartir, reanudarlo podría cargarlo dos veces.
            if not pendientes and t["estado"] == "seeding":
                reanudado = True
            elif not pendientes:
                try:
                    self.motor.gestor().reanudar([id_])
                    reanudado = True
                except ErrorFuente as e:
                    aviso = str(e)
            return {"hechos": hechos, "pendientes": pendientes, "reanudado": reanudado, "aviso": aviso}
        return self._hacer(t["titulo"], forma, trabajo, esperar)

    def vincular_varios(self, ids: list[str], forma: str) -> int:
        """Los elegidos, uno a uno y en segundo plano, con una sola consulta a Download Station."""
        if forma not in FORMAS:
            raise operaciones.ErrorOperacion("Elige cómo vincularlo.")
        lista = [t for t in self.lista()["problemas"] if t["id"] in ids and t["rescatable"]]
        if not lista:
            raise operaciones.ErrorOperacion("La lista ha cambiado. Vuelve a mirar.")

        def trabajo():
            rep, hechos, errores = self.motor.repetidos, 0, []
            rep.resultado = None
            for i, t in enumerate(lista, 1):
                if rep.parado:
                    errores.append("Parado. Lo que quedaba no se ha tocado.")
                    break
                rep.progreso = f"{i} de {len(lista)} · {t['titulo']}"
                try:
                    r = self.rescatar(t["id"], forma=forma, t=t, esperar=True)
                    hechos += not r["pendientes"]
                    if r["pendientes"] or r["aviso"]:
                        errores.append(f"{t['titulo']}: {r['aviso'] or 'no se ha encontrado ' + ', '.join(r['pendientes'][:3])}")
                except Exception as e:  # noqa: BLE001 - uno que falle no para a los demás
                    errores.append(f"{t['titulo']}: {e}")
            rep.resultado = {"hechas": hechos, "liberado": 0, "errores": errores[:20], "texto": f"{hechos} vinculado{'' if hechos == 1 else 's'}"}
        self.motor.repetidos.lanzar("vinculando", trabajo)
        return len(lista)

    def reanudar(self, ids: list[str]) -> None:
        """Solo los que tienen todos sus archivos: si falta alguno, volvería a descargarlo."""
        datos = self.lista()
        rotos = {t["id"] for t in datos["problemas"] if t["faltan"]}
        if {t["id"] for t in datos["problemas"] if t["repetido"]} & set(ids):
            raise operaciones.ErrorOperacion("Download Station ya lo tiene cargado y reanudarlo no lo arregla. Pulsa "
                                             "«Volver a cargar».")
        if {t["id"] for t in datos["problemas"] if not t["visible"]} & set(ids):
            raise operaciones.ErrorOperacion("Su carpeta no está montada en el contenedor y no se puede comprobar que tenga "
                                             "sus archivos. Compruébalo y reanúdalo desde Download Station.")
        if rotos & set(ids):
            raise operaciones.ErrorOperacion("A ese torrent le faltan archivos. Vincúlalo primero en Archivos → Sin vincular.")
        self.motor.gestor().reanudar(ids)

    # ---- vigilancia automática -------------------------------------------
    def _arreglar(self, problemas: list[dict]) -> list[str]:
        """Lo que se puede arreglar sin dudas: películas cambiadas de sitio y torrents atascados."""
        mensajes, self._arreglados = [], set()
        suyos, empezado, rehechos = {x.id: x for x in self.motor.gestor().torrents()}, time.monotonic(), 0
        rehacer = self.motor.config.get("ds_recargar_solo", True)
        for t in problemas:
            # Lo que borraste se rehace si el torrent sigue en el gestor y se sabe seguro cuál es su archivo.
            vivo = rehacer and t["visible"] and t["tracker"] != "borrado" and t["estado"] in ("seeding", "finished", "error")
            borrado = lambda f: vivo and not os.path.lexists(f["ruta"]) and f["seguro"]  # noqa: E731
            movidos = [f for f in t["faltan"] if f["candidatos"] and (os.path.islink(f["ruta"]) or borrado(f))]
            if not movidos or len(movidos) != len(t["faltan"]):
                continue
            faltaba = not any(os.path.islink(f["ruta"]) for f in movidos)
            if faltaba and t["id"] in self._sin_arreglo:
                continue
            if faltaba and time.monotonic() - empezado > TOPE_REHACER:     # comprobar cada archivo lleva su tiempo: el resto, enseguida
                self._arreglados.add(t["id"])
                self.motor.movido = time.time()
                continue
            elegidos = {f["ruta"]: c for f in movidos if (c := next(
                (c for c in f["candidatos"] if (ok := self._contenido(t["id"], f["ruta"], c)) or ok is None and f["propio"] and borrado(f)), None))}
            if len(elegidos) != len(movidos):
                if faltaba:
                    self._sin_arreglo.add(t["id"])       # no se vuelve a leer entero en cada vuelta
                continue
            try:
                if faltaba and not self._sin_carpeta(suyos.get(t["id"])):
                    continue
                directo = any(x.get("modo") == "mover_y_enlazar" for x in self.motor.config.tareas())
                self.rescatar(t["id"], elegidos, "acceso_directo" if faltaba and directo else "auto", t=t)
            except Exception as e:  # noqa: BLE001 - se intentará en la próxima vuelta
                log.info("«%s» sigue sin enlazar: %s", t["titulo"], e)
                continue
            self._arreglados.add(t["id"])
            if faltaba:
                rehechos += 1
                log.info("Accesos directos rehechos: %s", t["titulo"])
                continue
            sitio = os.path.dirname(next(iter(elegidos.values())))
            mensajes.append(Arreglo(f"«{t['titulo']}»: habías movido su archivo a {sitio}. Enlace rehecho."))
        if rehechos:
            mensajes.append(Arreglo(f"Habías borrado de Descargas lo que necesita{'' if rehechos == 1 else 'n'} {rehechos} torrent{'' if rehechos == 1 else 's'} "
                                    "para compartir. Se han rehecho los accesos directos."))
        for t in problemas if rehacer else []:
            if not t["repetido"] or t["faltan"] or self._recargas.get(t["titulo"], 0) >= MAX_RECARGAS:
                continue
            self._recargas[t["titulo"]] = self._recargas.get(t["titulo"], 0) + 1
            try:
                self.recargar(t["id"])
            except Exception as e:  # noqa: BLE001
                mensajes.append(f"«{t['titulo']}» se ha atascado en Download Station y no se ha podido arreglar: {e}")
                continue
            self._arreglados.add(t["id"])
            mensajes.append(Arreglo(f"«{t['titulo']}» se había atascado en Download Station. Se ha vuelto a cargar."))
        return mensajes + self._volver_a_enlazar(problemas)

    def _sin_carpeta(self, t: Torrent | None) -> bool:
        """Antes de rehacer lo borrado: su Descargas tiene que estar, y su carpeta, si se ocultan, no vuelve a verse."""
        from .motor import raices_permitidas
        base = self.carpeta_local(t.carpeta, raices_permitidas()) if t else None
        if not base or not os.path.isdir(base):
            return False
        dentro = os.path.join(base, t.titulo) + os.sep
        if self.motor.ocultas.activo and "/" not in t.titulo and any(r.startswith(dentro) for r, _ in self.rutas(t, self.motor.historial.origenes())):
            ocultas.preparar(base, t.titulo)
        return True

    def _volver_a_enlazar(self, problemas: list[dict]) -> list[str]:
        """Los que Download Station da por finalizados con su archivo o su acceso directo en su sitio.

        Primero se reanudan. Si en otra vuelta siguen parados, se vuelven a cargar, de uno en uno: cada uno se
        verifica entero. En otros gestores «finalizado» es una pausa tuya y no se toca."""
        from .motor import ErrorTarea
        ds = self.motor.gestor()
        if ds.absoluto or not self.motor.config.get("ds_recargar_solo", True):
            return []
        torrents = ds.torrents()
        activos = {(t.titulo, t.tamano) for t in torrents if t.estado in ("seeding", "hash_checking", "downloading", "waiting")}
        verificando = any(t.estado == "hash_checking" for t in torrents) or bool(self._arreglados)
        mensajes, reanudar = [], []
        for t in problemas:
            if t["estado"] != "finished" or t["faltan"] or not t["visible"] or t["tracker"] == "borrado" or t["id"] in self._arreglados:
                continue
            if (t["titulo"], t["tamano"]) in activos:
                self._notas[t["id"]] = "Está repetido: ya se comparte con otra tarea."
                continue
            if t["id"] not in self._terminados:
                self._terminados.add(t["id"])
                reanudar.append(t["id"])
            elif not verificando and self._recargas.get(t["titulo"], 0) < MAX_RECARGAS:
                try:
                    self.recargar(t["id"])
                except ErrorTarea:                    # hay otra tarea en marcha: en la próxima vuelta
                    break
                except Exception as e:  # noqa: BLE001
                    self._recargas[t["titulo"]] = MAX_RECARGAS
                    self._avisados.add(t["id"])
                    mensajes.append(f"«{t['titulo']}» está finalizado y no se ha podido volver a enlazar: {e}")
                    continue
                self._recargas[t["titulo"]] = self._recargas.get(t["titulo"], 0) + 1
                self._arreglados.add(t["id"])
                verificando = True
                mensajes.append(Arreglo(f"«{t['titulo']}» había dejado de compartir. Se ha vuelto a enlazar y se está verificando."))
            elif verificando and self._recargas.get(t["titulo"], 0) < MAX_RECARGAS:
                self._arreglados.add(t["id"])         # está en la cola: aún no hay nada que avisar
        if reanudar:
            try:
                ds.reanudar(reanudar)
                self._arreglados.update(reanudar)
                log.info("Finalizados que se han reanudado: %s", len(reanudar))
            except ErrorFuente as e:
                self._terminados.difference_update(reanudar)
                log.warning("%s", e)
        return mensajes

    def _equivalente(self, t: dict) -> str:
        """Si hay otro torrent con ese mismo archivo, se dice. Como mucho unos pocos por vuelta: cada consulta tarda."""
        tracker = self.motor.tracker()
        if not tracker.configurado or self._consultas >= 5:
            return ""
        self._consultas += 1
        mayor = next((x.archivos for x in self.motor.gestor().torrents() if x.id == t["id"]), [])
        nombre, tamano = max(((os.path.basename(n), s) for n, s, _ in mayor), default=("", 0), key=lambda x: x[1])
        a = analizar(nombre or t["titulo"])
        try:
            otro = tracker.con_tamano(tracker.buscar(name=a.titulo), tamano or t["tamano"]) if a.titulo else None
        except ErrorFuente:
            return ""
        return f" Hay otro igual en tu tracker: «{otro['nombre']}»." if otro else " No encuentro otro igual."

    def subida_parada(self, ahora: float) -> str:
        """Horas sin subir nada habiendo gente que lo pide: suele ser el puerto del router."""
        comparten = [t for t in self.motor.gestor().torrents() if t.estado == "seeding"]
        total, piden = sum(t.subido for t in comparten), sum(t.piden for t in comparten)
        if not comparten or not piden or total != self._subido[0]:
            self._subido = (total, ahora, False)
            return ""
        _, desde, dicho = self._subido
        if dicho or ahora - desde < SIN_SUBIR:
            return ""
        self._subido = (total, desde, True)
        return f"Llevas {int((ahora - desde) // 3600)} horas sin subir nada y hay {piden} {'persona' if piden == 1 else 'personas'} pidiéndolo. Comprueba que el puerto de Download Station está abierto en el router."

    def vistazo(self) -> bool:
        """Cada minuto, en Download Station: ¿alguno acaba de terminar o se ha parado? Entonces toca revisarlo ya."""
        ds = self.motor.gestor()
        if ds.absoluto or not ds.configurado or self._vistos is None:
            return False
        ahora = ds.estados()
        nuevos = {i for i, e in ahora.items() if e in ("finished", "error") and self._vistos.get(i) != e}
        self._vistos = ahora
        return bool(nuevos)

    def revisar_gestor(self) -> list[str]:
        """Ajustes de Download Station que hacen que los torrents dejen de compartirse."""
        ds = self.motor.gestor()
        a = ds.ajustes_bt() if not ds.absoluto and ds.configurado else {}
        self.avisos_gestor, donde = [], "En Download Station → Configuración → BT"
        cada, ratio, tope = a.get("seeding_interval"), a.get("seeding_ratio"), a.get("max_upload_rate")
        if isinstance(cada, int) and cada != -1:
            if not cada and not ratio:
                self.avisos_gestor.append(f"Download Station deja de compartir en cuanto termina la descarga. {donde}, pon «Tiempo de propagación» en «Para siempre».")
            elif cada < int(self.motor.config.get("ds_dias_minimos", 7) or 0) * 1440:
                self.avisos_gestor.append(f"Download Station puede dejar de compartir antes de lo que pide tu tracker. {donde}, pon «Tiempo de propagación» en «Para siempre».")
        if a.get("enable_seeding_auto_remove") and cada != -1:
            self.avisos_gestor.append(f"Download Station borra de su lista los torrents al dejar de compartir. {donde}, desmárcalo.")
        if isinstance(tope, int) and 0 < tope < 100:
            self.avisos_gestor.append(f"La subida está limitada a {tope} KB/s para todos los torrents juntos. {donde}, sube la velocidad de carga.")
        return self.avisos_gestor

    @staticmethod
    def _cuanto_falta(segundos: int) -> str:
        dias = segundos / 86400
        return f"{round(dias)} días" if dias >= 1.5 else f"{max(1, round(segundos / 3600))} horas"

    def _desaparecidos(self, datos: dict) -> list[str]:
        """Los que se han quitado del gestor (a mano o desde otro programa) antes de cumplir: H&R casi seguro.

        Se miran por el título, porque al volver a cargar uno cambia su número, y se espera a la vuelta siguiente."""
        ahora = {t["titulo"]: t for g in ("compartiendo", "descargando", "problemas") for t in datos[g]}
        faltan = {t: p for t, p in self._en_riesgo.items() if t not in ahora}
        seguros, self._perdidos = [t for t in faltan if t in self._perdidos], {t for t in faltan if t not in self._perdidos}
        self._en_riesgo = {**{t: x["pendiente"] for t, x in ahora.items() if x.get("pendiente")}, **{t: faltan[t] for t in self._perdidos}}
        return [f"🛡 H&R: «{t}» se ha quitado del gestor de torrents y aún le faltaban {self._cuanto_falta(faltan[t])} para cumplir "
                "con el tracker. Si fue sin querer, vuelve a añadirlo y que termine." for t in seguros]

    def vigilar(self) -> list[str]:
        """Arregla lo seguro y devuelve los avisos nuevos."""
        if not self._turno.acquire(blocking=False):
            return []
        try:
            return self._vigilar()
        finally:
            self._turno.release()

    def _vigilar(self) -> list[str]:
        mensajes, self._consultas = [], 0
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
        ds = self.motor.gestor()
        if not ds.configurado:
            self.estado = None
            return mensajes
        try:
            datos = self.lista()
        except ErrorFuente as e:
            self.estado = {"error": str(e)}
            return mensajes
        nuestros = Indice(ds.torrents())
        self._vistos = {t.id: t.estado for t in ds.torrents()}
        propios = {t.id for (nombre, tamano) in self.motor.historial.origenes() if nombre != "destinos"
                   for t in nuestros.de(nombre, tamano)}
        reanudar = []
        mensajes += self._arreglar(datos["problemas"])
        for t in datos["problemas"]:
            antes, id_ = self._previos.get(t["id"]), t["id"]
            if t["id"] in self._arreglados:
                continue
            if t["tracker"] == "borrado" and self._trackers.get(id_) == "bien":
                mensajes.append(Borrado(f"El tracker ha borrado «{t['titulo']}».{self._equivalente(t)} Puedes quitarlo en Archivos."))
                continue
            if t["estado"] == "error" and not t["repetido"] and t["visible"] and not t["faltan"] and (id_ in propios or antes == "seeding") \
                    and self._reintentos.get(id_, 0) < MAX_REINTENTOS:
                self._reintentos[id_] = self._reintentos.get(id_, 0) + 1
                reanudar.append(id_)
            elif id_ not in self._avisados and t["pendiente"] and t["estado"] in ("paused", "finished") and antes in ("seeding", None) \
                    and not t["faltan"] and t["tracker"] != "borrado":
                self._avisados.add(id_)                        # parado a mano o por Download Station antes de cumplir
                mensajes.append(Parado(f"🛡 H&R: «{t['titulo']}» está parado y aún le faltan {self._cuanto_falta(t['pendiente'])} para cumplir "
                                       "con el tracker. Si no lo reanudas, puede contar como H&R.", id_))
            elif id_ not in self._avisados and antes == "seeding" and t["estado"] != "paused":
                self._avisados.add(id_)
                motivo = "le falta algún archivo en Descargas" if t["faltan"] else \
                    "Download Station lo da por terminado (revisa su límite de ratio o de tiempo)" \
                    if t["estado"] == "finished" else f"error: {t['error'] or 'desconocido'}"
                mensajes.append(Parado(f"«{t['titulo']}» ha dejado de compartir: {motivo}.", "" if t["faltan"] else id_))
        for t in datos["compartiendo"]:
            self._reintentos.pop(t["id"], None)
            self._avisados.discard(t["id"])
        mensajes += self._desaparecidos(datos)
        self._trackers = {t["id"]: t["tracker"] for g in ("compartiendo", "descargando", "problemas") for t in datos[g] if t["tracker"]}
        self._previos = {t["id"]: t["estado"] for g in ("compartiendo", "descargando", "problemas") for t in datos[g]}
        if reanudar:
            try:
                ds.reanudar(reanudar)
                log.info("Torrents reanudados: %s", len(reanudar))
            except ErrorFuente as e:
                log.warning("%s", e)
        return mensajes
