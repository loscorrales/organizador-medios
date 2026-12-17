"""Consulta un tracker privado con UNIT3D para encontrar el .torrent de lo que ya tienes.

Solo lee: busca y descarga archivos .torrent. Las peticiones salen del NAS, a
menos de una cada dos segundos. El enlace de descarga lleva tu clave, así que
nunca se guarda ni se enseña.
"""
from __future__ import annotations

import logging
import re
import urllib.parse

from .red import ClienteJSON, ErrorFuente, pedir

log = logging.getLogger("tracker")
CALIDADES = ("480p", "576p", "720p", "1080p", "2160p")
_ESPANOL = re.compile(r"(?<![a-z])(es|esp|spa|cast|castellano|español|spanish)(?![a-z])", re.I)
_SERIE = re.compile(r"serie|\btv\b|anime", re.I)


def interpretar(texto: str) -> tuple[str, dict, str]:
    """«The Bear S03E02 1080p» → («The Bear», {temporada y episodio}, «1080p»)."""
    t, filtros, resolucion = texto, {}, ""
    m = re.search(r"\bS(\d{1,2})(?:\s*E(\d{1,3}))?\b|\btemporada\s+(\d{1,2})\b", t, re.I)
    if m:
        filtros["seasonNumber"] = int(m[1] or m[3])
        if m[2]:
            filtros["episodeNumber"] = int(m[2])
        t = t[:m.start()] + t[m.end():]
    m = re.search(r"\b(2160p|4k|uhd|1080p|720p|576p|480p)\b", t, re.I)
    if m:
        resolucion = {"4k": "2160p", "uhd": "2160p"}.get(m[1].lower(), m[1].lower())
        t = t[:m.start()] + t[m.end():]
    return " ".join(t.split()), filtros, resolucion


class Tracker(ClienteJSON):
    servicio = "El tracker"
    pausa = 2.2                       # UNIT3D admite unas 30 por minuto
    duracion_cache = 3600

    def __init__(self, url: str, token: str, descargar=None):
        super().__init__(descargar)
        url = (url or "").strip().rstrip("/")
        self.url = url if not url or "://" in url else "https://" + url
        self.token = (token or "").strip()

    @property
    def configurado(self) -> bool:
        return bool(self.url and self.token)

    def _get(self, ruta: str, fresco: bool = False, **params):
        if not self.configurado:
            raise ErrorFuente("Falta la dirección o la clave de API del tracker (Ajustes).")
        if not self.url.startswith("https://"):
            raise ErrorFuente("La dirección del tracker debe empezar por https://, o tu clave viajaría sin cifrar.")
        return self.pedir_json(self.url + ruta, params, {"Authorization": f"Bearer {self.token}"}, cache=not fresco)

    def probar(self) -> str:
        r = self._get("/api/torrents/filter", perPage=1)
        if not isinstance(r, dict) or not isinstance(r.get("data"), list):
            raise ErrorFuente("El tracker responde, pero no como los de tipo UNIT3D.")
        return "El tracker responde correctamente."

    @staticmethod
    def _leer(t: dict) -> dict:
        a = t.get("attributes") or {}
        archivos = [(str(f.get("name") or ""), int(f.get("size") or 0)) for f in a.get("files") or [] if isinstance(f, dict)]
        nombre, resolucion = str(a.get("name") or ""), str(a.get("resolution") or "")
        return {"id": str(t.get("id") or ""), "nombre": nombre, "tamano": int(a.get("size") or 0), "archivos": archivos, "freeleech": str(a.get("freeleech") or "").startswith("100"),
                "tmdb": int(a.get("tmdb_id") or 0), "resolucion": next((c for c in reversed(CALIDADES) if c in resolucion or c in nombre), ""),
                "tipo": str(a.get("type") or ""), "semillas": int(a.get("seeders") or 0), "url": str(a.get("details_link") or ""),
                "categoria": str(a.get("category") or ""), "fecha": str(a.get("created_at") or "")[:10],
                "serie": bool(_SERIE.search(str(a.get("category") or "")) or re.search(r"\bS\d{2}(E\d|\b)", nombre)),
                "poster": Tracker._caratula(a),
                "castellano": bool(_ESPANOL.search(nombre) or re.search(r"language\s*:\s*spanish", str(a.get("media_info") or ""), re.I))}

    def buscar(self, fresco: bool = False, **filtros) -> list[dict]:
        """Filtros de UNIT3D: tmdbId, name, file_name…"""
        r = self._get("/api/torrents/filter", fresco=fresco, perPage=100, **filtros)
        return [self._leer(t) for t in (r.get("data") if isinstance(r, dict) else None) or [] if isinstance(t, dict)]

    @staticmethod
    def _caratula(a: dict) -> str:
        url = str((a.get("meta") if isinstance(a.get("meta"), dict) else {}).get("poster") or "")
        return re.sub(r"/t/p/w\d+/", "/t/p/w500/", url) if url.startswith("https://") else ""

    def uno(self, id_: str) -> dict:
        r = self._get(f"/api/torrents/{id_}", fresco=True)
        datos = r.get("data") if isinstance(r, dict) and isinstance(r.get("data"), dict) else r
        if not isinstance(datos, dict) or not isinstance(datos.get("attributes"), dict):
            raise ErrorFuente("Ese torrent no está en el tracker.")
        return {**self._leer(datos), "id": id_}

    def encontrar(self, texto: str) -> list[dict]:
        """«Dune 2160p», «The Bear S03E02», un enlace del tracker o uno de IMDb o TMDB. Primero lo mejor en castellano."""
        texto = " ".join(texto.split())
        enlace = urllib.parse.urlsplit(texto) if texto.startswith(("http://", "https://")) else None
        propio, resolucion = enlace and enlace.hostname == urllib.parse.urlsplit(self.url).hostname, ""
        if propio and (m := re.search(r"/torrents/similar/(\d+)\.(\d+)", enlace.path)):
            lista = self.buscar(**{"tmdbId": int(m[2]), "categories[]": m[1]})
        elif propio and (m := re.search(r"/torrents?/(?:download/)?(\d{1,12})", enlace.path)):
            return [self.uno(m[1])]
        elif m := re.search(r"themoviedb\.org/(movie|tv)/(\d{1,9})", texto):
            lista = [t for t in self.buscar(tmdbId=int(m[2])) if t["serie"] == (m[1] == "tv")]
        elif m := re.search(r"\btt(\d{6,9})\b", texto):
            lista = self.buscar(imdbId=int(m[1]))
        elif enlace:
            raise ErrorFuente("Ese enlace no es de tu tracker, de IMDb ni de TMDB.")
        else:
            nombre, filtros, resolucion = interpretar(texto)
            if len(nombre) < 2:
                raise ErrorFuente("Escribe el título.")
            lista = self.buscar(name=nombre, **filtros)
        lista = [t for t in lista if not resolucion or t["resolucion"] == resolucion]
        return sorted(lista, key=lambda t: (t["castellano"], bool(t["semillas"]), CALIDADES.index(t["resolucion"]) if t["resolucion"] else -1, t["semillas"]), reverse=True)

    @staticmethod
    def con_tamano(lista: list[dict], tamano: int) -> dict | None:
        """El que contiene un archivo de esos bytes exactos. Entre varios, el que tenga menos cosas de más y más semillas."""
        iguales = [t for t in lista if any(n == tamano for _, n in t["archivos"]) or t["tamano"] == tamano]
        return min(iguales, key=lambda t: (t["tamano"] - tamano, -t["semillas"]), default=None)

    def bajar(self, id_: str) -> bytes:
        """El .torrent. Solo desde el propio tracker."""
        if not re.fullmatch(r"\d{1,12}", id_):
            raise ErrorFuente("Ese torrent no es válido.")
        r = self._get(f"/api/torrents/{id_}")
        datos = r.get("data") if isinstance(r, dict) and isinstance(r.get("data"), dict) else r
        enlace = str(((datos if isinstance(datos, dict) else {}).get("attributes") or {}).get("download_link") or "")
        if urllib.parse.urlsplit(enlace)[:2] != urllib.parse.urlsplit(self.url)[:2]:
            raise ErrorFuente("El tracker no ha dado un enlace de descarga válido.")
        return self._archivo(enlace)

    def _archivo(self, enlace: str) -> bytes:
        return pedir(self.servicio, enlace, pausa=self.pausa)
