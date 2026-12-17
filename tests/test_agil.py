import os
import threading
import time

import pytest

from app.analizador import es_extra
from app.instantanea import Instantanea
from app.planificador import Planificador
from tests.test_motor import crear, entorno  # noqa: F401
from tests.test_ocultas import operaciones_borrar, serie, tareas
from tests.test_torrents import ds, tarea_ds  # noqa: F401


def test_instantanea():
    veces, paso = [], threading.Event()
    paso.set()

    def calcular():
        paso.wait(5)
        veces.append(1)
        return {"n": len(veces)}
    v = Instantanea(calcular, 0.05)
    assert v.dar("a") == {"n": 1, "actualizando": False} == v.dar("a")
    time.sleep(0.06)
    assert v.dar("a") == {"n": 1, "actualizando": True}              # lo último, al momento
    v._hilo and v._hilo.join()
    assert v.dar("a")["n"] == 2 and v.dar("b")["n"] == 3             # otra situación: se calcula
    paso.clear()
    time.sleep(0.06)
    assert v.dar("b")["actualizando"]
    hilo = v._hilo
    time.sleep(0.05)
    v.olvidar()                                                      # lo que se estaba calculando ya no vale
    paso.set()
    hilo.join()
    assert v._valor is None and v.dar("b", esperar=False) is None
    v._hilo.join()
    assert v.dar("b")["n"] == 5


def test_instantanea_no_esconde_los_errores():
    falla = []

    def calcular():
        if falla:
            raise ValueError("caído")
        return {}
    v = Instantanea(calcular, 0)
    v.dar()
    falla.append(1)
    v.dar()
    time.sleep(0.05)
    with pytest.raises(ValueError):
        v.dar()


@pytest.mark.parametrize("ruta, extra", [
    ("/d/Dune.2021.1080p.mkv", False), ("/d/Dune (2021)-trailer.mkv", True), ("/d/Dune.2021.Tráiler.mp4", True), ("/d/Dune/Extras/Entrevista.mkv", True),
    ("/d/Dune/Featurettes/x.mkv", True), ("/d/Extras.S01E02.mkv", False), ("/d/Extras/Extras.S01E02.mkv", False), ("/d/Trailer.Park.Boys.The.Movie.2006.mkv", False),
    ("/d/The.Sample.Man.2019.mkv", False), ("/d/Dune.2021.sample.mkv", True), ("/d/Dune.2021.Making.Of.mkv", True)])
def test_traileres_y_extras(ruta, extra):
    assert es_extra(ruta, "/d") is extra


def test_ordenar_iso(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    iso = crear(descargas / "Dune.Part.Two.2024.2160p.iso")
    crear(descargas / "Dune.Part.Two.2024-trailer.mkv")
    assert motor.vista_previa(tarea)["items"] == []                  # sin carpeta para ellos, como siempre
    (base / "ISO").mkdir()
    tarea = motor.config.guardar_tarea({**tarea, "destino_iso": str(base / "ISO"), "modo": "mover_y_enlazar"})
    motor.ejecutar(tarea)
    assert iso.is_symlink() and os.path.realpath(iso).startswith(str(base / "ISO")) and iso.read_bytes() == b"video"


def test_lo_que_movio_la_app_no_se_vuelve_a_leer(ds, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    caps = serie(base, descargas)
    nas.tareas = [tareas(destino)]
    rutas = [descargas / "Dark.S01" / "e1.mkv", descargas / "Dark.S01" / "Extras" / "e2.mkv"]
    for r, c in zip(rutas, caps):
        motor.historial.enlace_reparado(str(r), str(c), "mover_y_enlazar", c.stat().st_size)
    leidos = []
    monkeypatch.setattr(motor.gestor(), "fuente", lambda i: leidos.append(i) or b"")
    motor.config.guardar_tarea({**tarea, "modo": "mover_y_enlazar"})
    motor.config.actualizar({"ocultar_carpetas": True})
    operaciones_borrar(descargas / "Dark.S01")
    motor.torrents.vigilar()
    assert not leidos and all(os.path.samefile(r, c) for r, c in zip(rutas, caps))
    os.utime(caps[0], (time.time() + 99, time.time() + 99))          # tocado después: hay que leerlo
    assert not motor.historial.intacto(str(rutas[0]), str(caps[0]), caps[0].stat().st_size)


def test_un_parado_se_ve_en_un_minuto(ds):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    crear(descargas / "x.mkv")
    nas.tareas = [tarea_ds("1", "seeding", destino, ("x.mkv", 5))]
    p = Planificador(motor.config, motor.historial, motor)
    p.mantener(1e9)
    nas.tareas[0]["status"] = "finished"
    p.mantener(1e9 + 30)
    assert nas.reanudadas == []
    p.mantener(1e9 + 61)
    assert nas.reanudadas == ["1"] and nas.tareas[0]["status"] == "seeding"


@pytest.mark.parametrize("ajustes, texto", [
    ({"seeding_interval": -1, "seeding_ratio": 0, "max_upload_rate": 30000, "enable_seeding_auto_remove": False}, None),
    ({"seeding_interval": 0, "seeding_ratio": 0, "max_upload_rate": 0}, "en cuanto termina"),
    ({"seeding_interval": 120, "seeding_ratio": 100}, "antes de lo que pide"), ({"seeding_interval": -1, "max_upload_rate": 20}, "20 KB/s"), ({}, None)])
def test_ajustes_de_download_station(ds, monkeypatch, ajustes, texto):  # noqa: F811
    motor = ds[2]
    motor.config.actualizar({"ds_dias_minimos": 7})
    monkeypatch.setattr(motor.gestor(), "ajustes_bt", lambda: ajustes)
    avisos = motor.torrents.revisar_gestor()
    assert (texto in avisos[0] if texto else avisos == [])
