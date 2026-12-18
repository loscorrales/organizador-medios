"""Libros electrónicos: se reconocen por dentro o por el nombre y se ordenan como «Autor/Título.epub»."""
import os
import zipfile

from app import libros
from tests.test_motor import crear, entorno  # noqa: F401


def epub(ruta, titulo, autor, como=None, fecha="2016-03-01"):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                   '<rootfiles><rootfile full-path="OEBPS/content.opf"/></rootfiles></container>')
        fa = f' opf:file-as="{como}"' if como else ""
        z.writestr("OEBPS/content.opf", '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" xmlns:opf="http://www.idpf.org/2007/opf">'
                   f'<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{titulo}</dc:title><dc:creator opf:role="aut"{fa}>{autor}</dc:creator>'
                   f'<dc:date>{fecha}</dc:date></metadata></package>')
    return ruta


def test_del_nombre():
    b = libros._del_nombre("Santiago, Mikel - [Serie Illumbe 04] El hijo olvidado [72679] (r1.1).epub")
    assert (b.autor, b.titulo, b.serie, b.numero) == ("Mikel Santiago", "El hijo olvidado", "Illumbe", "4")
    assert libros._del_nombre("Corujo, Lana - Han cantado bingo [80672] (r1.0).epub").autor == "Lana Corujo"
    assert libros._del_nombre("EPL_La_huella").titulo == "La huella" and not libros._del_nombre("EPL_La_huella").autor


def test_que_es_un_libro(tmp_path):
    e = epub(tmp_path / "EPL_Cuando_llega_la_noche", "Cuando llega la noche", "Marta Pérez")
    assert libros.es_libro(str(e), e.name) == ".epub"
    otro = crear(tmp_path / "LEEME", b"hola")
    assert libros.es_libro(str(otro), "LEEME") == "" and libros.es_libro("/x/manual.pdf", "manual.pdf") == ""
    assert libros.es_libro("/x/Dicker, Joel - El caso.pdf", "Dicker, Joel - El caso.pdf") == ".pdf"


def test_epub_roto_no_tumba_nada(tmp_path):
    malo = crear(tmp_path / "Autor, Uno - Título.epub", b"PK\x03\x04basura")
    b = libros.identificar(str(malo), malo.name, ".epub")
    assert (b.autor, b.titulo, b.fuente) == ("Uno Autor", "Título", "nombre")


def test_se_ordenan_y_siguen_compartiendo(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    (base / "Libros").mkdir()
    tarea = motor.config.guardar_tarea({**tarea, "destino_libros": str(base / "Libros"), "modo": "mover_y_enlazar"})
    a = epub(descargas / "Santiago, Mikel - El hijo olvidado [72679] (r1.1).epub", "El hijo olvidado", "Mikel Santiago", "Santiago, Mikel")
    b = epub(descargas / "EPL_Cuando_llega_la_noche", "Cuando llega la noche", "Marta Pérez")
    sin = crear(descargas / "EPL_Sin_autor.epub", b"no es un zip")
    items = {i["nombre"]: i for i in motor.vista_previa(tarea)["items"]}
    assert items[a.name]["estado"] == "listo" and items[b.name]["estado"] == "listo"
    assert items[sin.name]["estado"] == "revisar"
    assert motor.ejecutar(tarea)["hechos"] == 2
    nuevo = base / "Libros" / "Mikel Santiago" / "El hijo olvidado.epub"
    assert nuevo.is_file() and os.path.islink(a) and a.resolve() == nuevo.resolve()
    assert (base / "Libros" / "Marta Pérez" / "Cuando llega la noche.epub").is_file() and os.path.islink(b)
    assert motor.vista_previa(tarea)["items"][0]["nombre"] == sin.name               # lo ordenado no vuelve a salir


def test_sin_carpeta_de_libros_no_se_tocan(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    epub(descargas / "Santiago, Mikel - El hijo olvidado.epub", "El hijo olvidado", "Mikel Santiago")
    assert motor.vista_previa(tarea)["items"] == []
