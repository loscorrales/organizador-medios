"""Ejecuta las tareas a su hora, dentro del propio contenedor."""
from __future__ import annotations

import datetime as dt
import html
import logging
import sqlite3
import threading
import time

from .novedades import Arreglo, Borrado, Parado
from .red import ErrorFuente

log = logging.getLogger("planificador")
VIGILAR_CADA = 600
VISTAZO_CADA = 60
MAX_LINEAS = 4
TRAS_MOVER = 120
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def _hora(texto: str) -> tuple[int, int]:
    try:
        h, m = (int(x) for x in (texto or "03:00").split(":")[:2])
        return max(0, min(23, h)), max(0, min(59, m))
    except ValueError:
        return 3, 0


def intervalo_segundos(prog: dict) -> int:
    cada = max(1, int(prog.get("cada") or 15))
    return cada * (3600 if prog.get("unidad") == "horas" else 60)


def proxima(tarea: dict, ultima: float | None, ahora: float | None = None) -> float | None:
    """Momento (epoch) de la próxima ejecución, o None si es manual/inactiva."""
    if not tarea.get("activa", True):
        return None
    prog = tarea.get("programacion") or {}
    ahora = ahora if ahora is not None else time.time()
    referencia = ultima or tarea.get("creada") or ahora
    tipo = prog.get("tipo", "manual")
    if tipo == "intervalo":
        return referencia + intervalo_segundos(prog)
    if tipo == "diaria":
        h, m = _hora(prog.get("hora"))
        dias = [int(d) for d in prog.get("dias") or []] or list(range(7))
        momento = dt.datetime.fromtimestamp(referencia)
        candidato = momento.replace(hour=h, minute=m, second=0, microsecond=0)
        if candidato.timestamp() <= referencia:
            candidato += dt.timedelta(days=1)
        for _ in range(8):
            if candidato.weekday() in dias:
                return candidato.timestamp()
            candidato += dt.timedelta(days=1)
    return None


def describir(prog: dict) -> str:
    tipo = prog.get("tipo", "manual")
    if tipo == "intervalo":
        cada = int(prog.get("cada") or 15)
        unidad = prog.get("unidad", "minutos")
        if cada == 1:
            unidad = "hora" if unidad == "horas" else "minuto"
            return f"Cada {unidad}"
        return f"Cada {cada} {unidad}"
    if tipo == "diaria":
        dias = sorted(int(d) for d in prog.get("dias") or [])
        hora = prog.get("hora", "03:00")
        if not dias or len(dias) == 7:
            return f"Todos los días a las {hora}"
        if dias == [0, 1, 2, 3, 4]:
            return f"De lunes a viernes a las {hora}"
        if dias == [5, 6]:
            return f"Fines de semana a las {hora}"
        return f"{', '.join(DIAS[d] for d in dias).capitalize()} a las {hora}"
    return "Solo cuando lo pidas"


class Planificador(threading.Thread):
    def __init__(self, config, historial, motor, paso: float = 20):
        super().__init__(name="planificador", daemon=True)
        self.config, self.historial, self.motor = config, historial, motor
        self.paso = paso
        self._parar = threading.Event()
        self.latido = time.time()
        self._vigilado = self._limpiado = self._copiado = self._ojeado = self._revisado = 0.0

    def parar(self) -> None:
        self._parar.set()

    def revisar(self, ahora: float | None = None) -> list[str]:
        """Lanza las tareas que tocan. Devuelve los id ejecutados."""
        ahora = ahora if ahora is not None else time.time()
        lanzadas = []
        if self.motor.pausado_hasta or self.motor.mudanza.activa:
            return lanzadas
        for tarea in self.config.tareas() if self.config.modulos()["ordenar"] else []:
            momento = proxima(tarea, self.historial.ultima_programada(tarea["id"]), ahora)
            if momento is None or momento > ahora:
                continue
            if self.motor.en_curso:
                break  # otra tarea está trabajando; se reintenta en la próxima vuelta
            try:
                resumen = self.motor.ejecutar(tarea, "programada")
                if resumen["hechos"] or resumen["errores"]:
                    log.info("Tarea «%s»: %s hechos, %s errores", tarea["nombre"], resumen["hechos"], resumen["errores"])
            except Exception as e:  # noqa: BLE001 - el planificador nunca debe morir
                log.warning("Tarea «%s» no se pudo ejecutar: %s", tarea["nombre"], e)
                id_ = self.historial.empezar_ejecucion(tarea["id"], "programada")
                self.historial.terminar_ejecucion(id_, {"hechos": 0, "errores": 1, "errores_detalle": [str(e)]})
            lanzadas.append(tarea["id"])
        return lanzadas

    def mantener(self, ahora: float | None = None) -> None:
        """Entre tareas: torrents cada 10 minutos, avisos de Plex y limpieza diaria del historial."""
        ahora = ahora or time.time()
        self.motor.novedades.revisar_plex(ahora)
        self.motor.novedades.revisar_manana(ahora)
        self.motor.novedades.revisar_cola(ahora)
        self.motor.puente.revisar(ahora)
        if self.motor.pausado_hasta or self.motor.mudanza.activa:      # ni vigilar: se arreglaría o se borraría algo a destiempo
            return None
        if self.config.modulos()["lite"]:
            return self._lo_justo(ahora)
        try:
            self.motor.ritmo.revisar(ahora)
        except ErrorFuente as e:
            log.info("%s", e)
        self.motor.deseos.revisar(ahora)
        # Dos minutos después de mover algo se mira que siga compartiéndose, sin esperar a la vuelta siguiente.
        recien = 0 < self.motor.movido <= ahora - TRAS_MOVER
        if ahora - self._ojeado >= VISTAZO_CADA and not self.motor.en_curso and self.config.modulos()["torrents"]:
            self._ojeado = ahora
            try:
                recien = self.motor.torrents.vistazo() or recien
                if ahora - self._revisado >= 3600:
                    self._revisado = ahora
                    self.motor.torrents.revisar_gestor()
            except ErrorFuente as e:
                log.info("%s", e)
        if (recien or ahora - self._vigilado >= VIGILAR_CADA) and not self.motor.en_curso:
            self._vigilado = ahora
            if recien:
                self.motor.movido = 0.0
            usar = self.config.modulos()
            try:
                self.motor.aprender_rutas()
            except ErrorFuente as e:
                log.info("%s", e)
            mensajes = self.motor.torrents.vigilar() if usar["torrents"] else []
            for m in mensajes:
                log.warning("%s", m)
            self._avisar_torrents(mensajes)
            if usar["torrents"] and (texto := self._seguro(lambda: self.motor.torrents.subida_parada(ahora))):
                self.motor.novedades.enviar("⚠️ <b>Subida</b>\n" + html.escape(texto), tipo="subida", breve=html.escape(texto))
            try:
                lleno = self.motor.espacio.frenar()
            except ErrorFuente as e:
                log.warning("%s", e)
                lleno = []
            lleno += self.motor.espacio.revisar()
            if lleno:
                self.motor.novedades.enviar("💾 <b>Espacio en disco</b>\n" + "\n".join(lleno), tipo="espacio", breve="\n".join(lleno))
            try:
                if usar["torrents"]:
                    self.motor.ocultas.avanzar()
                    self.motor.compartiendo.avanzar()
                    self.motor.respaldo.revisar(ahora)
            except (OSError, ErrorFuente) as e:
                log.warning("%s", e)
            if usar["archivos"]:
                self.motor.peliculas.reglas(ahora)
                self._seguro(lambda: self.motor.reglas.revisar(ahora))
            if usar["trackers"]:
                self._seguro(lambda: self.motor.cruzado.revisar(ahora))
            if usar["torrents"]:
                try:
                    self.motor.estadisticas.revisar(ahora)
                except OSError as e:
                    log.info("Estadísticas: %s", e)
            self._seguro(lambda: self.motor.informe.revisar(ahora))
        self.motor.resumen.revisar(ahora)
        self.motor.version.revisar(ahora)
        self._avisar_version()
        self._cuidar(ahora)

    def _avisar_version(self) -> None:
        """Una vez por versión. Con «Preguntar», con un botón para actualizar si Portainer está conectado."""
        v = self.motor.version.nueva
        if not v or v["version"] == self.config.get("version_avisada"):
            return
        self.config.actualizar({"version_avisada": v["version"]})
        cambios = "\n".join("· " + html.escape(c) for c in v["cambios"][:6])
        botones = [("⬆️ Actualizar", {"accion": "actualizar"}), ("Luego", {"accion": "nada"})] if self.motor.actualizador.configurado else None
        self.motor.novedades.enviar(f"🆕 <b>Versión {html.escape(v['version'])} del organizador</b>\n{cambios}", tipo="version",
                                    breve=f"· {html.escape(v['version'])}", botones=botones)

    @staticmethod
    def _seguro(trabajo) -> str:
        try:
            return trabajo()
        except ErrorFuente as e:
            log.info("%s", e)
            return ""

    def _avisar_torrents(self, mensajes: list[str]) -> None:
        """Un mensaje por tipo. Si son muchos, los primeros y cuántos más.
        Con «Preguntar», cada torrent que se puede reanudar va aparte, con sus botones."""
        n = self.motor.novedades
        if n.pregunta("torrents"):
            sueltos = [m for m in mensajes if isinstance(m, Parado) and m.tid][:MAX_LINEAS]
            for m in sueltos:
                n.enviar("⚠️ <b>Torrents</b>\n" + html.escape(m) + "\n¿Lo reanudo?", tipo="torrents",
                         botones=[("▶️ Reanudar", {"accion": "reanudar", "tid": m.tid}), ("Dejarlo así", {"accion": "nada"})])
            mensajes = [m for m in mensajes if not any(m is x for x in sueltos)]
        for tipo, titulo, suyos in (("torrents", "⚠️ <b>Torrents</b>", [m for m in mensajes if not isinstance(m, (Arreglo, Borrado))]),
                                    ("arreglos", "🔧 <b>Arreglado</b>", [m for m in mensajes if isinstance(m, Arreglo)]),
                                    ("borrados", "🗑 <b>Borrados del tracker</b>", [m for m in mensajes if isinstance(m, Borrado)])):
            if suyos:
                lineas = [html.escape(m) for m in suyos[:MAX_LINEAS]] + ([f"y {len(suyos) - MAX_LINEAS} más. Míralos en Torrents."] if len(suyos) > MAX_LINEAS else [])
                self.motor.novedades.enviar(titulo + "\n" + "\n".join(lineas), tipo=tipo, breve="\n".join(lineas))

    def _lo_justo(self, ahora: float) -> None:
        """Modo lite: ni torrents, ni discos, ni Telegram a la escucha, ni GitHub. Solo lo que no se puede dejar de hacer."""
        if self.motor.espacio.pausadas and not self.motor.en_curso:      # lo que se pausó antes de encenderlo se devuelve
            try:
                self.motor.espacio.frenar()
            except ErrorFuente as e:
                log.info("%s", e)
        self._cuidar(ahora)

    def _cuidar(self, ahora: float) -> None:
        """Copia de seguridad y limpieza diaria."""
        if ahora - self._copiado >= 3600 and not self.motor.en_curso:
            self._copiado = ahora
            try:
                self.motor.copias.revisar(ahora)
            except (OSError, sqlite3.Error) as e:
                log.warning("No se pudo guardar la copia de seguridad: %s", e)
        if ahora - self._limpiado >= 86400:
            self._limpiado = ahora
            self.historial.limpiar()
            self.motor.papelera.caducar(ahora)

    def run(self) -> None:
        log.info("Planificador en marcha")
        while not self._parar.wait(self.paso * 3 if self.config.modulos()["lite"] else self.paso):
            self.latido = time.time()
            for trabajo in (self.revisar, self.mantener):
                try:
                    trabajo()
                except Exception:  # noqa: BLE001 - el planificador nunca debe morir
                    log.exception("Error en el planificador")
