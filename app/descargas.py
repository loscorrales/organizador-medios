"""Conexión con Download Station, para no cortar nunca un torrent.

Sirve para saber si un archivo ya está completo, qué torrents dependen de él
y si siguen compartiendo. Usa la API oficial de Synology, siempre por POST:
así la contraseña no queda en los registros del NAS.
"""
from __future__ import annotations

import ipaddress
import json
import logging
import os
import re
import ssl
import threading
import time
import urllib.parse
import uuid

from .red import ClienteJSON, Corte, ErrorFuente, pedir

log = logging.getLogger("descargas")
TRABAJANDO = {"downloading", "hash_checking", "finishing", "extracting"}
ESTADOS = {"waiting": "En espera", "downloading": "Descargando", "paused": "En pausa", "finishing": "Terminando",
           "finished": "Terminado, sin compartir", "hash_checking": "Verificando", "seeding": "Compartiendo",
           "extracting": "Descomprimiendo", "error": "Error"}
_ACCESO = {400: "Usuario o contraseña incorrectos.", 401: "Esa cuenta de DSM está desactivada.",
           402: "Esa cuenta no tiene permiso para usar Download Station.",
           403: "La cuenta usa verificación en dos pasos: escribe el código de 6 cifras y pulsa «Conectar».",
           404: "El código de verificación no es correcto.", 407: "DSM ha bloqueado esta dirección IP por fallos repetidos.",
           408: "La contraseña de esa cuenta ha caducado.", 409: "La contraseña de esa cuenta ha caducado."}
ESPERA_RECHAZO = 3600                  # sin insistir con un acceso rechazado: DSM bloquearía la IP
_SESION_CADUCADA = {105, 106, 107, 119}


def puertas_de_enlace(tabla: str = "/proc/net/route") -> list[str]:
    """Direcciones del propio NAS vistas desde el contenedor. El cortafuegos de DSM suele cortar la IP normal."""
    salida = []
    try:
        with open(tabla, encoding="ascii") as f:
            for campos in (linea.split() for linea in f):
                if len(campos) > 2 and campos[1] == "00000000" and campos[2] != "00000000":
                    salida.append(".".join(str(b) for b in reversed(bytes.fromhex(campos[2]))))
    except (OSError, ValueError):
        pass
    return list(dict.fromkeys([*salida, "172.17.0.1"]))


# Lo que contesta un tracker cuando ya no tiene ese torrent. Un corte de red no cuenta.
_BORRADO = re.compile(r"(info ?hash|torrent)\b.*(not found|deleted|not registered|not exist|removed)|unregistered", re.I)


class Torrent:
    def __init__(self, t: dict):
        extra = t.get("additional") or {}
        self.id, self.titulo = str(t.get("id") or ""), t.get("title") or ""
        self.estado = str(t.get("status") or "").lower()
        self.error = (t.get("status_extra") or {}).get("error_detail") or ""
        self.tamano = int(t.get("size") or 0)
        self.bajado = int((extra.get("transfer") or {}).get("size_downloaded") or 0)
        self.subido = int((extra.get("transfer") or {}).get("size_uploaded") or 0)
        self.velocidad = int((extra.get("transfer") or {}).get("speed_download") or 0)
        self.compartido = int((extra.get("detail") or {}).get("seedelapsed") or 0)      # segundos
        self.creado = int((extra.get("detail") or {}).get("create_time") or 0)
        self.carpeta = (extra.get("detail") or {}).get("destination") or ""
        self.archivos = [(str(a.get("filename") or ""), int(a.get("size") or 0), int(a.get("size_downloaded") or 0))
                         for a in extra.get("file") or [] if a.get("priority") != "skip" and a.get("filename")]
        # La respuesta del tracker dice más que el estado: Download Station da por compartido lo que no tiene archivo.
        respuestas = [re.sub(r"\w+://\S+", "", str(x.get("status") or "")).strip()[:120] for x in extra.get("tracker") or []]
        dichas = [r for r in respuestas if r]
        self.tracker = "" if not dichas else "bien" if "Success" in dichas else \
            "borrado" if all(_BORRADO.search(r) for r in dichas) else "error"
        self.tracker_texto = "" if self.tracker in ("", "bien") else dichas[0]
        self.maquinas = {m for x in extra.get("tracker") or [] if (m := urllib.parse.urlsplit(str(x.get("url") or "")).hostname)}   # nunca la ruta: lleva tu clave
        semillas = [int(x.get("seeds") or 0) for x in extra.get("tracker") or [] if isinstance(x.get("seeds"), int)]
        self.piden = max([int(x.get("peers") or 0) for x in extra.get("tracker") or [] if isinstance(x.get("peers"), int)], default=0)      # quién lo está bajando
        self.semillas = max([n for n in semillas if n >= 0], default=None)      # None: el tracker no lo dice
        self.sin_lista = not self.archivos       # con un error, Download Station no dice qué archivos tiene
        self.repetido = "duplicate" in self.error
        if self.sin_lista:
            self.archivos = [(self.titulo, self.tamano, self.bajado)]

    @property
    def completo(self) -> bool:
        return self.estado in ("seeding", "finished") or (self.estado not in TRABAJANDO
                                                          and 0 < self.tamano <= self.bajado)

    @property
    def bajado_entero(self) -> bool:
        """También mientras lo verifica: ya debería tener su archivo."""
        return self.completo or (self.estado == "hash_checking" and 0 < self.tamano <= self.bajado)

    def a_dict(self) -> dict:
        return {"tracker": self.tracker, "tracker_texto": self.tracker_texto, "id": self.id, "titulo": self.titulo, "estado": self.estado, "texto": ESTADOS.get(self.estado, self.estado),
                "error": self.error.replace("_", " "), "tamano": self.tamano, "bajado": self.bajado, "velocidad": self.velocidad, "subido": self.subido,
                "compartido": self.compartido, "semillas": self.semillas, "piden": max(0, self.piden), "ratio": round(self.subido / self.tamano, 2) if self.tamano else None}


class DownloadStation(ClienteJSON):
    servicio = "Download Station"
    absoluto = False                  # sus carpetas van sin el volumen: «Datos/Descargas»
    da_torrent = True
    DURACION_LISTA = 20
    FRESCO = 4                        # segundos en que una lista recién pedida se da por fresca

    def __init__(self, url: str, usuario: str, contrasena: str, dispositivo: str = "", sin_verificar: bool = False,
                 descargar=None):
        super().__init__(descargar or self._post)
        url = (url or "").strip().rstrip("/")
        self.url = url if not url or "://" in url else "http://" + url
        self.usuario, self.contrasena, self.dispositivo = (usuario or "").strip(), contrasena or "", dispositivo or ""
        self._contexto = None
        if sin_verificar:
            self._contexto = ssl.create_default_context()
            self._contexto.check_hostname, self._contexto.verify_mode = False, ssl.CERT_NONE
        self._rutas: dict[str, dict] = {}
        self._sid = ""
        self._rechazo: tuple[float, str, int | None] | None = None
        self._lista: tuple[float, list[Torrent]] = (0, [])
        self._turno = threading.RLock()
        self.corte = Corte(self.servicio)

    @property
    def configurado(self) -> bool:
        return bool(self.url and self.usuario and self.contrasena)

    def _post(self, url: str, cabeceras: dict, datos: bytes | None = None):
        # La primera consulta es inmediata si se llega al NAS; si no, conviene saberlo pronto.
        self.corte.antes()
        try:
            crudo = pedir(self.servicio, url, cabeceras=cabeceras, datos=datos, contexto=self._contexto,
                          espera=6 if url.endswith("/query.cgi") else 40 if b"method=list" in (datos or b"") else 20)
        except ErrorFuente as e:
            self.corte.resultado(e)
            raise
        self.corte.resultado(None)
        try:
            return json.loads(crudo.decode("utf-8"))
        except ValueError:
            raise ErrorFuente("Esa dirección no responde como un NAS Synology. Suele ser http://IP-del-NAS:5000.") from None

    def _llamar(self, camino: str, **params) -> dict:
        datos = urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, "")}).encode()
        r = self._descargar(f"{self.url}/webapi/{camino}", {"Content-Type": "application/x-www-form-urlencoded"}, datos)
        return r if isinstance(r, dict) else {}

    def _ruta(self, api: str) -> str:
        if not self._rutas:
            r = self._llamar("query.cgi", api="SYNO.API.Info", version=1, method="query",
                             query="SYNO.API.Auth,SYNO.DownloadStation.Task,SYNO.DownloadStation2.Task,"
                                   "SYNO.DownloadStation2.Task.Source,SYNO.FileStation.List,SYNO.DownloadStation2.Settings.BT,SYNO.DownloadStation.Info,"
                                   "SYNO.Storage.CGI.Storage,SYNO.Core.System")
            self._rutas = r.get("data") or {}
        ruta = (self._rutas.get(api) or {}).get("path")
        if not ruta:
            raise ErrorFuente("Download Station no está instalado o no está en marcha en ese NAS.")
        return ruta

    def entrar(self, codigo: str = "") -> None:
        if not self.configurado:
            raise ErrorFuente("Faltan la dirección, el usuario o la contraseña de Download Station.")
        if self._rechazo and not codigo and time.monotonic() - self._rechazo[0] < ESPERA_RECHAZO:
            raise ErrorFuente(self._rechazo[1], self._rechazo[2])
        ruta = self._ruta("SYNO.API.Auth")
        maxima = int((self._rutas.get("SYNO.API.Auth") or {}).get("maxVersion") or 3)
        r = self._llamar(ruta, api="SYNO.API.Auth", version=min(maxima, 6), method="login", account=self.usuario,
                         passwd=self.contrasena, session="DownloadStation", format="sid",
                         otp_code=codigo, enable_device_token="yes" if codigo else None,
                         device_name="Organizador de medios" if codigo or self.dispositivo else None,
                         device_id=None if codigo else self.dispositivo)
        if not r.get("success"):
            numero = (r.get("error") or {}).get("code")
            texto = "Download Station: " + _ACCESO.get(numero, f"no se pudo entrar (error {numero}).")
            self._rechazo = (time.monotonic(), texto, numero) if numero in _ACCESO else None
            raise ErrorFuente(texto, numero)
        self._rechazo = None
        datos = r.get("data") or {}
        self._sid = datos.get("sid") or ""
        self.dispositivo = datos.get("did") or datos.get("device_id") or self.dispositivo

    def _tarea(self, metodo: str, **params) -> dict:
        with self._turno:
            for intento in (1, 2):
                if not self._sid:
                    self.entrar()
                r = self._llamar(self._ruta("SYNO.DownloadStation.Task"), api="SYNO.DownloadStation.Task", version=1,
                                 method=metodo, _sid=self._sid, **params)
                if r.get("success"):
                    return r
                numero = (r.get("error") or {}).get("code")
                if numero in _SESION_CADUCADA and intento == 1:
                    self._sid = ""
                    continue
                raise ErrorFuente(f"Download Station respondió con un error ({numero}).", numero)
        return {}

    def torrents(self, fresco: bool = False) -> list[Torrent]:
        with self._turno:
            # «Fresco» vale si es de hace unos segundos: así varias partes de la app que preguntan a la vez comparten una sola consulta.
            if self._lista[0] and time.monotonic() - self._lista[0] < (self.FRESCO if fresco else self.DURACION_LISTA):
                return self._lista[1]
            r = self._tarea("list", additional="detail,transfer,file,tracker")
            lista = [Torrent(t) for t in (r.get("data") or {}).get("tasks") or [] if t.get("type") == "bt"]
            self._lista = (time.monotonic(), lista)
            return lista

    def estados(self) -> dict[str, str]:
        """Solo el estado de cada uno: pesa muy poco y se puede mirar cada minuto."""
        return {str(t.get("id")): str(t.get("status") or "").lower() for t in (self._tarea("list").get("data") or {}).get("tasks") or [] if t.get("type") == "bt"}

    def _ajuste(self, api: str, version: int, metodo: str, **params) -> dict:
        """Una consulta a los ajustes de Download Station. Vacío si esta versión o esta cuenta no lo permiten."""
        with self._turno:
            self.torrents()                       # deja la sesión renovada
            ruta = (self._rutas.get(api) or {}).get("path")
            r = self._llamar(ruta, api=api, version=version, method=metodo, _sid=self._sid, **params) if ruta else {}
            return (r.get("data") or {"hecho": True}) if r.get("success") else {}

    def salud_nas(self) -> dict:
        """Discos y volúmenes del Synology: temperatura, estado y SMART. Hace falta una cuenta administradora."""
        d = self._ajuste("SYNO.Storage.CGI.Storage", 1, "load_info")
        if not d or d == {"hecho": True}:
            return {"error": "DSM no da el estado de los discos con esta cuenta: hace falta que sea administradora."}
        bien = lambda e: str(e or "").lower() in ("normal", "healthy", "")  # noqa: E731
        discos = [{"nombre": x.get("longName") or x.get("name") or x.get("id") or "", "modelo": " ".join(filter(None, [x.get("vendor", "").strip(), x.get("model", "").strip()])),
                   "temp": x.get("temp") if isinstance(x.get("temp"), (int, float)) and x.get("temp") > 0 else None,
                   "estado": str(x.get("status") or ""), "smart": str(x.get("smart_status") or ""), "bien": bien(x.get("status")) and bien(x.get("smart_status")),
                   "tamano": int(x.get("size_total") or 0), "horas": x.get("power_on_hours") if isinstance(x.get("power_on_hours"), int) else None}
                  for x in d.get("disks") or [] if isinstance(x, dict)]
        volumenes = [{"nombre": x.get("display_name") or x.get("vol_path") or x.get("id") or "", "estado": str(x.get("status") or ""), "bien": bien(x.get("status")),
                      "raid": str(x.get("device_type") or "").upper()} for x in d.get("volumes") or [] if isinstance(x, dict)]
        sistema = self._ajuste("SYNO.Core.System", 1, "info")
        temp = sistema.get("sys_temp") if isinstance(sistema.get("sys_temp"), (int, float)) else None
        return {"discos": discos, "volumenes": volumenes, "temp_sistema": temp, "modelo": sistema.get("model") or "",
                "encendido": sistema.get("up_time") or ""}

    def ajustes_bt(self) -> dict:
        return self._ajuste("SYNO.DownloadStation2.Settings.BT", 1, "get")

    def limitar_subida(self, kb: int) -> bool:
        """Velocidad de subida de todos los torrents juntos, en KB/s. 0 = sin límite."""
        return bool(self._ajuste("SYNO.DownloadStation.Info", 1, "setserverconfig", bt_max_upload=kb))

    def reanudar(self, ids: list[str]) -> None:
        if ids:
            self._tarea("resume", id=",".join(ids))
            self._lista = (0, [])

    def pausar(self, ids: list[str]) -> None:
        if ids:
            self._tarea("pause", id=",".join(ids))
            self._lista = (0, [])

    def anadir(self, torrent: bytes, destino: str) -> None:
        """Añade un .torrent. DSM 7 solo lo acepta por DownloadStation2; los anteriores, por la API clásica."""
        with self._turno:
            self.torrents(fresco=True)   # deja la sesión renovada: esta petición no se repite nunca
            nueva = (self._rutas.get("SYNO.DownloadStation2.Task") or {}).get("path")
            if nueva:
                ruta, parte = nueva, "torrent"
                campos = {"api": "SYNO.DownloadStation2.Task", "version": 2, "method": "create", "type": '"file"',
                          "file": '["torrent"]', "destination": json.dumps(destino, ensure_ascii=False),
                          "create_list": "false", "size": len(torrent)}
            else:
                ruta, parte = self._ruta("SYNO.DownloadStation.Task"), "file"
                campos = {"api": "SYNO.DownloadStation.Task", "version": 1, "method": "create",
                          "destination": destino}
            marca = uuid.uuid4().hex
            cuerpo = b"".join(f'--{marca}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                              for k, v in campos.items())
            cuerpo += (f'--{marca}\r\nContent-Disposition: form-data; name="{parte}"; filename="volver.torrent"\r\n'
                       "Content-Type: application/x-bittorrent\r\n\r\n").encode() + torrent + f"\r\n--{marca}--\r\n".encode()
            r = self._descargar(f"{self.url}/webapi/{ruta}", 
                                # al subir archivos, DSM no lee la sesión del formulario
                                {"Content-Type": f"multipart/form-data; boundary={marca}", "Cookie": f"id={self._sid}"}, cuerpo)
            self._lista = (0, [])
            if not isinstance(r, dict) or not r.get("success"):
                numero = ((r.get("error") if isinstance(r, dict) else None) or {}).get("code")
                raise ErrorFuente(f"Download Station no ha aceptado el .torrent (error {numero}).", numero)

    def fuente(self, id_: str) -> bytes:
        """El .torrent original de una tarea, tal como lo guarda Download Station."""
        with self._turno:
            self.torrents()
            ruta = (self._rutas.get("SYNO.DownloadStation2.Task.Source") or {}).get("path")
            if not ruta:
                raise ErrorFuente("Esta versión de Download Station no permite recuperar el .torrent.")
            datos = urllib.parse.urlencode({"api": "SYNO.DownloadStation2.Task.Source", "version": 2, "method": "download",
                                            "id": json.dumps(id_), "_sid": self._sid}).encode()
            return self._bajar(f"{self.url}/webapi/{ruta}", {"Content-Type": "application/x-www-form-urlencoded"}, datos)

    def compartidas(self) -> list[str]:
        """Rutas reales de las carpetas compartidas del NAS, para avisar de las que el contenedor no ve."""
        with self._turno:
            self.torrents()
            ruta = (self._rutas.get("SYNO.FileStation.List") or {}).get("path")
            if not ruta:
                return []
            r = self._llamar(ruta, api="SYNO.FileStation.List", version=2, method="list_share", additional='["real_path"]',
                             _sid=self._sid)
            return [s["additional"]["real_path"] for s in (r.get("data") or {}).get("shares") or []
                    if (s.get("additional") or {}).get("real_path")]

    def _bajar(self, url: str, cabeceras: dict, datos: bytes) -> bytes:
        return pedir(self.servicio, url, cabeceras=cabeceras, datos=datos, contexto=self._contexto)

    def quitar(self, id_: str) -> None:
        """Quita la tarea de la lista. Download Station conserva los archivos ya terminados."""
        r = self._tarea("delete", id=id_, force_complete="false")
        self._lista = (0, [])
        if any(x.get("error") for x in r.get("data") or [] if isinstance(x, dict)):
            raise ErrorFuente("Download Station no ha podido quitar la tarea.")

    def _buscar_camino(self) -> None:
        """Si no se llega al NAS por su IP, prueba por la red interna de Docker, con el mismo puerto.

        Solo se pregunta qué API hay: la contraseña no se envía hasta tener respuesta de un Synology."""
        escrita = self.url
        try:
            self._ruta("SYNO.API.Auth")
            return
        except ErrorFuente as e:
            partes = urllib.parse.urlsplit(escrita)
            try:
                local = ipaddress.ip_address(partes.hostname or "").is_private
                puerto = partes.port or (443 if partes.scheme == "https" else 80)
            except ValueError:
                local, puerto = False, 0
            if not local or self._rutas:
                raise
            for ip in puertas_de_enlace():
                self.url, self._rutas = f"{partes.scheme}://{ip}:{puerto}", {}
                try:
                    self._ruta("SYNO.API.Auth")
                    log.info("Download Station responde por %s", self.url)
                    return
                except ErrorFuente:
                    continue
            self.url, self._rutas = escrita, {}
            raise ErrorFuente(f"{e} Comprueba la dirección y el puerto de DSM. Si son correctos, el cortafuegos del NAS "
                              "está cortando el paso al contenedor.") from None

    def probar(self, codigo: str = "") -> str:
        self._sid, self._rutas, self._rechazo = "", {}, None
        if self.configurado:
            self._buscar_camino()
        self.entrar(codigo)
        lista = self.torrents(fresco=True)
        comparten = sum(t.estado == "seeding" for t in lista)
        fallan = sum(t.estado == "error" for t in lista)
        if not lista:
            return "Conectado, pero esa cuenta no ve ningún torrent. Usa la misma con la que los añades."
        return f"Conectado: {len(lista)} torrents, {comparten} compartiendo" + (f" y {fallan} con error." if fallan else ".")


class Indice:
    """Busca qué torrents dependen de un archivo, por nombre y tamaño exactos."""

    def __init__(self, torrents: list[Torrent]):
        self._por_archivo: dict[tuple[str, int], list[tuple[Torrent, int]]] = {}
        for t in torrents:
            for nombre, tamano, bajado in t.archivos:
                self._por_archivo.setdefault((os.path.basename(nombre), tamano), []).append((t, bajado))

    def de(self, ruta: str, tamano: int) -> list[Torrent]:
        return [t for t, _ in self._por_archivo.get((os.path.basename(ruta), tamano), [])]

    def descargando(self, ruta: str, tamano: int) -> bool:
        """Un archivo puede tener ya su tamaño final y estar a medias."""
        return any(t.estado in TRABAJANDO or (not t.completo and bajado < tamano)
                   for t, bajado in self._por_archivo.get((os.path.basename(ruta), tamano), []))
