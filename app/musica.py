"""Identifica canciones: huella de audio (AcoustID), MusicBrainz y etiquetas."""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import urllib.parse
from dataclasses import asdict, dataclass

from .comparar import anio_de, normalizar, parecido
from .red import ClienteJSON, ErrorFuente

log = logging.getLogger("musica")


@dataclass
class Cancion:
    artista: str = ""
    artista_album: str = ""
    album: str = ""
    titulo: str = ""
    pista: int | None = None
    disco: int | None = None         # solo si el álbum tiene varios
    anio: int | None = None
    genero: str | None = None
    confianza: int = 0
    fuente: str = ""

    def a_dict(self) -> dict:
        return asdict(self)


def desde_nombre(ruta: str, etiquetas: dict | None = None) -> Cancion:
    """Etiquetas del archivo y, si faltan, lo que diga el nombre y la carpeta."""
    e = etiquetas or {}
    base = re.sub(r"[_]+", " ", os.path.splitext(os.path.basename(ruta))[0]).strip()
    pista = None
    m = re.match(r"(?:(\d)-)?(\d{1,2})[ .\-)]+(?=\D)(.+)", base)
    if m:
        pista, base = int(m.group(2)), m.group(3).strip()
    artista, separador, titulo = base.partition(" - ")
    if not separador:
        artista, titulo = "", base
    c = Cancion(e.get("artista") or artista.strip(), e.get("artista_album") or "", e.get("album") or "",
                e.get("titulo") or titulo.strip(), e.get("pista") or pista,
                e.get("disco") if (e.get("discos") or 1) > 1 else None, e.get("anio"), e.get("genero"),
                fuente="etiquetas")
    c.artista_album = c.artista_album or c.artista
    if e.get("artista") and e.get("titulo") and e.get("album"):
        c.confianza = 90
    elif c.artista and c.titulo:
        c.confianza = 50
    return c


class AcoustID(ClienteJSON):
    servicio = "AcoustID"
    pausa = 0.4
    API = "https://api.acoustid.org/v2/lookup"

    def __init__(self, clave: str, usuario: str = "", descargar=None, huella=None):
        super().__init__(descargar)
        self.clave, self.usuario = (clave or "").strip(), (usuario or "").strip()
        self._huella = huella or self._fpcalc
        self._vistos: dict[tuple, tuple[str, int] | None] = {}

    @property
    def configurado(self) -> bool:
        return bool(self.clave)

    @staticmethod
    def _fpcalc(ruta: str) -> tuple[int, str]:
        if not shutil.which("fpcalc"):
            raise ErrorFuente("Falta el programa fpcalc para leer la huella de audio.")
        try:
            r = subprocess.run(["fpcalc", "-json", os.path.abspath(ruta)], capture_output=True, timeout=120, check=False)
            datos = json.loads(r.stdout.decode() or "{}")
            return round(datos["duration"]), datos["fingerprint"]
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
            raise ErrorFuente("No se pudo leer la huella de audio del archivo.") from None

    def _consultar(self, duracion: int, huella: str) -> list[dict]:
        cabeceras = {"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded",
                     "Acoustid-App-Key": self.clave}
        if self.usuario:
            cabeceras["Acoustid-User-Key"] = self.usuario
        datos = urllib.parse.urlencode({"client": self.clave, "duration": duracion, "fingerprint": huella,
                                        "meta": "recordings", "format": "json"}).encode()
        try:
            r = self._descargar(self.API, cabeceras, datos) or {}
        except ErrorFuente as e:
            if e.codigo != 400:
                raise
            try:
                r = json.loads(e.cuerpo)
            except ValueError:
                r = {}
        if r.get("status") != "ok":
            error = r.get("error") or {}
            if error.get("code") == 21:
                raise ErrorFuente("AcoustID exige también la clave de usuario desde 2027. Añádela en Ajustes.", 21)
            raise ErrorFuente(f"AcoustID: {error.get('message') or 'petición rechazada'}", error.get("code"))
        return r.get("results") or []

    def buscar(self, ruta: str) -> tuple[str, int] | None:
        """Devuelve (identificador de MusicBrainz, confianza)."""
        st = os.stat(ruta)
        archivo = (ruta, st.st_size, st.st_mtime)
        if archivo not in self._vistos:
            self._vistos[archivo] = self._buscar(ruta)
        return self._vistos[archivo]

    def _buscar(self, ruta: str) -> tuple[str, int] | None:
        for r in sorted(self._consultar(*self._huella(ruta)), key=lambda r: -(r.get("score") or 0)):
            for grabacion in r.get("recordings") or []:
                if grabacion.get("id") and grabacion.get("title"):
                    return grabacion["id"], round((r.get("score") or 0) * 100)
        return None

    def probar(self) -> str:
        if not self.clave:
            raise ErrorFuente("Falta la clave de AcoustID.")
        # Con una huella inventada basta para saber si acepta la clave.
        try:
            self._consultar(10, "AQAAAA")
        except ErrorFuente as e:
            if e.codigo != 3:        # 3 = huella no válida: la clave sí vale
                raise
        return "AcoustID responde correctamente."


class MusicBrainz(ClienteJSON):
    servicio = "MusicBrainz"
    pausa = 1.1                      # piden como mucho una petición por segundo
    API = "https://musicbrainz.org/ws/2"

    def probar(self) -> str:
        self.pedir_json(self.API + "/recording", {"query": 'recording:"Entre dos aguas"', "fmt": "json", "limit": 1})
        return "MusicBrainz responde correctamente (no necesita clave)."

    @staticmethod
    def _artistas(creditos) -> str:
        return "".join((c.get("name") or "") + (c.get("joinphrase") or "") for c in creditos or [] if isinstance(c, dict))

    def por_id(self, id_: str, pista: Cancion, confianza: int) -> Cancion | None:
        if not re.fullmatch(r"[0-9a-f-]{36}", id_ or ""):
            return None
        r = self.pedir_json(f"{self.API}/recording/{id_}",
                            {"inc": "artist-credits releases release-groups media genres", "fmt": "json"})
        return self._cancion(r, pista, confianza)

    def por_texto(self, pista: Cancion) -> Cancion | None:
        if not pista.titulo or not pista.artista:
            return None
        limpio = lambda t: re.sub(r'[\\"]', " ", t)  # noqa: E731
        consulta = f'recording:"{limpio(pista.titulo)}" AND artist:"{limpio(pista.artista)}"'
        candidatos = []
        if pista.album:  # primero, en ese álbum concreto
            candidatos = self._grabaciones(f'{consulta} AND release:"{limpio(pista.album)}"')
        candidatos = candidatos or self._grabaciones(consulta)
        mejor, mejor_orden, nota = None, None, 0.0
        for g in candidatos:
            n = 0.5 * parecido(pista.titulo, g.get("title") or "") \
                + 0.5 * parecido(pista.artista, self._artistas(g.get("artist-credit")))
            # A igualdad, la grabación más antigua: suele ser la del álbum original.
            orden = (-round(n, 2), g.get("first-release-date") or "9999")
            if mejor is None or orden < mejor_orden:
                mejor, mejor_orden, nota = g, orden, n
        if not mejor:
            return None
        return self.por_id(mejor["id"], pista, min(100, round(nota * 100)))

    def _grabaciones(self, consulta: str) -> list[dict]:
        return self.pedir_json(self.API + "/recording", {"query": consulta, "fmt": "json", "limit": 25}) \
            .get("recordings") or []

    def _cancion(self, r: dict, pista: Cancion, confianza: int) -> Cancion:
        artista = self._artistas(r.get("artist-credit")) or pista.artista

        def orden(edicion: dict):
            grupo = edicion.get("release-group") or {}
            suyo = self._artistas(edicion.get("artist-credit"))
            return (-round(parecido(pista.album, edicion.get("title") or ""), 1) if pista.album else 0,
                    edicion.get("status") != "Official",
                    bool(suyo) and parecido(suyo, artista) < 0.6,  # discos de varios artistas
                    bool(grupo.get("secondary-types")),          # recopilatorios y directos, al final
                    grupo.get("primary-type") != "Album",
                    edicion.get("date") or "9999")
        generos = sorted(r.get("genres") or [], key=lambda g: -(g.get("count") or 0))
        c = Cancion(artista, artista, pista.album, r.get("title") or pista.titulo, pista.pista, pista.disco, pista.anio,
                    generos[0]["name"].capitalize() if generos else pista.genero, confianza, "musicbrainz")
        ediciones = sorted(r.get("releases") or [], key=orden)
        if ediciones:
            e = ediciones[0]
            c.album = e.get("title") or c.album
            c.artista_album = self._artistas(e.get("artist-credit")) or pista.artista_album or artista
            c.anio = anio_de((e.get("release-group") or {}).get("first-release-date") or e.get("date")) or c.anio
            medios = e.get("media") or []
            for m in medios:
                for t in m.get("tracks") or m.get("track") or []:
                    c.pista = t.get("position") or c.pista
                    disco = m.get("position") or 1
                    c.disco = disco if disco > 1 or (e.get("medium-count") or len(medios)) > 1 else pista.disco
        return c


def _contrastar(c: Cancion, pista: Cancion, por_sonido: bool) -> tuple[Cancion, str]:
    """El álbum es lo más fácil de equivocar: una canción sale en muchos discos."""
    if pista.album:
        if parecido(pista.album, c.album) >= 0.6:
            return c, ""
        if pista.confianza >= 90:
            return pista, ""          # las etiquetas completas saben más
        c.confianza = min(c.confianza, 60)
        return c, f"El archivo dice que es del álbum «{pista.album}». Compruébalo."
    if not por_sonido:
        c.confianza = min(c.confianza, 70)
        return c, "El álbum es una suposición. Compruébalo."
    return c, ""


def identificar(ruta: str, etiquetas: dict | None, acoustid: AcoustID, musicbrainz: MusicBrainz,
                fuente: str = "acoustid") -> tuple[Cancion, str]:
    """Devuelve (canción, aviso). Prueba la huella, luego el texto y, si no, las etiquetas."""
    pista, aviso = desde_nombre(ruta, etiquetas), ""
    if fuente == "etiquetas":
        return pista, aviso
    try:
        if fuente == "acoustid" and acoustid.configurado:
            hallado = acoustid.buscar(ruta)
            if hallado:
                c = musicbrainz.por_id(hallado[0], pista, hallado[1])
                if c:
                    c.fuente = "acoustid"
                    return _contrastar(c, pista, True)
    except ErrorFuente as e:
        aviso = str(e)
        log.warning("%s", e)
    try:
        c = musicbrainz.por_texto(pista)
        if c and c.confianza >= min(pista.confianza, 75):
            return _contrastar(c, pista, False)
    except ErrorFuente as e:
        aviso = str(e)
    return pista, aviso
