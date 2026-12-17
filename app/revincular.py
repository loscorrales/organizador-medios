"""Vuelve a unir tus archivos con su torrent, con la ayuda del tracker.

Sirve para dos cosas: los enlaces de Descargas rotos o perdidos, y los torrents
que se han quedado sin semillas y cuyos archivos tienes. El .torrent dice qué
archivo es: se busca en los discos por tamaño y se comprueba con sus huellas.
"""
from __future__ import annotations

import json
import logging
import os
import time

from . import operaciones, resembrar
from .analizador import EXT_AUDIO, EXT_VIDEO, analizar
from .red import ErrorFuente
from .torrents import FORMAS, MINIMO_SEGURO

log = logging.getLogger("revincular")
VALE = 14 * 86400                     # lo que no estaba no se vuelve a preguntar hasta entonces
PAGINAS = 10                          # de 100 torrents, por tracker y tipo


class Revincular:
    def __init__(self, motor):
        self.motor = motor
        self.ruta = os.path.join(motor.config.carpeta, "revincular.json")
        try:
            with open(self.ruta, encoding="utf-8") as f:
                datos = json.load(f)
            self.enlaces, self.semillas, self.mirado = dict(datos["enlaces"]), list(datos["semillas"]), float(datos["mirado"])
        except (OSError, ValueError, KeyError, TypeError):
            self.enlaces, self.semillas, self.mirado = {}, [], 0.0

    def _guardar(self) -> None:
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"enlaces": self.enlaces, "semillas": self.semillas, "mirado": self.mirado}, f, ensure_ascii=False)
        os.replace(self.ruta + ".tmp", self.ruta)

    @staticmethod
    def _corto(t: dict) -> dict:
        return {"id": t["id"], "nombre": t["nombre"], "tamano": t["tamano"], "semillas": t["semillas"], "tracker": t.get("tracker", "")}

    def _comprobar(self) -> None:
        if not self.motor.tracker().configurado:
            raise operaciones.ErrorOperacion("Añade antes un tracker en Ajustes.")

    # ---- enlaces rotos o perdidos ----------------------------------------
    def problemas(self) -> list[dict]:
        """Los enlaces con problemas y, si se ha hallado, su torrent."""
        lista = self.motor.revisar_enlaces()
        for p in lista:
            p["torrent"] = (self.enlaces.get(p["origen"]) or {}).get("torrent") if p["estado"] != "acceso_directo" else None
        return lista

    def detectar(self) -> None:
        self._comprobar()
        self.motor.repetidos.lanzar("cotejando", self._detectar)

    def _detectar(self) -> None:
        rep, tracker, ahora, errores = self.motor.repetidos, self.motor.tracker(), time.time(), []
        rep.resultado = None
        problemas = [p for p in self.motor.revisar_enlaces() if p["estado"] != "acceso_directo" and os.path.splitext(p["origen"])[1].lower() in EXT_VIDEO | EXT_AUDIO]
        self.enlaces = {p["origen"]: self.enlaces[p["origen"]] for p in problemas if p["origen"] in self.enlaces}
        lista = [p for p in problemas if ahora - (self.enlaces.get(p["origen"]) or {}).get("fecha", 0) > VALE]
        for i, p in enumerate(lista, 1):
            if rep.parado:
                errores.append("Parado. Al volver a buscar sigue por donde iba.")
                break
            nombre = os.path.basename(p["origen"])
            rep.progreso = f"{i} de {len(lista)} · {nombre}"
            try:
                t = self._suyo(tracker, nombre, os.path.getsize(p["destino"]) if p["destino"] else None)
            except ErrorFuente as e:
                errores.append(str(e))
                if len(errores) >= 3 or e.codigo in (401, 403):
                    break
                continue
            self.enlaces[p["origen"]] = {"fecha": ahora, "torrent": t and self._corto(t)}
        self._guardar()
        n = sum(bool((self.enlaces.get(p["origen"]) or {}).get("torrent")) for p in problemas)
        rep.resultado = {"hechas": n, "liberado": 0, "errores": list(dict.fromkeys(errores)), "texto": f"{n} de {len(problemas)} con su torrent en el tracker"}

    @staticmethod
    def _suyo(tracker, nombre: str, tamano: int | None) -> dict | None:
        """El torrent que contiene ese archivo: mismo nombre y, si se conoce, mismo tamaño."""
        def vale(t: dict) -> bool:
            return any(os.path.basename(n) == nombre and (tamano is None or s == tamano) for n, s in t["archivos"])
        a = analizar(nombre)
        for filtro in ({"file_name": nombre}, {"name": a.titulo} if a.titulo else None):
            if filtro and (buenos := [t for t in tracker.buscar(**filtro) if vale(t)]):
                return max(buenos, key=lambda t: (t["semillas"], -t["tamano"]))
        return None

    # ---- torrents sin semillas que tú tienes -----------------------------
    def buscar_semillas(self) -> None:
        self._comprobar()
        self.motor.repetidos.lanzar("cotejando", self._buscar_semillas)

    def _buscar_semillas(self) -> None:
        rep, errores, hallados = self.motor.repetidos, [], {}
        rep.resultado, rep.progreso = None, "Torrents sin semillas"
        for filtro in ("dead", "dying"):
            if rep.parado:
                break
            try:
                for t in self.motor.tracker().recorrer(PAGINAS, lambda: rep.parado, **{filtro: 1}):
                    if t["semillas"] <= 1:                 # si el tracker no conoce el filtro, los devuelve todos
                        hallados.setdefault(t["id"], t)
            except ErrorFuente as e:
                errores.append(str(e))
        grandes = {i: {n for _, n in t["archivos"] if n >= MINIMO_SEGURO} for i, t in hallados.items()}
        rep.progreso = "Comparando con tus discos"
        tengo = self.motor.torrents._en_discos({n for g in grandes.values() for n in g})
        self.semillas = sorted((self._corto(hallados[i]) for i, g in grandes.items() if g and all(n in tengo for n in g)), key=lambda t: (t["semillas"], t["nombre"].lower()))
        self.mirado = time.time()
        self._guardar()
        n = len(self.faltos())
        rep.resultado = {"hechas": n, "liberado": 0, "errores": list(dict.fromkeys(errores)), "texto": f"Tienes {n} de {len(hallados)} torrents sin semillas o con una sola"}

    def faltos(self) -> list[dict]:
        """Los hallados que aún no están en Download Station."""
        ds = self.motor.download_station()
        puestos = {t.tamano for t in ds.torrents()} if ds.configurado else set()
        return [t for t in self.semillas if t["tamano"] not in puestos]

    # ---- unir ------------------------------------------------------------
    def reparar(self, origenes: list[str], forma: str) -> int:
        """Lo elegido en Enlaces: con su torrent, si se ha hallado; si no, solo el enlace."""
        if forma not in FORMAS:
            raise operaciones.ErrorOperacion("Elige cómo vincularlo.")
        lista = [p for p in self.problemas() if p["origen"] in set(origenes) and (p["torrent"] or p["accion"])]
        if not lista:
            raise operaciones.ErrorOperacion("No has elegido nada que se pueda reparar.")
        sueltos = [p["origen"] for p in lista if not p["torrent"]]

        def antes() -> tuple[int, list[str]]:
            if not sueltos:
                return 0, []
            r = self.motor.reparar_enlaces(sueltos, forma, lambda nombre: setattr(self.motor.repetidos, "progreso", nombre))
            return r["hechos"], r["errores"]
        self.motor.repetidos.lanzar("reparando", lambda: self._unir([(p["torrent"], p["origen"]) for p in lista if p["torrent"]], forma, "reparado", antes))
        return len(lista)

    def compartir(self, ids: list[str], forma: str) -> int:
        lista = [(t, "") for t in self.faltos() if t["id"] in set(ids)]
        if not lista or forma not in FORMAS:
            raise operaciones.ErrorOperacion("No has elegido nada.")
        self.motor.repetidos.lanzar("compartiendo", lambda: self._unir(lista, forma, "añadido"))
        return len(lista)

    def _unir(self, lista: list[tuple[dict, str]], forma: str, palabra: str, antes=lambda: (0, [])) -> None:
        rep = self.motor.repetidos
        rep.resultado = None
        try:
            hechos, errores = antes()
        except Exception as e:  # noqa: BLE001
            hechos, errores = 0, [str(e)]
        for i, (t, origen) in enumerate(lista, 1):
            nombre = os.path.basename(origen) or t["nombre"]
            rep.progreso = f"{i} de {len(lista)} · {nombre}"
            self.motor.peliculas._hueco_en_ds()
            if rep.parado:
                errores.append("Parado. Lo que quedaba no se ha tocado.")
                break
            try:
                self._uno(self.motor.tracker().bajar(t["id"]), origen, forma)
                hechos += 1
                self.enlaces.pop(origen, None)
            except Exception as e:  # noqa: BLE001 - uno que falle no para a los demás
                errores.append(f"{nombre}: {e}")
        self._guardar()
        rep.resultado = {"hechas": hechos, "liberado": 0, "errores": errores[:20], "texto": f"{hechos} {palabra}{'' if hechos == 1 else 's'}"}

    def _uno(self, datos: bytes, origen: str, forma: str) -> None:
        v, ds, ficha = self.motor.torrents, self.motor.download_station(), resembrar.Ficha(datos)
        carpetas = [c for c in v._carpetas() if os.path.isdir(c)]
        if not carpetas:
            raise operaciones.ErrorOperacion("No hay ninguna tarea con carpeta de Descargas.")
        t = next((x for x in ds.torrents(fresco=True) if x.titulo == ficha.nombre and x.tamano == ficha.total), None)
        if t:
            return self._en_su_sitio(t, ficha, forma)
        carpeta = next((c for c in carpetas if origen.startswith(c + os.sep)), None) or self._cerca(carpetas, ficha)
        destino = self.motor.compartiendo.carpeta(carpeta)
        finales = [os.path.join(destino, n) for n, _, relleno in ficha.archivos if not relleno]
        # Un enlace roto ocupa el sitio del bueno: se aparta y, si algo falla, vuelve.
        rotos = {r: os.readlink(r) for r in dict.fromkeys([*finales, *([origen] if origen else [])]) if os.path.islink(r) and not os.path.exists(r)}
        for r in rotos:
            os.remove(r)
        try:
            r = v.resembrar(datos, carpeta, True, "", forma, esperar=True)
            if not r.get("anadido"):
                raise operaciones.ErrorOperacion(r.get("aviso") or "Download Station no lo ha aceptado.")
        except Exception:
            for ruta, a in rotos.items():
                if not os.path.lexists(ruta) and os.path.isdir(os.path.dirname(ruta)):
                    os.symlink(a, ruta)
            raise
        nueva = next((f for f in finales if os.path.basename(f) == os.path.basename(origen)), "")
        if origen and nueva and nueva != origen:
            self.motor.historial.cambiar_origen(origen, nueva)
        return None

    def _cerca(self, carpetas: list[str], ficha: resembrar.Ficha) -> str:
        """La carpeta de Descargas del disco donde está el archivo: así el enlace puede ser duro."""
        mayor = max(n for _, n, _ in ficha.archivos)
        disco = next((os.stat(r).st_dev for r in self.motor.torrents._en_discos({mayor}).get(mayor, [])), None)
        return next((c for c in carpetas if os.stat(c).st_dev == disco), carpetas[0])

    def _en_su_sitio(self, t, ficha: resembrar.Ficha, forma: str) -> None:
        """El torrent sigue en Download Station: basta con devolverle sus archivos."""
        v = self.motor.torrents
        rutas = {os.path.basename(r): r for r, _ in v.rutas(t)}
        hallados, _ = ficha.emparejar(v._en_discos({n for _, n, _ in ficha.archivos if n}))
        faltan = [(rutas[b], hallados.get(i), n) for i, (nombre, n, relleno) in enumerate(ficha.archivos)
                  if not relleno and (b := os.path.basename(nombre)) in rutas and not v._bien(rutas[b], n)]
        if any(not a and n > resembrar.MAX_FALTA for _, a, n in faltan) or not any(a for _, a, _ in faltan):
            raise operaciones.ErrorOperacion("no se encuentra su archivo en tus discos." if faltan else "ya tiene sus archivos.")

        def trabajo() -> dict:
            for ruta, archivo, n in faltan:
                if archivo:
                    v._vincular(ruta, archivo, forma, n)
            return {}
        v._hacer(ficha.nombre, forma, trabajo, True)
        self.motor.download_station().reanudar([t.id])
