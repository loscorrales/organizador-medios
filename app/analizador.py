"""Lee el nombre de un archivo de vídeo y deduce qué es.

Entiende los formatos habituales de los trackers, tanto internacionales
(«Serie.S01E02.1080p…», «Pelicula.2024.2160p…») como españoles
(«Serie - Temporada 2 [HDTV 720p][Cap.205]»).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field, asdict

EXT_VIDEO = {".mkv", ".mp4", ".avi", ".m4v", ".mov", ".wmv", ".ts", ".m2ts",
             ".mpg", ".mpeg", ".webm"}
EXT_ISO = ".iso"
EXT_AUDIO = {".mp3", ".flac", ".m4a", ".ogg", ".opus", ".wma", ".wav", ".aiff", ".aif", ".ape", ".wv", ".m4b"}
EXT_SUBTITULOS = {".srt", ".ass", ".ssa", ".sub", ".idx", ".vtt"}
# Tráilers y extras: por su carpeta o por cómo acaba su nombre, como los reconoce Plex. Un «S01E02» manda más.
_CARPETA_EXTRA = re.compile(r"^(extras?|featurettes?|trailers?|tr[áa]ilers?|behind the scenes|deleted scenes|interviews|bonus|shorts|samples?|muestras?)$", re.I)
_NOMBRE_EXTRA = re.compile(r"[-._ \[(](trailer|tr[áa]iler|teaser|featurette|behind[ ._]?the[ ._]?scenes|making[ ._]?of|deleted[ ._]?scenes?|interview|sample)[\])]?[-._ ]?\d{0,2}$", re.I)
_EPISODIO = re.compile(r"s\d{1,2}[ ._]?e\d{1,3}|\b\d{1,2}x\d{2,3}\b", re.I)


def es_extra(ruta: str, origen: str) -> bool:
    """¿Es un tráiler, una entrevista o una muestra, y no la película?"""
    nombre, ext = os.path.splitext(os.path.basename(ruta))
    if _EPISODIO.search(nombre):
        return False
    carpeta = os.path.dirname(ruta)
    return bool(_NOMBRE_EXTRA.search(nombre)) or os.path.abspath(carpeta) != os.path.abspath(origen) and bool(_CARPETA_EXTRA.match(os.path.basename(carpeta)))


EXT_INCOMPLETOS = {".part", ".!qb", ".!ut", ".crdownload", ".tmp", ".partial"}

_ETIQUETAS = (
    r"2160p|1080p|1080i|720p|576p|480p|4k|uhd|bluray|blu-ray|bdrip|brrip|bdremux|"
    r"remux|web-?dl|web-?rip|webrip|web|hdtv|hdtv-?rip|dvdrip|dvd|hdrip|microhd|"
    r"x264|x265|h\.?264|h\.?265|hevc|avc|hdr10\+?|hdr|dv|dolby|atmos|truehd|dts|ac3|"
    r"aac|dd5|ddp5|5\.1|7\.1|castellano|espa[nñ]ol|spanish|latino|vose|vo|dual|multi|"
    r"subs?|subtitulado|proper|repack|extended|unrated|remastered|imax|3d|"
    r"montaje del director|directors? cut|version extendida|temporada|season|"
    r"completa|complete|nf|amzn|dsnp|hmax|atvp"
)
_RE_ETIQUETA = re.compile(r"(?<![a-z0-9])(?:" + _ETIQUETAS + r")(?![a-z0-9])", re.I)
_RE_ANIO = re.compile(r"(?<![0-9])(19[0-9]{2}|20[0-9]{2})(?![0-9]|p\b)")
_RE_SXE = re.compile(r"(?<![a-z0-9])s(\d{1,2})\s*[ ._-]?\s*e(\d{1,3})((?:\s*[-_. ]?\s*e?\d{1,3}(?![0-9p]))*)", re.I)
_RE_NXN = re.compile(r"(?<![0-9a-z])[ts]?(\d{1,2})x(\d{2,3})(?![0-9])", re.I)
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

_RE_FECHA = re.compile(r"(?<!\d)((?:19|20)\d\d)[ ._-](0[1-9]|1[0-2])[ ._-](0[1-9]|[12]\d|3[01])(?!\d)")
_RE_ANIME = re.compile(r"^(?P<titulo>.+?)\s+-\s+(?:ep?\.?\s*)?(?P<n>\d{1,4})(?:v\d)?(?=\s*(?:[\[(]|-\s|$))", re.I)
_RE_ANIME_TEMP = re.compile(r"\s+(?:s(\d{1,2})|season\s+(\d{1,2})|(\d{1,2})(?:st|nd|rd|th)\s+season|temporada\s+(\d{1,2}))$",
                            re.I)
_RE_GRUPO_INICIAL = re.compile(r"^\[(?![^\]]*\.(?:com|org|net|es|club)\b)([^\]]+)\]")
_FUENTES_VIDEO = [("BDRemux", r"bd-?remux|(?:blu-?ray|uhd).{0,12}remux|remux"), ("MicroHD", r"micro-?hd"),
                  ("BDRip", r"bd-?rip|br-?rip"), ("BluRay", r"blu-?ray|bdfull|bd(?:25|50)"), ("WEBRip", r"web-?rip"),
                  ("WEB-DL", r"web-?dl|web"), ("HDTV", r"hdtv(?:rip)?"), ("DVDRip", r"dvd-?rip"), ("DVD", r"dvd"),
                  ("HDRip", r"hd-?rip")]


@dataclass
class Analisis:
    tipo: str = "pelicula"            # "pelicula", "serie", "musica", "libro", "audiolibro" o "comic"
    titulo: str = ""
    anio: int | None = None
    temporada: int | None = None
    episodios: list[int] = field(default_factory=list)
    resolucion: str | None = None
    anime: bool = False
    absoluto: int | None = None       # «[Grupo] One Piece - 1085»
    fecha: str | None = None          # programas diarios: «2024-05-12»
    origen_video: str | None = None   # BluRay, WEB-DL…
    grupo: str | None = None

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


def _origen_video(texto: str) -> str | None:
    return next((n for n, p in _FUENTES_VIDEO if re.search(rf"(?<![a-z0-9])(?:{p})(?![a-z0-9])", texto, re.I)), None)


def _grupo(base: str, anime: bool) -> str | None:
    m = _RE_GRUPO_INICIAL.match(base) if anime else None
    if m:
        return m.group(1).strip()
    m = re.search(r"-([A-Za-z0-9]{2,20})$", base.strip())
    # «WEB-DL» o «Spider-Man» no son grupos: hace falta alguna etiqueta técnica antes.
    if m and not _RE_ETIQUETA.fullmatch(m.group(1)) and m.group(1).lower() not in ("dl", "rip", "ray") \
            and _RE_ETIQUETA.search(base[:m.start()]):
        return m.group(1)
    return None


def _analizar_anime(base: str, solo_anime: bool) -> Analisis | None:
    """«[Grupo] Título - 12 [1080p]»: numeración absoluta, sin temporada."""
    if not solo_anime and not _RE_GRUPO_INICIAL.match(base):
        return None
    texto = re.sub(r"\s+", " ", _quitar_prefijos(base).replace("_", " ")).strip()
    if _buscar_episodio(texto):
        return None
    m = _RE_ANIME.match(texto)
    if not m or re.fullmatch(r"(?:19|20)\d\d", m.group("n")):
        return None
    titulo, numero = m.group("titulo"), int(m.group("n"))
    t = _RE_ANIME_TEMP.search(titulo)
    if t:
        temporada = int(next(g for g in t.groups() if g))
        return Analisis("serie", _limpiar_titulo(titulo[:t.start()]), None, temporada, [numero], anime=True)
    return Analisis("serie", _limpiar_titulo(titulo), None, None, [], anime=True, absoluto=numero)


def analizar(nombre_archivo: str, carpeta: str | None = None, solo_anime: bool = False) -> Analisis:
    base = nombre_archivo
    punto = base.rfind(".")
    if punto > 0 and base[punto:].lower() in EXT_VIDEO | EXT_SUBTITULOS:
        base = base[:punto]
    info = _analizar_anime(base, solo_anime)
    if info:
        info.resolucion = _resolucion(base) or (_resolucion(carpeta) if carpeta else None)
    else:
        info = _analizar_video(nombre_archivo, carpeta)
        info.anime = solo_anime and info.tipo == "serie"
    info.origen_video = _origen_video(base) or (_origen_video(carpeta) if carpeta else None)
    info.grupo = _grupo(base, info.anime)
    return info


def _analizar_video(nombre_archivo: str, carpeta: str | None = None) -> Analisis:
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

    m = _RE_FECHA.search(texto)
    if m and m.start() > 1:  # «El Hormiguero 2024.05.12»
        return Analisis("serie", _limpiar_titulo(texto[:m.start()]), None, None, [], res,
                        fecha="-".join(m.groups()))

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
