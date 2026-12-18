"""Peticiones HTTP con caché, límites por servicio y errores entendibles."""
from __future__ import annotations

import gzip
import logging
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import __version__

AGENTE = f"OrganizadorMedios v{__version__} (https://github.com/loscorrales/organizador-medios)"
MAX_RESPUESTA = 60 * 1024 * 1024


class Corte:
    """Si un servicio no contesta, no se le vuelve a esperar en cada consulta: falla al momento durante un rato.

    Así un Download Station colgado no tiene parada la app medio minuto por cada pregunta."""
    ESPERA = 90

    def __init__(self, servicio: str):
        self.servicio, self.hasta, self.caido = servicio, 0.0, False

    def antes(self) -> None:
        if time.monotonic() < self.hasta:
            raise ErrorFuente(f"{self.servicio} no responde. Se vuelve a probar en un momento.")

    def resultado(self, error: Exception | None) -> None:
        if error is None:
            if self.caido:
                logging.getLogger("red").info("%s vuelve a responder.", self.servicio)
            self.caido, self.hasta = False, 0.0
        elif str(error).startswith(("No se pudo conectar", f"{self.servicio} no responde")):
            if not self.caido:
                logging.getLogger("red").warning("%s no responde. Lo pruebo cada %s segundos sin parar lo demás.", self.servicio, self.ESPERA)
            self.caido, self.hasta = True, time.monotonic() + self.ESPERA


class ErrorFuente(Exception):
    """Fallo de un servicio externo, con un mensaje para enseñar tal cual."""

    def __init__(self, mensaje: str, codigo: int | None = None, cuerpo: str = ""):
        super().__init__(mensaje)
        self.codigo, self.cuerpo = codigo, cuerpo


_ultimas: dict[str, float] = {}
_lock = threading.Lock()


def _respetar_ritmo(servicio: str, pausa: float) -> None:
    """Espera lo necesario para no superar el ritmo que pide cada servicio."""
    if pausa <= 0:
        return
    with _lock:
        turno = max(time.monotonic(), _ultimas.get(servicio, 0) + pausa)
        _ultimas[servicio] = turno
    espera = turno - time.monotonic()
    if espera > 0:
        time.sleep(espera)


class _Redireccion(urllib.request.HTTPRedirectHandler):
    """Al saltar a otro servidor no se le mandan las claves del primero."""
    PRIVADAS = ("authorization", "x-plex-token", "api-key", "cookie", "acoustid-app-key", "acoustid-user-key")

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        nueva = super().redirect_request(req, fp, code, msg, headers, newurl)
        if nueva:
            viejo, nuevo = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
            if viejo.scheme == "https" and nuevo.scheme != "https":
                raise urllib.error.URLError("redirección insegura")
            if viejo.netloc != nuevo.netloc:
                nueva.headers = {k: v for k, v in nueva.headers.items() if k.lower() not in self.PRIVADAS}
        return nueva


def _abrir(peticion, espera: float, contexto=None):
    return urllib.request.build_opener(_Redireccion, urllib.request.HTTPSHandler(context=contexto)) \
        .open(peticion, timeout=espera)


def pedir(servicio: str, url: str, *, cabeceras: dict | None = None, datos: bytes | None = None,
          metodo: str | None = None, pausa: float = 0, espera: float = 20, contexto=None) -> bytes:
    """Los mensajes de error nunca incluyen la dirección: puede llevar la clave."""
    peticion = urllib.request.Request(url, data=datos, method=metodo,
                                      headers={"User-Agent": AGENTE, "Accept-Encoding": "gzip", **(cabeceras or {})})
    for intento in (1, 2, 3):
        _respetar_ritmo(servicio, pausa)
        try:
            with _abrir(peticion, espera, contexto) as r:
                cuerpo = r.read(MAX_RESPUESTA + 1)
            if len(cuerpo) > MAX_RESPUESTA:
                raise ErrorFuente(f"{servicio} envió una respuesta demasiado grande.")
            return gzip.decompress(cuerpo) if cuerpo[:2] == b"\x1f\x8b" else cuerpo
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and intento < 3:  # MusicBrainz avisa con 503
                try:
                    pausa_pedida = float(e.headers.get("Retry-After") or 2 * intento)
                except ValueError:
                    pausa_pedida = 2 * intento
                if pausa_pedida <= 15:
                    time.sleep(pausa_pedida)
                    continue
            if e.code in (401, 403):
                raise ErrorFuente(f"{servicio} no acepta la clave. Revísala en Ajustes.", e.code) from None
            if e.code in (429, 503):
                raise ErrorFuente(f"{servicio} está saturado o pide ir más despacio; prueba dentro de un rato.", e.code) from None
            try:
                cuerpo = e.read(4000).decode("utf-8", "replace")
            except OSError:
                cuerpo = ""
            raise ErrorFuente(f"{servicio} respondió con un error ({e.code}).", e.code, cuerpo) from None
        except (urllib.error.URLError, TimeoutError, OSError, EOFError) as e:
            if intento == 1 and datos is None:  # un corte puntual: solo se repite lo que es seguro repetir
                time.sleep(1)
                continue
            certificado = " Tiene un certificado propio." if "CERTIFICATE_VERIFY" in str(e) else ""
            raise ErrorFuente(f"No se pudo conectar con {servicio}.{certificado}") from None
    raise ErrorFuente(f"{servicio} no responde.")


class ClienteJSON:
    """Base de los servicios que responden en JSON. `descargar` se sustituye en las pruebas."""
    servicio = ""
    pausa = 0.0
    duracion_cache = 6 * 3600

    def __init__(self, descargar=None):
        self._descargar = descargar or self._http
        self._cache: dict[str, tuple[float, object]] = {}
        self._cache_lock = threading.Lock()

    def _http(self, url: str, cabeceras: dict, datos: bytes | None = None):
        crudo = pedir(self.servicio, url, cabeceras=cabeceras, datos=datos, pausa=self.pausa)
        try:
            return json.loads(crudo.decode("utf-8"))
        except ValueError:
            raise ErrorFuente(f"{self.servicio} envió una respuesta que no se entiende.") from None

    def pedir_json(self, url: str, params: dict | None = None, cabeceras: dict | None = None,
                   datos: dict | None = None, cache: bool = True):
        limpios = {k: v for k, v in sorted((params or {}).items()) if v not in (None, "")}
        if limpios:
            url += "?" + urllib.parse.urlencode(limpios)
        cabeceras = {"Accept": "application/json", **(cabeceras or {})}
        if datos is not None:
            cabeceras["Content-Type"] = "application/json"
            return self._descargar(url, cabeceras, json.dumps(datos).encode())
        if cache:
            with self._cache_lock:
                guardado = self._cache.get(url)
            if guardado and time.time() - guardado[0] < self.duracion_cache:
                return guardado[1]
        respuesta = self._descargar(url, cabeceras)
        if cache:
            with self._cache_lock:
                if len(self._cache) > 2000:
                    self._cache.clear()
                self._cache[url] = (time.time(), respuesta)
        return respuesta
