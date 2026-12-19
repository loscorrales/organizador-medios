"""Libros electrónicos: quién lo escribió y cómo se llama, sin preguntar a nadie.

Primero se lee de dentro del propio epub (sus metadatos). Si no lo dice, del nombre del archivo, que en las
descargas habituales sigue la forma «Apellido, Nombre - Título [id] (r1.2)». Los archivos sin extensión que
empiezan por «EPL_» suelen ser epub: se reconocen por dentro."""
from __future__ import annotations

import posixpath
import urllib.parse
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
    editorial: str = ""
    isbn: str = ""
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
            return Libro(_autor(autor), _limpiar(titulo), int(anio[1]) if anio else None, serie, numero, confianza=80, fuente="nombre")
    return Libro("", base, int(anio[1]) if anio else None, serie, numero, confianza=40 if base else 0, fuente="nombre")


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
    return Libro(autor, titulo, int(anio[1]) if anio else None, serie, numero, confianza=100 if autor else 60, fuente="epub")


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


# ---- buscar en internet lo que falte ----------------------------------------------------
def isbn_de(ruta: str) -> str:
    """El ISBN que traen los metadatos del epub, si lo traen."""
    try:
        with zipfile.ZipFile(ruta) as z:
            contenedor = ET.fromstring(z.read("META-INF/container.xml")[:MAX_OPF])
            opf = next((e.get("full-path") for e in contenedor.iter() if e.tag.endswith("rootfile") and e.get("full-path")), None)
            raiz = ET.fromstring(z.read(posixpath.normpath(opf))[:MAX_OPF]) if opf else None
    except (OSError, KeyError, zipfile.BadZipFile, ET.ParseError, ValueError, RuntimeError, TypeError):
        return ""
    for e in raiz.iter(DC + "identifier") if raiz is not None else ():
        numero = re.sub(r"[^0-9Xx]", "", e.text or "")
        if re.fullmatch(r"97[89]\d{10}|\d{9}[\dXx]", numero):
            return numero.upper()
    return ""


def _parecido(a: str, b: str) -> bool:
    simple = lambda t: re.sub(r"[^a-z0-9]", "", "".join(c for c in unicodedata.normalize("NFKD", t.lower()) if not unicodedata.combining(c)))  # noqa: E731
    x, y = simple(a), simple(b)
    return bool(x and y) and (x == y or (len(x) > 6 and (x in y or y in x)))


def _parte_de_autor(buscado: str, hallado: str) -> bool:
    return not buscado or any(_parecido(p, hallado) or _parecido(p, hallado.split()[-1] if hallado.split() else "") for p in buscado.split() if len(p) > 3)


class Fuentes:
    """Open Library y Google Books, sin clave; ISBNdb, con la tuya. Solo completan: nunca cambian un libro por otro."""

    def __init__(self, isbndb: str = "", descargar=None):
        from .red import ClienteJSON

        class Cliente(ClienteJSON):
            servicio = "Las fuentes de libros"
            pausa = 0.5
        self.web = Cliente(descargar)
        self.isbndb = (isbndb or "").strip()

    def _openlibrary(self, b: Libro, isbn: str) -> list[dict]:
        if isbn:
            r = self.web.pedir_json("https://openlibrary.org/search.json", {"isbn": isbn, "limit": 3, "fields": "title,author_name,first_publish_year,publisher,language"})
        else:
            r = self.web.pedir_json("https://openlibrary.org/search.json", {"title": b.titulo, "author": b.autor, "limit": 5,
                                                                             "fields": "title,author_name,first_publish_year,publisher,language"})
        return [{"titulo": d.get("title") or "", "autor": (d.get("author_name") or [""])[0], "anio": d.get("first_publish_year"),
                 "editorial": (d.get("publisher") or [""])[0], "fuente": "Open Library"} for d in (r or {}).get("docs") or [] if isinstance(d, dict)]

    def _google(self, b: Libro, isbn: str) -> list[dict]:
        q = f"isbn:{isbn}" if isbn else f'intitle:"{b.titulo}"' + (f' inauthor:"{b.autor}"' if b.autor else "")
        r = self.web.pedir_json("https://www.googleapis.com/books/v1/volumes", {"q": q, "maxResults": 5, "printType": "books"})
        salida = []
        for x in (r or {}).get("items") or []:
            v = x.get("volumeInfo") if isinstance(x, dict) else None
            if isinstance(v, dict):
                fecha = re.match(r"(\d{4})", str(v.get("publishedDate") or ""))
                salida.append({"titulo": v.get("title") or "", "autor": (v.get("authors") or [""])[0], "anio": int(fecha[1]) if fecha else None,
                               "editorial": v.get("publisher") or "", "fuente": "Google Books"})
        return salida

    def _isbndb(self, b: Libro, isbn: str) -> list[dict]:
        if not self.isbndb:
            return []
        cab = {"Authorization": self.isbndb}
        if isbn:
            r = self.web.pedir_json(f"https://api2.isbndb.com/book/{isbn}", cabeceras=cab)
            libros = [r.get("book")] if isinstance(r, dict) and isinstance(r.get("book"), dict) else []
        else:
            r = self.web.pedir_json("https://api2.isbndb.com/books/" + urllib.parse.quote(f"{b.titulo} {b.autor}".strip()), {"pageSize": 5}, cabeceras=cab)
            libros = [x for x in (r or {}).get("books") or [] if isinstance(x, dict)]
        return [{"titulo": x.get("title") or "", "autor": (x.get("authors") or [""])[0], "anio": int(m[1]) if (m := re.match(r"(\d{4})", str(x.get("date_published") or ""))) else None,
                 "editorial": x.get("publisher") or "", "fuente": "ISBNdb"} for x in libros]

    def completar(self, b: Libro, isbn: str = "") -> Libro:
        """Busca el libro y rellena lo que falta. Si se sabe autor y título, solo acepta uno que coincida."""
        from .red import ErrorFuente
        for buscar in (self._isbndb, self._openlibrary, self._google):
            try:
                hallados = buscar(b, isbn)
            except ErrorFuente:
                continue
            for h in hallados:
                if not h["titulo"] or not (isbn or _parecido(h["titulo"].split(":")[0], b.titulo.split(":")[0])):
                    continue
                if not isbn and not _parte_de_autor(b.autor, h["autor"]):
                    continue
                b.titulo = h["titulo"] if _parecido(h["titulo"], b.titulo) or isbn or not b.titulo else b.titulo
                b.autor = b.autor if b.autor and b.fuente == "epub" else (h["autor"] or b.autor)
                b.anio = b.anio or h["anio"]
                b.editorial = b.editorial or h["editorial"]
                b.confianza = max(b.confianza, 95 if b.autor else b.confianza)
                b.fuente = f"{b.fuente} + {h['fuente']}" if b.fuente else h["fuente"]
                return b
        return b

    def probar(self) -> str:
        self._openlibrary(Libro(titulo="El Quijote", autor="Cervantes"), "")
        return "Open Library responde" + (" y la clave de ISBNdb funciona." if self.isbndb and self._isbndb(Libro(titulo="Don Quijote"), "9788420412146") is not None else ".")


# ---- portadas ---------------------------------------------------------------------------
MAX_PORTADA = 4 * 1024 * 1024


def tipo_imagen(datos: bytes) -> str:
    if datos[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if datos[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "image/webp"
    if datos[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return ""


def portada_epub(ruta: str) -> bytes:
    """La portada que trae dentro el epub: la marcada como «cover-image», la del meta «cover» o una imagen llamada cover."""
    try:
        with zipfile.ZipFile(ruta) as z:
            contenedor = ET.fromstring(z.read("META-INF/container.xml")[:MAX_OPF])
            opf = next((e.get("full-path") for e in contenedor.iter() if e.tag.endswith("rootfile") and e.get("full-path")), None)
            if not opf or z.getinfo(opf).file_size > MAX_OPF:
                return b""
            raiz = ET.fromstring(z.read(posixpath.normpath(opf)))
            items = [e for e in raiz.iter() if e.tag.endswith("item") and e.get("href")]
            imagenes = [e for e in items if (e.get("media-type") or "").startswith("image/")]
            id_meta = next((e.get("content") for e in raiz.iter() if e.tag.endswith("meta") and e.get("name") == "cover"), None)
            elegida = None                # ojo: un elemento XML sin hijos cuenta como falso, así que nada de «or»
            for cumple in (lambda e: "cover-image" in (e.get("properties") or "").split(), lambda e: bool(id_meta) and e.get("id") == id_meta,
                           lambda e: "cover" in f"{e.get('id')} {e.get('href')}".lower()):
                elegida = next((e for e in imagenes if cumple(e)), None)
                if elegida is not None:
                    break
            if elegida is None:
                return b""
            dentro = posixpath.normpath(posixpath.join(posixpath.dirname(opf), urllib.parse.unquote(elegida.get("href"))))
            if z.getinfo(dentro).file_size > MAX_PORTADA:
                return b""
            datos = z.read(dentro)
    except (OSError, KeyError, zipfile.BadZipFile, ET.ParseError, ValueError, RuntimeError):
        return b""
    return datos if tipo_imagen(datos) else b""


def _portada_web(fuentes: "Fuentes", autor: str, titulo: str, isbn: str) -> bytes:
    """De Open Library (por ISBN o por título y autor) y, si no, de Google Books."""
    from .red import ErrorFuente, pedir
    direcciones = []
    if isbn:
        direcciones.append(f"https://covers.openlibrary.org/b/isbn/{isbn}-M.jpg?default=false")
    try:
        if titulo:
            r = fuentes.web.pedir_json("https://openlibrary.org/search.json", {"title": titulo, "author": autor, "limit": 5, "fields": "title,author_name,cover_i"})
            for d in (r or {}).get("docs") or []:
                if isinstance(d, dict) and d.get("cover_i") and _parecido(str(d.get("title") or "").split(":")[0], titulo.split(":")[0]) \
                        and _parte_de_autor(autor, (d.get("author_name") or [""])[0]):
                    direcciones.append(f"https://covers.openlibrary.org/b/id/{int(d['cover_i'])}-M.jpg?default=false")
                    break
            q = f"isbn:{isbn}" if isbn else f'intitle:"{titulo}"' + (f' inauthor:"{autor}"' if autor else "")
            r = fuentes.web.pedir_json("https://www.googleapis.com/books/v1/volumes", {"q": q, "maxResults": 3, "printType": "books"})
            for x in (r or {}).get("items") or []:
                v = x.get("volumeInfo") if isinstance(x, dict) else None
                enlace = ((v or {}).get("imageLinks") or {}).get("thumbnail") if isinstance(v, dict) else None
                if enlace and _parecido(str(v.get("title") or "").split(":")[0], titulo.split(":")[0]):
                    direcciones.append(str(enlace).replace("http://", "https://", 1))
                    break
    except ErrorFuente:
        pass
    for url in direcciones:
        if not url.startswith(("https://covers.openlibrary.org/", "https://books.google.com/", "https://books.googleusercontent.com/")):
            continue
        try:
            datos = pedir("Las portadas de libros", url, pausa=0.3, espera=15)
        except ErrorFuente:
            continue
        if tipo_imagen(datos) and len(datos) > 1000:
            return datos
    return b""


def buscar_portada(ruta: str, autor: str, titulo: str, fuentes: "Fuentes | None") -> bytes:
    datos = portada_epub(ruta) if ruta.lower().endswith(".epub") or es_epub(ruta) else b""
    if not datos and fuentes is not None:
        datos = _portada_web(fuentes, autor, titulo, isbn_de(ruta) if datos == b"" and es_epub(ruta) else "")
    return datos
