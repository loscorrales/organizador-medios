"""Libros electrónicos: quién lo escribió y cómo se llama, sin preguntar a nadie.

Primero se lee de dentro del propio epub (sus metadatos). Si no lo dice, del nombre del archivo, que en las
descargas habituales sigue la forma «Apellido, Nombre - Título [id] (r1.2)». Los archivos sin extensión que
empiezan por «EPL_» suelen ser epub: se reconocen por dentro."""
from __future__ import annotations

import posixpath
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import asdict, dataclass

EXT_LIBRO = {".epub", ".mobi", ".azw3", ".azw", ".fb2", ".pdf"}
MAX_OPF = 2 * 1024 * 1024
DC = "{http://purl.org/dc/elements/1.1/}"


@dataclass
class Libro:
    autor: str = ""
    titulo: str = ""
    anio: int | None = None
    serie: str = ""
    numero: str = ""
    confianza: int = 0
    fuente: str = ""

    def a_dict(self) -> dict:
        return asdict(self)


def es_epub(ruta: str) -> bool:
    """Para los que no tienen extensión: un epub es un zip que dice de qué tipo es."""
    try:
        with open(ruta, "rb") as f:
            cabeza = f.read(70)
        return cabeza[:2] == b"PK" and b"application/epub+zip" in cabeza
    except OSError:
        return False


def es_libro(ruta: str, nombre: str) -> str:
    """La extensión que le toca, o "" si no es un libro. Un pdf solo cuenta si su nombre parece de libro."""
    ext = ("." + nombre.rsplit(".", 1)[1].lower()) if "." in nombre[1:] else ""
    if ext == ".pdf":
        return ext if _del_nombre(nombre).autor else ""
    if ext in EXT_LIBRO:
        return ext
    if (not ext or len(ext) > 6) and es_epub(ruta):
        return ".epub"
    return ""


def _limpiar(texto: str) -> str:
    return " ".join(unicodedata.normalize("NFC", str(texto or "")).replace("_", " ").split()).strip(" .-")


def _autor(texto: str) -> str:
    """«Santiago, Mikel» → «Mikel Santiago». Varios autores: el primero."""
    texto = _limpiar(re.split(r"\s*(?:&|;| y | and )\s*", texto)[0])
    if texto.count(",") == 1:
        apellido, nombre = (x.strip() for x in texto.split(","))
        if nombre and apellido:
            return f"{nombre} {apellido}"
    return texto


def _del_nombre(nombre: str) -> Libro:
    base = re.sub(r"\.[A-Za-z0-9]{2,5}$", "", nombre)
    base = re.sub(r"^EPL_", "", base)
    base = re.sub(r"\s*\((?:r|v)\d+(?:\.\d+)*\)\s*$", "", base, flags=re.I)
    base = re.sub(r"\s*\[\d{1,7}\]\s*", " ", base)
    anio = re.search(r"\((1[5-9]\d\d|20\d\d)\)", base)
    serie = numero = ""
    if m := re.search(r"\[(?:Serie\s+)?([^\]]+?)\s+(\d{1,3})\]", base, re.I):
        serie, numero = _limpiar(m[1]), str(int(m[2]))
        base = base.replace(m[0], " ")
    base = _limpiar(re.sub(r"\((1[5-9]\d\d|20\d\d)\)", " ", base))
    if " - " in base:
        autor, titulo = base.split(" - ", 1)
        if autor and titulo and len(autor) <= 80:
            return Libro(_autor(autor), _limpiar(titulo), int(anio[1]) if anio else None, serie, numero, 80, "nombre")
    return Libro("", base, int(anio[1]) if anio else None, serie, numero, 40 if base else 0, "nombre")


def _del_epub(ruta: str) -> Libro:
    try:
        with zipfile.ZipFile(ruta) as z:
            contenedor = ET.fromstring(z.read("META-INF/container.xml")[:MAX_OPF])
            opf = next((e.get("full-path") for e in contenedor.iter() if e.tag.endswith("rootfile") and e.get("full-path")), None)
            if not opf or z.getinfo(opf).file_size > MAX_OPF:
                return Libro()
            raiz = ET.fromstring(z.read(posixpath.normpath(opf)))
    except (OSError, KeyError, zipfile.BadZipFile, ET.ParseError, ValueError, RuntimeError):
        return Libro()
    titulo = next((_limpiar(e.text) for e in raiz.iter(DC + "title") if e.text), "")
    autores = [e for e in raiz.iter(DC + "creator") if e.text]
    principal = next((e for e in autores if any(v == "aut" for k, v in e.attrib.items() if k.endswith("role"))), autores[0] if autores else None)
    autor = ""
    if principal is not None:
        como = next((v for k, v in principal.attrib.items() if k.endswith("file-as")), "")
        autor = _autor(como) if como and "," in como else _limpiar(principal.text)
    fecha = next((e.text for e in raiz.iter(DC + "date") if e.text), "")
    anio = re.match(r"\s*(1[5-9]\d\d|20\d\d)", fecha)
    serie = numero = ""
    for e in raiz.iter():
        if e.tag.endswith("meta"):
            if e.get("name") == "calibre:series":
                serie = _limpiar(e.get("content"))
            elif e.get("name") == "calibre:series_index":
                try:
                    numero = f"{float(e.get('content')):g}"
                except (TypeError, ValueError):
                    pass
    if not titulo:
        return Libro()
    return Libro(autor, titulo, int(anio[1]) if anio else None, serie, numero, 100 if autor else 60, "epub")


def identificar(ruta: str, nombre: str, ext: str) -> Libro:
    dentro = _del_epub(ruta) if ext == ".epub" else Libro()
    fuera = _del_nombre(nombre)
    if dentro.titulo and dentro.autor:
        dentro.serie, dentro.numero = dentro.serie or fuera.serie, dentro.numero or fuera.numero
        dentro.anio = fuera.anio or dentro.anio            # la del nombre suele ser la de la obra; la del epub, la de la edición
        return dentro
    if fuera.autor:
        fuera.titulo = fuera.titulo or dentro.titulo
        return fuera
    if dentro.titulo:
        return dentro
    return fuera
