"""Cambia películas de carpeta o de disco sin que ningún torrent pierda su archivo."""
from __future__ import annotations

import html
import logging
import os
import re
import shutil

from . import operaciones
from .red import ErrorFuente

log = logging.getLogger("mover")
ES_4K = re.compile(r"(?<![a-z0-9])(4k|uhd|2160p?)(?![a-z0-9])|\d?[a-z]4k(?![a-z0-9])", re.I)
OBJETIVO = 10                         # tanto por ciento libre que se busca al repartir


class Mover:
    def __init__(self, motor):
        self.motor = motor

    # ---- carpetas --------------------------------------------------------
    def carpetas(self) -> list[dict]:
        """Carpetas de películas que ya usas: [{ruta, cuatrok, cuantas}]."""
        cuantas: dict[str, int] = {}
        for ruta in self.motor.peliculas.archivos:
            b = self.motor.peliculas.base(ruta)
            cuantas[b] = cuantas.get(b, 0) + 1
        fijas = {os.path.abspath(t[c]): c for t in self.motor.config.tareas() for c in ("destino_peliculas", "destino_peliculas_4k") if t.get(c)}
        salida = [{"ruta": r, "cuatrok": fijas.get(r) == "destino_peliculas_4k" or self.parece_4k(r), "cuantas": cuantas.get(r, 0)}
                  for r in {*fijas, *(b for b, n in cuantas.items() if n >= 3 or self.parece_4k(b))} if os.path.isdir(r)]
        return sorted(salida, key=lambda c: c["ruta"])

    @staticmethod
    def parece_4k(carpeta: str) -> bool:
        return bool(ES_4K.search(os.path.basename(carpeta)))

    @staticmethod
    def propuesta(ruta: str, cuatrok: bool, carpetas: list[dict]) -> str:
        """La carpeta de ese tipo en el mismo disco; si no hay, la más usada."""
        disco = os.stat(ruta).st_dev
        buenas = [c for c in carpetas if c["cuatrok"] == cuatrok]
        return max(buenas, key=lambda c: (os.stat(c["ruta"]).st_dev == disco, c["cuantas"]), default={"ruta": ""})["ruta"]

    # ---- mover -----------------------------------------------------------
    def lanzar(self, pedidos: list[dict]) -> int:
        """`pedidos`: [{ruta, carpeta}]."""
        limpios = [(str(p.get("ruta") or ""), os.path.abspath(str(p.get("carpeta") or "/"))) for p in pedidos]
        if not limpios:
            raise operaciones.ErrorOperacion("No has elegido nada.")
        self.motor.repetidos.lanzar("moviendo", lambda: self._lote(limpios))
        return len(limpios)

    def _lote(self, pedidos: list[tuple[str, str]]) -> None:
        rep, hechas, errores = self.motor.repetidos, 0, []
        rep.resultado = None
        for i, (ruta, carpeta) in enumerate(pedidos, 1):
            if rep.parado:
                errores.append("Parado. Lo que quedaba no se ha tocado.")
                break
            rep.progreso = f"{i} de {len(pedidos)} · {os.path.basename(ruta)}"
            try:
                self.una(ruta, carpeta)
                hechas += 1
            except (OSError, ErrorFuente, operaciones.ErrorOperacion) as e:
                errores.append(f"{os.path.basename(ruta)}: {e.strerror if isinstance(e, OSError) else e}")
        self.motor.peliculas._guardar()
        rep.resultado = {"hechas": hechas, "liberado": 0, "errores": errores[:20], "texto": f"{hechas} movida{'' if hechas == 1 else 's'}"}
        if hechas and self.motor.config.get("aviso_torrents", True):
            self.motor.novedades.enviar(html.escape(f"📦 {hechas} películas cambiadas de carpeta"))

    def _cabe(self, carpeta: str, tamano: int) -> None:
        """Cuenta también lo que Download Station aún tiene que bajar a ese disco."""
        discos = [d for d in self.motor.espacio.discos() if any((carpeta + os.sep).startswith(r.rstrip(os.sep) + os.sep) for r in d["rutas"])]
        pendiente = max((d["bajando"] for d in discos), default=0)
        if shutil.disk_usage(carpeta).free - pendiente < tamano + operaciones.RESERVA:
            raise operaciones.ErrorOperacion("no cabe en ese disco" + (", contando lo que se está bajando." if pendiente else "."))

    def una(self, ruta: str, carpeta: str) -> str:
        from .motor import dentro_de_raices
        p = self.motor.peliculas
        a = p._conocida(ruta)
        if not os.path.isdir(carpeta) or not dentro_de_raices(os.path.realpath(carpeta)):
            raise operaciones.ErrorOperacion("esa carpeta no existe o está fuera de las permitidas.")
        base = p.base(ruta)
        if os.path.realpath(base) == os.path.realpath(carpeta):
            raise operaciones.ErrorOperacion("ya está en esa carpeta.")
        nueva = os.path.join(carpeta, os.path.relpath(ruta, base))
        if p.compartida_ahi([ruta]):
            raise operaciones.ErrorOperacion("un torrent la comparte desde esa misma carpeta; no se ha tocado.")
        with self.motor._lock:
            if os.path.lexists(nueva):
                raise operaciones.ErrorOperacion("en esa carpeta ya hay una con el mismo nombre.")
            subtitulos = [(s, os.path.join(os.path.dirname(nueva), os.path.basename(s))) for s in operaciones.acompanantes(ruta)]
            mismo = os.stat(carpeta).st_dev == os.stat(ruta).st_dev
            if not mismo:
                self._cabe(carpeta, a["tamano"])
            creada = not os.path.isdir(os.path.dirname(nueva))
            os.makedirs(os.path.dirname(nueva), exist_ok=True)
            try:
                for antes, ahora in [(ruta, nueva), *((s, d) for s, d in subtitulos if not os.path.lexists(d))]:
                    if mismo:
                        p._cambiar(antes, ahora, self.motor.repetidos._enlaces_a(antes))
                    else:
                        self._otro_disco(antes, ahora)
            except (OSError, operaciones.ErrorOperacion):
                if creada and not os.path.lexists(nueva):
                    operaciones.borrar_vacias(os.path.dirname(nueva), carpeta)
                raise
            operaciones.borrar_vacias(os.path.dirname(ruta), base)
        p.archivos[nueva] = p.archivos.pop(ruta)
        p.archivos[nueva]["fecha"] = os.stat(nueva).st_mtime_ns
        p._avisar_plex([ruta, nueva])
        log.info("Movida: %s → %s", ruta, nueva)
        return nueva

    def _otro_disco(self, antes: str, ahora: str) -> None:
        """Copia, compara entera, cambia lo que usan los torrents y, solo entonces, quita la de antes."""
        st = os.stat(antes)
        duros = [r for r in self._en_descargas(st) if r != antes]
        enlaces = self.motor.repetidos._enlaces_a(antes)
        if st.st_nlink > 1 + len(duros):
            raise operaciones.ErrorOperacion("tiene otro nombre (enlace duro) fuera de Descargas: moverla no liberaría espacio.")
        operaciones.copiar_seguro(antes, ahora)
        cambiados = []
        try:
            if not self.motor.repetidos.iguales(antes, ahora):
                raise operaciones.ErrorOperacion("la copia no ha salido idéntica; no se ha tocado.")
            for e in [*enlaces, *duros]:
                cambiados.append(e)
                operaciones.sustituir_por_enlace(e, ahora, duro=False)
        except (OSError, operaciones.ErrorOperacion):
            for e in cambiados:
                operaciones.sustituir_por_enlace(e, antes, duro=e in duros)
            os.remove(ahora)
            raise
        for e in duros:
            self.motor.historial.enlace_reparado(e, ahora, "mover_y_enlazar", st.st_size)
        os.remove(antes)
        self.motor.historial.cambiar_destino(antes, ahora)

    def _en_descargas(self, st: os.stat_result) -> list[str]:
        hallados = []
        for t in self.motor.config.tareas():
            for raiz, _, archivos in os.walk(t.get("origen") or ""):
                for n in archivos:
                    r = os.path.join(raiz, n)
                    try:
                        s = os.lstat(r)
                    except OSError:
                        continue
                    if (s.st_dev, s.st_ino) == (st.st_dev, st.st_ino) and r not in hallados:
                        hallados.append(r)
        return hallados

    # ---- repartir --------------------------------------------------------
    def repartir(self) -> dict:
        """Qué películas llevar de los discos casi llenos a los que tienen sitio. Las más grandes primero: menos movimientos."""
        discos, carpetas, p = self.motor.espacio.discos(), self.carpetas(), self.motor.peliculas
        for d in discos:
            d["pct"] = 100 * d["libre"] / d["total"]
        de = lambda ruta: max((d for d in discos if any((ruta + os.sep).startswith(r.rstrip(os.sep) + os.sep) for r in d["rutas"])),  # noqa: E731
                              key=lambda d: max(len(r) for r in d["rutas"]), default=None)
        libres = [d for d in discos if d["pct"] > OBJETIVO + 2]
        propuestas = []
        sitio = {id(d): d["libre"] - d["bajando"] - d["total"] * OBJETIVO / 100 for d in libres}
        for lleno in (d for d in discos if d["pct"] < OBJETIVO):
            falta = lleno["total"] * OBJETIVO / 100 - lleno["libre"]
            suyas = sorted((r for r in p.archivos if de(r) is lleno and os.path.isfile(r) and os.stat(r).st_nlink == 1), key=lambda r: -p.archivos[r]["tamano"])
            for ruta in suyas:
                if falta <= 0:
                    break
                tamano, cuatrok = p.archivos[ruta]["tamano"], p.archivos[ruta]["media"].get("resolucion") == "2160p"
                destinos = [(sitio[id(d)], c["ruta"], d) for c in carpetas if (d := de(c["ruta"])) and id(d) in sitio
                            and c["cuatrok"] == cuatrok and sitio[id(d)] >= tamano]
                if not destinos:
                    continue
                _, carpeta, d = max(destinos, key=lambda x: x[0])
                sitio[id(d)] -= tamano
                falta -= tamano
                propuestas.append({"ruta": ruta, "titulo": p.archivos[ruta]["titulo"], "anio": p.archivos[ruta]["anio"], "tamano": tamano,
                                   "carpeta": carpeta, "de": lleno["nombre"], "a": d["nombre"]})
        motivo = ""
        if not propuestas:
            if all(d["pct"] >= OBJETIVO for d in discos):
                motivo = "Todos los discos tienen sitio de sobra."
            elif not libres:
                motivo = "Todos los discos que veo están casi llenos. Si tienes otro con sitio, añádelo al stack y crea en él una carpeta de películas."
            else:
                motivo = "En el disco con sitio no hay ninguna carpeta de películas. Créala y ponla como destino en una tarea."
        return {"discos": discos, "propuestas": propuestas, "motivo": motivo, "objetivo": OBJETIVO, "analizado": p.hecho}
