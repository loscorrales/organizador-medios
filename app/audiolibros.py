"""Audiolibros: un .m4b suelto, o una carpeta con un .mp3 por capítulo.

Un .m4b siempre lo es. El resto de audio solo cuenta si lo dice su género o su carpeta: ante la duda es música."""
from __future__ import annotations

import os
import re

from .libros import Libro, _autor, _del_nombre, _limpiar

EXT_PROPIA = ".m4b"
_PISTA = re.compile(r"audio[ ._-]?(?:libro|book)s?|narrad[oa] por|h(?:ö|oe)rbuch", re.I)
_DISCO = re.compile(r"^(?:cd|disco?|disk|parte?|part)[ ._-]*(\d{1,3})$", re.I)
_CIFRAS = re.compile(r"(\d{1,4})(?!.*\d)")


def lo_parece(ruta: str) -> bool:
    """Sin abrir el archivo: por su nombre o el de su carpeta (la de encima, si está en «CD1»)."""
    carpeta, nombre = os.path.split(ruta)
    suya = os.path.basename(os.path.dirname(carpeta) if _DISCO.match(os.path.basename(carpeta)) else carpeta)
    return nombre.lower().endswith(EXT_PROPIA) or bool(_PISTA.search(nombre) or _PISTA.search(suya))


def es(ruta: str, etiquetas) -> bool:
    """`etiquetas`: función que las lee, porque abrir el archivo cuesta."""
    return lo_parece(ruta) or bool(_PISTA.search(str((etiquetas() or {}).get("genero") or "")))


def _partes(carpeta: str, ext: str) -> int:
    try:
        return sum(1 for n in os.listdir(carpeta) if n.lower().endswith(ext) and not n.startswith("."))
    except OSError:
        return 1


def identificar(ruta: str, etiquetas: dict | None, origen: str) -> tuple[Libro, int | None, int | None]:
    """(libro, parte, disco). La parte es None si es un solo archivo."""
    e = etiquetas or {}
    carpeta, archivo = os.path.split(ruta)
    base, ext = os.path.splitext(archivo)
    en_origen = os.path.abspath(carpeta) == os.path.abspath(origen)
    varios = not en_origen and _partes(carpeta, ext.lower()) > 1
    disco = None
    if not en_origen and (m := _DISCO.match(os.path.basename(carpeta))):
        disco, carpeta, varios = int(m[1]), os.path.dirname(carpeta), True
        en_origen = os.path.abspath(carpeta) == os.path.abspath(origen)
    nombre = os.path.basename(carpeta) if varios and not en_origen else base
    nombre = _limpiar(re.sub(r"\[[^\]]*(?:audio|mp3|m4b|kbps)[^\]]*\]|\([^)]*(?:audio|mp3|m4b|kbps|narrad)[^)]*\)|\baudio[ ._-]?(?:libro|book)s?\b", " ", nombre, flags=re.I))
    b = _del_nombre(nombre)
    if e.get("album"):                                    # en un audiolibro, el álbum es el libro y el artista quien lo escribió
        album = _del_nombre(_limpiar(e["album"]))
        b.titulo = album.titulo or b.titulo
        b.serie, b.numero = album.serie or b.serie, album.numero or b.numero
        b.autor = _autor(e.get("artista_album") or e.get("artista") or "") or b.autor
        b.confianza, b.fuente = (90 if b.autor else 50), "etiquetas"
    elif not varios and e.get("titulo") and e.get("artista"):
        b.titulo, b.autor, b.confianza, b.fuente = _limpiar(e["titulo"]), _autor(e["artista"]), 85, "etiquetas"
    b.anio = b.anio or e.get("anio")
    parte = None
    if varios:
        m = _CIFRAS.search(base)
        parte = e.get("pista") or (int(m[1]) if m else None)
        disco = disco or (e.get("disco") if (e.get("discos") or 1) > 1 else None)
    return b, parte, disco
