import os

import pytest

from app import operaciones
from tests.test_motor import crear, entorno  # noqa: F401


def _listo(motor):
    motor.repetidos.lanzar = lambda fase, trabajo: trabajo()       # sin hilos en las pruebas
    return motor.reetiquetar


def test_carpeta_y_archivo_en_su_sitio_sin_cortar_el_torrent(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    r = _listo(motor)
    vieja = base / "Peliculas" / "dune parte 2 2024"
    peli = crear(vieja / "Dune.Part.Two.2024.1080p.mkv")
    crear(vieja / "Dune.Part.Two.2024.1080p.es.srt")
    crear(vieja / "poster.jpg")
    crear(vieja / "@eaDir" / "poster.jpg" / "SYNOPHOTO_THUMB_M.jpg")
    enlace = descargas / "Dune.Part.Two.2024.1080p.mkv"
    enlace.symlink_to(peli)                                      # lo comparte un torrent desde Descargas
    r.mirar([str(vieja)], "auto", "ambas", "")
    i, = r.estado()["items"]
    nueva = base / "Peliculas" / "Dune - Parte dos (2024)" / "Dune - Parte dos (2024) - 1080p.mkv"
    assert i["estado"] == "listo" and i["ahora"] == os.path.relpath(nueva, base / "Peliculas") and i["titulo"] == "Dune: Parte dos"
    assert peli.exists()                                         # mirar no toca nada
    r.aplicar([i["id"]])
    assert motor.repetidos.resultado["hechas"] == 1 and not motor.repetidos.resultado["errores"]
    assert nueva.is_file() and os.path.realpath(enlace) == str(nueva)
    assert (nueva.parent / "poster.jpg").exists() and (nueva.parent / "Dune - Parte dos (2024) - 1080p.es.srt").exists()
    assert not vieja.exists()                                    # ni las miniaturas de Synology
    r.deshacer()
    assert peli.is_file() and os.path.realpath(enlace) == str(peli)


def test_serie_solo_carpetas_desde_la_coleccion(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    r = _listo(motor)
    ep = crear(base / "Series" / "TLOU" / "Season 2" / "The.Last.of.Us.S02E03.1080p.mkv")
    r.mirar([str(base / "Series")], "serie", "carpeta", "")
    i, = r.estado()["items"]
    assert i["ahora"] == os.path.join("The Last of Us (2023)", "Temporada 02", ep.name)
    r.aplicar([i["id"]])
    assert (base / "Series" / "The Last of Us (2023)" / "Temporada 02" / ep.name).is_file() and not (base / "Series" / "TLOU").exists()


def test_solo_el_nombre_a_otra_carpeta_y_lo_que_choca(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    r = _listo(motor)
    a = crear(base / "Peliculas" / "sueltas" / "Dune.Part.Two.2024.1080p.mkv")
    crear(base / "Peliculas" / "sueltas" / "Dune.Part.Two.2024.1080p.WEB.mkv", b"otra")
    otra = base / "Otra"
    otra.mkdir()
    r.mirar([str(a.parent)], "pelicula", "archivo", str(otra))
    estados = sorted(i["estado"] for i in r.estado()["items"])
    assert estados == ["choca", "listo"]                         # las dos quedarían igual: solo pasa una
    listo = next(i for i in r.estado()["items"] if i["estado"] == "listo")
    r.aplicar([i["id"] for i in r.estado()["items"]])
    assert (otra / "Dune - Parte dos (2024) - 1080p.mkv").is_file() and motor.repetidos.resultado["hechas"] == 1
    assert listo["id"] not in [i["id"] for i in r.estado()["items"]]


def test_corregir_y_lo_que_no_vale(entorno, tmp_path):  # noqa: F811
    base, descargas, motor, tarea = entorno
    r = _listo(motor)
    f = crear(base / "Peliculas" / "Cosa.Rara.1999.mkv")
    r.mirar([str(f)], "auto", "archivo", "")
    i, = r.estado()["items"]
    assert i["estado"] == "revisar", i["motivo"]
    nuevo = r.corregir(i["id"], {"tipo": "pelicula", "id": 1, "fuente": "tmdb"})
    assert nuevo["estado"] == "listo" and nuevo["ahora"] == "Dune (1984).mkv"
    with pytest.raises(operaciones.ErrorOperacion):
        r.mirar(["/etc/passwd"], "auto", "ambas", "")
    with pytest.raises(operaciones.ErrorOperacion):
        r.mirar([str(f)], "otra cosa", "ambas", "")
    with pytest.raises(operaciones.ErrorOperacion):
        r.aplicar([])
