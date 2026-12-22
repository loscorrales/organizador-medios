"""Servidor web y API JSON (solo biblioteca estándar de Python)."""
from __future__ import annotations

import base64
import collections
import json
import logging
import mimetypes
import os
import re
import secrets
import socket
import ssl
import threading
import time
import urllib.parse
import uuid
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__, acceso, dos_pasos, libros, avisos, familia, formatos, mediainfo, novedades, operaciones, planificador
from .configuracion import DESTINOS, EXTRAS, SECRETOS, Configuracion
from .descargas import DownloadStation
from .fuentes import TVDB, AniDB, OMDb
from .gestores import GESTORES, deducir_rutas
from .historial import Historial
from .instantanea import Instantanea
from .motor import ErrorTarea, Motor, dentro, dentro_de_raices, raices_permitidas
from .musica import AcoustID
from .comparar import normalizar
from .plex import Plex, limpiar_token, limpiar_url, nuevo_cliente
from .red import ErrorFuente
from .resembrar import TorrentNoValido
from .seguro import Seguro
from .subtitulos import OpenSubtitles, idiomas
from .tmdb import TMDB
from .torrents import FORMAS
from .tracker import Tracker

log = logging.getLogger("web")
ESTATICOS = os.path.join(os.path.dirname(__file__), "estaticos")
FUENTES = {"fuente_peliculas": ("tmdb", "omdb", "tvdb"), "fuente_series": ("tmdb", "tvdb", "tvmaze", "omdb"),
           "fuente_anime": ("tmdb", "tvdb", "anidb", "tvmaze"), "fuente_musica": ("acoustid", "musicbrainz", "etiquetas"),
           "orden_tvdb": ("official", "dvd", "absolute"), "quien_avisa": ("organizador", "plex", "nadie")}
MAX_CONEXIONES = 40


NOMBRE_DS = "Download Station"


def nombrar(datos, nombre: str):
    """Los mensajes hablan de Download Station: con otro gestor, llevan su nombre. Las rutas no se tocan."""
    if nombre == NOMBRE_DS:
        return datos
    if isinstance(datos, str):
        return datos if datos.startswith("/") else datos.replace(NOMBRE_DS, nombre)
    if isinstance(datos, dict):
        return {k: v if k in ("gestores", "viejo", "nuevo") else nombrar(v, nombre) for k, v in datos.items()}
    return [nombrar(v, nombre) for v in datos] if isinstance(datos, list | tuple) else datos


class RegistroEnMemoria(logging.Handler):
    """Las últimas líneas del registro, para verlas en la web. Con `ruta` se guardan también en disco y sobreviven a
    los reinicios. Un mismo aviso repetido en diez minutos no se vuelve a escribir: se cuenta."""
    TOPE = 2 * 1024 * 1024
    REPETIDO = 600

    def __init__(self, maximo: int = 1000, ruta: str = ""):
        super().__init__()
        self.lineas: collections.deque = collections.deque(maxlen=maximo)
        self.ruta, self._ultimo = ruta, {}
        for nombre in (ruta + ".1", ruta) if ruta else ():
            try:
                with open(nombre, encoding="utf-8") as f:
                    self.lineas.extend(x for x in map(self._leer, f) if x)
            except OSError:
                pass

    @staticmethod
    def _leer(linea: str):
        try:
            x = json.loads(linea)
            return x if isinstance(x, dict) and {"fecha", "nivel", "texto"} <= x.keys() else None
        except ValueError:
            return None

    def emit(self, record: logging.LogRecord) -> None:
        try:
            texto = record.getMessage()
            visto = self._ultimo.get(texto)
            if visto and record.created - visto["fecha"] < self.REPETIDO:
                visto["veces"] = visto.get("veces", 1) + 1
                return
            linea = {"fecha": record.created, "nivel": record.levelname, "texto": texto[:2000]}
            if len(self._ultimo) > 300:
                self._ultimo.clear()
            self._ultimo[texto] = linea
            self.lineas.append(linea)
            if self.ruta:
                self._escribir(linea)
        except Exception:  # noqa: BLE001 - el registro nunca debe tumbar a quien escribe
            self.handleError(record)

    def _escribir(self, linea: dict) -> None:
        try:
            if os.path.getsize(self.ruta) > self.TOPE:
                os.replace(self.ruta, self.ruta + ".1")
        except OSError:
            pass
        try:
            with open(self.ruta, "a", encoding="utf-8") as f:
                f.write(json.dumps(linea, ensure_ascii=False) + "\n")
        except OSError:
            self.ruta = ""                              # disco lleno o sin permiso: sigue solo en memoria


class ErrorHTTP(Exception):
    def __init__(self, codigo: int, mensaje: str):
        super().__init__(mensaje)
        self.codigo = codigo


MAXIMO_IDS = 5000


class Imagen:
    """Respuesta que es una imagen (las portadas de los libros)."""

    def __init__(self, contenido: bytes, tipo: str):
        self.contenido, self.tipo = contenido, tipo


class Descarga:
    """Respuesta que el navegador guarda como archivo."""

    def __init__(self, nombre: str, contenido: bytes):
        self.nombre, self.contenido = nombre, contenido


class App:
    def __init__(self, config: Configuracion, historial: Historial, motor: Motor,
                 registro: RegistroEnMemoria | None = None):
        self.config, self.historial, self.motor = config, historial, motor
        self.seguro = Seguro(config)
        self._dos_pasos_nuevo, self._ultimo_codigo, self._turno_codigo = "", 0, threading.Lock()
        self.sesiones = acceso.Sesiones(os.path.join(config.carpeta, "sesiones.json"))
        self.registro = registro or RegistroEnMemoria()
        self.resultados: dict[str, dict] = {}
        self._reserva = threading.Lock()
        # Las pantallas lentas enseñan lo último que se sabe. Cualquier orden tuya las borra.
        self.vistas = {"torrents": Instantanea(lambda: self.motor.torrents.lista(), 15), "archivos": Instantanea(self._numeros_archivos, 60),
                       "pendiente": Instantanea(self._calcular_pendiente, 120), "limpieza": Instantanea(self._calcular_limpieza, 300)}

    def olvidar_vistas(self) -> None:
        for v in self.vistas.values():
            v.olvidar()

    # ---------------------------------------------------------------- tareas
    def _tarea(self, id_: str) -> dict:
        tarea = self.config.tarea(id_)
        if not tarea:
            raise ErrorHTTP(404, "Esa tarea no existe.")
        return tarea

    def _en_segundo_plano(self, tarea: dict, funcion, *args) -> None:
        def trabajo():
            try:
                self.resultados[tarea["id"]] = {"fin": time.time(), "resumen": funcion(*args)}
            except (ErrorTarea, operaciones.ErrorOperacion, ErrorFuente) as e:
                self.resultados[tarea["id"]] = {"fin": time.time(), "error": str(e)}
            except Exception as e:  # noqa: BLE001
                log.exception("Error ejecutando la tarea")
                self.resultados[tarea["id"]] = {"fin": time.time(), "error": f"Error inesperado: {e}"}
            finally:
                self.motor.en_curso = None

        # Marcamos «en curso» ya, para que la web lo vea al momento.
        with self._reserva:
            if self.motor.en_curso:
                raise ErrorHTTP(409, "Ya hay otra tarea en marcha; espera a que termine.")
            self.motor.en_curso = {"tarea": tarea["nombre"], "inicio": time.time(), "total": 0, "hechos": 0,
                                   "preparando": True}
        threading.Thread(target=trabajo, daemon=True).start()

    def resumen(self) -> dict:
        ahora, usar = time.time(), self.config.modulos()
        tareas = []
        for t in self.config.tareas():
            ultima = self.historial.ultima_ejecucion(t["id"])
            prox = planificador.proxima(t, self.historial.ultima_programada(t["id"]), ahora)
            tareas.append({**t, "descripcion_programa": planificador.describir(t["programacion"]),
                           "proxima": prox, "ultima": ultima, "resultado": self.resultados.get(t["id"])})
        return {"tareas": tareas, "en_curso": self.motor.en_curso, "raices": raices_permitidas(),
                "recientes": self._con_espacio(self.historial.lista(8)), "extras": self.config.get("extras", []),
                "torrents": self.motor.torrents.estado if usar["torrents"] and self.motor.gestor().configurado else None, "modulos": usar,
                "avisos": self._avisos_configuracion(),
                "nueva": self.motor.version.nueva, "actualizable": self.motor.actualizador.configurado, "actualizando": self.motor.actualizador.en_curso,
                "error_actualizar": self.motor.actualizador.error, "pausa": self.motor.pausado_hasta, "mudanza": self.motor.mudanza.activa, "avanzada": bool(self.config.get("vista_avanzada")), "packs": bool(self.config.get("temporadas_packs")), "tracker": self.motor.tracker().configurado,
                "espacio": [self.motor.espacio.texto(d) for d in self.motor.espacio.ultimo if d["estado"] and usar["discos"]]}

    @staticmethod
    def _con_espacio(lista: list[dict]) -> list[dict]:
        """Comprueba en el disco si cada archivo está una sola vez o dos."""
        for op in lista:
            if op["estado"] in ("hecho", "reparado") and op["modo"] in ("enlace_duro", "copiar", "mover_y_enlazar"):
                op["doble"] = operaciones.ocupa_doble(op["origen"], op["destino"])
        return lista

    def _avisos_configuracion(self) -> list[str]:
        avisos_ = self.motor.avisos_fuentes() + (self.motor.torrents.avisos_gestor if self.config.modulos()["torrents"] else [])
        if not self.config.tareas():
            avisos_.append("Aún no hay tareas. Crea una para decir de dónde a dónde se ordenan los archivos.")
        return avisos_

    # --------------------------------------------------------------- carpetas
    @staticmethod
    def carpetas(ruta: str, con_archivos: bool = False) -> dict:
        raices = raices_permitidas()
        if not ruta:
            return {"ruta": "", "padre": None, "carpetas": [{"nombre": r, "ruta": r} for r in raices if os.path.isdir(r)]}
        ruta = os.path.abspath(ruta)
        if not dentro_de_raices(ruta):
            raise ErrorHTTP(403, "Esa carpeta está fuera de las permitidas.")
        if not os.path.isdir(ruta):
            raise ErrorHTTP(404, "Esa carpeta no existe.")
        try:
            nombres = sorted((n for n in os.listdir(ruta) if not n.startswith((".", "@", "#"))), key=str.lower)
        except OSError as e:
            raise ErrorHTTP(403, f"No se puede leer la carpeta: {e.strerror}") from e
        lista = [{"nombre": n, "ruta": os.path.join(ruta, n)} for n in nombres if os.path.isdir(os.path.join(ruta, n))]
        padre = os.path.dirname(ruta)
        r = {"ruta": ruta, "padre": padre if dentro_de_raices(padre) else "", "carpetas": lista}
        if con_archivos:
            r["archivos"] = [{"nombre": n, "ruta": p, "tamano": os.path.getsize(p)} for n in nombres
                             if os.path.isfile(p := os.path.join(ruta, n))][:1000]
        return r

    # ------------------------------------------------------------ enrutado
    RUTAS = [
        ("GET", r"/api/estado", "estado", False),
        ("POST", r"/api/primera-vez", "primera_vez", False),
        ("POST", r"/api/entrar", "entrar", False),
        ("POST", r"/api/salir", "salir", False),
        ("GET", r"/api/resumen", "api_resumen", True),
        ("GET", r"/api/ajustes", "ajustes", True),
        ("PUT", r"/api/ajustes", "guardar_ajustes", True),
        ("POST", r"/api/ajustes/contrasena", "cambiar_contrasena", True),
        ("POST", r"/api/probar/(\w+)", "probar", True),
        ("GET", r"/api/formatos", "api_formatos", True),
        ("POST", r"/api/formatos/probar", "probar_formato", True),
        ("POST", r"/api/tareas", "guardar_tarea", True),
        ("DELETE", r"/api/tareas/([\w-]+)", "borrar_tarea", True),
        ("POST", r"/api/tareas/([\w-]+)/vista-previa", "vista_previa", True),
        ("POST", r"/api/tareas/([\w-]+)/recalcular", "recalcular", True),
        ("POST", r"/api/tareas/([\w-]+)/aplicar", "aplicar", True),
        ("POST", r"/api/tareas/([\w-]+)/decidir", "decidir", True),
        ("POST", r"/api/tareas/([\w-]+)/ejecutar", "ejecutar", True),
        ("GET", r"/api/buscar", "buscar", True),
        ("GET", r"/api/torrents", "torrents", True),
        ("POST", r"/api/torrents/quitar", "quitar_torrents", True),
        ("GET", r"/api/limpieza", "limpieza", True),
        ("POST", r"/api/limpieza/borrar", "limpieza_borrar", True),
        ("POST", r"/api/limpieza/vacias", "limpieza_vacias", True),
        ("POST", r"/api/limpieza/ocultar", "limpieza_ocultar", True),
        ("GET", r"/api/repetidos", "repetidos", True),
        ("POST", r"/api/repetidos/(buscar|borrar|parar)", "repetidos_orden", True),
        ("GET", r"/api/archivos", "archivos_resumen", True),
        ("GET", r"/api/papelera", "papelera", True),
        ("GET", r"/api/pendiente", "pendiente", True),
        ("POST", r"/api/simular/(mover|versiones|quitar|episodios|compartiendo)", "simular", True),
        ("GET", r"/api/cambios", "cambios", True),
        ("GET", r"/api/casa", "casa", True),
        ("GET", r"/api/dias", "dias", True),
        ("GET", r"/api/arreglar", "arreglar", True),
        ("POST", r"/api/arreglar", "arreglar_ya", True),
        ("GET", r"/api/bloque", "bloque", True),
        ("POST", r"/api/bloque/(mirar|aplicar|deshacer)", "bloque_orden", True),
        ("GET", r"/api/aprendido", "aprendido", True),
        ("POST", r"/api/aprendido/olvidar", "aprendido_olvidar", True),
        ("GET", r"/api/deseos", "deseos", True),
        ("POST", r"/api/deseos/(anadir|quitar)", "deseos_orden", True),
        ("GET", r"/api/torrents/buscar", "buscar_torrents", True),
        ("GET", r"/api/torrents/copia", "respaldo", True),
        ("GET", r"/api/torrents/copia\.zip", "respaldo_zip", True),
        ("POST", r"/api/torrents/copia/recuperar", "respaldo_recuperar", True),
        ("POST", r"/api/cambios/(\d+)/deshacer", "cambio_deshacer", True),
        ("GET", r"/api/coleccion/(sagas|danados|idioma|olvidadas|soltar|series)", "coleccion", True),
        ("POST", r"/api/coleccion/(sagas|danados|idioma|olvidadas|series)", "coleccion_buscar", True),
        ("POST", r"/api/coleccion/(quitar|soltar|quitar-episodios)", "coleccion_quitar", True),
        ("GET", r"/api/tracker", "tracker_opciones", True),
        ("POST", r"/api/tracker", "tracker_bajar", True),
        ("POST", r"/api/papelera/(restaurar|vaciar)", "papelera_orden", True),
        ("GET", r"/api/repartir", "repartir", True),
        ("POST", r"/api/mover", "mover", True),
        ("POST", r"/api/compartiendo/reintentar", "compartiendo_reintentar", True),
        ("POST", r"/api/torrents/vincular", "vincular", True),
        ("GET", r"/api/peliculas", "peliculas", True),
        ("POST", r"/api/peliculas/(analizar|renombrar|quitar|dejar|cotejar|compartir|rastrear|mejorar)", "peliculas_orden", True),
        ("GET", r"/api/copias", "copias", True),
        ("POST", r"/api/copias", "copia_nueva", True),
        ("GET", r"/api/copias/([\w-]+\.zip)", "copia_bajar", True),
        ("POST", r"/api/copias/restaurar", "copia_restaurar", True),
        ("POST", r"/api/torrents/rescatar", "rescatar", True),
        ("POST", r"/api/torrents/rescatar-todos", "rescatar_todos", True),
        ("POST", r"/api/torrents/recargar", "recargar", True),
        ("POST", r"/api/torrents/resembrar", "resembrar", True),
        ("POST", r"/api/torrents/reanudar", "reanudar", True),
        ("POST", r"/api/plex/conectar", "plex_conectar", True),
        ("POST", r"/api/plex/comprobar", "plex_comprobar", True),
        ("POST", r"/api/enlaces/probar", "probar_enlaces", True),
        ("GET", r"/api/enlaces", "enlaces", True),
        ("POST", r"/api/enlaces/detectar", "detectar_enlaces", True),
        ("GET", r"/api/semillas", "semillas", True),
        ("POST", r"/api/semillas(/compartir)?", "semillas_orden", True),
        ("POST", r"/api/trackers", "guardar_tracker", True),
        ("POST", r"/api/gestor", "guardar_gestor", True),
        ("DELETE", r"/api/trackers/(\w+)", "borrar_tracker", True),
        ("POST", r"/api/enlaces/reparar", "reparar_enlaces", True),
        ("POST", r"/api/enlaces/olvidar", "olvidar_enlaces", True),
        ("GET", r"/api/cruzado", "cruzado", True),
        ("POST", r"/api/cruzado/(buscar|anadir|descartar)", "cruzado_orden", True),
        ("GET", r"/api/reglas", "reglas", True),
        ("POST", r"/api/reglas", "guardar_regla", True),
        ("DELETE", r"/api/reglas/(\w+)", "borrar_regla", True),
        ("POST", r"/api/reglas/(\w+)/(mirar|aplicar)", "regla_orden", True),
        ("GET", r"/api/salud", "salud", True),
        ("GET", r"/api/discos", "discos_estado", True),
        ("GET", r"/api/libros", "libros_estado", True),
        ("POST", r"/api/libros/enviar", "enviar_libro", True),
        ("GET", r"/api/libros/portada", "portada_libro", True),
        ("POST", r"/api/actualizar", "actualizar_app", True),
        ("POST", r"/api/dos-pasos/(empezar|activar|quitar)", "dos_pasos", True),
        ("GET", r"/api/https", "https_estado", True),
        ("POST", r"/api/https/(encender|apagar|obligar|soltar|certificado|renovar)", "https_orden", True),
        ("GET", r"/api/informe", "ver_informe", True),
        ("GET", r"/api/torrents/ratio", "ayuda_ratio", True),
        ("POST", r"/api/pausa", "pausa", True),
        ("GET", r"/api/mudanza", "mudanza", True),
        ("POST", r"/api/mudanza/(preparar|empezar|cambiar|deshacer|limpiar|olvidar)", "mudanza_orden", True),
        ("GET", r"/api/reetiquetar", "reetiquetar", True),
        ("POST", r"/api/reetiquetar/(mirar|aplicar|deshacer|corregir)", "reetiquetar_orden", True),
        ("GET", r"/api/buscar-todo", "buscar_todo", True),
        ("GET", r"/api/estadisticas", "estadisticas", True),
        ("POST", r"/api/peliculas/luego", "idioma_luego", True),
        ("GET", r"/api/historial", "historial_", True),
        ("POST", r"/api/historial/(\d+)/deshacer", "deshacer", True),
        ("POST", r"/api/historial/(\d+)/subtitulos", "subtitulos", True),
        ("GET", r"/api/carpetas", "api_carpetas", True),
        ("POST", r"/api/carpetas", "crear_carpeta", True),
        ("GET", r"/api/registro", "api_registro", True),
        ("GET", r"/api/puente", "puente", True),
        ("POST", r"/api/puente/(abrir|permitir|olvidar)", "puente_orden", True),
        # Para el bot de descargas, con su propia clave
        ("POST", r"/api/bot/emparejar", "bot_emparejar", False),
        ("POST", r"/api/bot/(hola|consultar|seguir|novedades|quitar|avisos|boton)", "bot_orden", False),
    ]

    def estado(self, ctx, cuerpo, q):
        return {"configurada": bool(self.config.get("contrasena")), "sesion": ctx["sesion_valida"],
                "version": __version__}

    def _validar_contrasena(self, contrasena: str) -> None:
        if not isinstance(contrasena, str) or not 8 <= len(contrasena) <= 200:
            raise ErrorHTTP(400, "La contraseña debe tener al menos 8 caracteres.")

    def primera_vez(self, ctx, cuerpo, q):
        if self.config.get("contrasena"):
            raise ErrorHTTP(403, "La contraseña ya está configurada.")
        self._validar_contrasena(cuerpo.get("contrasena"))
        if not self.config.poner_contrasena(acceso.hash_contrasena(cuerpo["contrasena"]), solo_si_falta=True):
            raise ErrorHTTP(403, "La contraseña ya está configurada.")
        ctx["nueva_sesion"] = self.sesiones.crear()
        return {"ok": True}

    def entrar(self, ctx, cuerpo, q):
        if self.sesiones.bloqueado(ctx["ip"]):
            raise ErrorHTTP(429, "Demasiados intentos. Espera unos minutos.")
        guardada, escrita = self.config.get("contrasena", ""), str(cuerpo.get("contrasena") or "")[:200]
        if not self.sesiones.turno.acquire(timeout=5):
            raise ErrorHTTP(429, "Demasiados intentos. Espera unos segundos.")
        try:
            correcta = acceso.comprobar(escrita, guardada)
            if correcta and f"${acceso.ITERACIONES}$" not in guardada:  # se refuerza la de versiones anteriores
                self.config.poner_contrasena(acceso.hash_contrasena(escrita))
        finally:
            self.sesiones.turno.release()
        if not correcta:
            self.sesiones.fallo(ctx["ip"])
            time.sleep(0.8)
            raise ErrorHTTP(401, "Contraseña incorrecta.")
        if secreto := self.config.get("dos_pasos_secreto"):
            escrito = str(cuerpo.get("codigo") or "").strip()[:40]
            if not escrito:
                return {"falta_codigo": True}
            if not self._codigo_vale(secreto, escrito):
                self.sesiones.fallo(ctx["ip"])
                time.sleep(0.8)
                raise ErrorHTTP(401, "Ese código no vale. Prueba con el siguiente.")
        ctx["nueva_sesion"] = self.sesiones.crear()
        return {"ok": True}

    # ---- doble verificación ------------------------------------------------
    def _codigo_vale(self, secreto: str, escrito: str) -> bool:
        with self._turno_codigo:
            if cuenta := dos_pasos.comprobar(secreto, escrito, self._ultimo_codigo):
                self._ultimo_codigo = cuenta
                return True
            guardados, h = list(self.config.get("dos_pasos_repuesto") or []), dos_pasos.huella(escrito)
            if len(escrito) >= 10 and h in guardados:            # los de repuesto valen una sola vez
                self.config.actualizar({"dos_pasos_repuesto": [x for x in guardados if x != h]})
                log.info("Se ha entrado con un código de repuesto. Quedan %s.", len(guardados) - 1)
                return True
            return False

    def dos_pasos(self, ctx, cuerpo, q, orden):
        if self.sesiones.bloqueado(ctx["ip"]):
            raise ErrorHTTP(429, "Demasiados intentos. Espera unos minutos.")
        if orden == "empezar":
            if not acceso.comprobar(str(cuerpo.get("contrasena") or ""), self.config.get("contrasena", "")):
                self.sesiones.fallo(ctx["ip"])
                raise ErrorHTTP(400, "La contraseña no es correcta.")
            if self.config.get("dos_pasos_secreto"):
                raise ErrorHTTP(409, "Ya está activada.")
            self._dos_pasos_nuevo = dos_pasos.nuevo_secreto()
            url = dos_pasos.direccion(self._dos_pasos_nuevo)
            return {"secreto": self._dos_pasos_nuevo, "url": url, "qr": dos_pasos.qr_svg(url)}
        if orden == "activar":
            if not self._dos_pasos_nuevo:
                raise ErrorHTTP(409, "Empieza otra vez.")
            if not (cuenta := dos_pasos.comprobar(self._dos_pasos_nuevo, str(cuerpo.get("codigo") or ""))):
                raise ErrorHTTP(400, "Ese código no coincide. Mira que el móvil tenga la hora automática y prueba con el siguiente.")
            repuesto = dos_pasos.nuevos_de_repuesto()
            self.config.actualizar({"dos_pasos_secreto": self._dos_pasos_nuevo, "dos_pasos_repuesto": [dos_pasos.huella(c) for c in repuesto]})
            self._dos_pasos_nuevo, self._ultimo_codigo = "", cuenta
            self.sesiones.cerrar_todas()                          # los demás aparatos tienen que volver a entrar
            ctx["nueva_sesion"] = self.sesiones.crear()
            log.info("Doble verificación activada")
            return {"repuesto": repuesto}
        secreto = self.config.get("dos_pasos_secreto")
        if secreto and not self._codigo_vale(secreto, str(cuerpo.get("codigo") or "")):
            self.sesiones.fallo(ctx["ip"])
            raise ErrorHTTP(400, "Ese código no vale.")
        self.config.actualizar({"dos_pasos_secreto": "", "dos_pasos_repuesto": []})
        log.info("Doble verificación quitada")
        return {"ok": True}

    # ---- https ---------------------------------------------------------------
    def https_estado(self, ctx, cuerpo, q):
        return {**self.seguro.estado(), "cifrada": ctx["cifrada"]}

    def https_orden(self, ctx, cuerpo, q, orden):
        s, maquina = self.seguro, re.sub(r":\d+$", "", ctx["maquina"])
        try:
            if orden == "encender":
                s.encender(maquina)
            elif orden == "renovar":
                s.crear(maquina)
            elif orden == "certificado":
                s.poner(str(cuerpo.get("certificado") or ""), str(cuerpo.get("clave") or ""))
                s.encender(maquina)
            elif orden == "obligar":
                if not ctx["cifrada"]:                            # si no te funciona, te quedarías fuera
                    raise ErrorHTTP(409, "Entra primero por https:// para comprobar que te funciona, y actívalo desde ahí.")
                self.config.actualizar({"https_obligatorio": True})
            else:
                self.config.actualizar({"https_obligatorio": False, **({"https_activo": False} if orden == "apagar" else {})})
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(400, str(e)) from e
        return self.https_estado(ctx, cuerpo, q)

    # ---- pausa, informe, ratio y mudanza ----------------------------------------
    def pausa(self, ctx, cuerpo, q):
        horas = self._entero(cuerpo.get("horas"), 0, 168)
        self.config.actualizar({"pausa_hasta": time.time() + horas * 3600 if horas else 0})
        log.info("Todo en pausa durante %s horas", horas) if horas else log.info("Fin de la pausa")
        return {"hasta": self.motor.pausado_hasta}

    def ver_informe(self, ctx, cuerpo, q):
        return self.motor.informe.de(q.get("mes", ""))

    def ayuda_ratio(self, ctx, cuerpo, q):
        try:
            return self.motor.torrents.ayuda_ratio()
        except ErrorFuente as e:
            raise ErrorHTTP(400, str(e)) from e

    def mudanza(self, ctx, cuerpo, q):
        try:
            return self.motor.mudanza.estado()
        except ErrorFuente as e:
            raise ErrorHTTP(400, str(e)) from e

    def mudanza_orden(self, ctx, cuerpo, q, orden):
        m = self.motor.mudanza
        try:
            if orden == "preparar":
                return m.preparar(str(cuerpo.get("gestor") or ""), str(cuerpo.get("url") or "").strip(), str(cuerpo.get("usuario") or ""), str(cuerpo.get("contrasena") or ""),
                                  bool(cuerpo.get("sin_verificar")), self._rutas_escritas(str(cuerpo.get("rutas") or "")))
            if orden == "empezar":
                return {"cuantos": m.lanzar(bool(cuerpo.get("rapido", True)))}
            return {"cuantos": getattr(m, orden)() or 0}
        except (operaciones.ErrorOperacion, ErrorFuente) as e:
            raise ErrorHTTP(409, str(e)) from e

    def salir(self, ctx, cuerpo, q):
        self.sesiones.cerrar(ctx["token"])
        ctx["borrar_sesion"] = True
        return {"ok": True}

    def api_resumen(self, ctx, cuerpo, q):
        return self.resumen()

    def ajustes(self, ctx, cuerpo, q):
        c = self.motor.compartiendo
        return {**self.config.publicos(), "mediainfo": mediainfo.disponible(), "gestor": self.motor.cual_gestor, "gestor_da_torrent": self.motor.gestor().da_torrent, "gestores": [
            {"id": i, "nombre": n, "ejemplo": e, "usuario": u, "ayuda": a} for i, (_, n, e, u, a) in GESTORES.items()], "compartiendo_error": c.error, "compartiendo_en_curso": c.en_curso, "tipos_aviso": [{"id": t, "nombre": n, "detalle": d, "modo": self.motor.novedades.modo(t), "modos": list(novedades.Novedades.modos(t)),
                            "pregunta": novedades.PREGUNTAN.get(t, ""), "bot": self.motor.novedades.canal(t)} for t, (n, d, _) in novedades.TIPOS.items()],
            "bot_conectado": self.motor.puente.conectado, "actualizador": self.motor.actualizador.estado(), "ritmo_ahora": self.motor.ritmo.aplicado, "ritmo_motivo": self.motor.ritmo.motivo, "ritmo_error": self.motor.ritmo.error}

    @staticmethod
    def _decimal(valor, minimo: float, maximo: float) -> float:
        try:
            n = float(str(valor).replace(",", "."))
        except ValueError:
            raise ErrorHTTP(400, "Tiene que ser un número.") from None
        if not minimo <= n <= maximo:
            raise ErrorHTTP(400, f"Tiene que estar entre {minimo:g} y {maximo:g}.")
        return round(n, 2)

    @staticmethod
    def _entero(valor, minimo: int, maximo: int) -> int:
        try:
            return max(minimo, min(maximo, int(valor or 0)))
        except (TypeError, ValueError) as e:
            raise ErrorHTTP(400, "Escribe un número.") from e

    def guardar_ajustes(self, ctx, cuerpo, q):
        cambios = {}
        for clave, valor in cuerpo.items():
            if clave in ("dos_pasos_secreto", "dos_pasos_repuesto"):
                continue                                         # solo con su contraseña y su código
            if clave in SECRETOS:
                if valor is None:
                    cambios[clave] = ""
                elif isinstance(valor, str) and valor.strip():
                    cambios[clave] = valor if "contrasena" in clave else limpiar_token(valor) if clave == "plex_token" else valor.strip()
            elif clave == "plex_url":
                cambios[clave] = limpiar_url(str(valor or ""))
            elif clave == "extras":
                cambios[clave] = [e for e in EXTRAS if isinstance(valor, list) and e in valor]
            elif clave in ("probar_otras_fuentes", "subtitulos_solo_exactos", "leer_mediainfo", "ds_sin_verificar", "ds_recargar_solo",
                           "aviso_ficha", "aviso_torrents", "regla_4k", "regla_analizar", "aviso_semanal", "telegram_botones", "pausar_sin_sitio", "ocultar_carpetas", "archivos_avanzado", "avisar_version", "usar_trackers", "usar_ordenar", "usar_torrents", "usar_discos", "modo_lite", "vista_avanzada", "ritmo_activo", "regla_versiones", "temporadas_packs", "familia", "usar_archivos", "avisos_silencio", "cruzado", "cruzado_auto", "libros_internet", "usar_registro"):
                cambios[clave] = bool(valor)
            elif clave in FUENTES:
                if valor not in FUENTES[clave]:
                    raise ErrorHTTP(400, "Esa fuente no sirve para ese tipo de archivo.")
                cambios[clave] = valor
            elif clave in ("formato_pelicula", "formato_serie", "formato_anime", "formato_musica", "formato_libro", "formato_audiolibro", "formato_comic"):
                tipo = clave.removeprefix("formato_")
                try:
                    formatos.probar(tipo, str(valor or ""))
                except formatos.ErrorFormato as e:
                    nombres = {"pelicula": "películas", "musica": "música", "serie": "series"}
                    raise ErrorHTTP(400, f"Formato de {nombres.get(tipo, tipo)}: {e}") from e
                cambios[clave] = str(valor).strip()
            elif clave in ("portainer_stack", "portainer_bot"):
                texto = str(valor or "").strip()
                if texto and not re.fullmatch(r"[\w.-]{1,64}", texto):
                    raise ErrorHTTP(400, "Ese nombre de stack no es válido.")
                cambios[clave] = texto or ("organizador-medios" if clave == "portainer_stack" else "")
            elif clave == "avisos_bot":
                v = valor if isinstance(valor, dict) else {}
                cambios[clave] = {**(self.config.get("avisos_bot") or {}), **{t: c for t, c in v.items() if t in novedades.TIPOS and c in novedades.CANALES}}
            elif clave in ("kavita_url", "komga_url", "abs_url", "portainer_url"):
                cambios[clave] = limpiar_url(str(valor or ""))
            elif clave in ("smtp_servidor", "smtp_usuario", "smtp_remitente", "lector_correo", "cwa_carpeta"):
                texto = str(valor or "").strip()[:300]
                if clave == "cwa_carpeta" and texto and not dentro_de_raices(texto):
                    raise ErrorHTTP(400, "Esa carpeta está fuera de los discos del contenedor.")
                if clave in ("smtp_remitente", "lector_correo") and texto and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", texto):
                    raise ErrorHTTP(400, "Ese correo no parece válido.")
                cambios[clave] = texto
            elif clave == "smtp_puerto":
                cambios[clave] = self._entero(valor, 1, 65535)
            elif clave == "subtitulos_idiomas":
                cambios[clave] = ",".join(idiomas(str(valor or ""))) or "es"
            elif clave == "ds_ratio_minimo":
                cambios[clave] = self._decimal(valor, 0, 20)
            elif clave in ("ds_dias_minimos", "espacio_minimo", "papelera_dias"):
                cambios[clave] = self._entero(valor, 0, {"ds_dias_minimos": 365, "papelera_dias": 60}.get(clave, 50))
            elif clave in ("ritmo_dia", "ritmo_noche", "ritmo_plex"):
                try:
                    cambios[clave] = max(0.0, min(1000.0, float(str(valor or 0).replace(",", "."))))
                except ValueError as e:
                    raise ErrorHTTP(400, "Escribe un número.") from e
            elif clave == "avisos":
                v = valor if isinstance(valor, dict) else {}
                cambios[clave] = {**(self.config.get("avisos") or {}), **{t: m for t, m in v.items() if t in novedades.TIPOS and m in novedades.Novedades.modos(t)}}
            elif clave in ("ritmo_desde", "ritmo_hasta", "avisos_hora", "avisos_callar"):
                if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", str(valor)):
                    raise ErrorHTTP(400, "Esa hora no es válida.")
                cambios[clave] = str(valor)
            elif clave == "criterio_versiones":
                v = valor if isinstance(valor, dict) else {}
                cambios[clave] = {"quedan": "dos" if v.get("quedan") == "dos" else "una", "prefiero": "1080p" if v.get("prefiero") == "1080p" else "2160p",
                                  "tamano": "pequena" if v.get("tamano") == "pequena" else "grande", "idioma": bool(v.get("idioma")), "torrents": bool(v.get("torrents"))}
            elif clave == "enlaces_en":
                cambios[clave] = "compartiendo" if valor == "compartiendo" else "descargas"
            elif clave == "confianza_minima":
                cambios[clave] = max(40, min(100, int(valor)))
            elif clave in ("telegram_chat", "ds_url", "ds_usuario", "idioma", "carpeta_temporada", "anidb_cliente", "anidb_version",
                           "opensubtitles_usuario"):
                cambios[clave] = str(valor or "").strip()
        if any(c in cambios and cambios[c] != self.config.get(c) for c in ("ds_url", "ds_usuario")):
            cambios["ds_dispositivo"] = ""
        if cambios.get("familia") and not self.config.get("familia_clave"):
            cambios["familia_clave"] = secrets.token_urlsafe(9)
        self.config.actualizar(cambios)
        if any(c.startswith("ritmo_") for c in cambios):
            self.motor.ritmo.aplicado, self.motor.ritmo._mirado = None, 0.0
        return self.ajustes(ctx, cuerpo, q)

    def casa(self, ctx, cuerpo, q):
        return self.motor.casa.buscar(str(q.get("q") or "")[:100])

    def arreglar(self, ctx, cuerpo, q):
        """Lo que se hizo, y lo que queda por decidir."""
        a, r = self.motor.arreglar, self.motor.repetidos
        if r.fase == "arreglando":
            return {"en_marcha": True, "progreso": r.progreso}
        return {"en_marcha": False, "hecho": a.hecho, "fallos": a.fallos, "cuando": a.cuando, "decidir": self._calcular_pendiente()["pendiente"]}

    def arreglar_ya(self, ctx, cuerpo, q):
        try:
            self.motor.arreglar.lanzar()
            return {"en_marcha": True}
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(409, str(e)) from e

    def dias(self, ctx, cuerpo, q):
        return {"dias": self.historial.por_dias(self.motor.papelera.lista())}

    def bloque(self, ctx, cuerpo, q):
        return self.motor.enbloque.estado()

    def bloque_orden(self, ctx, cuerpo, q, orden):
        b, rutas = self.motor.enbloque, cuerpo.get("rutas")
        if orden == "aplicar" and not isinstance(rutas, list):
            raise ErrorHTTP(400, "No has elegido nada.")
        try:
            return {"cuantos": b.aplicar([str(r) for r in rutas][:50000]) if orden == "aplicar" else b.deshacer() if orden == "deshacer" else b.mirar()}
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(409, str(e)) from e

    def aprendido(self, ctx, cuerpo, q):
        return {"casos": self.motor.aprendido.lista()}

    def aprendido_olvidar(self, ctx, cuerpo, q):
        self.motor.aprendido.olvidar(str(cuerpo.get("clave") or ""))
        return self.aprendido(ctx, cuerpo, q)

    def deseos(self, ctx, cuerpo, q):
        return self.motor.deseos.estado()

    def deseos_orden(self, ctx, cuerpo, q, orden):
        try:
            if orden == "anadir":
                self.motor.deseos.anadir(cuerpo)
            else:
                self.motor.deseos.quitar(str(cuerpo.get("id") or ""))
            return self.motor.deseos.estado()
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(400, str(e)) from e

    def api_formatos(self, ctx, cuerpo, q):
        return formatos.informacion()

    def probar_formato(self, ctx, cuerpo, q):
        try:
            return {"ejemplos": formatos.probar(cuerpo.get("tipo", ""), str(cuerpo.get("formato") or ""))}
        except formatos.ErrorFormato as e:
            return {"error": str(e)}

    def cambiar_contrasena(self, ctx, cuerpo, q):
        if not acceso.comprobar(cuerpo.get("actual", ""), self.config.get("contrasena", "")):
            raise ErrorHTTP(400, "La contraseña actual no es correcta.")
        self._validar_contrasena(cuerpo.get("nueva"))
        self.config.poner_contrasena(acceso.hash_contrasena(cuerpo["nueva"]))
        self.sesiones.cerrar_todas()
        ctx["nueva_sesion"] = self.sesiones.crear()
        return {"ok": True}

    def probar(self, ctx, cuerpo, q, servicio):
        valor = lambda c: (cuerpo.get(c) or "").strip() or self.config.get(c, "")  # noqa: E731
        try:
            if servicio == "tmdb":
                return {"mensaje": TMDB(valor("tmdb_clave"), self.config.get("idioma", "es-ES")).probar()}
            if servicio == "tvdb":
                return {"mensaje": TVDB(valor("tvdb_clave"), valor("tvdb_pin")).probar()}
            if servicio == "omdb":
                return {"mensaje": OMDb(valor("omdb_clave")).probar()}
            if servicio == "anidb":
                return {"mensaje": AniDB(valor("anidb_cliente"), valor("anidb_version"),
                                         carpeta=os.path.join(self.config.carpeta, "anidb")).probar()}
            if servicio == "acoustid":
                return {"mensaje": AcoustID(valor("acoustid_clave"), valor("acoustid_usuario")).probar()}
            if servicio == "opensubtitles":
                return {"mensaje": OpenSubtitles(valor("opensubtitles_clave"), valor("opensubtitles_usuario"),
                                                 valor("opensubtitles_contrasena")).probar()}
            if servicio == "tvmaze":
                return {"mensaje": self.motor.fuente("tvmaze").probar()}
            if servicio == "portainer":
                return {"mensaje": self.motor.actualizador.probar(valor)}
            if servicio in ("kavita", "komga", "abs", "correo"):
                try:
                    return {"mensaje": self.motor.lectores.probar(servicio, valor)}
                except operaciones.ErrorOperacion as e:
                    raise ErrorHTTP(400, str(e)) from e
            if servicio == "libros":
                return {"mensaje": libros.Fuentes(valor("isbndb_clave")).probar()}
            if servicio == "musicbrainz":
                return {"mensaje": self.motor.musicbrainz().probar()}
            if servicio == "telegram":
                avisos.telegram(valor("telegram_token"), valor("telegram_chat"),
                                "👋 Prueba del <b>Organizador de medios</b>: los avisos llegarán aquí.")
                return {"mensaje": "Mensaje de prueba enviado. Míralo en Telegram."}
            if servicio == "ds":
                ds = DownloadStation(valor("ds_url"), valor("ds_usuario"), cuerpo.get("ds_contrasena") or self.config.get("ds_contrasena"),
                                     self.config.get("ds_dispositivo"), bool(cuerpo.get("ds_sin_verificar", self.config.get("ds_sin_verificar"))))
                mensaje = ds.probar(re.sub(r"\D", "", str(cuerpo.get("ds_codigo") or "")))
                # Lo que funciona se guarda: el código de dos pasos solo vale una vez.
                self.config.actualizar({"ds_url": ds.url, "ds_usuario": ds.usuario, "ds_contrasena": ds.contrasena,
                                        "ds_dispositivo": ds.dispositivo, "ds_sin_verificar": bool(cuerpo.get("ds_sin_verificar")),
                                        "ds_dias_minimos": self._entero(cuerpo.get("ds_dias_minimos", self.config.get("ds_dias_minimos")), 0, 365),
                                        "ds_ratio_minimo": self._decimal(cuerpo.get("ds_ratio_minimo", self.config.get("ds_ratio_minimo")) or 0, 0, 20),
                                        "ds_recargar_solo": bool(cuerpo.get("ds_recargar_solo", True))})
                return {"mensaje": mensaje}
            if servicio != "plex":
                raise ErrorHTTP(404, "Ese servicio no existe.")
            return {"mensaje": Plex(valor("plex_url"), valor("plex_token"), self.config.get("plex_cliente")).probar()}
        except (ErrorFuente, avisos.ErrorAviso) as e:
            raise ErrorHTTP(400, str(e)) from e

    def _plex_nuevo(self, url: str) -> Plex:
        if not self.config.get("plex_cliente"):
            self.config.actualizar({"plex_cliente": nuevo_cliente()})
        return Plex(url or self.config.get("plex_url"), "", self.config.get("plex_cliente"))

    def plex_conectar(self, ctx, cuerpo, q):
        self._plex_url = str(cuerpo.get("plex_url") or "")
        try:
            return self._plex_nuevo(self._plex_url).empezar_conexion()
        except ErrorFuente as e:
            raise ErrorHTTP(400, str(e)) from e

    def plex_comprobar(self, ctx, cuerpo, q):
        try:
            r = self._plex_nuevo(getattr(self, "_plex_url", "")).terminar_conexion(int(cuerpo.get("pin") or 0), str(cuerpo.get("codigo") or ""))
        except ErrorFuente as e:
            raise ErrorHTTP(400, str(e)) from e
        if not r:
            return {"conectado": False}
        self.config.actualizar({"plex_url": r["url"], "plex_token": r["token"]})
        return {"conectado": True, "servidor": r["servidor"]}

    def torrents(self, ctx, cuerpo, q):
        try:
            if q.get("buscar") == "1":
                self.vistas["torrents"].olvidar()
                return self.motor.torrents.lista(buscar=True)
            return self.vistas["torrents"].dar(self._trabajo())
        except ErrorFuente as e:
            raise ErrorHTTP(400, str(e)) from e

    def quitar_torrents(self, ctx, cuerpo, q):
        ids = cuerpo.get("ids")
        if not isinstance(ids, list) or not ids:
            raise ErrorHTTP(400, "No has elegido nada.")
        try:
            return self.motor.torrents.quitar([str(i) for i in ids][:500])
        except ErrorFuente as e:
            raise ErrorHTTP(400, str(e)) from e

    def _trabajo(self):
        """Cambia al acabar cualquier trabajo largo o al tocar los interruptores: lo guardado deja de valer."""
        r = self.motor.repetidos
        return (id(r.resultado), r.fase, tuple(self.config.modulos().values()))

    def limpieza(self, ctx, cuerpo, q):
        """Recorre todos los discos: la primera vez se contesta enseguida y la web vuelve a preguntar."""
        v = self.vistas["limpieza"]
        try:
            self.motor.limpieza._usados()             # sin gestor o sin torrents se dice ya, sin recorrer nada
            return v.dar(self._trabajo(), esperar=False) or {"calculando": True}
        except (ErrorFuente, operaciones.ErrorOperacion) as e:
            raise ErrorHTTP(400, str(e)) from e

    def _calcular_limpieza(self) -> dict:
        lim = self.motor.limpieza
        origenes = lim._origenes()
        sobran = [{k: v for k, v in r.items() if k != "pares"} for r in lim.revisar()]
        vacias = [os.path.relpath(r, os.path.dirname(next(o for o in origenes if r.startswith(o + os.sep)))) for r in lim.vacias()]
        return {"sobran": sobran, "recientes": lim.recientes, "dias": self.config.get("ds_dias_minimos", 7),
                "discos": self.motor.espacio.discos(), "vacias": vacias, "ocultables": len(self.motor.ocultas.pendientes())}

    def limpieza_ocultar(self, ctx, cuerpo, q):
        """Lo deja activado: las próximas se ocultan solas. Con `probar`, solo una y sin activarlo."""
        probar = cuerpo.get("probar") is True
        if not probar:
            self.config.actualizar({"ocultar_carpetas": True})
        if self.motor.en_curso:
            return {"hechas": 0}
        try:
            return {"hechas": self.motor.ocultas.avanzar(probar)}
        except (ErrorFuente, OSError) as e:
            raise ErrorHTTP(409, str(e)) from e

    def limpieza_vacias(self, ctx, cuerpo, q):
        try:
            return {"hechas": self.motor.limpieza.borrar_vacias()}
        except (ErrorFuente, ErrorTarea, operaciones.ErrorOperacion) as e:
            raise ErrorHTTP(409, str(e)) from e

    def limpieza_borrar(self, ctx, cuerpo, q):
        rutas = cuerpo.get("rutas")
        if not isinstance(rutas, list):
            raise ErrorHTTP(400, "No has elegido nada.")
        try:
            self.motor.limpieza.borrar([str(r) for r in rutas][:2000], cuerpo.get("unicas") is True)
            return self.motor.repetidos.estado()
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(409, str(e)) from e

    def repetidos(self, ctx, cuerpo, q):
        return self.motor.repetidos.estado()

    def repetidos_orden(self, ctx, cuerpo, q, orden):
        try:
            if orden == "buscar":
                self.motor.repetidos.buscar()
            elif orden == "parar":
                self.motor.repetidos.parar()
            else:
                grupos = cuerpo.get("grupos")
                if not isinstance(grupos, list) or not all(isinstance(g, dict) for g in grupos):
                    raise ErrorHTTP(400, "Petición no válida.")
                self.motor.repetidos.borrar(grupos)
            return self.motor.repetidos.estado()
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(409, str(e)) from e

    def peliculas(self, ctx, cuerpo, q):
        return self.motor.peliculas.estado()

    def peliculas_orden(self, ctx, cuerpo, q, orden):
        p = self.motor.peliculas
        try:
            if orden == "analizar":
                p.analizar()
            elif orden == "dejar":
                p.dejar(str(cuerpo.get("clave") or ""))
            elif orden == "cotejar":
                p.cotejar()
            elif orden in ("compartir", "rastrear"):
                rutas = cuerpo.get("rutas")
                if not isinstance(rutas, list):
                    raise ErrorHTTP(400, "No has elegido nada.")
                rutas = [str(r) for r in rutas][:2000]
                p.compartir(rutas, str(cuerpo.get("forma") or "auto")) if orden == "compartir" else p.rastrear(rutas)
            elif orden == "mejorar":
                return {"nombre": p.bajar_mejor(str(cuerpo.get("ruta") or ""))}
            elif orden == "renombrar":
                return {"ruta": p.renombrar(str(cuerpo.get("ruta") or ""), self._entero(cuerpo.get("id"), 1, 2 ** 31))}
            else:
                grupos = cuerpo.get("grupos")
                if not isinstance(grupos, list) or not all(isinstance(g, dict) for g in grupos):
                    raise ErrorHTTP(400, "Petición no válida.")
                p.quitar(grupos)
            return {"ok": True}
        except (ErrorFuente, operaciones.ErrorOperacion) as e:
            raise ErrorHTTP(409, str(e)) from e

    def archivos_resumen(self, ctx, cuerpo, q):
        return {**self.vistas["archivos"].dar(self._trabajo()), "fase": self.motor.repetidos.fase, "sin_archivo": (self.motor.torrents.estado or {}).get("sin_archivo")}

    def _numeros_archivos(self) -> dict:
        """Los números de la portada de Archivos, con lo que ya se sabe: no recorre los discos."""
        m, e = self.motor, self.motor.peliculas.estado()
        papelera = m.papelera.lista()
        return {"avanzado": self.config.modulos()["archivos"], "hecho": e["hecho"], "fase": m.repetidos.fase, "sin_archivo": (m.torrents.estado or {}).get("sin_archivo"), "sin_torrent": len(e["sin_torrent"]),
                "repetidas": sum(g["tamano"] * (len(g["copias"]) - 1) for g in m.repetidos.estado()["grupos"]) if m.repetidos.buscado else None,
                "versiones": sum(c["tamano"] for v in e["versiones"] for c in v["copias"][1:]), "nombres": sum(not n["no_se"] for n in e["nombres"]),
                "cuatrok": len(e["cuatrok"]), "mejorar": len(e["mejorar"]), "sagas": len(m.coleccion.sagas_incompletas()) if m.coleccion.sagas else None,
                "danados": len(m.coleccion.danados) if m.coleccion.revisados else None, "idioma": len(m.coleccion.sin_idioma()["sin"]) if e["hecho"] else None,
                "propuestas": sum(bool(n["propuesta"]) and not n["no_se"] for n in e["nombres"]), "olvidadas": sum(o["tamano"] for o in m.coleccion.olvidadas_ahora() or []), "papelera": sum(c["tamano"] for c in papelera), "papelera_n": len(papelera),
                "papelera_dias": m.papelera.dias, "llenos": sum(d["libre"] * 100 < d["total"] * 10 for d in m.espacio.ultimo)}

    def pendiente(self, ctx, cuerpo, q):
        """Lo que más merece la pena mirar hoy, como mucho cuatro cosas."""
        return self.vistas["pendiente"].dar(self._trabajo())

    def _calcular_pendiente(self) -> dict:
        m, a = self.motor, self.archivos_resumen(None, {}, {})
        gb, salida, usar = avisos.tamano, [], self.config.modulos()
        poner = lambda si, texto, ir: salida.append({"texto": texto, "ir": ir}) if si else None  # noqa: E731
        for p in m.salud.problemas[:2]:
            poner(True, "⚠️ " + p["texto"], p["ir"])
        poner(usar["torrents"] and m.compartiendo.error, "Compartiendo está parado: un torrent no volvió a compartir", "ajuste:enlaces")
        poner(m.espacio.pausadas, f"{len(m.espacio.pausadas)} descarga{'' if len(m.espacio.pausadas) == 1 else 's'} en pausa porque no caben", "limpiar")
        poner(usar["archivos"] and a["danados"], f"Revisa {a['danados']} archivo{'' if a['danados'] == 1 else 's'} dañado{'' if a['danados'] == 1 else 's'}", "danados")
        poner(a["llenos"] and a["papelera"] > 10 ** 9, f"Vacía la papelera: {gb(a['papelera'])}", "papelera")
        if not a["avanzado"]:
            pass                                          # en modo básico no se proponen los apartados que no se ven
        elif not a["hecho"]:
            poner(m.tmdb().configurado and not a["fase"], "Analiza tus películas para ver qué mejorar", "versiones")
        else:
            propuestas = a["propuestas"]
            grandes = sorted(((a["versiones"], "Versiones", "versiones"), (a["repetidas"] or 0, "Repetidas", "repetidas"), (a["olvidadas"], "Lo que nadie ve", "olvidadas")), reverse=True)
            for bytes_, nombre, ir in grandes:
                poner(bytes_ > 5 * 10 ** 9, f"{nombre}: {gb(bytes_)} que puedes liberar", ir)
            poner(propuestas, f"Corrige {propuestas} nombre{'' if propuestas == 1 else 's'}", "nombres")
            poner(a["cuatrok"], f"{a['cuatrok']} películas fuera de la carpeta que les toca", "cuatrok")
        return {"pendiente": salida[:4]}

    def simular(self, ctx, cuerpo, q, que):
        """Lo mismo que se haría de verdad, pero sin tocar nada."""
        m, lista = self.motor, cuerpo.get("elegidos") or []
        if not isinstance(lista, list) or que not in ("quitar", "compartiendo") and not all(isinstance(x, dict) for x in lista):
            raise ErrorHTTP(400, "Petición no válida.")
        try:
            lineas = m.mover.simular(lista) if que == "mover" else m.peliculas.simular(lista) if que == "versiones" else m.series.simular(lista) if que == "episodios" \
                else m.compartiendo.simular() if que == "compartiendo" else m.coleccion.simular([str(x) for x in lista])
            return {"lineas": lineas}
        except (ErrorFuente, operaciones.ErrorOperacion) as e:
            raise ErrorHTTP(409, str(e)) from e

    def buscar_torrents(self, ctx, cuerpo, q):
        try:
            return self.motor.coleccion.buscar_torrents(str(q.get("texto") or "")[:300])
        except ErrorFuente as e:
            raise ErrorHTTP(409, str(e)) from e

    def respaldo(self, ctx, cuerpo, q):
        try:
            return self.motor.respaldo.estado()
        except ErrorFuente as e:
            raise ErrorHTTP(409, str(e)) from e

    def respaldo_zip(self, ctx, cuerpo, q):
        return Descarga(f"torrents_{time.strftime('%Y-%m-%d')}.zip", self.motor.respaldo.zip())

    def respaldo_recuperar(self, ctx, cuerpo, q):
        claves = cuerpo.get("claves")
        if not isinstance(claves, list) or not claves:
            raise ErrorHTTP(400, "No has elegido nada.")
        try:
            return {"cuantos": self.motor.respaldo.lanzar([str(c) for c in claves][:5000])}
        except (ErrorFuente, operaciones.ErrorOperacion) as e:
            raise ErrorHTTP(409, str(e)) from e

    def cambios(self, ctx, cuerpo, q):
        return {"cambios": [{**c, "se_puede": not c["deshecho_en"] and os.path.isfile(c["ahora"]) and not os.path.lexists(c["antes"])} for c in self.historial.cambios()]}

    def cambio_deshacer(self, ctx, cuerpo, q, id_):
        try:
            return {"en_curso": self.motor.mover.deshacer(int(id_))}
        except (OSError, ErrorFuente, operaciones.ErrorOperacion) as e:
            raise ErrorHTTP(409, str(e.strerror if isinstance(e, OSError) else e)) from e

    def coleccion(self, ctx, cuerpo, q, que):
        c, m = self.motor.coleccion, self.motor
        comun = {"analizado": m.peliculas.hecho, "tracker": m.tracker().configurado}
        try:
            if que == "sagas":
                return {**comun, "sagas": c.sagas_incompletas(), "hecho": bool(c.sagas)}
            if que == "danados":
                return {**comun, "danados": [d for d in c.danados if os.path.isfile(d["ruta"])], "revisados": c.revisados}
            if que == "idioma":
                return {**comun, **c.sin_idioma()}
            if que == "olvidadas":
                return {**comun, "olvidadas": c.olvidadas_ahora(), "plex": m.plex().configurado}
            if que == "soltar":
                ds = m.gestor().configurado
                return {**comun, "ds": ds, "torrents": m.torrents.soltables() if ds else [], "dias": self.config.get("ds_dias_minimos", 7)}
            return {**comun, **m.series.estado()}
        except (ErrorFuente, operaciones.ErrorOperacion) as e:
            raise ErrorHTTP(409, str(e)) from e

    def coleccion_buscar(self, ctx, cuerpo, q, que):
        c = self.motor.coleccion
        try:
            {"sagas": c.buscar_sagas, "danados": c.buscar_danados, "idioma": c.leer_subtitulos, "olvidadas": c.buscar_olvidadas,
             "series": self.motor.series.analizar}[que]()
            return {"ok": True}
        except (ErrorFuente, operaciones.ErrorOperacion) as e:
            raise ErrorHTTP(409, str(e)) from e

    def coleccion_quitar(self, ctx, cuerpo, q, que):
        lista = cuerpo.get("elegidos")
        if not isinstance(lista, list) or not lista:
            raise ErrorHTTP(400, "No has elegido nada.")
        try:
            if que == "soltar":
                return self.motor.torrents.soltar([str(i) for i in lista][:500])
            if que == "quitar":
                return {"cuantas": self.motor.coleccion.quitar([str(r) for r in lista][:2000])}
            if not all(isinstance(p, dict) for p in lista):
                raise ErrorHTTP(400, "Petición no válida.")
            return {"cuantas": self.motor.series.quitar(lista)}
        except (ErrorFuente, operaciones.ErrorOperacion) as e:
            raise ErrorHTTP(409, str(e)) from e

    def tracker_opciones(self, ctx, cuerpo, q):
        try:
            return {"opciones": self.motor.coleccion.opciones(q.get("tipo", "pelicula"), self._entero(q.get("tmdb"), 1, 2 ** 31),
                                                              self._entero(q.get("temporada"), 0, 200) or None)}
        except ErrorFuente as e:
            raise ErrorHTTP(400, str(e)) from e

    def tracker_bajar(self, ctx, cuerpo, q):
        try:
            self.motor.coleccion.bajar(str(cuerpo.get("id") or ""), self._entero(cuerpo.get("tamano"), 0, 10 ** 14))
            return {"ok": True}
        except (ErrorFuente, operaciones.ErrorOperacion) as e:
            raise ErrorHTTP(409, str(e)) from e

    def papelera(self, ctx, cuerpo, q):
        return {"cosas": self.motor.papelera.lista(), "dias": self.motor.papelera.dias}

    def papelera_orden(self, ctx, cuerpo, q, orden):
        try:
            if orden == "restaurar":
                return {"ruta": self.motor.papelera.restaurar(str(cuerpo.get("id") or ""))}
            ids = cuerpo.get("ids")
            if not isinstance(ids, list) or not ids:
                raise ErrorHTTP(400, "No has elegido nada.")
            return {"liberado": self.motor.papelera.vaciar([str(i) for i in ids])}
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(409, str(e)) from e

    def repartir(self, ctx, cuerpo, q):
        return self.motor.mover.repartir()

    def mover(self, ctx, cuerpo, q):
        pedidos = cuerpo.get("pedidos")
        if not isinstance(pedidos, list) or not all(isinstance(p, dict) for p in pedidos):
            raise ErrorHTTP(400, "No has elegido nada.")
        try:
            return {"cuantas": self.motor.mover.lanzar(pedidos[:2000])}
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(409, str(e)) from e

    def compartiendo_reintentar(self, ctx, cuerpo, q):
        self.motor.compartiendo.reintentar()
        return {"ok": True}

    def vincular(self, ctx, cuerpo, q):
        ids = cuerpo.get("ids")
        if not isinstance(ids, list) or not ids:
            raise ErrorHTTP(400, "No has elegido nada.")
        try:
            return {"cuantos": self.motor.torrents.vincular_varios([str(i) for i in ids][:500], str(cuerpo.get("forma") or "auto"))}
        except (ErrorFuente, operaciones.ErrorOperacion) as e:
            raise ErrorHTTP(409, str(e)) from e

    def copias(self, ctx, cuerpo, q):
        return {"copias": self.motor.copias.lista()}

    def copia_nueva(self, ctx, cuerpo, q):
        try:
            self.motor.copias.crear()
        except OSError as e:
            raise ErrorHTTP(500, f"No se pudo guardar la copia: {e.strerror}.") from e
        return self.copias(ctx, cuerpo, q)

    def _leer_copia(self, nombre: str) -> bytes:
        try:
            with open(self.motor.copias.ruta(nombre), "rb") as f:
                return f.read()
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(404, str(e)) from e

    def copia_bajar(self, ctx, cuerpo, q, nombre):
        return Descarga(f"organizador_{nombre}", self._leer_copia(nombre))

    def copia_restaurar(self, ctx, cuerpo, q):
        if cuerpo.get("nombre"):
            contenido = self._leer_copia(str(cuerpo["nombre"]))
        else:
            try:
                contenido = base64.b64decode(str(cuerpo.get("archivo") or ""), validate=True)
            except ValueError as e:
                raise ErrorHTTP(400, "No se pudo leer el archivo.") from e
        try:
            return {"anterior": self.motor.copias.restaurar(contenido)}
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(400, str(e)) from e

    def rescatar(self, ctx, cuerpo, q):
        elegidos = cuerpo.get("elegidos") or {}
        if not isinstance(elegidos, dict):
            raise ErrorHTTP(400, "Petición no válida.")
        try:
            return self.motor.torrents.rescatar(str(cuerpo.get("id") or ""), elegidos, str(cuerpo.get("forma") or "auto"))
        except (ErrorFuente, operaciones.ErrorOperacion) as e:
            raise ErrorHTTP(400, str(e)) from e
        except ErrorTarea as e:
            raise ErrorHTTP(409, str(e)) from e

    def rescatar_todos(self, ctx, cuerpo, q):
        try:
            return self.motor.torrents.rescatar_todos()
        except (ErrorFuente, operaciones.ErrorOperacion) as e:
            raise ErrorHTTP(400, str(e)) from e
        except ErrorTarea as e:
            raise ErrorHTTP(409, str(e)) from e

    def recargar(self, ctx, cuerpo, q):
        try:
            return self.motor.torrents.recargar(str(cuerpo.get("id") or ""))
        except (TorrentNoValido, ErrorFuente, operaciones.ErrorOperacion) as e:
            raise ErrorHTTP(400, str(e)) from e
        except ErrorTarea as e:
            raise ErrorHTTP(409, str(e)) from e

    def resembrar(self, ctx, cuerpo, q):
        try:
            datos = base64.b64decode(str(cuerpo.get("torrent") or ""), validate=True)
            return self.motor.torrents.resembrar(datos, str(cuerpo.get("carpeta") or ""), cuerpo.get("aplicar") is True,
                                                 str(cuerpo.get("buscar_en") or ""), str(cuerpo.get("forma") or "auto"))
        except (ValueError, TorrentNoValido, ErrorFuente, operaciones.ErrorOperacion) as e:
            texto = "Ese archivo no es un .torrent válido." if isinstance(e, ValueError) else str(e)
            raise ErrorHTTP(400, texto) from e
        except ErrorTarea as e:
            raise ErrorHTTP(409, str(e)) from e

    def reanudar(self, ctx, cuerpo, q):
        try:
            self.motor.torrents.reanudar([str(i) for i in cuerpo.get("ids") or []][:500])
            return {"ok": True}
        except (ErrorFuente, operaciones.ErrorOperacion) as e:
            raise ErrorHTTP(400, str(e)) from e

    def guardar_tarea(self, ctx, cuerpo, q):
        tarea = dict(cuerpo)
        for campo in ("origen", *DESTINOS):
            tarea[campo] = os.path.abspath(tarea[campo].strip()) if (tarea.get(campo) or "").strip() else ""
        if tarea.get("si_no_enlace", "error") not in ("error", "copiar", "mover_y_enlazar"):
            raise ErrorHTTP(400, "Elige qué hacer si el enlace duro no es posible.")
        if tarea.get("modo") not in operaciones.MODOS:
            raise ErrorHTTP(400, "Elige qué hacer con los archivos.")
        if not (tarea.get("nombre") or "").strip():
            raise ErrorHTTP(400, "Ponle un nombre a la tarea.")
        try:
            self.motor.validar_tarea(tarea)
        except ErrorTarea as e:
            raise ErrorHTTP(400, str(e)) from e
        if tarea.get("id") and not self.config.tarea(tarea["id"]):
            tarea.pop("id")
        return self.config.guardar_tarea(tarea)

    def borrar_tarea(self, ctx, cuerpo, q, id_):
        if not self.config.borrar_tarea(id_):
            raise ErrorHTTP(404, "Esa tarea no existe.")
        return {"ok": True}

    def vista_previa(self, ctx, cuerpo, q, id_):
        try:
            return self.motor.vista_previa(self._tarea(id_))
        except ErrorTarea as e:
            raise ErrorHTTP(400, str(e)) from e

    def recalcular(self, ctx, cuerpo, q, id_):
        tarea = self._tarea(id_)
        origen = cuerpo.get("origen", "")
        if not dentro(origen, tarea["origen"]) or not os.path.isfile(origen):
            raise ErrorHTTP(400, "Ese archivo ya no está en la carpeta de origen.")
        try:
            return self.motor.preparar(tarea, origen, os.path.getsize(origen), forzar=cuerpo.get("forzar") or {})
        except (TypeError, ValueError) as e:
            raise ErrorHTTP(400, "Revisa los números que has escrito.") from e

    def decidir(self, ctx, cuerpo, q, id_):
        tarea = self._tarea(id_)
        try:
            r = self.motor.decidir(tarea, str(cuerpo.get("origen") or ""), str(cuerpo.get("accion") or ""))
        except (operaciones.ErrorOperacion, ErrorTarea) as e:
            raise ErrorHTTP(409, str(e)) from e
        self.olvidar_vistas()
        return r

    def aplicar(self, ctx, cuerpo, q, id_):
        tarea = self._tarea(id_)
        items = [i for i in cuerpo.get("items", []) if isinstance(i, dict)]
        if not items:
            raise ErrorHTTP(400, "No has marcado ningún archivo.")
        self._en_segundo_plano(tarea, self.motor.aplicar, tarea, items, "manual")
        return {"en_marcha": True}

    def ejecutar(self, ctx, cuerpo, q, id_):
        tarea = self._tarea(id_)
        self._en_segundo_plano(tarea, self.motor.ejecutar, tarea, "manual")
        return {"en_marcha": True}

    def buscar(self, ctx, cuerpo, q):
        tipo = q.get("tipo", "pelicula")
        anio = q.get("anio")
        try:
            return {"resultados": self.motor.fuente(q.get("fuente", "tmdb")).buscar(tipo, q.get("q", ""), int(anio) if anio else None)}
        except ErrorFuente as e:
            raise ErrorHTTP(400, str(e)) from e
        except ValueError as e:
            raise ErrorHTTP(400, "El año no es válido.") from e

    def historial_(self, ctx, cuerpo, q):
        antes = q.get("antes")
        return {"operaciones": self._con_espacio(self.historial.lista(100, int(antes) if antes else None, q.get("texto", "")))}

    def deshacer(self, ctx, cuerpo, q, id_):
        if self.motor.en_curso:
            raise ErrorHTTP(409, "Espera a que termine la tarea en marcha.")
        try:
            return self.motor.deshacer(int(id_))
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(400, str(e)) from e

    def probar_enlaces(self, ctx, cuerpo, q):
        rutas = {c: os.path.abspath(str(cuerpo[c]).strip()) for c in ("origen", *DESTINOS) if str(cuerpo.get(c) or "").strip()}
        try:
            return {"resultados": self.motor.probar_enlaces(rutas.pop("origen", ""), rutas)}
        except ErrorTarea as e:
            raise ErrorHTTP(400, str(e)) from e

    def enlaces(self, ctx, cuerpo, q):
        return {"problemas": self.motor.revincular.problemas(), "tracker": self.motor.tracker().configurado}

    def cruzado(self, ctx, cuerpo, q):
        return {**self.motor.cruzado.estado(), "fase": self.motor.repetidos.fase, "progreso": self.motor.repetidos.progreso,
                "resultado": self.motor.repetidos.resultado}

    def cruzado_orden(self, ctx, cuerpo, q, orden):
        c, ids = self.motor.cruzado, cuerpo.get("ids") or []
        if not isinstance(ids, list):
            raise ErrorHTTP(400, "Petición no válida.")
        try:
            c.buscar() if orden == "buscar" else c.anadir([str(x) for x in ids]) if orden == "anadir" else c.descartar([str(x) for x in ids])
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(409, str(e)) from e
        return self.cruzado(ctx, cuerpo, q)

    def reglas(self, ctx, cuerpo, q):
        r = self.motor.reglas
        return {"reglas": r.lista(), "candidatos": r.candidatos, "plex": self.motor.plex().configurado}

    def guardar_regla(self, ctx, cuerpo, q):
        try:
            self.motor.reglas.guardar(cuerpo)
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(400, str(e)) from e
        return self.reglas(ctx, cuerpo, q)

    def borrar_regla(self, ctx, cuerpo, q, id_):
        self.motor.reglas.borrar(id_)
        return self.reglas(ctx, cuerpo, q)

    def regla_orden(self, ctx, cuerpo, q, id_, orden):
        r = self.motor.reglas
        try:
            if orden == "mirar":
                return {"candidatos": r.mirar(id_)}
            rutas = cuerpo.get("rutas")
            if not isinstance(rutas, list):
                raise ErrorHTTP(400, "Petición no válida.")
            n = r.aplicar(id_, [str(x) for x in rutas])
            self.olvidar_vistas()
            return {"quitadas": n}
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(409, str(e)) from e

    def libros_estado(self, ctx, cuerpo, q):
        return self.motor.lectores.estado()

    def reetiquetar(self, ctx, cuerpo, q):
        return self.motor.reetiquetar.estado()

    def reetiquetar_orden(self, ctx, cuerpo, q, orden):
        r = self.motor.reetiquetar
        try:
            if orden == "mirar":
                r.mirar(cuerpo.get("rutas") if isinstance(cuerpo.get("rutas"), list) else [], str(cuerpo.get("tipo") or "auto"),
                        str(cuerpo.get("que") or "ambas"), str(cuerpo.get("destino") or ""))
                return {"ok": True}
            if orden == "corregir":
                return r.corregir(str(cuerpo.get("id") or ""), cuerpo.get("forzar") or {})
            if orden == "deshacer":
                return {"cuantos": r.deshacer()}
            ids = cuerpo.get("ids")
            return {"cuantos": r.aplicar([str(x) for x in ids][:MAXIMO_IDS] if isinstance(ids, list) else [])}
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(409, str(e)) from e

    def actualizar_app(self, ctx, cuerpo, q):
        try:
            return {"texto": self.motor.actualizador.actualizar()}
        except ErrorFuente as e:
            raise ErrorHTTP(400, str(e)) from e

    def portada_libro(self, ctx, cuerpo, q):
        try:
            datos, tipo = self.motor.lectores.portada(str(q.get("ruta") or ""))
        except (operaciones.ErrorOperacion, OSError) as e:
            raise ErrorHTTP(404, "Sin portada.") from e
        if not datos or not tipo:
            raise ErrorHTTP(404, "Sin portada.")
        return Imagen(datos, tipo)

    def enviar_libro(self, ctx, cuerpo, q):
        try:
            return {"texto": self.motor.lectores.enviar(str(cuerpo.get("ruta") or ""))}
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(409, str(e)) from e

    def buscar_todo(self, ctx, cuerpo, q):
        """Un nombre, en todas partes: biblioteca, torrents, libros e historial."""
        texto = (q.get("q") or "").strip()
        if len(texto) < 2:
            return {"biblioteca": [], "torrents": [], "historial": [], "libros": []}
        m, buscado = self.motor, normalizar(texto)
        casa = m.casa.buscar(texto)
        torrents = []
        if m.config.modulos()["torrents"] and m.gestor().configurado:
            try:
                torrents = [{"titulo": t.titulo, "estado": t.estado, "tamano": t.tamano, "ratio": round(t.subido / t.tamano, 2) if t.tamano else 0}
                            for t in m.gestor().torrents() if buscado in normalizar(t.titulo)][:15]
            except ErrorFuente:
                torrents = []
        historial = [{"titulo": o["titulo"], "destino": o["destino"], "fecha": o["fecha"], "estado": o["estado"]}
                     for o in m.historial.buscar(texto, 15)]
        libros_ = [x for x in m.lectores.estado()["libros"] if buscado in normalizar(f"{x['autor']} {x['titulo']}")][:15] \
            if any(t.get("destino_libros") for t in m.config.tareas()) else []
        return {"biblioteca": casa.get("titulos", [])[:10], "torrents": torrents, "historial": historial, "libros": libros_}

    def estadisticas(self, ctx, cuerpo, q):
        return self.motor.estadisticas.resumen()

    def idioma_luego(self, ctx, cuerpo, q):
        clave = str(cuerpo.get("clave") or "")
        if not clave.startswith("i:"):
            raise ErrorHTTP(400, "Petición no válida.")
        luego = {k: v for k, v in (self.config.get("idioma_luego") or {}).items() if v > time.time()}
        luego[clave] = time.time() + 30 * 86400
        self.config.actualizar({"idioma_luego": luego})
        self.olvidar_vistas()
        return {"ok": True}

    def discos_estado(self, ctx, cuerpo, q):
        """Espacio de cada disco y cuándo se llena."""
        m = self.motor
        discos = [{k: v for k, v in d.items() if k != "rutas"} for d in m.espacio.discos()]
        return {"discos": discos, "problemas": m.salud.problemas}

    def salud(self, ctx, cuerpo, q):
        import resource
        from . import recorrido
        motor = self.motor
        return {"problemas": motor.salud.problemas, "memoria_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024),
                "hilos": threading.active_count(), "recorrido": recorrido.estadistica,
                "gestor_caido": bool(getattr(motor.gestor(), "corte", None) and motor.gestor().corte.caido)}

    def olvidar_enlaces(self, ctx, cuerpo, q):
        origenes = cuerpo.get("origenes")
        if not isinstance(origenes, list) or not all(isinstance(x, str) for x in origenes):
            raise ErrorHTTP(400, "Petición no válida.")
        return {"olvidados": self.motor.olvidar_enlaces(origenes)}

    def detectar_enlaces(self, ctx, cuerpo, q):
        try:
            self.motor.revincular.detectar()
            return {"ok": True}
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(409, str(e)) from e

    def semillas(self, ctx, cuerpo, q):
        try:
            r = self.motor.revincular
            return {"torrents": r.faltos(), "mirado": r.mirado, "tracker": self.motor.tracker().configurado}
        except ErrorFuente as e:
            raise ErrorHTTP(409, str(e)) from e

    def semillas_orden(self, ctx, cuerpo, q, compartir):
        try:
            if compartir:
                ids = cuerpo.get("ids") if isinstance(cuerpo.get("ids"), list) else []
                return {"cuantos": self.motor.revincular.compartir([str(i) for i in ids], str(cuerpo.get("forma") or "auto"))}
            self.motor.revincular.buscar_semillas()
            return {"ok": True}
        except (ErrorFuente, operaciones.ErrorOperacion) as e:
            raise ErrorHTTP(409, str(e)) from e

    def guardar_tracker(self, ctx, cuerpo, q):
        """Añade o cambia uno, después de comprobar que contesta."""
        lista = self.config.get("trackers", [])
        viejo = next((t for t in lista if t["id"] == cuerpo.get("id")), None)
        t = Tracker(str(cuerpo.get("url") or ""), str(cuerpo.get("token") or "").strip() or (viejo["token"] if viejo else ""))
        if viejo and t.url != viejo["url"] and not str(cuerpo.get("token") or "").strip():
            raise ErrorHTTP(400, "Al cambiar la dirección, escribe otra vez la clave.")      # no se manda la clave de uno a otro
        if not t.configurado:
            raise ErrorHTTP(400, "Faltan la dirección o la clave de API.")
        if any(x["url"] == t.url and x is not viejo for x in lista):
            raise ErrorHTTP(400, "Ese tracker ya está.")
        try:
            t.probar()
        except ErrorFuente as e:
            raise ErrorHTTP(400, str(e)) from e
        dias, ratio = cuerpo.get("dias"), cuerpo.get("ratio")
        nuevo = {"id": viejo["id"] if viejo else uuid.uuid4().hex[:6], "nombre": str(cuerpo.get("nombre") or "").strip()[:40] or t.maquina, "url": t.url,
                 "token": t.token, "dias": None if dias in (None, "") else self._entero(dias, 0, 365),
                 "ratio": None if ratio in (None, "") else self._decimal(ratio, 0, 20)}
        self.config.actualizar({"trackers": [nuevo if x is viejo else x for x in lista] if viejo else [*lista, nuevo]})
        return {"mensaje": f"{nuevo['nombre']} conectado."}

    def guardar_gestor(self, ctx, cuerpo, q):
        """Conecta con el gestor de torrents elegido, averigua cómo llama a las carpetas y lo guarda."""
        cual = str(cuerpo.get("gestor") or "")
        if cual and cual not in GESTORES:
            raise ErrorHTTP(400, "Ese gestor no existe.")
        if not cual:
            self.motor.cambiar_gestor({"gestor": "", "ds_url": "", "ds_contrasena": "", "ds_dispositivo": "", "gestor_contrasena": ""})
            return {"mensaje": "Sin gestor de torrents."}
        if cual == "ds":
            r = self.probar(ctx, cuerpo, q, "ds")
            self.motor.cambiar_gestor({"gestor": "ds"})
            return r
        mismo = cual == self.motor.cual_gestor
        url, clave = str(cuerpo.get("url") or "").strip(), str(cuerpo.get("contrasena") or "")
        sin_verificar = bool(cuerpo.get("sin_verificar"))
        if not clave and mismo and not cuerpo.get("sin_contrasena"):
            if GESTORES[cual][0](url, "", "").url != self.config.get("gestor_url"):
                clave = ""                                      # a otra dirección no se le manda la contraseña guardada
            else:
                clave = self.config.get("gestor_contrasena", "")
        g = GESTORES[cual][0](url, str(cuerpo.get("usuario") or ""), clave, [], sin_verificar)
        try:
            mensaje = g.probar()
            escritas = self._rutas_escritas(str(cuerpo.get("rutas") or ""))
            raices = raices_permitidas()
            deducidas, sin_ver = deducir_rutas(g, list(dict.fromkeys([*self.motor.torrents._carpetas(), *raices])))
        except ErrorFuente as e:
            raise ErrorHTTP(400, str(e)) from e
        rutas = escritas or deducidas
        self.motor.cambiar_gestor({"gestor": cual, "gestor_url": g.url, "gestor_usuario": g.usuario, "gestor_contrasena": clave, "gestor_rutas": rutas,
                                   "gestor_sin_verificar": sin_verificar, "ds_dias_minimos": self._entero(cuerpo.get("ds_dias_minimos", self.config.get("ds_dias_minimos")), 0, 365),
                                   "ds_ratio_minimo": self._decimal(cuerpo.get("ds_ratio_minimo", self.config.get("ds_ratio_minimo")) or 0, 0, 20)})
        if not escritas and sin_ver:
            mensaje += f" No encuentro aquí sus carpetas: {', '.join(sin_ver[:3])}. Móntalas en este contenedor o escribe la equivalencia en «Más opciones»."
        return {"mensaje": mensaje, "rutas": rutas, "sin_ver": sin_ver}

    @staticmethod
    def _rutas_escritas(texto: str) -> list[list[str]]:
        salida = []
        for linea in texto.splitlines():
            suya, igual, mia = (x.strip() for x in linea.partition("="))
            if not linea.strip():
                continue
            if not igual or not mia.startswith("/") or not suya:
                raise ErrorHTTP(400, "Escribe cada carpeta así: /downloads = /volume2/Descargas")
            if not dentro_de_raices(mia) or not os.path.isdir(mia):
                raise ErrorHTTP(400, f"Aquí no existe {mia}.")
            salida.append([suya.rstrip("/") or "/", mia.rstrip("/")])
        return salida

    def borrar_tracker(self, ctx, cuerpo, q, id_):
        self.config.actualizar({"trackers": [t for t in self.config.get("trackers", []) if t["id"] != id_]})
        return {"ok": True}

    def reparar_enlaces(self, ctx, cuerpo, q):
        origenes = cuerpo.get("origenes")
        if not isinstance(origenes, list) or not all(isinstance(o, str) for o in origenes):
            raise ErrorHTTP(400, "No has marcado ningún archivo.")
        forma = str(cuerpo.get("forma") or "auto")
        if forma not in FORMAS:
            raise ErrorHTTP(400, "Elige cómo vincularlo.")
        try:
            return {"cuantos": self.motor.revincular.reparar(origenes, forma)}
        except (ErrorFuente, operaciones.ErrorOperacion) as e:
            raise ErrorHTTP(409, str(e)) from e

    def subtitulos(self, ctx, cuerpo, q, id_):
        try:
            return self.motor.subtitulos_de(int(id_))
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(400, str(e)) from e

    def api_carpetas(self, ctx, cuerpo, q):
        return self.carpetas(q.get("ruta", ""), q.get("archivos") == "1")

    def crear_carpeta(self, ctx, cuerpo, q):
        padre = os.path.abspath(cuerpo.get("ruta", ""))
        nombre = (cuerpo.get("nombre") or "").strip()
        if not nombre or "/" in nombre or nombre in (".", ".."):
            raise ErrorHTTP(400, "Nombre de carpeta no válido.")
        if not dentro_de_raices(padre) or not os.path.isdir(padre):
            raise ErrorHTTP(403, "No se puede crear ahí.")
        nueva = os.path.join(padre, nombre)
        try:
            os.makedirs(nueva, exist_ok=True)
        except OSError as e:
            raise ErrorHTTP(400, f"No se pudo crear: {e.strerror}") from e
        return self.carpetas(nueva)

    def puente(self, ctx, cuerpo, q):
        return self.motor.puente.estado()

    def puente_orden(self, ctx, cuerpo, q, orden):
        p = self.motor.puente
        try:
            p.permitir(cuerpo.get("codigo")) if orden == "permitir" else p.abrir() if orden == "abrir" else p.olvidar()
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(400, str(e)) from e
        return p.estado()

    def bot_emparejar(self, ctx, cuerpo, q):
        try:
            return self.motor.puente.emparejar(cuerpo.get("clave"), cuerpo.get("nombre"))
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(403, str(e)) from e

    def bot_orden(self, ctx, cuerpo, q, orden):
        p = self.motor.puente
        if not p.vale(ctx.get("autoriza", "").removeprefix("Bearer ").strip()):
            raise ErrorHTTP(401, "Este bot no está conectado.")
        p.visto = self.motor.reloj()
        try:
            if orden == "consultar":
                return p.consultar(cuerpo)
            if orden == "seguir":
                return {"sigue": p.seguir(cuerpo.get("nombre"))}
            if orden == "novedades":
                recibidos = cuerpo.get("recibidos")
                return {"listos": p.novedades(recibidos if isinstance(recibidos, list) else [])}
            if orden == "quitar":
                texto = p.quitar(cuerpo.get("id"))
                self.olvidar_vistas()
                return {"texto": texto}
            if orden == "avisos":
                return {"avisos": p.avisos(cuerpo.get("cambiar"))}
            if orden == "boton":
                texto, final = self.motor.novedades.pulsar(str(cuerpo.get("id") or ""))
                return {"texto": texto, "final": final}
        except operaciones.ErrorOperacion as e:
            raise ErrorHTTP(400, str(e)) from e
        return {"ok": True, "version": __version__}

    def api_registro(self, ctx, cuerpo, q):
        return {"lineas": list(self.registro.lineas)[-600:]}


def crear_manejador(app: App):
    rutas = [(m, re.compile(f"^{p}$"), getattr(app, f), auth) for m, p, f, auth in App.RUTAS]

    class Manejador(BaseHTTPRequestHandler):
        server_version = "OrganizadorMedios"
        protocol_version = "HTTP/1.1"
        timeout = 30                  # una conexión parada no ocupa sitio para siempre

        def log_message(self, formato, *args):  # silencio: ya registramos lo importante
            pass

        def _token(self) -> str | None:
            galleta = cookies.SimpleCookie(self.headers.get("Cookie", ""))
            return galleta[self._galleta].value if self._galleta in galleta else None

        @property
        def _cifrada(self) -> bool:
            return isinstance(self.connection, ssl.SSLSocket)

        @property
        def _galleta(self) -> str:
            return "sesion_s" if self._cifrada else "sesion"      # una «Secure» no se puede cambiar desde http

        def _a_https(self, ruta: str) -> bool:
            """Con el HTTPS obligatorio, lo que llega sin cifrar se manda allí. El bot y las comprobaciones siguen igual."""
            if self._cifrada or not app.seguro.obligatorio or ruta == "/api/estado" or ruta.startswith("/api/bot/"):
                return False
            maquina = self.headers.get("Host", "")
            self.close_connection = True
            if self.command in ("GET", "HEAD") and not ruta.startswith("/api/") and re.fullmatch(r"[\w.:\[\]-]{1,255}", maquina):
                self._enviar(307, b"", "text/plain", {"Location": f"https://{maquina}{ruta if ruta.startswith('/') and not ruta.startswith('//') else '/'}", "Cache-Control": "no-store"})
            else:
                self._json(403, {"error": "Entra por https://"})
            return True

        def _enviar(self, codigo: int, cuerpo: bytes, tipo: str, extra: dict | None = None):
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' data: https://image.tmdb.org https://artworks.thetvdb.com "
                             "https://static.tvmaze.com https://m.media-amazon.com https://cdn.anidb.net; "
                             "style-src 'self' 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'; "
                             "base-uri 'none'; form-action 'self'; object-src 'none'")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(cuerpo)

        def _json(self, codigo: int, datos, extra: dict | None = None):
            self._enviar(codigo, json.dumps(nombrar(datos, app.motor.nombre_gestor), ensure_ascii=False).encode(), "application/json; charset=utf-8",
                         {"Cache-Control": "no-store", **(extra or {})})

        def _familia(self, clave: str):
            buena = app.config.get("familia_clave")
            if not app.config.get("familia") or not buena or not secrets.compare_digest(clave.encode(), buena.encode()):
                return self._json(404, {"error": "No encontrado"})
            return self._enviar(200, familia.pagina(app.historial.lista(familia.CUANTOS * 3), time.time()).encode(), "text/html; charset=utf-8", {"Cache-Control": "no-store"})

        def _estatico(self, ruta: str):
            if ruta in ("/", "/index.html"):
                ruta = "/index.html"
            elif not ruta.startswith("/estaticos/"):
                ruta = "/index.html"
            else:
                ruta = ruta[len("/estaticos"):]
            fichero = os.path.abspath(os.path.join(ESTATICOS, ruta.lstrip("/")))
            if not fichero.startswith(ESTATICOS + os.sep) or not os.path.isfile(fichero):
                return self._json(404, {"error": "No encontrado"})
            with open(fichero, "rb") as f:
                datos = f.read()
            if fichero.endswith(".js"):
                datos = datos.replace(NOMBRE_DS.encode(), app.motor.nombre_gestor.encode())
            tipo = "application/manifest+json" if fichero.endswith(".webmanifest") else mimetypes.guess_type(fichero)[0] or "application/octet-stream"
            if tipo.startswith("text/") or tipo in ("application/javascript", "image/svg+xml"):
                tipo += "; charset=utf-8"
            self._enviar(200, datos, tipo, {"Cache-Control": "no-cache"})

        def _atender(self):
            url = urllib.parse.urlsplit(self.path)
            if self._a_https(url.path):
                return None
            if not url.path.startswith("/api/"):
                if self.command in ("GET", "HEAD"):
                    if url.path.startswith("/familia/"):
                        return self._familia(url.path[len("/familia/"):])
                    return self._estatico(url.path)
                return self._json(405, {"error": "Método no permitido"})
            q = {k: v[-1] for k, v in urllib.parse.parse_qs(url.query).items()}
            try:
                token = self._token()
            except cookies.CookieError:
                token = None
            ctx = {"ip": self.client_address[0], "token": token, "sesion_valida": app.sesiones.valida(token), "autoriza": self.headers.get("Authorization", ""),
                   "cifrada": self._cifrada, "maquina": self.headers.get("Host", "")}
            for metodo, patron, funcion, requiere in rutas:
                m = patron.match(url.path)
                if not m or metodo != self.command:
                    continue
                leido = False
                try:
                    if self.headers.get("Sec-Fetch-Site") == "cross-site" and self.command != "GET":
                        raise ErrorHTTP(403, "Petición desde otra web rechazada.")
                    if requiere and not ctx["sesion_valida"]:
                        raise ErrorHTTP(401, "Inicia sesión para continuar.")
                    cuerpo = {}
                    if self.command in ("POST", "PUT", "DELETE"):
                        # Exigir JSON evita que otra web envíe formularios en tu nombre.
                        if "application/json" not in self.headers.get("Content-Type", ""):
                            raise ErrorHTTP(415, "Se esperaba JSON.")
                        largo = self.headers.get("Content-Length") or "0"
                        if not largo.isdigit() or self.headers.get("Transfer-Encoding") \
                                or len(self.headers.get_all("Content-Length") or []) > 1:
                            raise ErrorHTTP(400, "Petición no válida.")
                        longitud = int(largo)
                        if longitud > 17 * 1024 * 1024 or longitud > 5 * 1024 * 1024 and not ctx["sesion_valida"]:
                            raise ErrorHTTP(413, "Petición demasiado grande.")
                        crudo = self.rfile.read(longitud) if longitud else b"{}"
                        leido = True
                        try:
                            cuerpo = json.loads(crudo or b"{}")
                        except (ValueError, RecursionError) as e:
                            raise ErrorHTTP(400, "JSON no válido.") from e
                        if not isinstance(cuerpo, dict):
                            raise ErrorHTTP(400, "JSON no válido.")
                    try:
                        respuesta = funcion(ctx, cuerpo, q, *m.groups())
                    finally:
                        if self.command != "GET" and not url.path.startswith("/api/bot/"):
                            app.olvidar_vistas()
                    extra = {}
                    if ctx.get("nueva_sesion"):
                        extra["Set-Cookie"] = (f"{self._galleta}={ctx['nueva_sesion']}; Path=/; HttpOnly; SameSite=Strict; {'Secure; ' if self._cifrada else ''}"
                                               f"Max-Age={acceso.DURACION_SESION}")
                    if ctx.get("borrar_sesion"):
                        extra["Set-Cookie"] = f"{self._galleta}=; Path=/; HttpOnly; SameSite=Strict; {'Secure; ' if self._cifrada else ''}Max-Age=0"
                    if isinstance(respuesta, Imagen):
                        return self._enviar(200, respuesta.contenido, respuesta.tipo, {"Cache-Control": "private, max-age=86400"})
                    if isinstance(respuesta, Descarga):
                        return self._enviar(200, respuesta.contenido, "application/zip", {
                            "Content-Disposition": f'attachment; filename="{respuesta.nombre}"', "Cache-Control": "no-store"})
                    return self._json(200, respuesta, extra)
                except ErrorHTTP as e:
                    # Si queda cuerpo sin leer, se confundiría con la siguiente petición.
                    self.close_connection = self.close_connection or not leido
                    return self._json(e.codigo, {"error": str(e)})
                except (ConnectionError, TimeoutError):
                    self.close_connection = True
                    return None
                except Exception:  # noqa: BLE001
                    log.exception("Error en %s %s", self.command, url.path)
                    self.close_connection = True
                    return self._json(500, {"error": "Error inesperado. Mira el registro (Ajustes → Registro)."})
            return self._json(404, {"error": "No encontrado"})

        do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = _atender

    return Manejador


class Servidor(ThreadingHTTPServer):
    """Un hilo por conexión, con un tope para que nadie agote la memoria."""
    daemon_threads = True

    def __init__(self, *args, seguro=None):
        super().__init__(*args)
        self.seguro = seguro
        self._huecos = threading.BoundedSemaphore(MAX_CONEXIONES)

    def process_request(self, request, client_address):
        if not self._huecos.acquire(timeout=2):
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._huecos.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._huecos.release()

    def finish_request(self, request, client_address):
        """El primer byte dice si viene cifrada (22). Se mira aquí, en su hilo, para que nadie haga esperar a los demás."""
        contexto = self.seguro.contexto() if self.seguro else None
        if not contexto:
            return super().finish_request(request, client_address)
        request.settimeout(15)
        if request.recv(1, socket.MSG_PEEK) != b"\x16":
            return super().finish_request(request, client_address)
        with contexto.wrap_socket(request, server_side=True) as cifrada:
            return super().finish_request(cifrada, client_address)

    def handle_error(self, request, client_address):
        log.debug("Conexión cortada por %s", client_address[0])


def crear_servidor(app: App, host: str = "0.0.0.0", puerto: int = 8765) -> ThreadingHTTPServer:
    return Servidor((host, puerto), crear_manejador(app), seguro=app.seguro)
