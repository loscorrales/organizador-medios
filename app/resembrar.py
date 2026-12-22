"""Vuelve a compartir algo que ya no está en Download Station, a partir de su .torrent.

El .torrent trae la huella SHA-1 de cada fragmento. Con ella se reconoce el
archivo en la biblioteca aunque se haya renombrado, y se descarta si es otra
versión o se ha modificado. El .torrent lleva la clave del tracker: no se
guarda en disco ni aparece en el registro.
"""
from __future__ import annotations

import hashlib
import os

MUESTRAS = 24                         # fragmentos comprobados por archivo, repartidos de principio a fin
MAX_TORRENT = 12_000_000
MAX_FALTA = 100 * 1024 * 1024         # extras pequeños (.nfo, muestras) que puede bajar Download Station


class TorrentNoValido(Exception):
    pass


def _leer(d: bytes, i: int, nivel: int = 0):
    if nivel > 20:
        raise ValueError
    c = d[i:i + 1]
    if c == b"i":
        j = d.index(b"e", i)
        return int(d[i + 1:j]), j + 1
    if c in (b"l", b"d"):
        i, piezas = i + 1, []
        while d[i:i + 1] != b"e":
            v, i = _leer(d, i, nivel + 1)
            piezas.append(v)
        return (piezas if c == b"l" else dict(zip(piezas[::2], piezas[1::2], strict=True))), i + 1
    j = d.index(b":", i, i + 12)
    n = int(d[i:j])
    if n < 0 or j + 1 + n > len(d):
        raise ValueError
    return d[j + 1:j + 1 + n], j + 1 + n


def _nombre(b: bytes) -> str:
    n = b.decode("utf-8")
    if n in ("", ".", "..") or "/" in n or "\0" in n:
        raise ValueError
    return n


class Ficha:
    """Contenido de un .torrent: nombre, archivos [(ruta relativa, tamaño, relleno)] y huellas."""

    def __init__(self, datos: bytes):
        if len(datos) > MAX_TORRENT:
            raise TorrentNoValido("Ese .torrent es demasiado grande.")
        try:
            info = _leer(datos, 0)[0][b"info"]
            self.nombre = _nombre(info.get(b"name.utf-8") or info[b"name"])
            if b"pieces" not in info:
                raise TorrentNoValido("Es un torrent de tipo v2, que Download Station no admite.")
            self.largo, self.huellas = info[b"piece length"], info[b"pieces"]
            if b"files" in info:
                self.archivos = [("/".join([self.nombre, *map(_nombre, a.get(b"path.utf-8") or a[b"path"])]),
                                  a[b"length"], b"p" in a.get(b"attr", b"")) for a in info[b"files"]]
            else:
                self.archivos = [(self.nombre, info[b"length"], False)]
            self.total = sum(a[1] for a in self.archivos)
            if self.largo <= 0 or self.largo > 64 * 1024 * 1024 or min(a[1] for a in self.archivos) < 0 or not self.total \
                    or len(self.huellas) != -(-self.total // self.largo) * 20:
                raise ValueError
        except TorrentNoValido:
            raise
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError):
            raise TorrentNoValido("Ese archivo no es un .torrent válido.") from None
        self.inicios, suma = [], 0
        for _, n, _ in self.archivos:
            self.inicios.append(suma)
            suma += n

    def _pieza_bien(self, pieza: int, rutas: dict[int, str]) -> bool | None:
        """None si el fragmento pisa un archivo que no se tiene."""
        desde, hasta = pieza * self.largo, min((pieza + 1) * self.largo, self.total)
        h = hashlib.sha1(usedforsecurity=False)
        for i, (_, n, relleno) in enumerate(self.archivos):
            a, b = max(desde, self.inicios[i]), min(hasta, self.inicios[i] + n)
            if a >= b:
                continue
            if relleno:
                h.update(bytes(b - a))
                continue
            if i not in rutas:
                return None
            with open(rutas[i], "rb") as f:
                f.seek(a - self.inicios[i])
                h.update(f.read(b - a))
        return h.digest() == self.huellas[pieza * 20:pieza * 20 + 20]

    def es(self, i: int, ruta: str, rutas: dict[int, str]) -> bool | None:
        """¿`ruta` es el archivo `i` del torrent? None si no se puede saber."""
        _, n, _ = self.archivos[i]
        primera, ultima = self.inicios[i] // self.largo, (self.inicios[i] + n - 1) // self.largo
        cuantas = ultima - primera + 1
        if cuantas > MUESTRAS:
            elegidas = sorted({primera + round(k * (cuantas - 1) / (MUESTRAS - 1)) for k in range(MUESTRAS)}
                              | {primera + 1, ultima - 1})
        else:
            elegidas = range(primera, ultima + 1)
        visto = None
        try:
            for p in elegidas:
                r = self._pieza_bien(p, {**rutas, i: ruta})
                if r is False:
                    return False
                visto = visto or r
        except OSError:
            return False
        return visto

    def emparejar(self, por_tamano: dict[int, list[str]]) -> tuple[dict[int, str], set[int]]:
        """(archivo del torrent → archivo del NAS, los que están pero con otro contenido)."""
        rutas: dict[int, str] = {}
        distintos: set[int] = set()
        for i in sorted(range(len(self.archivos)), key=lambda i: -self.archivos[i][1]):
            nombre, n, relleno = self.archivos[i]
            if relleno or not n:
                continue
            candidatos = sorted(por_tamano.get(n, []), key=lambda r: os.path.basename(r) != os.path.basename(nombre))[:30]
            for r in candidatos:
                bien = self.es(i, r, rutas)
                if bien:
                    rutas[i] = r
                    distintos.discard(i)
                    break
                if bien is False:
                    distintos.add(i)
        return rutas, distintos


def huella_info(datos: bytes) -> str:
    """La huella que identifica al torrent: es su nombre en todos los gestores menos Download Station."""
    try:
        i = 1
        while datos[i:i + 1] != b"e":
            clave, i = _leer(datos, i)
            desde = i
            _, i = _leer(datos, i)
            if clave == b"info":
                return hashlib.sha1(datos[desde:i], usedforsecurity=False).hexdigest()
    except (ValueError, IndexError):
        pass
    raise TorrentNoValido("Ese archivo no es un .torrent válido.")
