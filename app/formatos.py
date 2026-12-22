"""Formatos de nombre al estilo de FileBot: «{ny}/{ny}{' - '+vf}».

- Lo que va fuera de las llaves se escribe tal cual; «/» separa carpetas.
- Entre llaves va una variable, que se puede unir con textos usando «+».
- Si falta un dato, desaparecen esas llaves enteras, textos incluidos.
- «a ?: b» usa b cuando falta a. Hay funciones: {s.pad(2)}, {n.upper()}…

No se ejecuta código: solo se entiende este pequeño lenguaje.
"""
from __future__ import annotations

import re
import unicodedata

from .nombres import limpiar

MAX_LARGO = 600


class ErrorFormato(Exception):
    pass


class SinDato(Exception):
    """Falta una variable: ese trozo del nombre se omite."""


# variable → (descripción, tipos en los que sirve)
P, S, M, L, A, C = "pelicula", "serie", "musica", "libro", "audiolibro", "comic"
VARIABLES = {
    "autor": ("Autor del libro o del cómic", (L, A, C)),
    "serie": ("Serie a la que pertenece", (L, A, C)),
    "numero": ("Número dentro de la serie: 4", (L, A, C)),
    "tomo": ("Tomo del cómic o manga: 3", (C,)),
    "parte": ("Número del capítulo, si el audiolibro son varios archivos", (A,)),
    "editorial": ("Editorial", (L, A, C)),
    "isbn": ("ISBN", (L,)),
    "n": ("Título de la película, serie, libro o serie de cómic (en música, artista del álbum)", (P, S, M, L, A, C)),
    "y": ("Año", (P, S, M, L, A, C)),
    "ny": ("Título y año: «Dune (2021)»", (P, S, M)),
    "original": ("Título original", (P, S)),
    "s": ("Temporada: 2", (S,)),
    "e": ("Episodio: 3", (S,)),
    "s00": ("Temporada con dos cifras: 02", (S,)),
    "e00": ("Episodio con dos cifras: 03", (S,)),
    "s00e00": ("S02E03 (o S01E01-E02)", (S,)),
    "sxe": ("2x03", (S,)),
    "t": ("Título del episodio, de la canción o del número", (S, M, C)),
    "d": ("Fecha de emisión: 2023-04-12", (S,)),
    "absoluto": ("Número absoluto del episodio (anime)", (S,)),
    "carpeta_temporada": ("«Temporada 02», o «Especiales» en la 0", (S,)),
    "vf": ("Resolución: 1080p", (P, S)),
    "vc": ("Códec de vídeo: HEVC, x265, H264…", (P, S)),
    "hdr": ("HDR10, DV, HLG…", (P, S)),
    "bits": ("Profundidad de color: 10bit", (P, S)),
    "ac": ("Códec de audio: EAC3, DTS-HD MA, FLAC…", (P, S, M)),
    "canales": ("Canales de audio: 5.1", (P, S, M)),
    "atmos": ("«Atmos» si lo lleva", (P, S)),
    "audios": ("Idiomas del audio: ES+EN", (P, S)),
    "subs": ("Idiomas de los subtítulos incluidos: ES+EN", (P, S)),
    "minutos": ("Duración en minutos", (P, S)),
    "source": ("Origen del vídeo: BluRay, WEB-DL…", (P, S)),
    "group": ("Grupo que lo publicó", (P, S)),
    "genero": ("Género principal", (P, S, M)),
    "coleccion": ("Saga: «Dune - Colección» (solo TMDB)", (P,)),
    "id": ("Identificador en la fuente usada", (P, S)),
    "tmdbid": ("Identificador de TMDB", (P, S)),
    "tvdbid": ("Identificador de TheTVDB", (P, S)),
    "imdbid": ("Identificador de IMDb: tt1160419", (P, S)),
    "artist": ("Artista de la canción", (M,)),
    "album": ("Álbum", (M,)),
    "pi": ("Número de pista", (M,)),
    "disco": ("Número de disco, si hay varios", (M, A)),
    "fn": ("Nombre original del archivo, sin extensión", (P, S, M, A, C)),
    "ext": ("Extensión: mkv", (P, S, M, A, C)),
}
# Otros nombres admitidos: los de FileBot y en castellano.
ALIAS = {
    "titulo": "n", "anio": "y", "año": "y", "temporada": "s", "episodio": "e", "titulo_episodio": "t",
    "cancion": "t", "fecha": "d", "absolute": "absoluto", "primaryTitle": "original", "channels": "canales",
    "af": "canales", "bitdepth": "bits", "resolucion": "vf", "origen": "source", "grupo": "group",
    "genre": "genero", "collection": "coleccion", "artista": "artist", "pista": "pi", "minutes": "minutos",
    "albumArtist": "n", "artista_album": "n", "title": "t", "airdate": "d", "audioLanguages": "audios",
}

PREDETERMINADOS = {
    "pelicula": "{ny}/{ny}{' - '+vf}",
    "serie": "{ny}/{carpeta_temporada}/{ny} - {s00e00}{' - '+t}",
    "anime": "{ny}/{carpeta_temporada}/{ny} - {s00e00}{' - '+t}",
    "musica": "{n}/{album}{' ('+y+')'}/{disco+'-'}{pi.pad(2)+' - '}{t}",
    "libro": "{autor}/{n}",
    "audiolibro": "{autor}/{serie+'/'}{n}/{n}{' - '+disco}{' - '+parte.pad(2)}",
    "comic": "{n}/{n}{' v'+tomo.pad(2)}{' '+numero.pad(3)}",
}
PLANTILLAS = {
    "pelicula": [
        ("Plex, con la resolución", PREDETERMINADOS["pelicula"]),
        ("Plex, solo título y año", "{ny}/{ny}"),
        ("Con todos los datos técnicos", "{ny}/{ny} - {vf} {source} {vc} {hdr} {ac} {canales}"),
        ("Plex con identificador de TMDB", "{ny} {'{tmdb-'+tmdbid+'}'}/{ny} {'{tmdb-'+tmdbid+'}'}{' - '+vf}"),
        ("Jellyfin con identificador", "{ny} {'[tmdbid-'+tmdbid+']'}/{ny} {'[tmdbid-'+tmdbid+']'}{' - '+vf}"),
        ("Agrupadas por saga", "{coleccion+'/'}{ny}/{ny}{' - '+vf}"),
        ("FileBot, sin carpetas", "{n} ({y})"),
    ],
    "serie": [
        ("Plex, con título del episodio", PREDETERMINADOS["serie"]),
        ("Plex, sin título del episodio", "{ny}/{carpeta_temporada}/{ny} - {s00e00}"),
        ("Con resolución y códec", "{ny}/{carpeta_temporada}/{ny} - {s00e00}{' - '+t} {'['+vf+']'}{'['+vc+']'}"),
        ("Plex con identificador de TheTVDB", "{ny} {'{tvdb-'+tvdbid+'}'}/{carpeta_temporada}/{ny} - {s00e00}{' - '+t}"),
        ("FileBot clásico", "{n}/Season {s}/{n} - {sxe}{' - '+t}"),
        ("Por fecha de emisión", "{ny}/{carpeta_temporada}/{ny} - {d ?: s00e00}{' - '+t}"),
    ],
    "anime": [
        ("Igual que las series", PREDETERMINADOS["anime"]),
        ("Numeración absoluta", "{n}/{n} - {absoluto.pad(3) ?: s00e00}{' - '+t}"),
        ("Absoluta y por temporadas", "{ny}/{carpeta_temporada}/{ny} - {s00e00}{' - '+absoluto.pad(3)}{' - '+t}"),
        ("Con grupo y resolución", "{n}/{'['+group+'] '}{n} - {absoluto.pad(2) ?: s00e00} {'['+vf+']'}"),
    ],
    "musica": [
        ("Artista / Álbum (año) / 01 - Canción", PREDETERMINADOS["musica"]),
        ("Artista / Álbum / 01. Artista - Canción", "{n}/{album}/{disco+'-'}{pi.pad(2)+'. '}{artist} - {t}"),
        ("Artista - Álbum en una carpeta", "{n+' - '}{album}/{disco+'-'}{pi.pad(2)+' - '}{t}"),
    ],
    "libro": [
        ("Autor / Título", PREDETERMINADOS["libro"]),
        ("Autor / Serie / 04 - Título", "{autor}/{serie+'/'}{numero.pad(2)+' - '}{n}"),
        ("Autor / Título (año), como Calibre", "{autor}/{n}{' ('+y+')'}"),
        ("Autor - Título, sin carpetas", "{autor} - {n}"),
    ],
    "audiolibro": [
        ("Autor / Serie / Título, como Audiobookshelf", PREDETERMINADOS["audiolibro"]),
        ("Autor / Título, sin la serie", "{autor}/{n}/{n}{' - '+disco}{' - '+parte.pad(2)}"),
        ("Autor / Serie / 04 - Título (año)", "{autor}/{serie+'/'}{numero.pad(2)+' - '}{n}{' ('+y+')'}/{n}{' - '+disco}{' - '+parte.pad(2)}"),
    ],
    "comic": [
        ("Serie / Serie v01 001, para Komga y Kavita", PREDETERMINADOS["comic"]),
        ("Serie (año) / Serie 001", "{n}{' ('+y+')'}/{n}{' v'+tomo.pad(2)}{' '+numero.pad(3)}"),
        ("Editorial / Serie / Serie 001 - Título", "{editorial+'/'}{n}/{n}{' v'+tomo.pad(2)}{' '+numero.pad(3)}{' - '+t}"),
    ],
}

_FICHAS = re.compile(r"""\s*(?:(?P<texto>'[^']*'|"[^"]*")|(?P<numero>\d+)|(?P<nombre>[^\W\d]\w*)"""
                     r"""|(?P<signo>\?:|[+.(),]))""")


def _sin_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)) \
        .encode("ascii", "ignore").decode()


def _ordenable(texto: str) -> str:
    m = re.match(r"(The|An?|El|La|Los|Las|Un|Una)\s+(.+)", texto, re.I)
    return f"{m.group(2)}, {m.group(1)}" if m else texto


# función → (número mínimo y máximo de argumentos, cómo se aplica)
FUNCIONES = {
    "pad": (1, 2, lambda v, n, c="0": v.rjust(min(int(n), 20), (str(c) or "0")[0])),
    "upper": (0, 0, str.upper),
    "lower": (0, 0, str.lower),
    "upperInitial": (0, 0, lambda v: re.sub(r"(^|\s)(\w)", lambda m: m.group(1) + m.group(2).upper(), v)),
    "space": (1, 1, lambda v, por: re.sub(r"\s+", lambda _: str(por), v.strip())),
    "replace": (2, 2, lambda v, a, b: v.replace(str(a), str(b)) if str(a) else v),
    "ascii": (0, 0, _sin_acentos),
    "truncate": (1, 1, lambda v, n: v[:int(n)].rstrip()),
    "take": (1, 1, lambda v, n: v[:int(n)]),
    "acronym": (0, 0, lambda v: "".join(p[0] for p in re.findall(r"\w+", v)).upper()),
    "sortName": (0, 0, _ordenable),
}


class _Expresion:
    """Analizador de lo que va entre llaves."""

    def __init__(self, texto: str):
        self.texto, self.fichas, self.i = texto, [], 0
        pos = 0
        while texto[pos:].strip():
            m = _FICHAS.match(texto, pos)
            if not m:
                raise ErrorFormato(f"No entiendo «{texto[pos:].strip()[:20]}» dentro de {{{texto}}}.")
            self.fichas.append((m.lastgroup, m.group(m.lastgroup)))
            pos = m.end()
        if not self.fichas:
            raise ErrorFormato("Hay unas llaves vacías: {}.")
        self.arbol = self._alternativa()
        if self.i < len(self.fichas):
            raise ErrorFormato(f"Sobra «{self.fichas[self.i][1]}» en {{{texto}}}. Para unir textos usa «+».")

    def _es(self, signo: str) -> bool:
        if self.i < len(self.fichas) and self.fichas[self.i] == ("signo", signo):
            self.i += 1
            return True
        return False

    def _alternativa(self):
        opciones = [self._suma()]
        while self._es("?:"):
            opciones.append(self._suma())
        return ("o", opciones) if len(opciones) > 1 else opciones[0]

    def _suma(self):
        partes = [self._termino()]
        while self._es("+"):
            partes.append(self._termino())
        return ("suma", partes) if len(partes) > 1 else partes[0]

    def _termino(self):
        if self._es("("):
            nodo = self._alternativa()
            if not self._es(")"):
                raise ErrorFormato(f"Falta cerrar un paréntesis en {{{self.texto}}}.")
        else:
            if self.i >= len(self.fichas):
                raise ErrorFormato(f"Falta algo al final de {{{self.texto}}}.")
            clase, valor = self.fichas[self.i]
            self.i += 1
            if clase == "texto":
                nodo = ("texto", valor[1:-1])
            elif clase == "numero":
                nodo = ("texto", valor)
            elif clase == "nombre":
                nombre = ALIAS.get(valor, valor)
                if nombre not in VARIABLES:
                    raise ErrorFormato(f"No existe la variable «{valor}».")
                nodo = ("variable", nombre)
            else:
                raise ErrorFormato(f"No esperaba «{valor}» en {{{self.texto}}}.")
        while self._es("."):
            clase, nombre = self.fichas[self.i] if self.i < len(self.fichas) else ("", "")
            if clase != "nombre" or nombre not in FUNCIONES:
                raise ErrorFormato(f"No existe la función «{nombre}». Puedes usar: {', '.join(FUNCIONES)}.")
            self.i += 1
            argumentos = []
            if not self._es("("):
                raise ErrorFormato(f"Faltan los paréntesis de «{nombre}()».")
            while not self._es(")"):
                if argumentos and not self._es(","):
                    raise ErrorFormato(f"Falta cerrar el paréntesis de «{nombre}(».")
                clase, valor = self.fichas[self.i] if self.i < len(self.fichas) else ("", "")
                if clase not in ("texto", "numero"):
                    raise ErrorFormato(f"«{nombre}» solo admite números o textos entre comillas.")
                self.i += 1
                argumentos.append(int(valor) if clase == "numero" else valor[1:-1])
            minimo, maximo, _ = FUNCIONES[nombre]
            if not minimo <= len(argumentos) <= maximo:
                raise ErrorFormato(f"«{nombre}» necesita {minimo} dato(s) entre paréntesis.")
            if nombre in ("pad", "truncate", "take") and not isinstance(argumentos[0], int):
                raise ErrorFormato(f"«{nombre}» necesita un número.")
            nodo = ("funcion", nodo, nombre, argumentos)
        return nodo


def _evaluar(nodo, datos) -> str:
    clase = nodo[0]
    if clase == "texto":
        return nodo[1]
    if clase == "variable":
        valor = datos.get(nodo[1])
        valor = valor() if callable(valor) else valor
        if valor in (None, "", []):
            raise SinDato(nodo[1])
        # Una «/» dentro de un título no debe crear carpetas.
        return limpiar(str(valor).replace("/", "-"))
    if clase == "suma":
        return "".join(_evaluar(n, datos) for n in nodo[1])
    if clase == "funcion":
        return str(FUNCIONES[nodo[2]][2](_evaluar(nodo[1], datos), *nodo[3]))
    for opcion in nodo[1]:
        try:
            return _evaluar(opcion, datos)
        except SinDato:
            continue
    raise SinDato("")


def _variables(nodo) -> set[str]:
    if nodo[0] == "variable":
        return {nodo[1]}
    if nodo[0] in ("suma", "o"):
        return set().union(*(_variables(n) for n in nodo[1]))
    return _variables(nodo[1]) if nodo[0] == "funcion" else set()


class Formato:
    def __init__(self, texto: str):
        self.texto = (texto or "").strip()
        if not self.texto:
            raise ErrorFormato("El formato está vacío.")
        if len(self.texto) > MAX_LARGO:
            raise ErrorFormato("El formato es demasiado largo.")
        self.trozos: list = []
        literal, i = "", 0
        while i < len(self.texto):
            c = self.texto[i]
            if c == "}":
                raise ErrorFormato("Hay una llave } de más.")
            if c != "{":
                literal += c
                i += 1
                continue
            fin, comilla = i + 1, ""
            while fin < len(self.texto) and (comilla or self.texto[fin] != "}"):
                if comilla:
                    comilla = "" if self.texto[fin] == comilla else comilla
                elif self.texto[fin] in "'\"":
                    comilla = self.texto[fin]
                fin += 1
            if fin >= len(self.texto):
                raise ErrorFormato("Falta cerrar unas comillas." if comilla else "Falta cerrar una llave }.")
            self.trozos += [literal, _Expresion(self.texto[i + 1:fin]).arbol]
            literal, i = "", fin + 1
        self.trozos.append(literal)
        self.variables = set().union(set(), *(_variables(t) for t in self.trozos if not isinstance(t, str)))

    def aplicar(self, datos: dict) -> list[str]:
        """Devuelve las partes de la ruta, sin extensión y ya limpias."""
        texto = ""
        for t in self.trozos:
            if isinstance(t, str):
                texto += t
                continue
            try:
                texto += _evaluar(t, datos)
            except SinDato:
                pass
        partes = [_rematar(p) for p in texto.replace("\\", "/").split("/")]
        if not partes[-1]:
            raise ErrorFormato("Con este formato el archivo se quedaría sin nombre.")
        return [p for p in partes if p]


def _rematar(parte: str) -> str:
    """Quita lo que queda suelto cuando falta un dato: «()», « -» al final…"""
    parte = re.sub(r"\(\s*\)|\[\s*\]", "", parte)
    parte = re.sub(r"\s+", " ", parte)
    parte = re.sub(r"(?:\s+-)+(?=\s+-\s)", "", parte)
    parte = re.sub(r"\s+-\s*$|^\s*-\s+", "", parte).strip()
    if not parte.strip(". "):  # «.» y «..» no son nombres
        return ""
    return limpiar(parte)


_VIDEO = {"vf": "2160p", "vc": "HEVC", "hdr": "DV HDR10", "bits": "10bit", "ac": "EAC3", "canales": "5.1",
          "atmos": "Atmos", "audios": "ES+EN", "subs": "ES+EN", "source": "WEB-DL", "group": "GRUPO", "ext": "mkv"}
EJEMPLOS = {
    "pelicula": [
        {**_VIDEO, "n": "Dune: Parte dos", "y": 2024, "ny": "Dune: Parte dos (2024)", "original": "Dune: Part Two",
         "minutos": 166, "genero": "Ciencia ficción", "coleccion": "Dune - Colección", "id": 693134, "tmdbid": 693134,
         "imdbid": "tt15239678", "fn": "Dune.Part.Two.2024.2160p.WEB-DL-GRUPO"},
        {"n": "El verdugo", "y": 1963, "ny": "El verdugo (1963)", "original": "El verdugo", "vf": "1080p",
         "vc": "H264", "ac": "AC3", "canales": "1.0", "minutos": 87, "genero": "Comedia", "id": 34689,
         "tmdbid": 34689, "fn": "El verdugo (1963)", "ext": "mkv"},
    ],
    "serie": [
        {**_VIDEO, "n": "The Last of Us", "y": 2023, "ny": "The Last of Us (2023)", "original": "The Last of Us",
         "s": 2, "e": e, "s00": "02", "e00": f"{e:02d}", "s00e00": f"S02E{e:02d}", "sxe": f"2x{e:02d}", "t": t, "d": d,
         "absoluto": 9 + e, "carpeta_temporada": "Temporada 02", "minutos": 57, "genero": "Drama", "id": 100088,
         "tmdbid": 100088, "tvdbid": 392256, "imdbid": "tt3581920", "fn": f"The.Last.of.Us.S02E{e:02d}.2160p"}
        for e, t, d in ((3, "El camino", "2025-04-27"), (4, "Día uno", "2025-05-04"))],
    "anime": [
        {**_VIDEO, "n": "One Piece", "y": 1999, "ny": "One Piece (1999)", "original": "One Piece", "s": 21, "e": e,
         "s00": "21", "e00": str(e), "s00e00": f"S21E{e}", "sxe": f"21x{e}", "t": t, "d": d, "absoluto": a,
         "carpeta_temporada": "Temporada 21", "vf": "1080p", "hdr": None, "audios": "JA", "minutos": 24,
         "genero": "Animación", "id": 37854, "tmdbid": 37854, "tvdbid": 81797, "fn": f"[GRUPO] One Piece - {a}"}
        for e, a, t, d in ((194, 1085, "El último deseo", "2023-11-26"), (195, 1086, "Un nuevo emperador", "2023-12-03"))],
    "musica": [
        {"n": "Triana", "artist": "Triana", "album": "El patio", "y": 1975, "ny": "Triana (1975)", "pi": p, "t": t,
         "genero": "Rock", "ac": "FLAC", "canales": "2.0", "ext": "flac", "fn": f"{p:02d} {t}"}
        for p, t in ((1, "Abre la puerta"), (2, "Luminosa mañana"))],
    "libro": [
        {"autor": "Mikel Santiago", "n": t, "serie": "Illumbe", "numero": n, "y": y, "editorial": "Ediciones B", "isbn": "9788466666497", "ext": "epub", "fn": f"Santiago, Mikel - {t}"}
        for n, t, y in ((1, "El mentiroso", 2020), (2, "En plena noche", 2021))],
    "audiolibro": [
        {"autor": "Mikel Santiago", "n": "El mentiroso", "serie": "Illumbe", "numero": 1, "y": 2020, "editorial": "Ediciones B", "parte": p, "ext": "mp3", "fn": f"Capítulo {p}"}
        for p in (1, 2)],
    "comic": [
        {"n": "Akira", "serie": "Akira", "tomo": 3, "y": 1984, "autor": "Katsuhiro Otomo", "editorial": "Norma", "ext": "cbz", "fn": "Akira v03"},
        {"n": "Watchmen", "serie": "Watchmen", "numero": 7, "y": 1986, "autor": "Alan Moore", "editorial": "ECC", "t": "Un hermano de los dragones", "ext": "cbz", "fn": "Watchmen 07 (1986)"}],
}


def probar(tipo: str, texto: str) -> list[str]:
    """Comprueba un formato con los ejemplos y devuelve cómo quedan los nombres."""
    if tipo not in EJEMPLOS:
        raise ErrorFormato("Tipo de formato desconocido.")
    formato = Formato(texto)
    clase = "serie" if tipo == "anime" else tipo
    ajenas = sorted(v for v in formato.variables if clase not in VARIABLES[v][1])
    if ajenas:
        raise ErrorFormato(f"«{ajenas[0]}» no sirve para este tipo de archivo.")
    rutas = ["/".join(formato.aplicar(e)) + "." + e["ext"] for e in EJEMPLOS[tipo]]
    if rutas[0] == rutas[1]:
        raise ErrorFormato("Dos archivos distintos quedarían con el mismo nombre. "
                           + {"pelicula": "Añade {n} o {ny}.", "musica": "Añade {t} o {pi}.", "libro": "Añade {n}.", "audiolibro": "Añade {parte}.", "comic": "Añade {n} y {numero}."}.get(tipo, "Añade {s00e00}."))
    return rutas


def informacion() -> dict:
    """Lo que necesita la web para ayudar a escribir formatos."""
    return {
        "variables": [{"nombre": n, "ayuda": a, "tipos": [*t, *(["anime"] if S in t else [])]}
                      for n, (a, t) in VARIABLES.items()],
        "funciones": list(FUNCIONES),
        "plantillas": {t: [{"nombre": n, "formato": f} for n, f in lista] for t, lista in PLANTILLAS.items()},
    }
