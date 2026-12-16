"""Fuentes de datos para películas, series y anime.

Todas ofrecen lo mismo: buscar, detalle y episodio. Los resultados son
diccionarios con id, fuente, tipo, titulo, titulo_original, alias, anio,
popularidad y poster.
"""
from __future__ import annotations

import logging
import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from urllib.parse import urlencode

from .analizador import Analisis
from .comparar import Coincidencia, anio_de, mejor, normalizar, parecido
from .red import ClienteJSON, ErrorFuente, pedir

log = logging.getLogger("fuentes")
_RE_SIN_TITULO = re.compile(r"^(?:episodio|episode|capítulo|chapter|tba|tbd)\s*\d*$", re.I)


def titulo_util(titulo: str | None) -> str | None:
    """«Episodio 3» aparece cuando no hay traducción: no aporta nada."""
    titulo = (titulo or "").strip()
    return None if not titulo or _RE_SIN_TITULO.match(titulo) else titulo


class Fuente(ClienteJSON):
    nombre = ""
    tipos: tuple[str, ...] = ()

    def __init__(self, idioma: str = "es-ES", descargar=None):
        super().__init__(descargar)
        self.idioma = idioma or "es-ES"

    @property
    def configurado(self) -> bool:
        return True

    def buscar(self, tipo: str, consulta: str, anio: int | None = None) -> list[dict]:
        raise NotImplementedError

    def detalle(self, tipo: str, id_) -> dict:
        raise NotImplementedError

    def episodio(self, id_, temporada=None, episodio=None, absoluto=None, fecha=None) -> dict | None:
        return None

    def probar(self) -> str:
        raise NotImplementedError

    def identificar(self, info: Analisis) -> Coincidencia | None:
        resultados = self.buscar(info.tipo, info.titulo, info.anio)
        if not resultados and info.anio:
            resultados = self.buscar(info.tipo, info.titulo)
        return mejor(self.nombre, info, resultados)


def _elegir(lista: list[dict], temporada, episodio, absoluto, fecha) -> dict | None:
    """Busca un episodio en una lista completa y ordenada."""
    if fecha:
        return next((e for e in lista if e["fecha"] == fecha and e["temporada"]), None)
    if absoluto is not None:
        con_numero = next((e for e in lista if e["absoluto"] == absoluto and e["temporada"]), None)
        if con_numero:
            return con_numero
        normales = [e for e in lista if e["temporada"]]
        if any(e["absoluto"] for e in normales) or not 0 < absoluto <= len(normales):
            return None
        return {**normales[absoluto - 1], "absoluto": absoluto}
    return next((e for e in lista if e["temporada"] == temporada and e["episodio"] == episodio), None)


# ------------------------------------------------------------------ TheTVDB
class TVDB(Fuente):
    nombre = "tvdb"
    servicio = "TheTVDB"
    tipos = ("serie", "pelicula")
    API = "https://api4.thetvdb.com/v4"
    IDIOMAS = {"es": "spa", "en": "eng", "ca": "cat", "gl": "glg", "eu": "eus", "pt": "por", "fr": "fra",
               "it": "ita", "de": "deu", "ja": "jpn"}

    def __init__(self, clave: str, pin: str = "", idioma: str = "es-ES", orden: str = "official", descargar=None):
        super().__init__(idioma, descargar)
        self.clave, self.pin = (clave or "").strip(), (pin or "").strip()
        self.orden = orden if orden in ("official", "dvd", "absolute") else "official"
        self.lengua = self.IDIOMAS.get(self.idioma[:2], "eng")
        self._token = ""

    @property
    def configurado(self) -> bool:
        return bool(self.clave)

    def _entrar(self) -> None:
        datos = {"apikey": self.clave}
        if self.pin:
            datos["pin"] = self.pin
        r = self.pedir_json(self.API + "/login", datos=datos)
        self._token = ((r or {}).get("data") or {}).get("token") or ""
        if not self._token:
            raise ErrorFuente("TheTVDB no acepta la clave. Revísala en Ajustes.")

    def _get(self, ruta: str, **params) -> dict:
        if not self.configurado:
            raise ErrorFuente("Falta la clave de TheTVDB (Ajustes).")
        for intento in (1, 2):
            if not self._token:
                self._entrar()
            try:
                return self.pedir_json(self.API + ruta, params, {"Authorization": f"Bearer {self._token}"}) or {}
            except ErrorFuente as e:
                if e.codigo == 401 and intento == 1:  # el permiso dura un mes
                    self._token = ""
                    continue
                if e.codigo in (400, 404):
                    return {}
                raise
        return {}

    def probar(self) -> str:
        self._token = ""
        if not self.configurado:
            raise ErrorFuente("Falta la clave de TheTVDB.")
        self._entrar()
        return "TheTVDB responde correctamente."

    def buscar(self, tipo, consulta, anio=None):
        if not consulta.strip():
            return []
        datos = self._get("/search", query=consulta, type="series" if tipo == "serie" else "movie", year=anio, limit=15)
        resultados = []
        for r in datos.get("data") or []:
            traducciones = r.get("translations") or {}
            if not isinstance(traducciones, dict):
                traducciones = {}
            original = r.get("name") or ""
            resultados.append({
                "id": r.get("tvdb_id"), "fuente": self.nombre, "tipo": tipo,
                "titulo": traducciones.get(self.lengua) or traducciones.get("eng") or original,
                "titulo_original": original,
                "alias": [*(r.get("aliases") or []), *traducciones.values()],
                "anio": anio_de(r.get("year")), "popularidad": 0,
                "poster": r.get("thumbnail") or r.get("image_url"),
                "anime": tipo == "serie" and r.get("primary_language") == "jpn" and "Anime" in (r.get("genres") or []),
            })
        return resultados

    def detalle(self, tipo, id_):
        camino = "series" if tipo == "serie" else "movies"
        r = self._get(f"/{camino}/{int(id_)}/extended", short="true").get("data")
        if not r:
            raise ErrorFuente("No se encontró ese título en TheTVDB.")
        traducido = (self._get(f"/{camino}/{int(id_)}/translations/{self.lengua}").get("data") or {}).get("name")
        generos = [g.get("name") for g in r.get("genres") or [] if g.get("name")]
        imdb = next((x.get("id") for x in r.get("remoteIds") or [] if x.get("sourceName") == "IMDB"), None)
        return {"id": id_, "fuente": self.nombre, "tipo": tipo, "titulo": traducido or r.get("name") or "",
                "titulo_original": r.get("name"), "anio": anio_de(r.get("year") or r.get("firstAired")),
                "poster": r.get("image"), "imdb_id": imdb, "genero": generos[0] if generos else None,
                "coleccion": None, "anime": tipo == "serie" and "Anime" in generos}

    def _episodios(self, id_, orden: str, lengua: str) -> list[dict]:
        lista, pagina = [], 0
        while pagina < 40:
            r = self._get(f"/series/{int(id_)}/episodes/{orden}/{lengua}", page=pagina)
            lista += [{"id": e.get("id"), "temporada": e.get("seasonNumber"), "episodio": e.get("number"),
                       "titulo": e.get("name"), "fecha": e.get("aired"), "absoluto": e.get("absoluteNumber") or None}
                      for e in (r.get("data") or {}).get("episodes") or []]
            if not (r.get("links") or {}).get("next"):
                break
            pagina += 1
        return lista

    def episodio(self, id_, temporada=None, episodio=None, absoluto=None, fecha=None):
        hallado = _elegir(self._episodios(id_, "official", self.lengua), temporada, episodio, absoluto, fecha)
        if not hallado:
            return None
        if not titulo_util(hallado["titulo"]) and self.lengua != "eng":
            ingles = next((e for e in self._episodios(id_, "official", "eng") if e["id"] == hallado["id"]), None)
            hallado = {**hallado, "titulo": (ingles or {}).get("titulo")}
        if self.orden != "official":
            # Es el mismo episodio (mismo id), pero numerado según el DVD o en absoluto.
            otro = next((e for e in self._episodios(id_, self.orden, self.lengua) if e["id"] == hallado["id"]), None)
            if otro:
                return {**hallado, "temporada": otro["temporada"], "episodio": otro["episodio"]}
            log.warning("TheTVDB no tiene ese episodio en el orden elegido; se usa el de emisión.")
        return hallado


# ------------------------------------------------------------------- TVmaze
class TVmaze(Fuente):
    nombre = "tvmaze"
    servicio = "TVmaze"
    tipos = ("serie",)
    pausa = 0.5
    API = "https://api.tvmaze.com"

    def _get(self, ruta: str, **params):
        try:
            return self.pedir_json(self.API + ruta, params)
        except ErrorFuente as e:
            if e.codigo == 404:
                return None
            raise

    def probar(self) -> str:
        self._get("/shows/1")
        return "TVmaze responde correctamente (no necesita clave)."

    def _resultado(self, s: dict) -> dict:
        return {"id": s.get("id"), "fuente": self.nombre, "tipo": "serie", "titulo": s.get("name") or "",
                "titulo_original": s.get("name"), "anio": anio_de(s.get("premiered")),
                "popularidad": s.get("weight") or 0, "poster": (s.get("image") or {}).get("medium"),
                "anime": s.get("language") == "Japanese" and s.get("type") == "Animation",
                "imdb_id": (s.get("externals") or {}).get("imdb"), "nota": (s.get("rating") or {}).get("average"),
                "sinopsis": re.sub(r"<[^>]+>", "", s.get("summary") or ""),
                "genero": next(iter(s.get("genres") or []), None), "coleccion": None}

    def buscar(self, tipo, consulta, anio=None):
        if tipo != "serie" or not consulta.strip():
            return []
        return [self._resultado(r.get("show") or {}) for r in self._get("/search/shows", q=consulta) or []]

    def detalle(self, tipo, id_):
        s = self._get(f"/shows/{int(id_)}")
        if not s:
            raise ErrorFuente("No se encontró esa serie en TVmaze.")
        return self._resultado(s)

    def episodio(self, id_, temporada=None, episodio=None, absoluto=None, fecha=None):
        lista = [{"temporada": e.get("season"), "episodio": e.get("number"), "titulo": e.get("name"),
                  "fecha": e.get("airdate"), "absoluto": None}
                 for e in self._get(f"/shows/{int(id_)}/episodes") or []]
        return _elegir(lista, temporada, episodio, absoluto, fecha)


# --------------------------------------------------------------------- OMDb
class OMDb(Fuente):
    nombre = "omdb"
    servicio = "OMDb"
    tipos = ("pelicula", "serie")
    API = "https://www.omdbapi.com/"

    def __init__(self, clave: str, idioma: str = "es-ES", descargar=None):
        super().__init__(idioma, descargar)
        self.clave = (clave or "").strip()

    @property
    def configurado(self) -> bool:
        return bool(self.clave)

    def _get(self, **params) -> dict:
        if not self.configurado:
            raise ErrorFuente("Falta la clave de OMDb (Ajustes).")
        r = self.pedir_json(self.API, {**params, "apikey": self.clave}) or {}
        if r.get("Response") == "False":
            error = r.get("Error") or ""
            if "key" in error.lower() or "limit" in error.lower():
                raise ErrorFuente("OMDb no acepta la clave o se ha agotado el límite diario.")
            return {}
        return r

    def probar(self) -> str:
        self._get(i="tt0133093")
        return "OMDb responde correctamente."

    def _resultado(self, tipo: str, r: dict) -> dict:
        valor = lambda c: None if r.get(c) in (None, "N/A", "") else r[c]  # noqa: E731
        return {"id": r.get("imdbID"), "fuente": self.nombre, "tipo": tipo, "titulo": r.get("Title") or "",
                "titulo_original": r.get("Title"), "anio": anio_de(r.get("Year")), "popularidad": 0,
                "poster": valor("Poster"), "imdb_id": r.get("imdbID"), "sinopsis": valor("Plot"),
                "nota": float(valor("imdbRating") or 0) or None,
                "genero": (valor("Genre") or "").split(",")[0] or None, "coleccion": None, "anime": False}

    def buscar(self, tipo, consulta, anio=None):
        if not consulta.strip():
            return []
        clase = "series" if tipo == "serie" else "movie"
        r = self._get(s=consulta, type=clase, y=anio)
        if not r:  # la búsqueda general falla con títulos muy cortos
            exacto = self._get(t=consulta, type=clase, y=anio)
            return [self._resultado(tipo, exacto)] if exacto else []
        return [self._resultado(tipo, x) for x in r.get("Search") or []]

    def detalle(self, tipo, id_):
        if not re.fullmatch(r"tt\d+", str(id_)):
            raise ErrorFuente("Ese identificador de IMDb no es válido.")
        r = self._get(i=id_)
        if not r:
            raise ErrorFuente("No se encontró ese título en OMDb.")
        return self._resultado(tipo, r)

    def episodio(self, id_, temporada=None, episodio=None, absoluto=None, fecha=None):
        if absoluto is not None or fecha or not re.fullmatch(r"tt\d+", str(id_)):
            return None
        for e in self._get(i=id_, Season=temporada).get("Episodes") or []:
            if str(e.get("Episode")) == str(episodio):
                return {"temporada": temporada, "episodio": episodio, "titulo": e.get("Title"),
                        "fecha": e.get("Released"), "absoluto": None}
        return None


# -------------------------------------------------------------------- AniDB
class AniDB(Fuente):
    """AniDB veta a quien abusa: la lista de títulos se baja como mucho una vez
    al día y cada ficha se guarda en disco una semana."""
    nombre = "anidb"
    servicio = "AniDB"
    tipos = ("serie",)
    TITULOS = "https://anidb.net/api/anime-titles.xml.gz"
    API = "http://api.anidb.net:9001/httpapi"
    _lock = threading.Lock()
    _memoria: dict[str, tuple[float, list]] = {}

    def __init__(self, cliente: str = "", version: str = "1", idioma: str = "es-ES", carpeta: str = "/config/anidb",
                 descargar=None):
        super().__init__(idioma)
        self.cliente, self.version = (cliente or "").strip().lower(), str(version or "1").strip()
        self.carpeta = carpeta
        self._bajar = descargar or (lambda url: pedir("AniDB", url, pausa=2.5, espera=60))

    def _en_disco(self, nombre: str, dias: float, url: str) -> str:
        ruta = os.path.join(self.carpeta, nombre)
        with self._lock:
            if os.path.exists(ruta) and time.time() - os.path.getmtime(ruta) < dias * 86400:
                return ruta
            fallo = ruta + ".fallo"  # tras un error se espera, para no insistir
            if os.path.exists(fallo) and time.time() - os.path.getmtime(fallo) < 3600:
                if os.path.exists(ruta):
                    return ruta
                raise ErrorFuente("AniDB falló hace poco; se volverá a intentar dentro de una hora.")
            os.makedirs(self.carpeta, exist_ok=True)
            try:
                datos = self._bajar(url)
                raiz = ET.fromstring(datos)
                if raiz.tag == "error":
                    detalle = (raiz.text or "").strip()
                    if "client" in detalle.lower():
                        raise ErrorFuente("AniDB no reconoce el cliente o su versión. Revísalos en Ajustes.")
                    raise ErrorFuente(f"AniDB rechazó la petición: {detalle}")
            except (ErrorFuente, ET.ParseError) as e:
                open(fallo, "w").close()
                if os.path.exists(ruta):
                    log.warning("AniDB: %s Se usan los datos guardados.", e)
                    return ruta
                if isinstance(e, ErrorFuente):
                    raise
                raise ErrorFuente("AniDB envió una respuesta que no se entiende.") from None
            with open(ruta + ".tmp", "wb") as f:
                f.write(datos)
            os.replace(ruta + ".tmp", ruta)
            if os.path.exists(fallo):
                os.remove(fallo)
            return ruta

    def _titulos(self) -> list[dict]:
        ruta = self._en_disco("titulos.xml", 2, self.TITULOS)
        fecha = os.path.getmtime(ruta)
        guardado = self._memoria.get(ruta)
        if guardado and guardado[0] == fecha:
            return guardado[1]
        lista = []
        for _, nodo in ET.iterparse(ruta):
            if nodo.tag != "anime":
                continue
            titulos = self._leer_titulos(nodo.findall("title"))
            titulos["id"] = int(nodo.get("aid"))
            titulos["normales"] = {normalizar(t) for t in titulos["todos"]} - {""}
            lista.append(titulos)
            nodo.clear()
        self._memoria[ruta] = (fecha, lista)
        return lista

    def _leer_titulos(self, nodos) -> dict:
        principal, oficiales, todos = "", {}, []
        for n in nodos:
            texto, lengua = (n.text or "").strip(), n.get("{http://www.w3.org/XML/1998/namespace}lang", "")
            if not texto:
                continue
            todos.append(texto)
            if n.get("type") == "main":
                principal = texto
            elif n.get("type") == "official":
                oficiales.setdefault(lengua, texto)
        return {"titulo": oficiales.get(self.idioma[:2]) or principal or (todos or [""])[0],
                "principal": principal, "todos": todos}

    def buscar(self, tipo, consulta, anio=None):
        buscado = normalizar(consulta)
        if tipo != "serie" or not buscado:
            return []
        palabras = set(buscado.split())
        candidatos = []
        for a in self._titulos():
            nota = 0.0
            for n in a["normales"]:
                if n == buscado:
                    nota = 2.0
                    break
                comunes = len(palabras & set(n.split()))
                if comunes:
                    nota = max(nota, 2 * comunes / (len(palabras) + len(n.split())))
            if nota:
                candidatos.append((nota, a))
        candidatos.sort(key=lambda c: (-c[0], c[1]["id"]))
        finos = sorted(candidatos[:80], key=lambda c: (-max(parecido(consulta, t) for t in c[1]["todos"]), c[1]["id"]))
        return [{"id": a["id"], "fuente": self.nombre, "tipo": "serie", "titulo": a["titulo"],
                 "titulo_original": a["principal"], "alias": a["todos"], "anio": None, "popularidad": 0,
                 "poster": None, "anime": True} for _, a in finos[:15]]

    def identificar(self, info):
        # En AniDB cada temporada es un anime distinto: «… 2», «… 2nd Season».
        coincidencia = None
        if (info.temporada or 1) > 1:
            n = info.temporada
            ordinal = {2: "2nd", 3: "3rd"}.get(n, f"{n}th")
            for titulo in (f"{info.titulo} {ordinal} Season", f"{info.titulo} {n}", f"{info.titulo} Season {n}"):
                c = mejor(self.nombre, Analisis("serie", titulo), self.buscar("serie", titulo))
                if c and (not coincidencia or c.confianza > coincidencia.confianza):
                    coincidencia = c
            if not coincidencia or coincidencia.confianza < 95:
                # La primera temporada no es la que se busca: que lo revise una persona.
                coincidencia = coincidencia and Coincidencia(**{**vars(coincidencia),
                                                                "confianza": min(coincidencia.confianza, 60)})
        else:
            coincidencia = mejor(self.nombre, Analisis("serie", info.titulo), self.buscar("serie", info.titulo))
        if coincidencia and self.cliente:
            d = self.detalle("serie", coincidencia.id)
            coincidencia.anio, coincidencia.poster = d["anio"], d["poster"]
        return coincidencia

    def _ficha(self, id_) -> ET.Element:
        if not self.cliente:
            raise ErrorFuente("Falta el nombre de cliente de AniDB (Ajustes).")
        url = self.API + "?" + urlencode({"client": self.cliente, "clientver": self.version, "protover": 1,
                                          "request": "anime", "aid": int(id_)})
        return ET.parse(self._en_disco(f"{int(id_)}.xml", 7, url)).getroot()

    def detalle(self, tipo, id_):
        if not self.cliente:
            a = next((x for x in self._titulos() if x["id"] == int(id_)), None)
            if not a:
                raise ErrorFuente("No se encontró ese anime en AniDB.")
            return {"id": int(id_), "fuente": self.nombre, "tipo": "serie", "titulo": a["titulo"],
                    "titulo_original": a["principal"], "anio": None, "poster": None, "imdb_id": None,
                    "genero": None, "coleccion": None, "anime": True}
        raiz = self._ficha(id_)
        t = self._leer_titulos(raiz.findall("titles/title"))
        imagen = raiz.findtext("picture")
        return {"id": int(id_), "fuente": self.nombre, "tipo": "serie", "titulo": t["titulo"],
                "titulo_original": t["principal"], "anio": anio_de(raiz.findtext("startdate")),
                "poster": f"https://cdn.anidb.net/images/main/{imagen}" if imagen else None,
                "imdb_id": None, "genero": None, "coleccion": None, "anime": True}

    def episodio(self, id_, temporada=None, episodio=None, absoluto=None, fecha=None):
        numero = absoluto if absoluto is not None else episodio
        if not self.cliente:  # sin cliente no hay títulos de episodio, pero el número es válido
            return None if numero is None else {"temporada": 1, "episodio": numero, "titulo": None,
                                                "fecha": None, "absoluto": numero}
        for e in self._ficha(id_).findall("episodes/episode"):
            marca = e.find("epno")
            if marca is None or marca.get("type") != "1":
                continue
            if (fecha and e.findtext("airdate") == fecha) or (not fecha and marca.text == str(numero)):
                titulos = {t.get("{http://www.w3.org/XML/1998/namespace}lang"): t.text for t in e.findall("title")}
                return {"temporada": 1, "episodio": int(marca.text), "absoluto": int(marca.text),
                        "titulo": titulos.get(self.idioma[:2]) or titulos.get("en") or titulos.get("x-jat"),
                        "fecha": e.findtext("airdate")}
        return None

    def probar(self) -> str:
        if not self.cliente:
            return f"Lista de AniDB descargada: {len(self._titulos())} animes. Sin cliente no habrá títulos de episodio."
        url = self.API + "?" + urlencode({"client": self.cliente, "clientver": self.version, "protover": 1,
                                          "request": "anime", "aid": 1})
        raiz = ET.fromstring(self._bajar(url))
        if raiz.tag == "error":
            raise ErrorFuente(f"AniDB rechazó la petición: {(raiz.text or '').strip()}")
        if os.path.isdir(self.carpeta):  # los ajustes ya valen: se olvidan los fallos anteriores
            for nombre in os.listdir(self.carpeta):
                if nombre.endswith(".fallo"):
                    os.remove(os.path.join(self.carpeta, nombre))
        return "AniDB responde correctamente."
