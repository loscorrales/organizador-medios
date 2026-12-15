import json
import os

import pytest

from app import formatos
from app.configuracion import Configuracion
from app.formatos import ErrorFormato, Formato, probar


def ruta(texto, **datos):
    return "/".join(Formato(texto).aplicar(datos))


@pytest.mark.parametrize("tipo", formatos.PLANTILLAS)
def test_todas_las_plantillas_valen(tipo):
    for nombre, texto in formatos.PLANTILLAS[tipo]:
        assert len(probar(tipo, texto)) == 2, nombre


def test_lo_que_falta_desaparece():
    assert ruta("{n} ({y}){' - '+vf}", n="Dune", y=2021, vf="1080p") == "Dune (2021) - 1080p"
    assert ruta("{n} ({y}){' - '+vf}", n="Dune") == "Dune"
    assert ruta("{coleccion+'/'}{n}", n="Dune") == "Dune"
    assert ruta("{d ?: s00e00}", s00e00="S01E02") == "S01E02"
    assert ruta("{n} - {vf} {ac}", n="Dune") == "Dune"
    assert ruta("{n} - {d} - {t}", n="Serie", t="Uno") == "Serie - Uno"


def test_funciones():
    assert ruta("{n.upper()} {s.pad(3)}", n="dune", s=2) == "DUNE 002"
    assert ruta("{n.space('.')}", n="La casa de papel") == "La.casa.de.papel"
    assert ruta("{n.ascii().lower()}", n="Canción") == "cancion"
    assert ruta("{n.sortName()}", n="The Wire") == "Wire, The"
    assert ruta("{titulo.replace('a','o')}", n="casa") == "coso"


def test_un_titulo_no_puede_crear_carpetas_ni_salir():
    assert ruta("{n}/{t}", n="Face/Off", t="../../etc/passwd") == "Face-Off/..-..-etc-passwd"
    assert ruta("../../{n}/./x{n}", n="a") == "a/xa"
    with pytest.raises(ErrorFormato):
        ruta("{n}/..", n="a")


@pytest.mark.parametrize("malo,pista", [
    ("", "vacío"), ("{n", "cerrar una llave"), ("{n}}", "de más"), ("{nada}", "variable"), ("{n.borrar()}", "función"),
    ("{n + }", "Falta algo"), ("{n y}", "Sobra"), ("{n}", "mismo nombre"), ("{album} {s00e00}", "no sirve"),
    ("{n.__class__}", "función"), ("{'a}", "comillas")])
def test_errores_claros(malo, pista):
    with pytest.raises(ErrorFormato, match=pista):
        probar("serie", malo)


def test_migracion_conserva_los_nombres_de_la_version_1(tmp_path):
    (tmp_path / "ajustes.json").write_text(json.dumps({"incluir_calidad": False, "incluir_titulo_episodio": False,
                                                       "tmdb_clave": "x", "tareas": [{"nombre": "a", "id": "1"}]}))
    c = Configuracion(str(tmp_path))
    assert c.get("formato_pelicula") == "{ny}/{ny}"
    assert c.get("formato_serie") == "{ny}/{carpeta_temporada}/{ny} - {s00e00}"
    assert c.tareas()[0]["destino_musica"] == ""
    c.actualizar({"idioma": "es-ES"})
    assert Configuracion(str(tmp_path)).get("formato_pelicula") == "{ny}/{ny}"
    assert os.stat(tmp_path / "ajustes.json").st_mode & 0o077 == 0
