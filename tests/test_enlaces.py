import errno
import os

import pytest

from app import operaciones
from app.configuracion import Configuracion
from app.operaciones import ErrorOperacion
from tests.test_motor import crear, entorno  # noqa: F401


def sin(errno_):
    def falla(*_, **__):
        raise OSError(errno_, os.strerror(errno_))
    return falla


def test_si_no_hay_enlace_no_se_mueve(tmp_path, monkeypatch):
    origen, destino = crear(tmp_path / "D" / "a.mkv"), tmp_path / "P" / "b.mkv"
    monkeypatch.setattr(os, "symlink", sin(errno.EPERM))
    for enlace_duro in (True, False):
        if not enlace_duro:
            monkeypatch.setattr(os, "link", sin(errno.EPERM))
        with pytest.raises(ErrorOperacion, match="no se ha movido nada"):
            operaciones.aplicar(str(origen), str(destino), "mover_y_enlazar")
        assert origen.read_bytes() == b"video" and not origen.is_symlink() and not destino.exists()
        assert os.listdir(tmp_path / "D") == ["a.mkv"]


def test_entre_discos(tmp_path, monkeypatch):
    origen, destino = crear(tmp_path / "D" / "a.mkv"), tmp_path / "P" / "b.mkv"
    real = os.rename
    monkeypatch.setattr(os, "link", sin(errno.EXDEV))
    monkeypatch.setattr(os, "rename", lambda a, b: real(a, b) if os.path.dirname(a) == os.path.dirname(b) else sin(errno.EXDEV)())
    assert operaciones.aplicar(str(origen), str(destino), "enlace_duro", "mover_y_enlazar") == "mover_y_enlazar"
    assert origen.is_symlink() and origen.read_bytes() == b"video" and os.listdir(tmp_path / "P") == ["b.mkv"]
    otro = crear(tmp_path / "D" / "c.mkv")
    with pytest.raises(ErrorOperacion):
        operaciones.aplicar(str(otro), str(tmp_path / "P" / "c.mkv"), "enlace_duro")
    assert otro.exists()


def test_enlace_relativo_aguanta_otro_montaje(tmp_path):
    origen, destino = crear(tmp_path / "Disco5" / "D" / "a.mkv"), tmp_path / "Disco5" / "P" / "b.mkv"
    operaciones.aplicar(str(origen), str(destino), "mover_y_enlazar")
    assert os.readlink(origen) == "../P/b.mkv"
    os.rename(tmp_path / "Disco5", tmp_path / "otra-ruta")
    assert (tmp_path / "otra-ruta" / "D" / "a.mkv").read_bytes() == b"video"
    assert operaciones.texto_enlace("/volume5/Disco5/D/a", "/volume1/Disco1/P/a") == "/volume1/Disco1/P/a"


def test_los_subtitulos_del_torrent_tambien_se_quedan(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    tarea = motor.config.guardar_tarea({**tarea, "modo": "mover_y_enlazar"})
    video, sub = crear(descargas / "Dune" / "Dune.Part.Two.2024.mkv"), crear(descargas / "Dune" / "Dune.Part.Two.2024.es.srt", b"s")
    nfo = crear(descargas / "Dune" / "x.nfo", b"n")
    assert motor.ejecutar(tarea)["hechos"] == 1
    assert video.is_symlink() and video.read_bytes() == b"video" and sub.is_symlink() and sub.read_bytes() == b"s" and nfo.exists()
    motor.deshacer(motor.historial.lista()[0]["id"])
    assert not video.is_symlink() and not sub.is_symlink() and sub.read_bytes() == b"s"


def test_reparar_rotos_perdidos_y_convertir(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    tarea = motor.config.guardar_tarea({**tarea, "modo": "mover_y_enlazar"})
    video = crear(descargas / "Dune" / "Dune.Part.Two.2024.mkv")
    motor.ejecutar(tarea)
    op = motor.historial.lista()[0]
    assert [p["estado"] for p in motor.revisar_enlaces()] == ["acceso_directo"]

    # Falta por completo, como tras el fallo de la versión 2.0.
    os.remove(video)
    os.rmdir(descargas / "Dune")
    p = motor.revisar_enlaces()[0]
    assert (p["estado"], p["accion"], p["destino"]) == ("falta", "enlace_duro", op["destino"])

    # Un enlace de FileBot, hecho con el disco montado en otra ruta.
    serie = crear(base / "Series" / "Dark" / "Dark - S01E01.mkv", b"otro video")
    ajeno = descargas / "Dark.S01E01.mkv"
    os.symlink("/volumeX/Series/Dark/Dark - S01E01.mkv", ajeno)
    perdido = descargas / "Nada.mkv"
    os.symlink("/volumeX/Series/Nada.mkv", perdido)
    r = {p["origen"]: p for p in motor.revisar_enlaces()}
    assert r[str(ajeno)]["destino"] == str(serie) and r[str(ajeno)]["estado"] == "roto"
    assert r[str(perdido)]["accion"] is None

    assert motor.reparar_enlaces([str(video), str(ajeno), str(perdido), "/etc/passwd"]) == {"hechos": 2, "errores": []}
    assert os.path.samefile(video, op["destino"]) and not video.is_symlink()
    assert os.path.samefile(ajeno, serie) and not ajeno.is_symlink()
    assert [p["origen"] for p in motor.revisar_enlaces()] == [str(perdido)]
    # Ahora son archivos normales en Descargas: no hay que volver a ordenarlos.
    assert motor.vista_previa(tarea)["items"] == []
    assert motor.historial.operacion(op["id"])["modo"] == "enlace_duro"
    motor.deshacer(op["id"])
    assert video.read_bytes() == b"video" and not os.path.exists(op["destino"])


def test_no_repara_si_la_pelicula_ha_cambiado(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    tarea = motor.config.guardar_tarea({**tarea, "modo": "mover_y_enlazar"})
    video = crear(descargas / "Dune.Part.Two.2024.mkv")
    motor.ejecutar(tarea)
    os.remove(video)
    crear(type(base)(motor.historial.lista()[0]["destino"]), b"otra version distinta")
    p = motor.revisar_enlaces()[0]
    assert p["accion"] is None and "ha cambiado" in p["motivo"]


def test_migra_copiar_si_falla(tmp_path):
    c = Configuracion(str(tmp_path))
    assert c.guardar_tarea({"nombre": "a", "copiar_si_falla": True})["si_no_enlace"] == "copiar"
    t = c.guardar_tarea({"nombre": "b", "copiar_si_falla": True, "si_no_enlace": "error"})
    assert t["si_no_enlace"] == "error" and "copiar_si_falla" not in t
