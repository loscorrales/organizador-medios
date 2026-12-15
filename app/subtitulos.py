"""Descarga subtítulos de OpenSubtitles.com a partir del hash del vídeo."""
from __future__ import annotations

import logging
import os
import re
import struct
from urllib.parse import urlsplit

from .red import ClienteJSON, ErrorFuente, pedir

log = logging.getLogger("subtitulos")
MAX_SUBTITULO = 5 * 1024 * 1024
BLOQUE = 65536


def hash_video(ruta: str) -> str | None:
    """Hash de OpenSubtitles: tamaño + primeros y últimos 64 KB."""
    tamano = os.path.getsize(ruta)
    if tamano < BLOQUE * 2:
        return None
    total = tamano
    with open(ruta, "rb") as f:
        for posicion in (0, tamano - BLOQUE):
            f.seek(posicion)
            total += sum(struct.unpack(f"<{BLOQUE // 8}Q", f.read(BLOQUE)))
    return f"{total & 0xFFFFFFFFFFFFFFFF:016x}"


def idiomas(texto: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"[a-z]{2}(?:-[a-z]{2})?", (texto or "").lower())))


class OpenSubtitles(ClienteJSON):
    servicio = "OpenSubtitles"
    pausa = 0.3
    ANFITRION = "api.opensubtitles.com"

    def __init__(self, clave: str, usuario: str = "", contrasena: str = "", descargar=None, bajar=None):
        super().__init__(descargar)
        self.clave, self.usuario, self.contrasena = (clave or "").strip(), (usuario or "").strip(), contrasena or ""
        self._token, self._anfitrion = "", self.ANFITRION
        self._bajar = bajar or (lambda url: pedir("OpenSubtitles", url))

    @property
    def configurado(self) -> bool:
        return bool(self.clave)

    def _get(self, ruta: str, params: dict | None = None, datos: dict | None = None):
        if not self.clave:
            raise ErrorFuente("Falta la clave de OpenSubtitles (Ajustes).")
        cabeceras = {"Api-Key": self.clave}
        if self._token:
            cabeceras["Authorization"] = f"Bearer {self._token}"
        try:
            return self.pedir_json(f"https://{self._anfitrion}/api/v1{ruta}", params, cabeceras, datos, cache=False) or {}
        except ErrorFuente as e:
            if e.codigo == 406:
                raise ErrorFuente("Has agotado las descargas de subtítulos de hoy en OpenSubtitles.", 406) from None
            raise

    def _entrar(self) -> None:
        if self._token or not (self.usuario and self.contrasena):
            return
        r = self._get("/login", datos={"username": self.usuario, "password": self.contrasena})
        self._token = r.get("token") or ""
        anfitrion = str(r.get("base_url") or "")
        if re.fullmatch(r"[\w.-]+\.opensubtitles\.com", anfitrion):
            self._anfitrion = anfitrion

    def probar(self) -> str:
        self._token, self._anfitrion = "", self.ANFITRION
        self._get("/subtitles", {"languages": "es", "query": "matrix"})
        self._entrar()
        return "OpenSubtitles responde correctamente" + (" y la sesión es válida." if self._token else ".")

    def buscar(self, idioma: str, hash_: str | None, datos: dict, solo_exactos: bool) -> dict | None:
        """El mejor subtítulo de ese idioma. `datos`: titulo, anio, tmdb_id, temporada, episodio."""
        consultas = [{"moviehash": hash_}] if hash_ else []
        if not solo_exactos:
            c = {"type": "episode" if datos.get("episodio") is not None else "movie"}
            if datos.get("episodio") is not None:
                c.update(season_number=datos.get("temporada"), episode_number=datos["episodio"])
            if datos.get("tmdb_id"):
                c["parent_tmdb_id" if datos.get("episodio") is not None else "tmdb_id"] = datos["tmdb_id"]
            else:
                c.update(query=(datos.get("titulo") or "").lower(), year=datos.get("anio"))
            consultas.append(c)
        for consulta in consultas:
            por_hash = "moviehash" in consulta
            candidatos = []
            for r in self._get("/subtitles", {**consulta, "languages": idioma}).get("data") or []:
                a = r.get("attributes") or {}
                if a.get("ai_translated") or a.get("machine_translated") or not a.get("files"):
                    continue
                if por_hash and not a.get("moviehash_match"):
                    continue
                candidatos.append(a)
            if candidatos:
                a = max(candidatos, key=lambda a: (not a.get("foreign_parts_only"), not a.get("hearing_impaired"),
                                                   a.get("download_count") or 0))
                return {"archivo": a["files"][0].get("file_id"), "exacto": por_hash, "version": a.get("release")}
        return None

    def descargar(self, archivo: int) -> bytes:
        self._entrar()
        enlace = self._get("/download", datos={"file_id": int(archivo)}).get("link") or ""
        partes = urlsplit(enlace)
        if partes.scheme != "https" or not (partes.hostname or "").endswith(".opensubtitles.com"):
            raise ErrorFuente("OpenSubtitles no dio un enlace de descarga válido.")
        contenido = self._bajar(enlace)
        if not contenido or len(contenido) > MAX_SUBTITULO:
            raise ErrorFuente("El subtítulo descargado no es válido.")
        return contenido


def ya_presentes(video: str, incluidos: list[str] | None = None) -> set[str]:
    """Idiomas que el vídeo ya tiene, dentro o en archivos al lado."""
    presentes = {i.lower()[:2] for i in incluidos or []}
    carpeta, archivo = os.path.split(video)
    raiz = os.path.splitext(archivo)[0]
    largos = {"spa": "es", "esp": "es", "cas": "es", "eng": "en", "cat": "ca", "fre": "fr", "por": "pt"}
    for nombre in os.listdir(carpeta):
        if nombre.startswith(raiz + ".") and nombre.lower().endswith((".srt", ".ass", ".ssa", ".sub", ".vtt")):
            for trozo in nombre[len(raiz) + 1:].lower().split(".")[:-1]:
                presentes.add(largos.get(trozo, trozo[:2]))
    return presentes


def completar(video: str, datos: dict, servicio: OpenSubtitles, quiero: list[str], solo_exactos: bool = True,
              incluidos: list[str] | None = None) -> tuple[list[str], list[str]]:
    """Baja los idiomas que faltan junto al vídeo. Devuelve (archivos creados, avisos)."""
    creados, avisos = [], []
    faltan = [i for i in quiero if i[:2] not in ya_presentes(video, incluidos)]
    if not faltan:
        return creados, avisos
    hash_ = hash_video(video)
    for idioma in faltan:
        destino = f"{os.path.splitext(video)[0]}.{idioma}.srt"
        try:
            encontrado = servicio.buscar(idioma, hash_, datos, solo_exactos)
            if not encontrado:
                avisos.append(f"Sin subtítulos en «{idioma}».")
                continue
            contenido = servicio.descargar(encontrado["archivo"])
            with open(destino, "xb") as f:
                f.write(contenido)
            creados.append(destino)
        except ErrorFuente as e:
            avisos.append(str(e))
            if e.codigo in (401, 403, 406, 429):
                break
        except OSError as e:
            avisos.append(f"No se pudo guardar el subtítulo: {e.strerror}")
    return creados, avisos
