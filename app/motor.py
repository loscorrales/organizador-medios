"""Escanea las carpetas, propone el destino de cada archivo y lo aplica."""
from __future__ import annotations

import glob
import hashlib
import logging
import os
import threading
import time

from . import avisos, nombres, operaciones
from .analizador import EXT_INCOMPLETOS, EXT_VIDEO, Analisis, analizar
from .configuracion import Configuracion
from .historial import Historial
from .tmdb import TMDB, ErrorTMDB

log = logging.getLogger("motor")


def raices_permitidas() -> list[str]:
    """Carpetas del NAS que la aplicación puede tocar."""
    valor = os.environ.get("RAICES", "").strip()
    if valor:
        raices = [r.strip() for r in valor.split(",") if r.strip()]
    else:
        raices = sorted(d for d in glob.glob("/volume*") if os.path.isdir(d)) or ["/medios"]
    return [os.path.abspath(r) for r in raices]


def dentro(ruta: str, carpeta: str) -> bool:
    if not ruta or not carpeta:
        return False
    ruta, carpeta = os.path.abspath(ruta), os.path.abspath(carpeta)
    return ruta == carpeta or ruta.startswith(carpeta.rstrip(os.sep) + os.sep)


def dentro_de_raices(ruta: str) -> bool:
    return any(dentro(ruta, r) for r in raices_permitidas())


class ErrorTarea(Exception):
    pass


class Motor:
    def __init__(self, config: Configuracion, historial: Historial):
        self.config = config
        self.historial = historial
        self._lock = threading.Lock()
        self.en_curso: dict | None = None
        self._revisar_avisados: set[str] = set()

    # ---- utilidades ------------------------------------------------------
    def tmdb(self) -> TMDB:
        return TMDB(self.config.get("tmdb_clave", ""), self.config.get("idioma", "es-ES"))

    def validar_tarea(self, tarea: dict) -> None:
        if not tarea.get("origen"):
            raise ErrorTarea("Falta la carpeta de origen (dónde están las descargas).")
        for campo, texto in (("origen", "de origen"), ("destino_peliculas", "de películas"),
                             ("destino_peliculas_4k", "de películas 4K"), ("destino_series", "de series")):
            ruta = tarea.get(campo)
            if ruta and not dentro_de_raices(ruta):
                raise ErrorTarea(f"La carpeta {texto} está fuera de las carpetas permitidas "
                                 f"({', '.join(raices_permitidas())}).")
        if not any(tarea.get(c) for c in ("destino_peliculas", "destino_peliculas_4k", "destino_series")):
            raise ErrorTarea("Indica al menos una carpeta de destino.")
        for campo in ("destino_peliculas", "destino_peliculas_4k", "destino_series"):
            if tarea.get(campo) and (dentro(tarea[campo], tarea["origen"]) or dentro(tarea["origen"], tarea[campo])):
                raise ErrorTarea("El origen y el destino no pueden estar uno dentro del otro.")

    @staticmethod
    def _base_destino(tarea: dict, info: Analisis) -> str:
        if info.tipo == "serie":
            return tarea.get("destino_series") or ""
        if info.es_4k and tarea.get("destino_peliculas_4k"):
            return tarea["destino_peliculas_4k"]
        return tarea.get("destino_peliculas") or ""

    # ---- escaneo ---------------------------------------------------------
    def archivos_candidatos(self, tarea: dict) -> tuple[list[tuple[str, int]], list[dict]]:
        """Devuelve (vídeos listos, vídeos que aún se están descargando)."""
        origen = tarea["origen"]
        if not os.path.isdir(origen):
            raise ErrorTarea(f"La carpeta de origen no existe: {origen}")
        minimo = int(tarea.get("tamano_minimo_mb") or 0) * 1024 * 1024
        espera = int(tarea.get("espera_minutos") or 0) * 60
        ahora = time.time()
        listos, esperando = [], []
        for raiz, dirs, archivos in os.walk(origen):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "@eaDir")
            hay_incompletos = any(os.path.splitext(a)[1].lower() in EXT_INCOMPLETOS for a in archivos)
            for nombre in sorted(archivos):
                ruta = os.path.join(raiz, nombre)
                ext = os.path.splitext(nombre)[1].lower()
                if ext not in EXT_VIDEO or os.path.islink(ruta):
                    continue
                try:
                    st = os.stat(ruta)
                except OSError:
                    continue
                if st.st_size < minimo:
                    continue
                if ("sample" in nombre.lower() or "muestra" in nombre.lower()) and st.st_size < 300 * 1024 * 1024:
                    continue
                if self.historial.ya_procesado(ruta, st.st_size):
                    continue
                if (ahora - st.st_mtime) < espera or hay_incompletos:
                    esperando.append({"origen": ruta, "nombre": nombre, "tamano": st.st_size})
                    continue
                listos.append((ruta, st.st_size))
        return listos, esperando

    def preparar(self, tarea: dict, ruta: str, tamano: int, tmdb: TMDB | None = None,
                 forzar: dict | None = None) -> dict:
        """Calcula qué es el archivo y dónde quedaría.

        `forzar` permite corregir a mano: {"tipo", "tmdb_id", "temporada", "episodio"}.
        """
        tmdb = tmdb or self.tmdb()
        carpeta = os.path.dirname(ruta)
        carpeta_nombre = os.path.basename(carpeta) if os.path.abspath(carpeta) != os.path.abspath(tarea["origen"]) else None
        nombre = os.path.basename(ruta)
        info = analizar(nombre, carpeta_nombre)
        item = {
            "id": hashlib.sha1(ruta.encode()).hexdigest()[:12],
            "origen": ruta,
            "nombre": nombre,
            "carpeta": os.path.relpath(carpeta, tarea["origen"]) if carpeta != tarea["origen"] else "",
            "tamano": tamano,
            "analisis": info.a_dict(),
            "coincidencia": None,
            "titulo_episodio": None,
            "destino": None,
            "estado": "revisar",
            "motivo": "",
        }
        coincidencia = None
        try:
            if forzar:
                if forzar.get("tipo") in ("pelicula", "serie"):
                    info.tipo = forzar["tipo"]
                if info.tipo == "serie":
                    if forzar.get("temporada") is not None:
                        info.temporada = int(forzar["temporada"])
                    if forzar.get("episodio") is not None:
                        info.episodios = [int(forzar["episodio"])]
                    info.temporada = info.temporada if info.temporada is not None else 1
                    info.episodios = info.episodios or [1]
                item["analisis"] = info.a_dict()
                if forzar.get("tmdb_id"):
                    d = tmdb.detalle(info.tipo, int(forzar["tmdb_id"]))
                    from .tmdb import Coincidencia
                    coincidencia = Coincidencia(d["tmdb_id"], info.tipo, d["titulo"], d["anio"], 100,
                                                d["poster"], d["titulo_original"])
            elif tmdb.configurado and info.titulo:
                coincidencia = tmdb.identificar(info)
        except ErrorTMDB as e:
            item["motivo"] = str(e)

        titulo, anio = info.titulo, info.anio
        if coincidencia:
            item["coincidencia"] = coincidencia.a_dict()
            titulo, anio = coincidencia.titulo, coincidencia.anio
        elif not item["motivo"]:
            item["motivo"] = ("No se encontró en TMDB; revisa el título." if tmdb.configurado
                              else "Sin comprobar: falta la clave de TMDB en Ajustes.")

        base = self._base_destino(tarea, info)
        if not titulo:
            item.update(estado="error", motivo="No se ha podido sacar un título del nombre del archivo.")
            return item
        if not base:
            que = "series" if info.tipo == "serie" else "películas"
            item.update(estado="sin_destino", motivo=f"Esta tarea no tiene carpeta para {que}.")
            return item

        ext = os.path.splitext(nombre)[1]
        if info.tipo == "serie":
            if coincidencia and len(info.episodios) == 1 and self.config.get("incluir_titulo_episodio", True):
                item["titulo_episodio"] = tmdb.titulo_episodio(coincidencia.tmdb_id, info.temporada or 0, info.episodios[0])
            destino = nombres.ruta_episodio(base, titulo, anio, info.temporada or 0, info.episodios or [1], ext,
                                            item["titulo_episodio"], self.config.get("carpeta_temporada", "Temporada"),
                                            self.config.get("incluir_titulo_episodio", True))
        else:
            destino = nombres.ruta_pelicula(base, titulo, anio, ext, info.resolucion,
                                            self.config.get("incluir_calidad", True))
        item["destino"] = destino

        minima = int(self.config.get("confianza_minima", 75))
        if os.path.lexists(destino):
            if tarea.get("si_existe") == "renombrar":
                item["destino"] = nombres.ruta_libre(destino)
            else:
                item.update(estado="existe", motivo="Ya está en la biblioteca con ese nombre.")
                return item
        if coincidencia and coincidencia.confianza >= minima:
            item.update(estado="listo", motivo="")
        elif coincidencia:
            item.update(estado="revisar", motivo=f"Coincidencia dudosa ({coincidencia.confianza} %). Compruébala.")
        return item

    def vista_previa(self, tarea: dict) -> dict:
        self.validar_tarea(tarea)
        listos, esperando = self.archivos_candidatos(tarea)
        tmdb = self.tmdb()
        items = [self.preparar(tarea, ruta, tamano, tmdb) for ruta, tamano in listos]
        self._resolver_duplicados(tarea, items)
        return {"items": items, "esperando": esperando, "tmdb": tmdb.configurado}

    @staticmethod
    def _resolver_duplicados(tarea: dict, items: list[dict]) -> None:
        vistos: set[str] = set()
        for item in items:
            destino = item.get("destino")
            if not destino or item["estado"] not in ("listo", "revisar"):
                continue
            if destino in vistos:
                if tarea.get("si_existe") == "renombrar":
                    raiz, ext = os.path.splitext(destino)
                    n = 2
                    while f"{raiz} ({n}){ext}" in vistos or os.path.lexists(f"{raiz} ({n}){ext}"):
                        n += 1
                    item["destino"] = f"{raiz} ({n}){ext}"
                else:
                    item.update(estado="existe", motivo="Otro archivo de esta lista va al mismo sitio.")
                    continue
            vistos.add(item["destino"])

    # ---- aplicar -----------------------------------------------------------
    def _validar_item(self, tarea: dict, item: dict) -> None:
        origen, destino = item.get("origen"), item.get("destino")
        if not origen or not destino:
            raise operaciones.ErrorOperacion("Faltan datos del archivo.")
        if not dentro(origen, tarea["origen"]):
            raise operaciones.ErrorOperacion("El archivo no está en la carpeta de origen de la tarea.")
        bases = [tarea.get(c) for c in ("destino_peliculas", "destino_peliculas_4k", "destino_series") if tarea.get(c)]
        if not any(dentro(destino, b) for b in bases):
            raise operaciones.ErrorOperacion("El destino está fuera de las carpetas de la tarea.")

    def aplicar(self, tarea: dict, items: list[dict], disparo: str = "manual", extra: dict | None = None) -> dict:
        if not self._lock.acquire(blocking=False):
            raise ErrorTarea("Ya hay otra tarea en marcha; espera a que termine.")
        try:
            return self._aplicar(tarea, items, disparo, extra or {})
        finally:
            self.en_curso = None
            self._lock.release()

    def _aplicar(self, tarea: dict, items: list[dict], disparo: str, extra: dict) -> dict:
        self.en_curso = {"tarea": tarea["nombre"], "inicio": time.time(), "total": len(items), "hechos": 0}
        id_ejec = self.historial.empezar_ejecucion(tarea["id"], disparo)
        resumen = {"hechos": 0, "errores": 0, "revisar": 0, "existen": 0, "esperando": 0,
                   "hechos_titulos": [], "errores_detalle": []}
        for clave, valor in extra.items():
            resumen[clave] = resumen.get(clave, 0) + valor
        carpetas_a_limpiar: set[str] = set()
        modo = tarea.get("modo", "mover")
        for item in items:
            titulo = self._titulo_legible(item)
            try:
                self._validar_item(tarea, item)
                destino = item["destino"]
                if os.path.lexists(destino):
                    if tarea.get("si_existe") == "renombrar":
                        destino = nombres.ruta_libre(destino)
                    else:
                        resumen["existen"] += 1
                        continue
                subtitulos = operaciones.acompanantes(item["origen"])
                tamano = os.path.getsize(item["origen"])
                modo_real = operaciones.aplicar(item["origen"], destino, modo, tarea.get("copiar_si_falla", False))
                hechos_subs = []
                for sub in subtitulos:
                    destino_sub = operaciones.destino_acompanante(sub, item["origen"], destino)
                    try:
                        operaciones.aplicar(sub, destino_sub, modo_real if modo_real != "mover_y_enlazar" else "mover",
                                            True)
                        hechos_subs.append([sub, destino_sub])
                    except operaciones.ErrorOperacion as e:
                        log.warning("Subtítulo %s: %s", sub, e)
                base = self._base_destino(tarea, Analisis(**item["analisis"]))
                self.historial.registrar(
                    tarea=tarea, origen=item["origen"], destino=destino, modo=modo_real,
                    tipo=item["analisis"]["tipo"], titulo=titulo, tamano=tamano, estado="hecho",
                    mensaje="Copiado porque el enlace duro no era posible." if modo_real != modo else "",
                    extras={"subtitulos": hechos_subs, "base": base})
                resumen["hechos"] += 1
                resumen["hechos_titulos"].append(titulo)
                if modo_real == "mover" and tarea.get("limpiar_restos", True):
                    carpetas_a_limpiar.add(os.path.dirname(item["origen"]))
                log.info("[%s] %s → %s (%s)", tarea["nombre"], item["origen"], destino, modo_real)
            except operaciones.ErrorOperacion as e:
                resumen["errores"] += 1
                resumen["errores_detalle"].append(f"{item.get('nombre', titulo)}: {e}")
                self.historial.registrar(tarea=tarea, origen=item.get("origen", ""), destino=item.get("destino"),
                                         modo=modo, tipo=item.get("analisis", {}).get("tipo"), titulo=titulo,
                                         tamano=item.get("tamano"), estado="error", mensaje=str(e))
                log.warning("[%s] %s: %s", tarea["nombre"], item.get("origen"), e)
            if self.en_curso:
                self.en_curso["hechos"] += 1
        for carpeta in carpetas_a_limpiar:
            operaciones.limpiar_restos(carpeta, tarea["origen"])
        self._avisar(tarea, resumen)
        self.historial.terminar_ejecucion(id_ejec, resumen)
        return resumen

    @staticmethod
    def _titulo_legible(item: dict) -> str:
        a = item.get("analisis") or {}
        c = item.get("coincidencia") or {}
        titulo = c.get("titulo") or a.get("titulo") or item.get("nombre", "")
        anio = c.get("anio") or a.get("anio")
        texto = f"{titulo} ({anio})" if anio else titulo
        if a.get("tipo") == "serie" and a.get("episodios"):
            texto += f" T{a.get('temporada') or 0}E{a['episodios'][0]:02d}"
        return texto

    def _avisar(self, tarea: dict, resumen: dict) -> None:
        if resumen["hechos"] and tarea.get("actualizar_plex") and self.config.get("plex_url") and self.config.get("plex_token"):
            try:
                avisos.plex_actualizar(self.config.get("plex_url"), self.config.get("plex_token"))
            except avisos.ErrorAviso as e:
                log.warning("Plex: %s", e)
        if (resumen["hechos"] or resumen["errores"] or resumen.get("revisar_nuevos")) and tarea.get("notificar") \
                and self.config.get("telegram_token") and self.config.get("telegram_chat"):
            try:
                avisos.telegram(self.config.get("telegram_token"), self.config.get("telegram_chat"),
                                avisos.resumen_telegram(tarea["nombre"], resumen))
            except avisos.ErrorAviso as e:
                log.warning("Telegram: %s", e)

    def ejecutar(self, tarea: dict, disparo: str = "manual") -> dict:
        """Escanea y aplica lo que sea seguro (o todo lo identificado si la
        tarea no exige seguridad)."""
        previa = self.vista_previa(tarea)
        aplicables, revisar, existen, nuevos = [], 0, 0, 0
        for item in previa["items"]:
            if item["estado"] == "listo" or (item["estado"] == "revisar" and item.get("destino")
                                             and not tarea.get("solo_seguros", True)):
                aplicables.append(item)
            elif item["estado"] == "revisar":
                revisar += 1
                if item["origen"] not in self._revisar_avisados:
                    self._revisar_avisados.add(item["origen"])
                    nuevos += 1
            elif item["estado"] == "existe":
                existen += 1
        return self.aplicar(tarea, aplicables, disparo,
                            {"revisar": revisar, "revisar_nuevos": nuevos, "existen": existen,
                             "esperando": len(previa["esperando"])})

    def deshacer(self, id_operacion: int) -> dict:
        op = self.historial.operacion(id_operacion)
        if not op:
            raise operaciones.ErrorOperacion("No existe esa operación.")
        if op["estado"] != "hecho":
            raise operaciones.ErrorOperacion("Esta operación no se puede deshacer.")
        extras = op.get("extras") or {}
        operaciones.deshacer(op["origen"], op["destino"], op["modo"], extras.get("base"))
        for origen_sub, destino_sub in extras.get("subtitulos", []):
            modo_sub = "mover" if op["modo"] == "mover_y_enlazar" else op["modo"]
            try:
                operaciones.deshacer(origen_sub, destino_sub, modo_sub, extras.get("base"))
            except operaciones.ErrorOperacion as e:
                log.warning("Subtítulo %s: %s", destino_sub, e)
        self.historial.marcar_deshecho(id_operacion)
        return self.historial.operacion(id_operacion)
