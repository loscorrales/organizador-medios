"""Plex: conexión con la cuenta y actualización solo de lo que ha cambiado."""
from __future__ import annotations

import logging
import os
import re
import urllib.parse
import uuid

from . import __version__
from .red import ClienteJSON, ErrorFuente, pedir

log = logging.getLogger("plex")
NUBE = "https://plex.tv/api/v2"
PRODUCTO = "Organizador de medios"


def limpiar_token(texto: str) -> str:
    """Admite el token suelto o la dirección entera copiada de «Ver XML»."""
    texto = (texto or "").strip().strip("\"'")
    m = re.search(r"X-Plex-Token(?:=|:\s*)([\w.-]+)", texto)
    return m.group(1) if m else texto


def limpiar_url(texto: str) -> str:
    """«192.168.1.50», «…:32400/web/index.html#!/»… acaban en «http://192.168.1.50:32400»."""
    texto = (texto or "").strip()
    if not texto:
        return ""
    p = urllib.parse.urlsplit(texto if "://" in texto else "http://" + texto)
    try:
        puerto = p.port
    except ValueError:
        puerto = None
    if not p.hostname or p.scheme not in ("http", "https"):
        return ""
    anfitrion = f"[{p.hostname}]" if ":" in p.hostname else p.hostname
    return f"{p.scheme}://{anfitrion}:{puerto or 32400}"


class Plex(ClienteJSON):
    servicio = "Plex"

    def __init__(self, url: str = "", token: str = "", cliente: str = "", descargar=None):
        super().__init__(descargar)
        self.url, self.token = limpiar_url(url), limpiar_token(token)
        self.cliente = cliente or "organizador-medios"

    @property
    def configurado(self) -> bool:
        return bool(self.url and self.token)

    def _cabeceras(self, token: str = "") -> dict:
        c = {"X-Plex-Product": PRODUCTO, "X-Plex-Version": __version__, "X-Plex-Client-Identifier": self.cliente,
             "X-Plex-Device-Name": PRODUCTO, "X-Plex-Platform": "Docker"}
        if token:
            c["X-Plex-Token"] = token
        return c

    # ---- iniciar sesión sin copiar tokens --------------------------------
    def empezar_conexion(self) -> dict:
        r = self.pedir_json(NUBE + "/pins", cabeceras=self._cabeceras(), datos={"strong": True}, cache=False)
        if not r.get("id") or not r.get("code"):
            raise ErrorFuente("Plex no ha devuelto un código para conectar.")
        parametros = urllib.parse.urlencode({"clientID": self.cliente, "code": r["code"],
                                             "context[device][product]": PRODUCTO})
        return {"pin": int(r["id"]), "codigo": r["code"], "url": "https://app.plex.tv/auth#?" + parametros}

    def terminar_conexion(self, pin: int, codigo: str) -> dict | None:
        """None mientras no se haya autorizado; luego, dirección y token del servidor."""
        try:
            r = self.pedir_json(f"{NUBE}/pins/{int(pin)}", {"code": codigo}, self._cabeceras(), cache=False)
        except ErrorFuente as e:
            if e.codigo == 404:
                raise ErrorFuente("El código de Plex ha caducado. Vuelve a pulsar «Conectar con Plex».") from None
            raise
        cuenta = r.get("authToken")
        if not cuenta:
            return None
        recursos = self.pedir_json(NUBE + "/resources", {"includeHttps": 1}, self._cabeceras(cuenta), cache=False)
        servidores = sorted((s for s in recursos if "server" in str(s.get("provides") or "").split(",")),
                            key=lambda s: not s.get("owned"))
        if not servidores:
            raise ErrorFuente("Esa cuenta de Plex no tiene ningún servidor.")
        for s in servidores:
            token = s.get("accessToken") or cuenta
            conexiones = sorted((c for c in s.get("connections") or [] if not c.get("relay")), key=lambda c: not c.get("local"))
            direcciones = [self.url] if self.url else []
            for c in conexiones:
                direcciones += [f"http://{c.get('address')}:{c.get('port')}"] if c.get("local") else []
                direcciones += [c.get("uri") or ""]
            for url in dict.fromkeys(filter(None, direcciones)):
                prueba = Plex(url, token, self.cliente, self._descargar_ajeno())
                try:
                    prueba.bibliotecas()
                    return {"url": prueba.url, "token": token, "servidor": s.get("name") or "Plex"}
                except ErrorFuente:
                    continue
        raise ErrorFuente("Plex ha aceptado la cuenta, pero no se llega al servidor desde aquí. "
                          "Escribe su dirección (http://IP-del-NAS:32400) y vuelve a conectar.")

    def _descargar_ajeno(self):
        return None if self._descargar == self._http else self._descargar

    # ---- servidor --------------------------------------------------------
    def _servidor(self, ruta: str, params: dict | None = None):
        if not self.configurado:
            raise ErrorFuente("Plex no está conectado. Pulsa «Conectar con Plex» en Ajustes.")
        try:
            return self.pedir_json(self.url + ruta, params, self._cabeceras(self.token), cache=False)
        except ErrorFuente as e:
            if e.codigo in (401, 403, 498):
                raise ErrorFuente("Plex no acepta el token (algunos caducan). Pulsa «Conectar con Plex» en Ajustes.",
                                  e.codigo) from None
            raise

    def bibliotecas(self) -> list[dict]:
        r = self._servidor("/library/sections")
        return [{"id": str(d.get("key")), "nombre": d.get("title") or "", "tipo": d.get("type"),
                 "carpetas": [c.get("path") for c in d.get("Location") or [] if c.get("path")]}
                for d in ((r or {}).get("MediaContainer") or {}).get("Directory") or []]

    def _refrescar(self, biblioteca: str, carpeta: str | None) -> None:
        # Responde sin contenido, así que no se espera JSON.
        self._pedir_sin_cuerpo(f"{self.url}/library/sections/{biblioteca}/refresh", {"path": carpeta} if carpeta else {})

    def _pedir_sin_cuerpo(self, url: str, params: dict) -> None:
        if params:
            url += "?" + urllib.parse.urlencode(params)
        if self._descargar != self._http:
            self._descargar(url, self._cabeceras(self.token))
            return
        pedir("Plex", url, cabeceras=self._cabeceras(self.token))

    def actualizar(self, archivos: list[tuple[str, str]]) -> int:
        """`archivos`: (ruta, tipo). Revisa solo sus carpetas. Devuelve cuántas peticiones hizo."""
        bibliotecas = self.bibliotecas()
        pendientes: dict[tuple[str, str | None], None] = {}
        for ruta, tipo in archivos:
            clase = {"pelicula": "movie", "serie": "show", "musica": "artist"}.get(tipo, "movie")
            posibles = [b for b in bibliotecas if b["tipo"] == clase]
            halladas = [(b["id"], c) for b in posibles for c in [carpeta_en_plex(os.path.dirname(ruta), b["carpetas"])] if c]
            for p in halladas or [(b["id"], None) for b in posibles]:
                pendientes[p] = None
        enteras = {b for b, c in pendientes if c is None}
        pendientes = {p: None for p in pendientes if p[1] is None or p[0] not in enteras}
        for biblioteca, carpeta in pendientes:
            self._refrescar(biblioteca, carpeta)
        return len(pendientes)

    def buscar_archivo(self, nombre: str, tipo: str) -> dict | None:
        """¿Está ya en la biblioteca? Mira solo lo último añadido."""
        clase, hoja = {"serie": ("show", 4), "musica": ("artist", 10)}.get(tipo, ("movie", 1))
        for b in self.bibliotecas():
            if b["tipo"] != clase:
                continue
            r = self._servidor(f"/library/sections/{b['id']}/all",
                               {"type": hoja, "sort": "addedAt:desc", "X-Plex-Container-Start": 0, "X-Plex-Container-Size": 100})
            for m in ((r or {}).get("MediaContainer") or {}).get("Metadata") or []:
                archivos = [p.get("file") or "" for x in m.get("Media") or [] for p in x.get("Part") or []]
                if nombre in (os.path.basename(a) for a in archivos):
                    return self._ficha(m, tipo)
        return None

    def _paginas(self, ruta: str, params: dict, maximo: int = 60):
        """Recorre un listado largo de 500 en 500."""
        for i in range(maximo):
            c = (self._servidor(ruta, {**params, "X-Plex-Container-Start": i * 500, "X-Plex-Container-Size": 500}) or {}).get("MediaContainer") or {}
            lista = c.get("Metadata") or []
            yield from lista
            if len(lista) < 500:
                return

    def viendo(self) -> int:
        """Cuántas reproducciones hay ahora mismo."""
        r = ((self._servidor("/status/sessions") or {}).get("MediaContainer") or {}).get("Metadata") or []
        return sum((x.get("Player") or {}).get("state") != "paused" for x in r)

    def sin_ver(self, antes_de: float) -> list[dict]:
        """Películas añadidas antes de esa fecha que no ha visto nadie de la casa: [{titulo, anio, desde, archivos}]."""
        vistas = {str(h.get("ratingKey")) for h in self._paginas("/status/sessions/history/all", {"sort": "viewedAt:desc"})}
        salida = []
        for b in self.bibliotecas():
            if b["tipo"] != "movie":
                continue
            for m in self._paginas(f"/library/sections/{b['id']}/all", {"type": 1}):
                if m.get("viewCount") or m.get("viewOffset") or str(m.get("ratingKey")) in vistas or not 0 < int(m.get("addedAt") or 0) < antes_de:
                    continue
                archivos = [(os.path.basename(p.get("file") or ""), int(p.get("size") or 0)) for x in m.get("Media") or [] for p in x.get("Part") or []]
                salida.append({"titulo": m.get("title") or "", "anio": m.get("year"), "desde": int(m["addedAt"]), "archivos": archivos})
        return salida

    @staticmethod
    def _ficha(m: dict, tipo: str) -> dict:
        detalle = {"sinopsis": m.get("summary"), "nota": m.get("audienceRating") or m.get("rating")}
        if tipo == "pelicula":
            detalle.update(titulo=m.get("title"), anio=m.get("year"),
                           genero=next((g.get("tag") for g in m.get("Genre") or []), None))
        caratula = m.get("grandparentThumb") if tipo == "serie" else m.get("parentThumb") if tipo == "musica" else m.get("thumb")
        return {"detalle": detalle, "caratula": caratula or m.get("thumb")}

    def caratula(self, ruta: str) -> bytes | None:
        """La imagen en sí: Telegram no puede entrar en la red de casa a buscarla."""
        if not ruta.startswith("/"):
            return None
        try:
            imagen = pedir("Plex", f"{self.url}/photo/:/transcode?" + urllib.parse.urlencode(
                {"width": 600, "height": 900, "minSize": 1, "upscale": 0, "url": ruta}), cabeceras=self._cabeceras(self.token))
            return imagen if imagen[:3] == b"\xff\xd8\xff" or imagen[:4] == b"\x89PNG" else None
        except ErrorFuente as e:
            log.info("Sin carátula de Plex: %s", e)
            return None

    def probar(self) -> str:
        lista = self.bibliotecas()
        if not lista:
            return "Plex responde, pero no tiene bibliotecas."
        return f"Plex responde. Bibliotecas: {', '.join(b['nombre'] for b in lista)}."


def carpeta_en_plex(carpeta: str, ubicaciones: list[str]) -> str | None:
    """La misma carpeta, tal como la ve Plex (puede tener los discos montados en otra ruta)."""
    for u in ubicaciones:
        u = u.rstrip("/")
        if carpeta == u or carpeta.startswith(u + "/"):
            return carpeta
    partes = carpeta.split("/")
    for i in range(len(partes) - 1, 0, -1):
        for u in ubicaciones:
            if partes[i] and os.path.basename(u.rstrip("/")).lower() == partes[i].lower():
                return "/".join([u.rstrip("/"), *partes[i + 1:]])
    return None


def nuevo_cliente() -> str:
    return "organizador-" + uuid.uuid4().hex
