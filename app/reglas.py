"""Reglas de limpieza a tu gusto, al estilo de Maintainerr.

Cada regla junta condiciones (sin ver en Plex, cuánto hace que llegó, cuánto ocupa, su calidad, si hay una versión
mejor) y dice qué hacer: proponerlo para que lo confirmes, o llevarlo a la papelera cada noche. Quitar de la
biblioteca nunca corta un torrent: si alguno usa el archivo, se queda compartiendo en Descargas."""
from __future__ import annotations

import logging
import os
import time
import uuid

from . import operaciones
from .red import ErrorFuente

log = logging.getLogger("reglas")
CALIDAD = {"": 0, "480p": 1, "576p": 1, "720p": 2, "1080p": 3, "2160p": 4}
CAMPOS = {"sin_ver_dias", "anadida_dias", "mas_de_gb", "calidad_max", "hay_mejor"}
HORA = 4


def normalizar(r: dict) -> dict:
    """Una regla válida a partir de lo que llega de la web."""
    if not isinstance(r, dict):
        raise operaciones.ErrorOperacion("Regla no válida.")
    entero = lambda v: int(v) if str(v).strip().isdigit() and 0 < int(v) < 100_000 else None  # noqa: E731
    try:
        gb = float(r.get("mas_de_gb") or 0) or None
    except (TypeError, ValueError):
        gb = None
    salida = {"id": str(r.get("id") or uuid.uuid4().hex[:8])[:12], "nombre": str(r.get("nombre") or "Regla").strip()[:60] or "Regla",
              "activa": bool(r.get("activa", True)), "sin_ver_dias": entero(r.get("sin_ver_dias")), "anadida_dias": entero(r.get("anadida_dias")),
              "mas_de_gb": gb if gb and 0 < gb < 10_000 else None, "calidad_max": r.get("calidad_max") if r.get("calidad_max") in CALIDAD else "",
              "hay_mejor": bool(r.get("hay_mejor")), "accion": "papelera" if r.get("accion") == "papelera" else "proponer"}
    if not any(salida[c] for c in CAMPOS):
        raise operaciones.ErrorOperacion("Pon al menos una condición: si no, la regla cogería toda la biblioteca.")
    return salida


def describir(r: dict) -> str:
    partes = []
    if r["sin_ver_dias"]:
        partes.append(f"nadie la ha visto en {r['sin_ver_dias']} días")
    if r["anadida_dias"]:
        partes.append(f"llegó hace más de {r['anadida_dias']} días")
    if r["mas_de_gb"]:
        partes.append(f"ocupa más de {r['mas_de_gb']:g} GB")
    if r["calidad_max"]:
        partes.append(f"es {r['calidad_max']} o peor")
    if r["hay_mejor"]:
        partes.append("tienes otra versión mejor")
    return " y ".join(partes)


class Reglas:
    def __init__(self, motor):
        self.motor = motor
        self.candidatos: dict[str, list[dict]] = {}
        self.hecho = ""

    def lista(self) -> list[dict]:
        return [{**r, "texto": describir(r)} for r in self.motor.config.get("reglas_limpieza") or []]

    def guardar(self, regla: dict) -> dict:
        r = normalizar(regla)
        todas = [x for x in self.motor.config.get("reglas_limpieza") or [] if x["id"] != r["id"]]
        self.motor.config.actualizar({"reglas_limpieza": [*todas, r][:20]})
        self.candidatos.pop(r["id"], None)
        return r

    def borrar(self, id_: str) -> None:
        self.motor.config.actualizar({"reglas_limpieza": [x for x in self.motor.config.get("reglas_limpieza") or [] if x["id"] != id_]})
        self.candidatos.pop(id_, None)

    # ---- qué cogería ---------------------------------------------------------------
    def evaluar(self, regla: dict, ahora: float | None = None) -> list[dict]:
        ahora = ahora or time.time()
        p = self.motor.peliculas
        pelis = {r: a for r, a in list(p.archivos.items()) if os.path.isfile(r)}
        sin_ver = None
        if regla["sin_ver_dias"]:
            plex = self.motor.plex()
            if not plex.configurado:
                raise operaciones.ErrorOperacion("Conecta Plex en Ajustes: es quien sabe lo que se ha visto.")
            try:
                sin_ver = {x for m in plex.sin_ver(ahora - regla["sin_ver_dias"] * 86400) for x in m["archivos"]}
            except ErrorFuente as e:
                raise operaciones.ErrorOperacion(str(e)) from e
        mejor: dict = {}
        for a in pelis.values():
            if a.get("id"):
                mejor[a["id"]] = max(mejor.get(a["id"], 0), CALIDAD.get((a.get("media") or {}).get("resolucion") or "", 0))
        salida = []
        for ruta, a in pelis.items():
            calidad = CALIDAD.get((a.get("media") or {}).get("resolucion") or "", 0)
            try:
                llegada = os.stat(ruta).st_mtime
            except OSError:
                continue
            if sin_ver is not None and (os.path.basename(ruta), a["tamano"]) not in sin_ver:
                continue
            if regla["anadida_dias"] and ahora - llegada < regla["anadida_dias"] * 86400:
                continue
            if regla["mas_de_gb"] and a["tamano"] < regla["mas_de_gb"] * 1024 ** 3:
                continue
            if regla["calidad_max"] and calidad > CALIDAD[regla["calidad_max"]]:
                continue
            if regla["hay_mejor"] and not (a.get("id") and mejor.get(a["id"], 0) > calidad):
                continue
            salida.append({"ruta": ruta, "titulo": a["titulo"], "anio": a.get("anio"), "tamano": a["tamano"],
                           "calidad": (a.get("media") or {}).get("resolucion") or ""})
        return sorted(salida, key=lambda x: -x["tamano"])

    def mirar(self, id_: str) -> list[dict]:
        regla = next((r for r in self.motor.config.get("reglas_limpieza") or [] if r["id"] == id_), None)
        if not regla:
            raise operaciones.ErrorOperacion("Esa regla ya no existe.")
        self.candidatos[id_] = self.evaluar(regla)
        return self.candidatos[id_]

    def aplicar(self, id_: str, rutas: list[str]) -> int:
        from .coleccion import quitar_varias
        validas = {c["ruta"] for c in self.candidatos.get(id_) or []}
        lista = [r for r in dict.fromkeys(rutas) if r in validas and r in self.motor.peliculas.archivos]
        if not lista:
            raise operaciones.ErrorOperacion("La lista ha cambiado. Vuelve a mirar.")
        nombre = next((r["nombre"] for r in self.motor.config.get("reglas_limpieza") or [] if r["id"] == id_), "Regla")
        self.motor.repetidos.lanzar("quitando", lambda: quitar_varias(self.motor, [(None, r) for r in lista], None, f"Regla «{nombre}»"))
        self.candidatos.pop(id_, None)
        return len(lista)

    # ---- cada noche ---------------------------------------------------------------------
    def revisar(self, ahora: float) -> None:
        hoy = time.strftime("%Y-%m-%d", time.localtime(ahora))
        automaticas = [r for r in self.motor.config.get("reglas_limpieza") or [] if r["activa"] and r["accion"] == "papelera"]
        if not automaticas or self.hecho == hoy or time.localtime(ahora).tm_hour != HORA or self.motor.repetidos.fase:
            return
        self.hecho = hoy
        for r in automaticas:
            try:
                lista = self.evaluar(r, ahora)
                if lista:
                    self.candidatos[r["id"]] = lista
                    n = self.aplicar(r["id"], [c["ruta"] for c in lista])
                    self.motor.novedades.enviar(f"🧹 <b>Regla «{r['nombre']}»</b>\n{n} película{'' if n == 1 else 's'} a la papelera ({describir(r)}).",
                                                tipo="limpieza", breve=f"Regla «{r['nombre']}»: {n} a la papelera")
                    return                               # una por noche: la siguiente, mañana
            except operaciones.ErrorOperacion as e:
                log.warning("Regla «%s»: %s", r["nombre"], e)
