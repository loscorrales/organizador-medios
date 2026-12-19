import os

import pytest
import zipfile

from app import libros
from tests.test_motor import crear, entorno  # noqa: F401

JPG = b"\xff\xd8\xff\xe0" + b"0" * 2000


def _epub(ruta, opf, imagenes):
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="OEBPS/content.opf"/></rootfiles></container>')
        z.writestr("OEBPS/content.opf", opf)
        for nombre, datos in imagenes.items():
            z.writestr(nombre, datos)


def test_portada_epub3(tmp_path):
    r = str(tmp_path / "a.epub")
    _epub(r, '<package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="x" href="img/tapa%20b.jpg" media-type="image/jpeg" properties="cover-image"/>'
             '<item id="y" href="img/otra.png" media-type="image/png"/></manifest></package>', {"OEBPS/img/tapa b.jpg": JPG})
    assert libros.portada_epub(r) == JPG and libros.tipo_imagen(JPG) == "image/jpeg"


def test_portada_epub2_meta(tmp_path):
    r = str(tmp_path / "a.epub")
    _epub(r, '<package xmlns="http://www.idpf.org/2007/opf"><metadata><meta name="cover" content="im1"/></metadata>'
             '<manifest><item id="im1" href="../tapa.jpg" media-type="image/jpeg"/></manifest></package>', {"tapa.jpg": JPG})
    assert libros.portada_epub(r) == JPG


def test_sin_portada_o_falsa(tmp_path):
    r = str(tmp_path / "a.epub")
    _epub(r, '<package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="cover" href="c.jpg" media-type="image/jpeg"/></manifest></package>', {"OEBPS/c.jpg": b"no es imagen"})
    assert libros.portada_epub(r) == b""
    assert libros.portada_epub(str(tmp_path / "no.epub")) == b""


def test_portada_de_tus_libros_y_se_guarda(entorno):  # noqa: F811
    from app.operaciones import ErrorOperacion
    from tests.test_version_2_28 import libros_en
    base, descargas, motor, tarea = libros_en(entorno)
    motor.config.actualizar({"libros_internet": False})
    con = base / "Libros" / "A" / "con.epub"
    con.parent.mkdir()
    _epub(str(con), '<package><manifest><item id="cover" href="c.jpg" media-type="image/jpeg"/></manifest></package>', {"OEBPS/c.jpg": JPG})
    assert motor.lectores.portada(str(con)) == (JPG, "image/jpeg")
    assert os.listdir(os.path.join(motor.config.carpeta, "portadas"))
    sin = base / "Libros" / "A" / "sin.pdf"
    sin.write_bytes(b"%PDF-1.4")
    assert motor.lectores.portada(str(sin)) == (b"", "")
    fuera = descargas / "fuera.epub"
    fuera.write_bytes(con.read_bytes())
    with pytest.raises(ErrorOperacion):
        motor.lectores.portada(str(fuera))
