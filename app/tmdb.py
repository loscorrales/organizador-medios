"""Cliente mínimo de The Movie Database (TMDB) con resultados en castellano."""
from __future__ import annotations

import json
import logging
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, asdict
from difflib import SequenceMatcher

from .analizador import Analisis

log = logging.getLogger("tmdb")
API = "https://api.themoviedb.org/3"
IMAGENES = "https://image.tmdb.org/t/p/w154"


class ErrorTMDB(Exception):
    pass


@dataclass
class Coincidencia:
    tmdb_id: int
    tipo: str
    titulo: str
    anio: int | None
    confianza: int
    poster: str | None = None
    titulo_original: str | None = None

    def a_dict(self) -> dict:
        return asdict(self)


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c)).lower()
    texto = texto.replace("&", " y ")
    texto = "".join(c if c.isalnum() else " " for c in texto)
    palabras = [p for p in texto.split() if p not in {"the", "el", "la", "los", "las", "a", "an"}]
    return " ".join(palabras)


def parecido(a: str, b: str) -> float:
    na, nb = normalizar(a), normalizar(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    return SequenceMatcher(None, na, nb).ratio()


def _anio(fecha: str | None) -> int | None:
    try:
        return int((fecha or "")[:4])
    except ValueError:
        return None


class TMDB:
    def __init__(self, clave: str, idioma: str = "es-ES", descargar=None):
        self.clave = (clave or "").strip()
        self.idioma = idioma
        self._descargar = descargar or self._http
        self._cache: dict[str, tuple[float, object]] = {}
        self._lock = threading.Lock()

    @property
    def configurado(self) -> bool:
        return bool(self.clave)

    def _http(self, url: str, cabeceras: dict) -> dict:
        peticion = urllib.request.Request(url, headers=cabeceras)
        try:
            with urllib.request.urlopen(peticion, timeout=15) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise ErrorTMDB("La clave de TMDB no es válida. Revísala en Ajustes.") from e
            if e.code == 404:
                return {}
            raise ErrorTMDB(f"TMDB respondió con un error ({e.code}).") from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ErrorTMDB("No se pudo conectar con TMDB. ¿Hay conexión a internet?") from e

    def _get(self, ruta: str, **params) -> dict:
        if not self.configurado:
            raise ErrorTMDB("Falta la clave de TMDB (Ajustes).")
        params = {k: v for k, v in params.items() if v not in (None, "")}
        params["language"] = self.idioma
        cabeceras = {"Accept": "application/json"}
        # Admite tanto la «clave de API» corta como el «token de lectura» largo.
        if self.clave.startswith("eyJ"):
            cabeceras["Authorization"] = f"Bearer {self.clave}"
        else:
            params["api_key"] = self.clave
        url = f"{API}{ruta}?{urllib.parse.urlencode(params)}"
        clave_cache = url
        with self._lock:
            guardado = self._cache.get(clave_cache)
            if guardado and time.time() - guardado[0] < 6 * 3600:
                return guardado[1]
        datos = self._descargar(url, cabeceras)
        with self._lock:
            if len(self._cache) > 2000:
                self._cache.clear()
            self._cache[clave_cache] = (time.time(), datos)
        return datos

    def probar(self) -> None:
        self._get("/configuration")

    def buscar(self, tipo: str, consulta: str, anio: int | None = None) -> list[dict]:
        if not consulta.strip():
            return []
        if tipo == "serie":
            datos = self._get("/search/tv", query=consulta, first_air_date_year=anio)
            campo_titulo, campo_original, campo_fecha = "name", "original_name", "first_air_date"
        else:
            datos = self._get("/search/movie", query=consulta, year=anio)
            campo_titulo, campo_original, campo_fecha = "title", "original_title", "release_date"
        resultados = []
        for r in (datos.get("results") or [])[:15]:
            resultados.append({
                "tmdb_id": r.get("id"),
                "tipo": tipo,
                "titulo": r.get(campo_titulo) or r.get(campo_original) or "",
                "titulo_original": r.get(campo_original),
                "anio": _anio(r.get(campo_fecha)),
                "popularidad": r.get("popularity") or 0,
                "poster": IMAGENES + r["poster_path"] if r.get("poster_path") else None,
            })
        return resultados

    def detalle(self, tipo: str, tmdb_id: int) -> dict:
        if tipo == "serie":
            r = self._get(f"/tv/{tmdb_id}")
            titulo, original, fecha = r.get("name"), r.get("original_name"), r.get("first_air_date")
        else:
            r = self._get(f"/movie/{tmdb_id}")
            titulo, original, fecha = r.get("title"), r.get("original_title"), r.get("release_date")
        if not r:
            raise ErrorTMDB("No se encontró ese título en TMDB.")
        return {"tmdb_id": tmdb_id, "tipo": tipo, "titulo": titulo or original or "",
                "titulo_original": original, "anio": _anio(fecha),
                "poster": IMAGENES + r["poster_path"] if r.get("poster_path") else None}

    def titulo_episodio(self, tmdb_id: int, temporada: int, episodio: int) -> str | None:
        try:
            datos = self._get(f"/tv/{tmdb_id}/season/{temporada}")
        except ErrorTMDB as e:
            log.warning("No se pudo leer la temporada %s: %s", temporada, e)
            return None
        for ep in datos.get("episodes") or []:
            if ep.get("episode_number") == episodio:
                nombre = (ep.get("name") or "").strip()
                # TMDB pone «Episodio 3» cuando no hay traducción: no aporta nada.
                if nombre and not nombre.lower().startswith(("episodio ", "episode ")):
                    return nombre
        return None

    def identificar(self, info: Analisis) -> Coincidencia | None:
        resultados = self.buscar(info.tipo, info.titulo, info.anio)
        if not resultados and info.anio:
            resultados = self.buscar(info.tipo, info.titulo)
        if not resultados:
            return None
        mejor, mejor_nota = None, -1.0
        for r in resultados:
            nota = max(parecido(info.titulo, r["titulo"]), parecido(info.titulo, r["titulo_original"] or ""))
            if info.anio and r["anio"]:
                diferencia = abs(info.anio - r["anio"])
                nota += 0.15 if diferencia == 0 else 0.05 if diferencia == 1 else -0.25
            nota += min(r["popularidad"], 100) / 2000  # desempata a favor de lo conocido
            if nota > mejor_nota:
                mejor, mejor_nota = r, nota
        confianza = max(0, min(100, round(mejor_nota * 100)))
        return Coincidencia(mejor["tmdb_id"], info.tipo, mejor["titulo"], mejor["anio"], confianza,
                            mejor["poster"], mejor["titulo_original"])
