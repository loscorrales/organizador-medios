"""Qué hacer, desde «Qué haría», con lo que ya existe o no está claro."""
import os

import pytest

from app.motor import Motor
from app.operaciones import ErrorOperacion
from tests.test_archivos import grande
from tests.test_motor import crear, entorno  # noqa: F401
from tests.test_torrents import ds, tarea_ds  # noqa: F401

NOMBRE = "Dune.Part.Two.2024.[V. Cine].[UHDRemux 2160p].mkv"


def test_edicion():
    assert Motor.edicion("El retorno del rey (2003) [V. Cine] [PROPER][UHDRemux 2160p HEVC]", "/P/R (2003)/R (2003).mkv") == "/P/R (2003)/R (2003) {edition-V. Cine}.mkv"
    assert Motor.edicion("Dune [UHDRemux 2160p HEVC]", "/P/D.mkv") == "/P/D {edition-2160p}.mkv"


def preparar(entorno, contenido=b"nueva"):
    base, descargas, motor, tarea = entorno
    nueva = crear(descargas / NOMBRE, contenido)
    destino = motor.preparar(tarea, str(nueva), os.path.getsize(nueva))["destino"]
    crear(type(base)(destino), b"la de antes")
    return base, descargas, motor, tarea, nueva, destino


def test_guardar_las_dos(entorno):  # noqa: F811
    base, descargas, motor, tarea, nueva, destino = preparar(entorno)
    assert motor.preparar(tarea, str(nueva), 5)["estado"] == "existe"
    item = motor.decidir(tarea, str(nueva), "las_dos")
    assert item["estado"] == "listo" and item["destino"].endswith("{edition-V. Cine}.mkv")
    assert motor.aplicar(tarea, [item])["hechos"] == 1 and os.path.isfile(destino) and os.path.isfile(item["destino"])


def test_sustituir(entorno):  # noqa: F811
    base, descargas, motor, tarea, nueva, destino = preparar(entorno)
    r = motor.decidir(tarea, str(nueva), "sustituir")
    assert r["quitado"] and not os.path.exists(destino)
    assert any(p.name.endswith("{edition-V. Cine}.mkv") for p in base.rglob("*.mkv"))
    assert motor.papelera.lista()


def test_ocultar(entorno):  # noqa: F811
    base, descargas, motor, tarea, nueva, destino = preparar(entorno)
    motor.decidir(tarea, str(nueva), "ocultar")
    assert not motor.vista_previa(tarea)["items"] and nueva.exists()


def test_eliminar_no_toca_lo_que_comparte_un_torrent(ds):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    f = crear(descargas / NOMBRE, b"12345")
    nas.tareas = [tarea_ds("1", "seeding", destino, (NOMBRE, 5))]
    with pytest.raises(ErrorOperacion, match="compartiendo"):
        motor.decidir(tarea, str(f), "eliminar")
    nas.tareas = []
    assert motor.decidir(tarea, str(f), "eliminar")["quitado"] and not f.exists()
    with pytest.raises(ErrorOperacion):
        motor.decidir(tarea, "/etc/passwd", "eliminar")


def test_con_su_nombre(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    f = grande(descargas / "Cosa.Rara.2010.mkv")
    item = motor.decidir(tarea, str(f), "nombre_original")
    assert item["estado"] == "listo" and item["destino"] == str(base / "Peliculas" / "Cosa.Rara.2010.mkv")
