"""Otros gestores de torrents: qBittorrent, Transmission, Deluge, rTorrent y BiglyBT.

Todos se usan igual que Download Station (descargas.py): la lista de torrents sale
con la misma forma y las carpetas, ya traducidas a las de aquí. Dentro de su
contenedor, el gestor puede llamar «/downloads» a lo que aquí es «/volume2/Descargas».
"""
from __future__ import annotations

import base64
import contextlib
import gzip
import http.cookiejar
import json
import logging
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.parsers.expat
import xmlrpc.client

from .descargas import ESPERA_RECHAZO, DownloadStation, Torrent
from .red import Corte, ErrorFuente

log = logging.getLogger("gestores")
MAXIMO = 64 * 1024 * 1024


class SinRedirigir(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None                       # la contraseña no se manda a otro sitio


class Gestor:
    """Lo común. Cada uno pone `_leer`, `reanudar`, `pausar`, `anadir` y `quitar`."""
    servicio = ""
    puerto = 0
    absoluto = True                       # las carpetas se dan con su ruta completa
    puede_rapido = False                  # si admite añadir algo ya comprobado sin volver a leerlo entero
    da_torrent = False                    # si deja recuperar el .torrent de una tarea
    DURACION_LISTA = 20
    FRESCO = 4                        # segundos en que una lista recién pedida se da por fresca

    def __init__(self, url: str, usuario: str, contrasena: str, rutas: list | None = None, sin_verificar: bool = False):
        url = (url or "").strip().rstrip("/")
        self.url = url if not url or "://" in url else "http://" + url
        self.usuario, self.contrasena = (usuario or "").strip(), contrasena or ""
        self.rutas = sorted(((str(a).rstrip("/") or "/", str(b).rstrip("/") or "/") for a, b in rutas or []), key=lambda x: -len(x[0]))
        contexto = ssl.create_default_context()
        if sin_verificar:
            contexto.check_hostname, contexto.verify_mode = False, ssl.CERT_NONE
        self._galletas = http.cookiejar.CookieJar()
        self._abridor = urllib.request.build_opener(SinRedirigir, urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=contexto),
                                                    urllib.request.HTTPCookieProcessor(self._galletas))
        self._lista: tuple[float, list[Torrent]] = (0, [])
        self._rechazo: tuple[float, str, int | None] | None = None
        self._turno = threading.RLock()
        self.corte = Corte(self.servicio)

    @property
    def configurado(self) -> bool:
        return bool(self.url)

    # ---- red ---------------------------------------------------------------
    def _http(self, camino: str, datos: bytes | None = None, tipo: str = "", cabeceras: dict | None = None) -> tuple[int, dict, bytes]:
        """(código, cabeceras, cuerpo). Los errores nunca llevan la dirección completa."""
        c = {"User-Agent": "organizador-medios", "Accept-Encoding": "gzip", "Referer": self.url, "Origin": "/".join(self.url.split("/")[:3]), **(cabeceras or {})}
        if tipo:
            c["Content-Type"] = tipo
        peticion = urllib.request.Request(self.url + camino, datos, c)
        self.corte.antes()
        try:
            with self._abridor.open(peticion, timeout=25) as r:
                codigo, cab, cuerpo = r.status, dict(r.headers), r.read(MAXIMO + 1)
        except urllib.error.HTTPError as e:
            codigo, cab, cuerpo = e.code, dict(e.headers), e.read(100_000)
        except (urllib.error.URLError, OSError, ValueError, EOFError) as e:
            propio = " Tiene un certificado propio: acéptalo en «Más opciones»." if "CERTIFICATE_VERIFY" in str(e) else ""
            error = ErrorFuente(f"No se pudo conectar con {self.servicio}.{propio} Comprueba la dirección y el puerto.")
            self.corte.resultado(error)
            raise error from None
        self.corte.resultado(None)
        if len(cuerpo) > MAXIMO:
            raise ErrorFuente(f"{self.servicio} envió una respuesta demasiado grande.")
        if cuerpo[:2] == b"\x1f\x8b":
            cuerpo = gzip.decompress(cuerpo)
        return codigo, {k.lower(): v for k, v in cab.items()}, cuerpo

    def _basico(self) -> dict:
        return {"Authorization": "Basic " + base64.b64encode(f"{self.usuario}:{self.contrasena}".encode()).decode()} if self.usuario or self.contrasena else {}

    def _no_entra(self, codigo: int | None = 401) -> ErrorFuente:
        texto = f"{self.servicio}: usuario o contraseña incorrectos."
        self._rechazo = (time.monotonic(), texto, codigo)      # sin insistir: algunos bloquean la IP
        return ErrorFuente(texto, codigo)

    def _se_puede(self) -> None:
        if not self.configurado:
            raise ErrorFuente(f"Falta la dirección de {self.servicio}.")
        if self._rechazo and time.monotonic() - self._rechazo[0] < ESPERA_RECHAZO:
            raise ErrorFuente(self._rechazo[1], self._rechazo[2])

    @staticmethod
    def _json(cuerpo: bytes):
        try:
            return json.loads(cuerpo.decode("utf-8", "replace"))
        except ValueError:
            return None

    # ---- carpetas ------------------------------------------------------------
    @staticmethod
    def _cambiar(ruta: str, pares: list[tuple[str, str]]) -> str:
        ruta = ruta.rstrip("/") or "/"
        for de, a in pares:
            if ruta == de:
                return a
            if ruta.startswith(de.rstrip("/") + "/"):
                return a.rstrip("/") + "/" + ruta[len(de.rstrip("/")) + 1:]
        return ruta

    def a_mia(self, ruta: str) -> str:
        return self._cambiar(ruta.replace("\\", "/"), self.rutas)

    def a_suya(self, ruta: str) -> str:
        return self._cambiar(ruta, sorted(((b, a) for a, b in self.rutas), key=lambda x: -len(x[0])))

    def seguiria(self, enlace: str, archivo: str) -> bool:
        """¿Encontraría el gestor el archivo a través de un acceso directo? Solo si ve los dos bajo la misma carpeta."""
        dentro = lambda r: next((b for _, b in sorted(self.rutas, key=lambda x: -len(x[1])) if r == b or r.startswith(b.rstrip("/") + "/")), "")  # noqa: E731
        return dentro(enlace) == dentro(os.path.realpath(archivo))

    # ---- lo que usan los demás -------------------------------------------------
    def torrents(self, fresco: bool = False) -> list[Torrent]:
        with self._turno:
            if self._lista[0] and time.monotonic() - self._lista[0] < (self.FRESCO if fresco else self.DURACION_LISTA):
                return self._lista[1]
            self._se_puede()
            try:
                lista = [Torrent(t) for t in self._leer()]
            except (KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
                log.warning("%s: %r", self.servicio, e)
                raise ErrorFuente(f"No se entiende la respuesta de {self.servicio}. Comprueba la dirección.") from None
            self._lista = (time.monotonic(), lista)
            return lista

    def _leer(self) -> list[dict]:
        raise NotImplementedError

    def _olvidar(self) -> None:
        self._lista = (0, [])

    def _tarea(self, id_: str, nombre: str, estado: str, carpeta: str, tamano: int, bajado: int, archivos: list[tuple[str, int, int]], *, subido: int = 0,
               velocidad: int = 0, compartido: int = 0, creado: int = 0, trackers: list[dict] | None = None, error: str = "") -> dict:
        """Con la forma de Download Station."""
        return {"id": id_, "type": "bt", "title": nombre, "status": estado, "size": tamano, "status_extra": {"error_detail": error},
                "additional": {"detail": {"destination": self.a_mia(carpeta), "seedelapsed": compartido, "create_time": creado},
                               "transfer": {"size_downloaded": bajado, "size_uploaded": subido, "speed_download": velocidad},
                               "file": [{"filename": n, "size": t, "size_downloaded": b} for n, t, b in archivos], "tracker": trackers or []}}

    def fuente(self, id_: str) -> bytes:
        raise ErrorFuente(f"{self.servicio} no permite recuperar el .torrent.")

    def compartidas(self) -> list[str]:
        return []

    def probar(self) -> str:
        self._rechazo = None
        self._olvidar()
        lista = self.torrents(fresco=True)
        return f"Conectado: {len(lista)} torrents, {sum(t.estado == 'seeding' for t in lista)} compartiendo." if lista else "Conectado. Aún no tiene torrents."

    @staticmethod
    def _formulario(campos: dict, parte: str, datos: bytes) -> tuple[bytes, str]:
        marca = uuid.uuid4().hex
        cuerpo = b"".join(f'--{marca}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in campos.items())
        cuerpo += (f'--{marca}\r\nContent-Disposition: form-data; name="{parte}"; filename="volver.torrent"\r\nContent-Type: application/x-bittorrent\r\n\r\n').encode()
        return cuerpo + datos + f"\r\n--{marca}--\r\n".encode(), f"multipart/form-data; boundary={marca}"


class QBittorrent(Gestor):
    servicio, puerto, da_torrent, puede_rapido = "qBittorrent", 8080, True, True
    ESTADOS = {"error": "error", "missingFiles": "error", "uploading": "seeding", "stalledUP": "seeding", "forcedUP": "seeding", "queuedUP": "seeding",
               "pausedUP": "finished", "stoppedUP": "finished", "checkingUP": "hash_checking", "checkingDL": "hash_checking", "checkingResumeData": "hash_checking",
               "queuedForChecking": "hash_checking", "moving": "finishing", "queuedDL": "waiting", "pausedDL": "paused", "stoppedDL": "paused"}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._dentro, self._archivos = False, {}

    def _entrar(self) -> None:
        self._galletas.clear()
        if self.usuario:
            codigo, _, cuerpo = self._http("/api/v2/auth/login", urllib.parse.urlencode({"username": self.usuario, "password": self.contrasena}).encode(),
                                           "application/x-www-form-urlencoded")
            if codigo == 403:
                self._rechazo = (time.monotonic(), "qBittorrent ha bloqueado esta dirección por fallos repetidos. Reinícialo o espera una hora.", 403)
                raise ErrorFuente(self._rechazo[1], 403)
            if codigo == 401 or cuerpo.strip() == b"Fails.":
                raise self._no_entra()
            if codigo not in (200, 204):
                raise ErrorFuente("Esa dirección no responde como qBittorrent.", codigo)
        self._dentro = True

    def _api(self, camino: str, datos: dict | None = None, crudo: tuple[bytes, str] | None = None, vale: tuple = ()) -> tuple[int, bytes]:
        self._se_puede()
        for intento in (1, 2):
            if not self._dentro:
                self._entrar()
            cuerpo, tipo = crudo or ((urllib.parse.urlencode(datos).encode(), "application/x-www-form-urlencoded") if datos is not None else (None, ""))
            codigo, _, r = self._http("/api/v2/" + camino, cuerpo, tipo)
            if codigo in (401, 403) and intento == 1:
                self._dentro = False
                continue
            if codigo in (401, 403):
                raise self._no_entra(codigo)
            if codigo not in (200, 202, 204, *vale):
                raise ErrorFuente(f"qBittorrent respondió con un error ({codigo}).", codigo)
            return codigo, r
        raise ErrorFuente("qBittorrent no responde.")

    def _leer(self) -> list[dict]:
        salida, vivos = [], set()
        lista = self._json(self._api("torrents/info")[1])
        if not isinstance(lista, list):
            raise ValueError("lista")
        for t in lista:
            h, estado, tamano = t["hash"], self.ESTADOS.get(t["state"], "downloading"), int(t.get("size") or 0)
            vivos.add(h)
            hecho = int(t.get("completed") or 0)
            entero = int(t.get("amount_left") or 0) == 0 and t["state"].endswith("UP")
            guardado = self._archivos.get(h)
            if not guardado or guardado[0] != (t.get("save_path"), t["name"], tamano) or not guardado[1]:
                codigo, r = self._api("torrents/files?hash=" + urllib.parse.quote(h), vale=(404, 409))
                archivos = [(f["name"].replace("\\", "/"), int(f["size"]), int(f["size"] * float(f.get("progress") or 0))) for f in (self._json(r) if codigo == 200 else None) or []
                            if int(f.get("priority", 1)) != 0]
                if entero:                                  # ya no cambian: no hace falta volver a preguntar
                    self._archivos[h] = ((t.get("save_path"), t["name"], tamano), archivos)
            else:
                archivos = guardado[1]
            if entero:
                archivos, hecho = [(n, s, s) for n, s, _ in archivos], max(hecho, tamano)
            trackers = [{"url": t["tracker"], "status": "Success", "seeds": int(t.get("num_complete", -1))}] if t.get("tracker") else self._trackers(h) if estado == "seeding" else []
            salida.append(self._tarea(h, t["name"], estado, t.get("save_path") or "", tamano, hecho, archivos, subido=int(t.get("uploaded") or 0),
                                      velocidad=int(t.get("dlspeed") or 0), compartido=int(t.get("seeding_time") or 0), creado=int(t.get("added_on") or 0), trackers=trackers,
                                      error="missing files" if t["state"] == "missingFiles" else "error" if estado == "error" else ""))
        self._archivos = {h: a for h, a in self._archivos.items() if h in vivos}
        return salida

    def _trackers(self, h: str) -> list[dict]:
        """Solo cuando ninguno contesta bien: dicen por qué."""
        codigo, r = self._api("torrents/trackers?hash=" + urllib.parse.quote(h), vale=(404, 409))
        return [{"url": t.get("url"), "status": "Success" if t.get("status") == 2 else t.get("msg") or "", "seeds": int(t.get("num_seeds", -1))}
                for t in (self._json(r) if codigo == 200 else None) or [] if str(t.get("url") or "").startswith(("http", "udp"))]

    def _orden(self, nueva: str, vieja: str, ids: list[str]) -> None:
        if ids:
            with self._turno:
                if self._api("torrents/" + nueva, {"hashes": "|".join(ids)}, vale=(404,))[0] == 404:       # hasta la versión 4
                    self._api("torrents/" + vieja, {"hashes": "|".join(ids)})
                self._olvidar()

    def reanudar(self, ids: list[str]) -> None:
        self._orden("start", "resume", ids)

    def pausar(self, ids: list[str]) -> None:
        self._orden("stop", "pause", ids)

    def anadir(self, torrent: bytes, destino: str, rapido: bool = False) -> None:
        with self._turno:
            campos = {"savepath": self.a_suya(destino), "autoTMM": "false", "paused": "false", "stopped": "false", "contentLayout": "Original", "skip_checking": "true" if rapido else "false"}
            codigo, r = self._api("torrents/add", crudo=self._formulario(campos, "torrents", torrent), vale=(409, 415))
            self._olvidar()
            if codigo in (409, 415) or r.strip() == b"Fails.":
                raise ErrorFuente("qBittorrent no ha aceptado el .torrent. Quizá ya lo tiene.", codigo)

    def quitar(self, id_: str) -> None:
        with self._turno:
            self._api("torrents/delete", {"hashes": id_, "deleteFiles": "false"})
            self._olvidar()

    def fuente(self, id_: str) -> bytes:
        with self._turno:
            codigo, r = self._api("torrents/export?hash=" + urllib.parse.quote(id_), vale=(404, 409))
            if codigo != 200 or r[:1] != b"d":
                raise ErrorFuente("Este qBittorrent no permite recuperar el .torrent (hace falta la versión 4.5).")
            return r


class Transmission(Gestor):
    servicio, puerto = "Transmission", 9091
    ESTADOS = {1: "hash_checking", 2: "hash_checking", 3: "waiting", 4: "downloading", 5: "seeding", 6: "seeding"}
    CAMPOS = ["hashString", "name", "status", "totalSize", "sizeWhenDone", "leftUntilDone", "uploadedEver", "rateDownload", "secondsSeeding", "addedDate", "downloadDir",
              "error", "errorString", "files", "wanted", "trackerStats"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._sesion = ""

    def _rpc(self, metodo: str, **argumentos) -> dict:
        self._se_puede()
        camino = "" if self.url.endswith("/rpc") else "/transmission/rpc"
        datos = json.dumps({"method": metodo, "arguments": argumentos}).encode()
        for _ in (1, 2):
            codigo, cab, cuerpo = self._http(camino, datos, "application/json", {**self._basico(), "X-Transmission-Session-Id": self._sesion})
            if codigo != 409:
                break
            self._sesion = cab.get("x-transmission-session-id") or ""
        if codigo in (401, 403) and b"hitelist" in cuerpo:
            raise ErrorFuente(f"{self.servicio} no admite conexiones desde aquí. Añade esta dirección a su lista blanca (rpc-whitelist).", codigo)
        if codigo in (401, 403):
            raise self._no_entra(codigo)
        r = self._json(cuerpo)
        if codigo != 200 or not isinstance(r, dict):
            raise ErrorFuente(f"Esa dirección no responde como {self.servicio}.", codigo)
        if r.get("result") != "success":
            raise ErrorFuente(f"{self.servicio} respondió: {str(r.get('result'))[:120]}")
        return r.get("arguments") or {}

    def _leer(self) -> list[dict]:
        salida = []
        for t in self._rpc("torrent-get", fields=self.CAMPOS)["torrents"]:
            falta, tamano = int(t["leftUntilDone"]), int(t["sizeWhenDone"])
            estado = "error" if t.get("error") == 3 else self.ESTADOS.get(t["status"]) or ("finished" if tamano and not falta else "paused")
            quiere = t.get("wanted") or []
            archivos = [(f["name"], int(f["length"]), int(f["bytesCompleted"])) for i, f in enumerate(t.get("files") or []) if i >= len(quiere) or quiere[i]]
            trackers = [{"url": x.get("announce"), "seeds": int(x.get("seederCount", -1)),
                         "status": "Success" if x.get("lastAnnounceSucceeded") else x.get("lastAnnounceResult") or ""} for x in t.get("trackerStats") or []]
            salida.append(self._tarea(t["hashString"], t["name"], estado, t["downloadDir"], tamano, tamano - falta, archivos, subido=max(0, int(t.get("uploadedEver") or 0)),
                                      velocidad=int(t.get("rateDownload") or 0), compartido=int(t.get("secondsSeeding") or 0), creado=int(t.get("addedDate") or 0),
                                      trackers=trackers, error=str(t.get("errorString") or "")[:120] if t.get("error") == 3 else ""))
        return salida

    def _orden(self, metodo: str, ids: list[str], **mas) -> None:
        if ids:
            with self._turno:
                self._rpc(metodo, ids=ids, **mas)
                self._olvidar()

    def reanudar(self, ids: list[str]) -> None:
        self._orden("torrent-start", ids)

    def pausar(self, ids: list[str]) -> None:
        self._orden("torrent-stop", ids)

    def quitar(self, id_: str) -> None:
        self._orden("torrent-remove", [id_], **{"delete-local-data": False})

    def anadir(self, torrent: bytes, destino: str) -> None:
        with self._turno:
            r = self._rpc("torrent-add", **{"metainfo": base64.b64encode(torrent).decode(), "download-dir": self.a_suya(destino), "paused": False})
            self._olvidar()
            if "torrent-duplicate" in r:
                raise ErrorFuente(f"{self.servicio} ya tiene ese torrent.")


class BiglyBT(Transmission):
    """Con su complemento «Transmission Web / Remote», habla igual que Transmission."""
    servicio = "BiglyBT"


class Deluge(Gestor):
    servicio, puerto, puede_rapido = "Deluge", 8112, True
    ESTADOS = {"Seeding": "seeding", "Downloading": "downloading", "Checking": "hash_checking", "Allocating": "downloading", "Error": "error", "Moving": "finishing"}
    CAMPOS = ["hash", "name", "state", "total_wanted", "total_done", "total_uploaded", "download_payload_rate", "seeding_time", "time_added", "save_path", "download_location",
              "files", "file_progress", "file_priorities", "tracker_status", "trackers", "total_seeds", "is_finished", "message"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._dentro, self._numero = False, 0

    def _pedir(self, metodo: str, *valores):
        self._numero += 1
        codigo, _, cuerpo = self._http("/json", json.dumps({"method": metodo, "params": list(valores), "id": self._numero}).encode(), "application/json")
        r = self._json(cuerpo)
        if codigo != 200 or not isinstance(r, dict) or "result" not in r:
            raise ErrorFuente("Esa dirección no responde como la web de Deluge.", codigo)
        return r["result"], r.get("error") or {}

    def _rpc(self, metodo: str, *valores):
        self._se_puede()
        for intento in (1, 2):
            if not self._dentro:
                self._entrar()
            r, error = self._pedir(metodo, *valores)
            if not error:
                return r
            if intento == 1 and (error.get("code") in (1, 2) or "onnect" in str(error.get("message"))):
                self._dentro = False
                continue
            dice = str(error.get("message") or "")
            if "already in session" in dice:
                raise ErrorFuente("Deluge ya tiene ese torrent.")
            raise ErrorFuente(f"Deluge respondió: {re.sub(r'^.*Error.>: ', '', dice.splitlines()[0] if dice else '')[:160]}")
        return None

    def _entrar(self) -> None:
        if not self._pedir("auth.login", self.contrasena)[0]:
            raise self._no_entra()
        if not self._pedir("web.connected")[0]:            # la web puede estar sin enlazar con su demonio
            hosts = self._pedir("web.get_hosts")[0] or []
            if not hosts:
                raise ErrorFuente("La web de Deluge no está conectada a ningún demonio. Conéctala una vez desde su página.")
            self._pedir("web.connect", hosts[0][0])
            for _ in range(10):
                if self._pedir("web.connected")[0]:
                    break
                time.sleep(.5)
            else:
                raise ErrorFuente("La web de Deluge no consigue conectar con su demonio.")
        self._dentro = True

    def _leer(self) -> list[dict]:
        salida = []
        for h, t in (self._rpc("core.get_torrents_status", {}, self.CAMPOS) or {}).items():
            entero, tamano = bool(t.get("is_finished")), int(t.get("total_wanted") or 0)
            estado = self.ESTADOS.get(t["state"]) or ("seeding" if t["state"] == "Queued" and entero else "waiting" if t["state"] == "Queued" else "finished" if entero else "paused")
            avance, quiere = t.get("file_progress") or [], t.get("file_priorities") or []
            archivos = [(f["path"], int(f["size"]), int(f["size"] * (avance[i] if i < len(avance) else 0))) for i, f in enumerate(t.get("files") or [])
                        if i >= len(quiere) or quiere[i]]
            dice = str(t.get("tracker_status") or "")
            bien = "Announce OK" in dice
            dice = "Success" if bien else re.sub(r"^(Error|Warning):?\s*", "", dice) if "rror" in dice else ""
            trackers = [{"url": x.get("url"), "status": dice, "seeds": int(t.get("total_seeds", -1)) if bien else -1} for x in (t.get("trackers") or [])[:1]]
            salida.append(self._tarea(h, t["name"], estado, t.get("download_location") or t.get("save_path") or "", tamano, tamano if entero else int(t.get("total_done") or 0),
                                      archivos, subido=int(t.get("total_uploaded") or 0), velocidad=int(t.get("download_payload_rate") or 0),
                                      compartido=int(t.get("seeding_time") or 0), creado=int(t.get("time_added") or 0), trackers=trackers,
                                      error=str(t.get("message") or "")[:120] if estado == "error" else ""))
        return salida

    def _orden(self, metodo: str, *valores) -> None:
        with self._turno:
            self._rpc(metodo, *valores)
            self._olvidar()

    def reanudar(self, ids: list[str]) -> None:
        if ids:
            self._orden("core.resume_torrent", ids)

    def pausar(self, ids: list[str]) -> None:
        if ids:
            self._orden("core.pause_torrent", ids)

    def quitar(self, id_: str) -> None:
        self._orden("core.remove_torrent", id_, False)

    def anadir(self, torrent: bytes, destino: str, rapido: bool = False) -> None:
        with self._turno:
            r = self._rpc("core.add_torrent_file", "volver.torrent", base64.b64encode(torrent).decode(), {"download_location": self.a_suya(destino), "add_paused": False, **({"seed_mode": True} if rapido else {})})
            self._olvidar()
            if not r:
                raise ErrorFuente("Deluge no ha aceptado el .torrent. Quizá ya lo tiene.")


class RTorrent(Gestor):
    servicio, puerto = "rTorrent", 80
    CAMPOS = ["d.hash=", "d.name=", "d.directory=", "d.is_multi_file=", "d.size_bytes=", "d.left_bytes=", "d.up.total=", "d.down.rate=", "d.is_active=", "d.state=", "d.hashing=",
              "d.complete=", "d.message=", "d.timestamp.finished=", "d.timestamp.started=", "d.peers_complete=", "d.is_hash_checking="]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._archivos: dict[str, tuple] = {}

    def _rpc(self, metodo: str, *valores):
        self._se_puede()
        codigo, _, cuerpo = self._http("", xmlrpc.client.dumps(valores, metodo, allow_none=True).encode(), "text/xml", self._basico())
        if codigo in (401, 403):
            raise self._no_entra(codigo)
        try:
            return xmlrpc.client.loads(cuerpo)[0][0]
        except xmlrpc.client.Fault as e:
            raise ErrorFuente(f"rTorrent respondió: {str(e.faultString)[:160]}") from None
        except (xmlrpc.client.Error, xml.parsers.expat.ExpatError, ValueError, IndexError, LookupError):
            raise ErrorFuente("Esa dirección no responde como rTorrent. Suele acabar en /RPC2 o en /plugins/httprpc/action.php.", codigo) from None

    def _leer(self) -> list[dict]:
        salida, ahora, vivos = [], time.time(), set()
        for fila in self._rpc("d.multicall2", "", "main", *self.CAMPOS):
            t = dict(zip((c.rstrip("=") for c in self.CAMPOS), fila, strict=True))
            h, carpeta, entero, tamano = t["d.hash"], t["d.directory"].rstrip("/"), bool(t["d.complete"]), int(t["d.size_bytes"])
            vivos.add(h)
            # En los de varios archivos, la carpeta ya incluye la del torrent.
            raiz = os.path.basename(carpeta) + "/" if t["d.is_multi_file"] else ""
            carpeta = os.path.dirname(carpeta) if t["d.is_multi_file"] else carpeta
            if h in self._archivos and self._archivos[h][0] == t["d.directory"]:
                archivos = self._archivos[h][1]
            else:
                datos = self._rpc("f.multicall", h, "", "f.path=", "f.size_bytes=", "f.completed_chunks=", "f.size_chunks=", "f.priority=")
                archivos = [(raiz + n, int(s), int(s) if not trozos or hechos >= trozos else int(s * hechos / trozos)) for n, s, hechos, trozos, quiere in datos if quiere]
                if entero:
                    self._archivos[h] = (t["d.directory"], archivos)
            estado = "hash_checking" if t["d.hashing"] or t["d.is_hash_checking"] else ("seeding" if entero else "downloading") if t["d.is_active"] else "finished" if entero else "paused"
            dice, desde = str(t["d.message"]), int(t["d.timestamp.finished"] or t["d.timestamp.started"] or 0)
            problema = re.sub(r"^Tracker: \[(.*)\]$", r"\1", dice)
            if dice and not dice.startswith("Tracker") and not t["d.is_active"]:
                estado = "error"
            urls = self._rpc("t.multicall", h, "", "t.url=", "t.success_counter=") if estado == "seeding" else []
            trackers = [{"url": u, "status": "Success" if bien and not dice else problema, "seeds": -1} for u, bien in urls if str(u).startswith(("http", "udp"))]
            salida.append(self._tarea(h, t["d.name"], estado, carpeta, tamano, tamano - int(t["d.left_bytes"]), archivos, subido=int(t["d.up.total"]), velocidad=int(t["d.down.rate"]),
                                      compartido=int(max(0, ahora - desde)) if entero and desde else 0, creado=int(t["d.timestamp.started"] or 0), trackers=trackers,
                                      error=problema[:120] if estado == "error" else ""))
        self._archivos = {h: a for h, a in self._archivos.items() if h in vivos}
        return salida

    def _orden(self, ids: list[str], *metodos: str) -> None:
        with self._turno:
            for h in ids:
                for m in metodos:
                    self._rpc(m, h)
            self._olvidar()

    def reanudar(self, ids: list[str]) -> None:
        self._orden(ids, "d.open", "d.start", "d.resume")

    def pausar(self, ids: list[str]) -> None:
        self._orden(ids, "d.stop")

    def quitar(self, id_: str) -> None:
        with self._turno:
            with contextlib.suppress(ErrorFuente):
                self._rpc("d.stop", id_)
            self._rpc("d.erase", id_)                      # solo la tarea: los archivos se quedan
            self._olvidar()

    def anadir(self, torrent: bytes, destino: str) -> None:
        destino = self.a_suya(destino)
        if '"' in destino or "\\" in destino or "\n" in destino:
            raise ErrorFuente("rTorrent no admite el nombre de esa carpeta.")
        with self._turno:
            self._rpc("load.raw_start", "", xmlrpc.client.Binary(torrent), f'd.directory.set="{destino}"')
            self._olvidar()


# id → (clase, nombre que se enseña, dirección de ejemplo, si pide usuario, ayuda)
GESTORES = {
    "ds": (DownloadStation, "Synology Download Station", "http://192.168.1.50:5000", True, ""),
    "qbittorrent": (QBittorrent, "qBittorrent", "http://192.168.1.50:8080", True, "Actívalo en qBittorrent: Opciones → Interfaz web."),
    "transmission": (Transmission, "Transmission", "http://192.168.1.50:9091", True, "Deja el usuario vacío si no tiene."),
    "deluge": (Deluge, "Deluge", "http://192.168.1.50:8112", False, "La contraseña de su página web."),
    "rtorrent": (RTorrent, "rTorrent / ruTorrent", "http://192.168.1.50:8080/plugins/httprpc/action.php", True,
                 "Con ruTorrent, su dirección acabada en /plugins/httprpc/action.php. Sin él, la de XML-RPC, normalmente /RPC2."),
    "biglybt": (BiglyBT, "BiglyBT", "http://192.168.1.50:9091", True, "Necesita su complemento «Web Remote» activado."),
}


def deducir_rutas(gestor: Gestor, carpetas: list[str]) -> tuple[list[list[str]], list[str]]:
    """Compara los torrents con lo que hay en `carpetas` para saber cómo llama el gestor a cada una.

    Devuelve ([[la suya, la de aquí]], [las suyas que no se encuentran])."""
    pares, sin_ver = [], []
    gestor.rutas = []
    por_carpeta: dict[str, list] = {}
    for t in gestor.torrents(fresco=True):
        if t.bajado_entero and t.archivos:
            por_carpeta.setdefault(t.carpeta, []).append(t)
    aqui = [os.path.join(raiz) for c in carpetas for raiz in [c, *(os.path.join(c, d) for d in sorted(_subcarpetas(c)))]]

    def estan(c: str, suyos: list) -> int:
        return sum(any(_mide(os.path.join(c, n)) == s for n, s, _ in sorted(t.archivos, key=lambda a: -a[1])[:1]) for t in suyos[:40])
    for suya, suyos in sorted(por_carpeta.items(), key=lambda x: len(x[0])):
        mia = gestor._cambiar(suya, [tuple(p) for p in pares])
        if estan(mia, suyos):
            continue                                     # se llama igual, o ya se dedujo con otra
        mejor = max(aqui, key=lambda c: estan(c, suyos), default="")
        if not mejor or not estan(mejor, suyos):
            sin_ver.append(suya)
            continue
        a, b = suya.rstrip("/").split("/"), mejor.rstrip("/").split("/")
        while len(a) > 2 and len(b) > 2 and a[-1] == b[-1]:      # /downloads/pelis ↔ /volume2/Descargas/pelis: basta con la de arriba
            a, b = a[:-1], b[:-1]
        pares.append(["/".join(a) or "/", "/".join(b) or "/"])
    return pares, sin_ver


def _subcarpetas(c: str) -> list[str]:
    try:
        return [e.name for e in os.scandir(c) if e.is_dir(follow_symlinks=False) and not e.name.startswith((".", "@", "#"))][:500]
    except OSError:
        return []


def _mide(ruta: str) -> int:
    try:
        return os.path.getsize(ruta)
    except OSError:
        return -1
