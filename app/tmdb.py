"""The Movie Database (TMDB): la fuente principal, con resultados en castellano."""
from __future__ import annotations

import logging

from .comparar import anio_de
from .fuentes import Fuente
from .red import ErrorFuente as ErrorTMDB  # nombre histórico

log = logging.getLogger("tmdb")
API = "https://api.themoviedb.org/3"
IMAGENES = "https://image.tmdb.org/t/p/w154"
ANIMACION = 16


class TMDB(Fuente):
    nombre = "tmdb"
    servicio = "TMDB"
    tipos = ("pelicula", "serie")

    def __init__(self, clave: str, idioma: str = "es-ES", descargar=None):
        super().__init__(idioma, descargar)
        self.clave = (clave or "").strip()

    @property
    def configurado(self) -> bool:
        return bool(self.clave)

    def _get(self, ruta: str, **params) -> dict:
        if not self.configurado:
            raise ErrorTMDB("Falta la clave de TMDB (Ajustes).")
        cabeceras = {}
        params["language"] = self.idioma
        # Admite tanto la «clave de API» corta como el «token de lectura» largo.
        if self.clave.startswith("eyJ"):
            cabeceras["Authorization"] = f"Bearer {self.clave}"
        else:
            params["api_key"] = self.clave
        try:
            return self.pedir_json(API + ruta, params, cabeceras) or {}
        except ErrorTMDB as e:
            if e.codigo == 404:
                return {}
            raise

    def probar(self) -> str:
        self._get("/configuration")
        return "TMDB responde correctamente."

    @staticmethod
    def _poster(r: dict) -> str | None:
        return IMAGENES + r["poster_path"] if r.get("poster_path") else None

    def buscar(self, tipo: str, consulta: str, anio: int | None = None) -> list[dict]:
        if not consulta.strip():
            return []
        if tipo == "serie":
            datos = self._get("/search/tv", query=consulta, first_air_date_year=anio)
            campo_titulo, campo_original, campo_fecha = "name", "original_name", "first_air_date"
        else:
            datos = self._get("/search/movie", query=consulta, year=anio)
            campo_titulo, campo_original, campo_fecha = "title", "original_title", "release_date"
        return [{
            "id": r.get("id"), "fuente": self.nombre, "tipo": tipo,
            "titulo": r.get(campo_titulo) or r.get(campo_original) or "",
            "titulo_original": r.get(campo_original),
            "anio": anio_de(r.get(campo_fecha)),
            "popularidad": r.get("popularity") or 0,
            "poster": self._poster(r),
            "anime": tipo == "serie" and r.get("original_language") == "ja" and ANIMACION in (r.get("genre_ids") or []),
        } for r in (datos.get("results") or [])[:15]]

    def detalle(self, tipo: str, id_) -> dict:
        r = self._get(f"/{'tv' if tipo == 'serie' else 'movie'}/{int(id_)}")
        if not r:
            raise ErrorTMDB("No se encontró ese título en TMDB.")
        if tipo == "serie":
            titulo, original, fecha = r.get("name"), r.get("original_name"), r.get("first_air_date")
            imdb = (self._get(f"/tv/{int(id_)}/external_ids") or {}).get("imdb_id")
        else:
            titulo, original, fecha = r.get("title"), r.get("original_title"), r.get("release_date")
            imdb = r.get("imdb_id")
        generos = [g.get("name") for g in r.get("genres") or [] if g.get("name")]
        return {"id": id_, "fuente": self.nombre, "tipo": tipo, "titulo": titulo or original or "",
                "titulo_original": original, "anio": anio_de(fecha), "poster": self._poster(r),
                "imdb_id": imdb, "sinopsis": r.get("overview"), "nota": r.get("vote_average") or None,
                "minutos": r.get("runtime") or None, "genero": generos[0] if generos else None,
                "coleccion": (r.get("belongs_to_collection") or {}).get("name"),
                "saga": (r.get("belongs_to_collection") or {}).get("id"),
                "anime": tipo == "serie" and r.get("original_language") == "ja"
                and any(g.get("id") == ANIMACION for g in r.get("genres") or [])}

    def coleccion(self, id_: int) -> dict:
        """{nombre, partes: [{id, titulo, anio, fecha}]} de una saga, por orden de estreno."""
        r = self._get(f"/collection/{int(id_)}")
        partes = [{"id": p.get("id"), "titulo": p.get("title") or p.get("original_title") or "", "anio": anio_de(p.get("release_date")),
                   "fecha": p.get("release_date") or ""} for p in r.get("parts") or []]
        return {"nombre": r.get("name") or "", "partes": sorted(partes, key=lambda p: p["fecha"] or "9999")}

    def temporadas(self, id_) -> list[dict]:
        """[{temporada, episodios, fecha}], sin los especiales."""
        return [{"temporada": t["season_number"], "episodios": t.get("episode_count") or 0, "fecha": t.get("air_date") or ""}
                for t in self._get(f"/tv/{int(id_)}").get("seasons") or [] if t.get("season_number")]

    def _temporada(self, id_, temporada: int) -> list[dict]:
        return [{
            "temporada": temporada, "episodio": ep.get("episode_number"), "fecha": ep.get("air_date"),
            "titulo": ep.get("name"), "absoluto": None,
        } for ep in self._get(f"/tv/{int(id_)}/season/{int(temporada)}").get("episodes") or []]

    def episodio(self, id_, temporada=None, episodio=None, absoluto=None, fecha=None) -> dict | None:
        if absoluto is None and fecha is None:
            return next((e for e in self._temporada(id_, temporada or 0) if e["episodio"] == episodio), None)
        temporadas = sorted((t for t in self._get(f"/tv/{int(id_)}").get("seasons") or []
                             if t.get("season_number")), key=lambda t: t["season_number"])
        if fecha:
            for t in reversed([t for t in temporadas if (t.get("air_date") or "9999") <= fecha]):
                hallado = next((e for e in self._temporada(id_, t["season_number"]) if e["fecha"] == fecha), None)
                if hallado:
                    return hallado
            return None
        # TMDB no da el número absoluto: se cuenta temporada a temporada.
        anteriores = 0
        for t in temporadas:
            cuantos = t.get("episode_count") or 0
            if absoluto <= anteriores + cuantos:
                lista = self._temporada(id_, t["season_number"])
                posicion = absoluto - anteriores - 1
                return {**lista[posicion], "absoluto": absoluto} if posicion < len(lista) else None
            anteriores += cuantos
        return None
