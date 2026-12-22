"""Cómics y manga (.cbz, .cbr…): de qué serie son y qué número o tomo.

Primero el ComicInfo.xml que llevan dentro muchos .cbz; si no, el nombre del archivo y, si solo dice el número,
el de su carpeta. No se pregunta a nadie."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import asdict, dataclass

EXT_COMIC = {".cbz", ".cbr", ".cb7", ".cbt"}
MAX_XML = 1024 * 1024
_ANIO = re.compile(r"\(((?:19|20)\d\d)(?:-\d{2,4})?\)")
_TOMO = re.compile(r"(?:\b(?:v|vol|volumen|volume|tomo|t)[ ._]*)(\d{1,3})\b", re.I)
_NUMERO = re.compile(r"(?:#|\b(?:n[º°]|num|numero|número|cap|capitulo|capítulo|ch|chapter|c|issue)[ ._]*)(\d{1,4}(?:\.\d)?)\b", re.I)
_SUELTO = re.compile(r"(?:^|[ _-])(\d{1,4}(?:\.\d)?)(?=$|[ _-]*$|\s*(?:de|of)\s*\d+\s*$)", re.I)


@dataclass
class Comic:
    serie: str = ""
    numero: str = ""
    tomo: str = ""
    titulo: str = ""
    autor: str = ""
    editorial: str = ""
    anio: int | None = None
    confianza: int = 0
    fuente: str = ""

    def a_dict(self) -> dict:
        return asdict(self)


def _limpio(texto) -> str:
    return " ".join(str(texto or "").replace("_", " ").split()).strip(" .-,")


def _cifra(texto) -> str:
    try:
        n = float(str(texto).strip())
    except ValueError:
        return ""
    return f"{n:g}" if 0 <= n < 10000 else ""


def del_nombre(nombre: str) -> Comic:
    base = re.sub(r"\.cb[zr7t]$", "", nombre, flags=re.I)
    anio = _ANIO.search(base)
    base = re.sub(r"\[[^\]]*\]|\([^)]*\)|\{[^}]*\}", " ", base)           # año, grupo, «Digital»…
    if " " not in base.strip():
        base = base.replace(".", " ")
    base = " ".join(base.replace("_", " ").split())
    c = Comic(anio=int(anio[1]) if anio else None, fuente="nombre")
    corte = len(base)
    if m := _TOMO.search(base):
        c.tomo, corte = _cifra(m[1]), min(corte, m.start())
    if m := _NUMERO.search(base):
        c.numero, corte = _cifra(m[1]), min(corte, m.start())
    if not c.tomo and not c.numero and (m := _SUELTO.search(base)):
        c.numero, corte = _cifra(m[1]), m.start()
    c.serie = _limpio(base[:corte])
    c.confianza = 0 if not c.serie else 85 if c.numero or c.tomo else 80 if c.anio else 50
    return c


def _de_dentro(ruta: str) -> Comic:
    try:
        with zipfile.ZipFile(ruta) as z:
            dentro = next((i for i in z.infolist() if i.filename.rsplit("/", 1)[-1].lower() == "comicinfo.xml"), None)
            if not dentro or dentro.file_size > MAX_XML:
                return Comic()
            raiz = ET.fromstring(z.read(dentro))
    except (OSError, zipfile.BadZipFile, ET.ParseError, KeyError, ValueError, RuntimeError, NotImplementedError):
        return Comic()
    v = {e.tag.rsplit("}", 1)[-1]: _limpio(e.text) for e in raiz if e.text}
    anio = re.match(r"(?:19|20)\d\d$", v.get("Year", ""))
    tomo = _cifra(v.get("Volume", ""))
    if tomo and int(float(tomo)) > 1900:                                  # algunos ponen ahí el año de la serie
        tomo = ""
    return Comic(v.get("Series", ""), _cifra(v.get("Number", "")), tomo, v.get("Title", ""), v.get("Writer", "").split(",")[0],
                 v.get("Publisher", ""), int(anio[0]) if anio else None, 100 if v.get("Series") else 0, "ComicInfo")


def identificar(ruta: str, nombre: str, carpeta: str | None = None) -> Comic:
    fuera = del_nombre(nombre)
    if not fuera.serie and carpeta:                                       # «Akira/Tomo 03.cbz»
        de_carpeta = del_nombre(carpeta)
        fuera.serie, fuera.anio = de_carpeta.serie, fuera.anio or de_carpeta.anio
        fuera.confianza = 80 if fuera.serie and (fuera.numero or fuera.tomo) else 40
    dentro = _de_dentro(ruta) if ruta.lower().endswith(".cbz") else Comic()
    if not dentro.serie:
        return fuera
    if not dentro.numero and not dentro.tomo:
        dentro.numero, dentro.tomo = fuera.numero, fuera.tomo
    dentro.anio = dentro.anio or fuera.anio
    return dentro


def portada(ruta: str, maximo: int = 4 * 1024 * 1024) -> bytes:
    """La primera página de un .cbz."""
    try:
        with zipfile.ZipFile(ruta) as z:
            paginas = sorted((i for i in z.infolist() if i.filename.lower().endswith((".jpg", ".jpeg", ".png", ".webp")) and "__macosx" not in i.filename.lower()),
                             key=lambda i: i.filename.lower())
            return z.read(paginas[0]) if paginas and paginas[0].file_size <= maximo else b""
    except (OSError, zipfile.BadZipFile, KeyError, ValueError, RuntimeError, NotImplementedError):
        return b""
