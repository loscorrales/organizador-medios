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

    def _get(self, ruta: str, **params):
        if not self.configurado:
            raise ErrorFuente("Falta la dirección o la clave de API del tracker (Ajustes).")
        if not self.url.startswith("https://"):
            raise ErrorFuente("La dirección del tracker debe empezar por https://, o tu clave viajaría sin cifrar.")
        return self.pedir_json(self.url + ruta, params, {"Authorization": f"Bearer {self.token}"})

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
                "castellano": bool(_ESPANOL.search(nombre) or re.search(r"language\s*:\s*spanish", str(a.get("media_info") or ""), re.I))}

    def buscar(self, **filtros) -> list[dict]:
        """Filtros de UNIT3D: tmdbId, name, file_name…"""
        r = self._get("/api/torrents/filter", perPage=100, **filtros)
        return [self._leer(t) for t in (r.get("data") if isinstance(r, dict) else None) or [] if isinstance(t, dict)]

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
