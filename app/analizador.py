"""Lee el nombre de un archivo de vídeo y deduce qué es.

Entiende los formatos habituales de los trackers, tanto internacionales
(«Serie.S01E02.1080p…», «Pelicula.2024.2160p…») como españoles
(«Serie - Temporada 2 [HDTV 720p][Cap.205]»).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict

EXT_VIDEO = {".mkv", ".mp4", ".avi", ".m4v", ".mov", ".wmv", ".ts", ".m2ts",
             ".mpg", ".mpeg", ".webm"}
EXT_SUBTITULOS = {".srt", ".ass", ".ssa", ".sub", ".idx", ".vtt"}
EXT_INCOMPLETOS = {".part", ".!qb", ".!ut", ".crdownload", ".tmp", ".partial"}

_ETIQUETAS = (
    r"2160p|1080p|1080i|720p|576p|480p|4k|uhd|bluray|blu-ray|bdrip|brrip|bdremux|"
    r"remux|web-?dl|web-?rip|webrip|web|hdtv|hdtv-?rip|dvdrip|dvd|hdrip|microhd|"
    r"x264|x265|h\.?264|h\.?265|hevc|avc|hdr10\+?|hdr|dv|dolby|atmos|truehd|dts|ac3|"
    r"aac|dd5|ddp5|5\.1|7\.1|castellano|espa[nñ]ol|spanish|latino|vose|vo|dual|multi|"
    r"subs?|subtitulado|proper|repack|extended|unrated|remastered|imax|3d|"
    r"montaje del director|directors? cut|version extendida|temporada|season|"
    r"completa|complete|capitulo|cap[ií]tulo|cap|episodio|nf|amzn|dsnp|hmax|atvp"
)
_RE_ETIQUETA = re.compile(r"(?<![a-z0-9])(?:" + _ETIQUETAS + r")(?![a-z0-9])", re.I)
_RE_ANIO = re.compile(r"(?<![0-9])(19[0-9]{2}|20[0-9]{2})(?![0-9]|p\b)")
_RE_SXE = re.compile(r"(?<![a-z0-9])s(\d{1,2})\s*[ ._-]?\s*e(\d{1,3})((?:\s*[-_. ]?\s*e?\d{1,3}(?![0-9p]))*)", re.I)
_RE_NXN = re.compile(r"(?<![0-9a-z])(\d{1,2})x(\d{2,3})(?![0-9])", re.I)
_RE_CAP = re.compile(r"cap(?:itulo|ítulo)?[ ._]*(\d{3,4})(?![0-9])", re.I)
_RE_TEMP_CAP = re.compile(
    r"(?:temporada|season|t)[ ._]*(\d{1,2}).{0,40}?(?:cap[ií]tulo|episodio|episode|ep|cap)[ ._]*(\d{1,3})",
    re.I)
_RE_TEMPORADA = re.compile(r"(?:temporada|season|temp|s)[ ._-]*(\d{1,2})(?![0-9])", re.I)
_RE_EP_SOLO = re.compile(r"(?<![a-z0-9])(?:e|ep|episodio|episode|cap[ií]tulo)[ ._]*(\d{1,3})(?![0-9])", re.I)
_RE_PREFIJO_WEB = re.compile(r"^\s*(?:\[[^\]]*\]|www\.[^ ]+\s*-?|\([^)]*\.(?:com|org|net|es|club)[^)]*\))\s*", re.I)
_RE_RES = [("2160p", re.compile(r"2160p|(?<![a-z0-9])(?:4k|uhd)(?![a-z0-9])", re.I)),
           ("1080p", re.compile(r"1080[pi]", re.I)),
           ("720p", re.compile(r"720p", re.I)),
           ("480p", re.compile(r"(?:480|576)p", re.I))]


@dataclass
class Analisis:
    tipo: str = "pelicula"            # "pelicula" o "serie"
    titulo: str = ""
    anio: int | None = None
    temporada: int | None = None
    episodios: list[int] = field(default_factory=list)
    resolucion: str | None = None

    @property
    def es_4k(self) -> bool:
        return self.resolucion == "2160p"

    def a_dict(self) -> dict:
        return asdict(self)


def _separadores_a_espacios(texto: str) -> str:
    # Los puntos y guiones bajos separan palabras salvo en cifras como «5.1».
    texto = re.sub(r"(?<!\d)[._](?!\d)|(?<=\d)[._](?!\d)|(?<!\d)[._](?=\d)", " ", texto)
    return re.sub(r"\s+", " ", texto)


def _limpiar_titulo(texto: str) -> str:
    texto = re.sub(r"\[[^\]]*\]|\{[^}]*\}", " ", texto)
    texto = re.sub(r"\(\s*\)", " ", texto)
    texto = _separadores_a_espacios(texto)
    texto = re.sub(r"\s+", " ", texto).strip(" -–_.,([")
    return texto.strip()


def _quitar_prefijos(texto: str) -> str:
    anterior = None
    while anterior != texto:
        anterior = texto
        texto = _RE_PREFIJO_WEB.sub("", texto, count=1)
    return texto


def _buscar_episodio(texto: str):
    """Devuelve (temporada, [episodios], posición donde empieza la marca)."""
    m = _RE_SXE.search(texto)
    if m:
        eps = [int(m.group(2))]
        for extra in re.findall(r"\d{1,3}", m.group(3) or ""):
            n = int(extra)
            if n > eps[-1] and n - eps[-1] <= 10:
                eps.append(n)
        return int(m.group(1)), eps, m.start()
    m = _RE_CAP.search(texto)
    if m:
        d = m.group(1)
        temp, ep = (d[0], d[1:]) if len(d) == 3 else (d[:2], d[2:])
        inicio = m.start()
        # «Serie - Temporada 2 [Cap.205]»: el título termina en «Temporada».
        t = re.search(r"(?:temporada|season)", texto[:inicio], re.I)
        return int(temp), [int(ep)], t.start() if t else inicio
    m = _RE_TEMP_CAP.search(texto)
    if m:
        return int(m.group(1)), [int(m.group(2))], m.start()
    m = _RE_NXN.search(texto)
    if m:
        return int(m.group(1)), [int(m.group(2))], m.start()
    return None


def _fin_etiquetas(texto: str, desde: int = 1) -> int:
    """Posición de la primera etiqueta técnica o corchete."""
    fin = len(texto)
    m = _RE_ETIQUETA.search(texto, desde)
    if m:
        fin = m.start()
    corchete = texto.find("[", desde)
    if 0 <= corchete < fin:
        fin = corchete
    return fin


def _titulo_y_anio(texto: str) -> tuple[int, int | None]:
    """Devuelve (fin del título, año). Si hay varios años antes de las
    etiquetas se toma el último: «Blade Runner 2049 (2017)», «1917 2019»."""
    fin = _fin_etiquetas(texto)
    anios = [m for m in _RE_ANIO.finditer(texto[:fin]) if m.start() >= 1]
    if anios:
        m = anios[-1]
        return m.start(), int(m.group(1))
    m = _RE_ANIO.search(texto, max(fin, 1))
    return fin, int(m.group(1)) if m else None


def _resolucion(texto: str) -> str | None:
    for nombre, patron in _RE_RES:
        if patron.search(texto):
            return nombre
    return None


def analizar(nombre_archivo: str, carpeta: str | None = None) -> Analisis:
    """Analiza el nombre del archivo; la carpeta que lo contiene ayuda
    cuando el archivo tiene un nombre pobre («S01E02.mkv», «pelicula.mkv»)."""
    base = nombre_archivo
    punto = base.rfind(".")
    if punto > 0 and base[punto:].lower() in EXT_VIDEO | EXT_SUBTITULOS:
        base = base[:punto]
    base = _quitar_prefijos(base)
    texto = _separadores_a_espacios(base)
    carpeta_txt = _separadores_a_espacios(_quitar_prefijos(carpeta)) if carpeta else ""

    res = _resolucion(base) or (_resolucion(carpeta) if carpeta else None)
    episodio = _buscar_episodio(texto)
    if episodio is None:
        m = _RE_EP_SOLO.search(texto)
        t = _RE_TEMPORADA.search(carpeta_txt) if carpeta_txt else None
        if m and t:
            episodio = (int(t.group(1)), [int(m.group(1))], m.start())

    if episodio:
        temporada, eps, pos = episodio
        fin, anio = _titulo_y_anio(texto[:pos] + " ")
        titulo = _limpiar_titulo(texto[:min(fin, pos)])
        if not titulo and carpeta_txt:
            corte = _buscar_episodio(carpeta_txt)
            pos_c = corte[2] if corte else None
            if pos_c is None:
                t = _RE_TEMPORADA.search(carpeta_txt)
                pos_c = t.start() if t else len(carpeta_txt)
            fin, anio_c = _titulo_y_anio(carpeta_txt[:pos_c] + " ")
            titulo = _limpiar_titulo(carpeta_txt[:min(fin, pos_c)])
            anio = anio or anio_c
        return Analisis("serie", titulo, anio, temporada, eps, res)

    corte, anio = _titulo_y_anio(texto)
    titulo = _limpiar_titulo(texto[:corte])
    genericos = {"", "pelicula", "película", "movie", "video", "vídeo"}
    if carpeta_txt and (titulo.lower() in genericos or len(titulo) < 2):
        corte, anio_c = _titulo_y_anio(carpeta_txt)
        titulo = _limpiar_titulo(carpeta_txt[:corte])
        anio = anio or anio_c
    # «1917.mkv»: el número es el título, no el año.
    if not titulo and anio:
        titulo, anio = str(anio), None
    return Analisis("pelicula", titulo, anio, None, [], res)
