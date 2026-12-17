"""Espacio libre de cada disco, contando lo que Download Station aún tiene que bajar."""
from __future__ import annotations

import html
import json
import logging
import os
import time

from .operaciones import RESERVA
from .red import ErrorFuente

log = logging.getLogger("espacio")
DIAS_MINIMOS = 3                      # con menos días no se puede decir a qué ritmo se llena
BAJANDO = ("downloading", "waiting")


def _montajes(raices: list[str], tabla: str = "/proc/self/mountinfo") -> list[str]:
    """Las carpetas montadas. «/volume1» a secas es del contenedor, no del NAS."""
    dentro = []
    try:
        with open(tabla, encoding="utf-8") as f:
            for linea in f:
                ruta = linea.split()[4].replace("\\040", " ")
                if any(ruta == r or ruta.startswith(r + os.sep) for r in raices):
                    dentro.append(ruta)
    except (OSError, IndexError):
        pass
    return sorted(set(dentro)) or [r for r in raices if os.path.isdir(r)]


class Espacio:
    def __init__(self, motor):
        self.motor = motor
        self._avisado: dict[str, str] = {}
        self.ruta = os.path.join(motor.config.carpeta, "pausadas.json")
        try:
            with open(self.ruta, encoding="utf-8") as f:
                datos = json.load(f)
            self.pausadas, self.respetar = list(datos["pausadas"]), list(datos["respetar"])
        except (OSError, ValueError, KeyError, TypeError):
            self.pausadas, self.respetar = [], []          # las que se han pausado aquí y las que has reanudado tú
        self.ultimo: list[dict] = []
        self.ruta_diario, self._sucio = os.path.join(motor.config.carpeta, "espacio.json"), False
        try:
            with open(self.ruta_diario, encoding="utf-8") as f:
                self.diario = {str(r): {str(int(k)): int(v) for k, v in d.items()} for r, d in json.load(f).items()}
        except (OSError, ValueError, TypeError, AttributeError):
            self.diario = {}

    def _apuntar(self, discos: list[dict]) -> None:
        """Lo que queda libre, una vez al día, para saber a qué ritmo se llena."""
        hoy = int(time.time() // 86400)
        for d in discos:
            dias = self.diario.setdefault(d["rutas"][0], {})
            if str(hoy) not in dias:
                dias[str(hoy)] = d["libre"]
                self.diario[d["rutas"][0]] = {k: v for k, v in dias.items() if int(k) > hoy - 30}
                self._sucio = True
            pasados = sorted((int(k), v) for k, v in dias.items())
            desde, libre = pasados[0]
            ritmo = (libre - d["libre"]) / (hoy - desde) if hoy - desde >= DIAS_MINIMOS else 0
            d["se_llena"] = int(d["libre"] / ritmo) if ritmo > 0 and d["libre"] / ritmo < 180 else None
        if self._sucio:
            self._sucio = False
            with open(self.ruta_diario + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self.diario, f)
            os.replace(self.ruta_diario + ".tmp", self.ruta_diario)

    def discos(self) -> list[dict]:
        """[{nombre, ruta, total, libre, bajando, estado}]. estado: «», «poco» o «no_cabe»."""
        from .motor import raices_permitidas
        raices, discos = raices_permitidas(), []
        for ruta in _montajes(raices):
            try:
                s = os.statvfs(ruta)
            except OSError:
                continue
            if s.f_blocks:
                total, libre = s.f_blocks * s.f_frsize, s.f_bavail * s.f_frsize
                # Dos carpetas compartidas del mismo volumen tienen el mismo total y (salvo lo que baje entretanto) lo mismo libre.
                d = next((x for x in discos if x["total"] == total and abs(x["libre"] - libre) < 1024 ** 3), None)
                if not d:
                    d = {"nombres": [], "rutas": [], "total": total, "libre": libre, "bajando": 0}
                    discos.append(d)
                d["nombres"].append(os.path.basename(ruta) or ruta)
                d["rutas"].append(ruta)
        self._sumar_descargas(discos, raices)
        minimo = int(self.motor.config.get("espacio_minimo", 5) or 0)
        for d in discos:
            d["nombre"] = ", ".join(d.pop("nombres"))
            d["estado"] = "" if not minimo else "no_cabe" if d["bajando"] > d["libre"] else "poco" if d["libre"] * 100 < d["total"] * minimo else ""
        self._apuntar(discos)
        self.ultimo = sorted(discos, key=lambda d: d["rutas"])
        return self.ultimo

    def _sumar_descargas(self, discos: list[dict], raices: list[str]) -> None:
        ds = self.motor.gestor()
        if not ds.configurado:
            return
        try:
            torrents = ds.torrents()
        except ErrorFuente:
            return
        for t in torrents:
            if t.id in self.pausadas or not self._por_bajar(t, raices):
                continue
            suyo = self._suyo(t, discos, raices)
            if suyo:
                suyo["bajando"] += t.tamano - t.bajado

    def _por_bajar(self, t, raices: list[str]) -> bool:
        """Si ya está en su carpeta, es que se ha vuelto a añadir para compartirlo: no baja nada."""
        if t.bajado_entero or t.tamano <= t.bajado:
            return False
        carpeta = self.motor.torrents.carpeta_local(t.carpeta, raices)
        return not (carpeta and os.path.lexists(os.path.join(carpeta, t.titulo)))

    def _suyo(self, t, discos: list[dict], raices: list[str]) -> dict | None:
        """El disco en el que se guarda ese torrent."""
        return self.de(self.motor.torrents.carpeta_local(t.carpeta, raices), discos)

    @staticmethod
    def de(ruta: str | None, discos: list[dict]) -> dict | None:
        return max((d for d in discos if ruta and any((ruta + os.sep).startswith(r.rstrip(os.sep) + os.sep) for r in d["rutas"])),
                   key=lambda d: max(len(r) for r in d["rutas"]), default=None)

    def frenar(self) -> list[str]:
        """Pausa las descargas más recientes que no van a caber y las reanuda cuando haya sitio.

        Lo que reanudes tú a mano no se vuelve a pausar."""
        from .motor import raices_permitidas
        ds = self.motor.gestor()
        if not ds.configurado:
            return []
        if not self.motor.config.get("pausar_sin_sitio", True) or not self.motor.config.modulos()["discos"]:
            if self.pausadas:                             # se ha desactivado: se devuelve todo a como estaba
                ds.reanudar(self.pausadas)
                self.pausadas = []
                self._guardar()
            return []
        discos, raices, torrents, mensajes = self.discos(), raices_permitidas(), ds.torrents(fresco=True), []
        estado = {t.id: t.estado for t in torrents}
        antes = (list(self.pausadas), list(self.respetar))
        self.respetar = [i for i in self.respetar if i in estado] + [i for i in self.pausadas if estado.get(i) in BAJANDO]
        self.pausadas = [i for i in self.pausadas if estado.get(i) == "paused"]
        for d in discos:
            suyos = [t for t in torrents if self._por_bajar(t, raices) and self._suyo(t, discos, raices) is d]
            activos = sorted((t for t in suyos if t.estado in BAJANDO), key=lambda t: t.creado)
            falta, sitio = sum(t.tamano - t.bajado for t in activos), d["libre"] - RESERVA
            fuera = []
            for t in reversed(activos):
                if falta <= sitio:
                    break
                if t.id not in self.respetar:
                    fuera.append(t)
                    falta -= t.tamano - t.bajado
            if fuera:
                ds.pausar([t.id for t in fuera])
                self.pausadas += [t.id for t in fuera]
                mensajes.append(f"No cabe en {d['nombre']}. He pausado: {', '.join(t.titulo for t in fuera)}. Seguirá cuando haya sitio.")
                continue
            vuelven = []
            for t in sorted((t for t in suyos if t.id in self.pausadas), key=lambda t: t.creado):
                if falta + t.tamano - t.bajado <= sitio:
                    vuelven.append(t)
                    falta += t.tamano - t.bajado
            if vuelven:
                ds.reanudar([t.id for t in vuelven])
                self.pausadas = [i for i in self.pausadas if i not in {t.id for t in vuelven}]
                mensajes.append(f"Ya hay sitio en {d['nombre']}. Sigue bajando: {', '.join(t.titulo for t in vuelven)}.")
        if (self.pausadas, self.respetar) != antes:
            self._guardar()
        for m in mensajes:
            log.warning("%s", m)
        return [html.escape(m) for m in mensajes]

    def _guardar(self) -> None:
        with open(self.ruta + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"pausadas": self.pausadas, "respetar": self.respetar}, f)
        os.replace(self.ruta + ".tmp", self.ruta)

    @staticmethod
    def texto(d: dict) -> str:
        gb = lambda n: f"{n / 1024 ** 3:.0f} GB"  # noqa: E731
        if d["estado"] == "no_cabe":
            return f"{d['nombre']}: no cabe lo que se está bajando. Faltan por bajar {gb(d['bajando'])} y quedan {gb(d['libre'])} libres."
        return f"{d['nombre']}: quedan {gb(d['libre'])} libres ({d['libre'] * 100 / d['total']:.0f} %)."

    def revisar(self) -> list[str]:
        """Avisos nuevos: uno por disco, y otro si empeora. Se olvida cuando se recupera con holgura."""
        mensajes, minimo = [], int(self.motor.config.get("espacio_minimo", 5) or 0)
        if not self.motor.config.modulos()["discos"]:
            return []
        for d in self.discos():
            clave, antes = d["rutas"][0], self._avisado.get(d["rutas"][0], "")
            if d["estado"] and d["estado"] != antes and antes != "no_cabe":
                mensajes.append(self.texto(d))
            if d["estado"]:
                self._avisado[clave] = d["estado"]
            elif d["libre"] * 100 >= d["total"] * (minimo + 1):
                self._avisado.pop(clave, None)
            elif antes == "no_cabe":
                self._avisado[clave] = "poco"
        for m in mensajes:
            log.warning("%s", m)
        return [html.escape(m) for m in mensajes]
