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
        if hechas:
            self.motor.novedades.enviar(html.escape(f"📦 {hechas} películas cambiadas de carpeta"), tipo="limpieza")

    def _cabe(self, carpeta: str, tamano: int, reservado: int = 0) -> None:
        """Cuenta también lo que Download Station aún tiene que bajar a ese disco."""
        discos = [d for d in self.motor.espacio.discos() if any((carpeta + os.sep).startswith(r.rstrip(os.sep) + os.sep) for r in d["rutas"])]
        pendiente = max((d["bajando"] for d in discos), default=0)
        if shutil.disk_usage(carpeta).free - pendiente - reservado < tamano + operaciones.RESERVA:
            raise operaciones.ErrorOperacion("no cabe en ese disco" + (", contando lo que se está bajando." if pendiente else "."))

    def _plan(self, ruta: str, carpeta: str, reservado: dict | None = None, libres: set | frozenset = frozenset()) -> dict:
        """Todo lo que se comprueba antes de mover, sin tocar nada. Es lo mismo que enseña la prueba.

        `reservado`: {disco: bytes} de lo que iría antes; `libres`: rutas que para entonces ya no estarán."""
        from .motor import dentro_de_raices
        p = self.motor.peliculas
        a = p._conocida(ruta)
        if not os.path.isdir(carpeta) or not dentro_de_raices(os.path.realpath(carpeta)):
            raise operaciones.ErrorOperacion("esa carpeta no existe o está fuera de las permitidas.")
        base = p.base(ruta)
        if os.path.realpath(base) == os.path.realpath(carpeta):
            raise operaciones.ErrorOperacion("ya está en esa carpeta.")
        return self._plan_ruta(ruta, os.path.join(carpeta, os.path.relpath(ruta, base)), carpeta, a["tamano"], reservado, libres)

    def _plan_ruta(self, ruta: str, nueva: str, carpeta: str, tamano: int, reservado: dict | None = None, libres: set | frozenset = frozenset()) -> dict:
        if self.motor.peliculas.compartida_ahi([ruta]):
            raise operaciones.ErrorOperacion("un torrent la comparte desde esa misma carpeta; no se ha tocado.")
        if os.path.lexists(nueva) and nueva not in libres:
            raise operaciones.ErrorOperacion("en esa carpeta ya hay una con el mismo nombre.")
        st, disco = os.stat(ruta), os.stat(carpeta).st_dev
        enlaces, duros = self.motor.repetidos._enlaces_a(ruta), [r for r in self._en_descargas(st) if r != ruta]
        if disco != st.st_dev:
            if st.st_nlink > 1 + len(duros):
                raise operaciones.ErrorOperacion("tiene otro nombre (enlace duro) fuera de Descargas: moverla no liberaría espacio.")
            self._cabe(carpeta, tamano, (reservado or {}).get(disco, 0))
            if reservado is not None:
                reservado[disco] = reservado.get(disco, 0) + tamano
        return {"nueva": nueva, "mismo": disco == st.st_dev, "torrent": bool(enlaces or duros), "tamano": tamano}

    def simular(self, pedidos: list[dict], libres: set | frozenset = frozenset()) -> list[dict]:
        """Qué haría con cada una: [{nombre, texto, problema}]."""
        salida, reservado = [], {}
        for x in pedidos:
            ruta, carpeta = str(x.get("ruta") or ""), os.path.abspath(str(x.get("carpeta") or "/"))
            linea = {"nombre": os.path.basename(ruta), "texto": "", "problema": ""}
            try:
                plan = self._plan(ruta, carpeta, reservado, libres)
                como = "cambio inmediato" if plan["mismo"] else f"copia de {plan['tamano'] / 1024 ** 3:.0f} GB a otro disco"
                linea["texto"] = f"Va a {os.sep.join(carpeta.split(os.sep)[2:])} · {como}" + (" · el torrent sigue compartiendo" if plan["torrent"] else "")
            except (OSError, ErrorFuente, operaciones.ErrorOperacion) as e:
                linea["problema"] = str(e.strerror if isinstance(e, OSError) else e)
            salida.append(linea)
        return salida

    def una(self, ruta: str, carpeta: str) -> str:
        plan = self._plan(ruta, carpeta)
        nueva = self._trasladar(ruta, plan["nueva"], carpeta)
        self.motor.historial.anotar_cambio("movida", ruta, nueva, plan["tamano"])
        log.info("Movida: %s → %s", ruta, nueva)
        return nueva

    def _trasladar(self, ruta: str, nueva: str, carpeta: str, limite: str | None = "", plex: bool = True) -> str:
        """Cambia la ruta de una película y sus subtítulos, dentro de su disco o a otro.

        `limite`: hasta dónde se quitan las carpetas que queden vacías; sin decirlo, la de películas."""
        p = self.motor.peliculas
        base, tamano = p.base(ruta) if limite == "" else limite, os.path.getsize(ruta)
        with self.motor._lock:
            if os.path.lexists(nueva):
                raise operaciones.ErrorOperacion("en esa carpeta ya hay una con el mismo nombre.")
            subtitulos = [(s, operaciones.destino_acompanante(s, ruta, nueva)) for s in operaciones.acompanantes(ruta)]
            mismo = os.stat(carpeta).st_dev == os.stat(ruta).st_dev
            if not mismo:
                self._cabe(carpeta, tamano)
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
        if ruta in p.archivos:
            p.archivos[nueva] = p.archivos.pop(ruta)
            p.archivos[nueva]["fecha"] = os.stat(nueva).st_mtime_ns
        if plex:
            p._avisar_plex([ruta, nueva])
        return nueva

    # ---- deshacer --------------------------------------------------------
    def deshacer(self, id_: int) -> bool:
        """Devuelve una película a donde estaba. True si hay que esperar, porque es otro disco."""
        from .motor import dentro_de_raices
        c = self.motor.historial.cambio(id_)
        if not c or c["deshecho_en"]:
            raise operaciones.ErrorOperacion("Ese cambio ya no se puede deshacer.")
        antes, ahora = c["antes"], c["ahora"]
        if not os.path.isfile(ahora) or os.path.islink(ahora):
            raise operaciones.ErrorOperacion("Ya no está donde se dejó. Si la moviste después, deshaz primero ese cambio.")
        if not dentro_de_raices(os.path.realpath(ahora)) or not dentro_de_raices(antes):
            raise operaciones.ErrorOperacion("Esa carpeta está fuera de las permitidas.")
        carpeta = os.path.dirname(antes)
        while not os.path.isdir(carpeta):
            carpeta = os.path.dirname(carpeta)
        plan = self._plan_ruta(ahora, antes, carpeta, os.path.getsize(ahora))

        def hacer():
            self._trasladar(ahora, antes, carpeta)
            p = self.motor.peliculas
            if c["tipo"] == "renombrada" and antes in p.archivos:
                p.archivos[antes].update(id=None, propuesta=None, motivo="")      # vuelve a ser lo que decía su nombre
            p._guardar()
            self.motor.historial.cambio_deshecho(id_)
            log.info("Deshecho: %s → %s", ahora, antes)
        if plan["mismo"]:
            hacer()
            return False

        def de_fondo():
            rep = self.motor.repetidos
            rep.resultado, rep.progreso, errores = None, os.path.basename(antes), []
            try:
                hacer()
            except (OSError, ErrorFuente, operaciones.ErrorOperacion) as e:
                errores.append(f"{os.path.basename(ahora)}: {e.strerror if isinstance(e, OSError) else e}")
            rep.resultado = {"hechas": int(not errores), "liberado": 0, "errores": errores, "texto": "No se pudo deshacer" if errores else "Deshecho"}
        self.motor.repetidos.lanzar("moviendo", de_fondo)
        return True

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
        de = lambda ruta: self.motor.espacio.de(ruta, discos)  # noqa: E731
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
