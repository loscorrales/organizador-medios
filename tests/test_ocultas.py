import os

from app.ocultas import OCULTA
from tests.test_motor import crear, entorno  # noqa: F401
from tests.test_resembrar import VIDEO, listo, torrent  # noqa: F401
from tests.test_torrents import GRANDE, ds, tarea_ds  # noqa: F401


def serie(base, descargas, nombre="Dark.S01", absoluto=False):
    (descargas / nombre / "Extras").mkdir(parents=True)
    caps = [crear(base / "Series" / "Dark" / f"{nombre} {i}.mkv", bytes([i]) * (GRANDE + i)) for i in (1, 2)]
    for c, r in zip(caps, (descargas / nombre / "e1.mkv", descargas / nombre / "Extras" / "e2.mkv")):
        r.symlink_to(c if absoluto else os.path.relpath(c, r.parent))
    return caps


def tareas(destino, nombre="Dark.S01", estado="seeding"):
    return tarea_ds(nombre, estado, destino, ("e1.mkv", GRANDE + 1), ("Extras/e2.mkv", GRANDE + 2), titulo=nombre)


def test_ocultar(ds):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    caps = serie(base, descargas) + serie(base, descargas, "Abs.S01", True)
    serie(base, descargas, "Con.nfo")
    crear(descargas / "Con.nfo" / "a.nfo")
    serie(base, descargas, "Bajando")
    crear(descargas / "Dark.S01" / "@eaDir" / "mini.jpg")
    nas.tareas = [tareas(destino), tareas(destino, "Abs.S01"), tareas(destino, "Con.nfo"), tareas(destino, "Bajando", "hash_checking")]
    assert motor.ocultas.avanzar() == 0 and not (descargas / OCULTA).exists()          # apagado, no toca nada
    assert motor.ocultas.avanzar(probar=True) == 1 and motor.ocultas.avanzar() == 0
    motor.config.actualizar({"ocultar_carpetas": True})
    assert motor.ocultas.avanzar() == 1 and motor.ocultas.avanzar() == 0
    visibles = [n for n in os.listdir(descargas) if not os.path.islink(descargas / n) and not n.startswith(".")]
    assert sorted(visibles) == ["Bajando", "Con.nfo"]
    for n, (a, b) in (("Dark.S01", caps[:2]), ("Abs.S01", caps[2:])):
        assert os.path.samefile(descargas / n / "e1.mkv", a) and os.path.samefile(descargas / n / "Extras" / "e2.mkv", b)
    assert os.readlink(descargas / "Dark.S01") == ".enlaces/Dark.S01" and sorted(os.listdir(descargas / OCULTA)) == ["Abs.S01", "Dark.S01"]
    d = motor.torrents.lista()
    assert len(d["compartiendo"]) == 3 and d["problemas"] == []
    assert "Dark.S01" not in [r["nombre"] for r in motor.limpieza.revisar()] and motor.limpieza.vacias() == []
    nas.tareas = nas.tareas[1:]                                     # se quita el torrent y se limpia Descargas
    os.remove(descargas / "Dark.S01")
    motor.ocultas.avanzar()
    assert os.listdir(descargas / OCULTA) == ["Abs.S01"] and all(c.exists() for c in caps)
    nas.tareas = []
    motor.ocultas.avanzar()
    assert os.listdir(descargas / OCULTA) == ["Abs.S01"]            # una lista vacía puede ser un fallo


def test_si_borras_la_carpeta_se_rehace_sin_verse(ds, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    monkeypatch.setattr(motor.torrents, "_contenido", lambda *a: True)
    motor.config.guardar_tarea({**tarea, "modo": "mover_y_enlazar"})
    caps = serie(base, descargas)
    nas.tareas = [tareas(destino)]
    motor.torrents.vigilar()
    borrar = lambda: operaciones_borrar(descargas / "Dark.S01")  # noqa: E731
    motor.config.actualizar({"ds_recargar_solo": False})
    borrar()
    motor.torrents.vigilar()
    assert not (descargas / "Dark.S01").exists()                    # apagado, no
    motor.config.actualizar({"ds_recargar_solo": True, "ocultar_carpetas": True})
    avisos = motor.torrents.vigilar()
    assert len(avisos) == 1 and "rehecho" in avisos[0] and (descargas / "Dark.S01").is_symlink()
    assert os.path.samefile(descargas / "Dark.S01" / "e1.mkv", caps[0]) and os.path.samefile(descargas / "Dark.S01" / "Extras" / "e2.mkv", caps[1])
    assert (descargas / "Dark.S01" / "e1.mkv").is_symlink() and motor.torrents.vigilar() == []
    operaciones_borrar(descargas / OCULTA)                          # aunque borres la oculta
    assert "rehecho" in motor.torrents.vigilar()[0] and os.path.samefile(descargas / "Dark.S01" / "e1.mkv", caps[0])
    nas.tareas = []                                                 # quitado del gestor: ya no se rehace
    operaciones_borrar(descargas / OCULTA)
    motor.torrents.vigilar()
    assert not (descargas / OCULTA).exists()


def operaciones_borrar(ruta):
    import shutil
    shutil.rmtree(ruta)


def test_una_tanda_espera_su_turno(ds, monkeypatch):  # noqa: F811
    import threading
    base, descargas, motor, tarea, nas, destino = ds
    monkeypatch.setattr(motor.torrents, "_contenido", lambda *a: True)
    serie(base, descargas)
    nas.tareas = [tareas(destino)]
    operaciones_borrar(descargas / "Dark.S01")
    motor._lock.acquire()
    threading.Timer(0.5, motor._lock.release).start()
    assert motor.torrents.vincular_varios(["Dark.S01"], "acceso_directo") == 1
    with motor.repetidos._turno:
        pass
    assert motor.repetidos.resultado["errores"] == [] and (descargas / "Dark.S01" / "e1.mkv").is_symlink()
