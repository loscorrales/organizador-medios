import os
import time

import pytest

from app import operaciones
from app.acceso import Sesiones
from app.descargas import Torrent
from app.operaciones import ErrorOperacion
from tests.test_motor import crear, entorno  # noqa: F401
from tests.test_resembrar import VIDEO, NASNuevo, listo, torrent  # noqa: F401
from tests.test_torrents import GRANDE, ds, tarea_ds  # noqa: F401

MITAD = 60 * 1024 * 1024


def grande(ruta, semilla=b"a", tamano=MITAD):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "wb") as f:
        f.write(semilla)
        f.truncate(tamano)
    return ruta


def envejecer(carpeta, monkeypatch):
    real = time.time
    monkeypatch.setattr("app.limpieza.time.time", lambda: real() + 2 * 86400)


def esperar(motor):
    with motor.repetidos._turno:
        pass


def con_tracker(t, *estados):
    t["additional"]["tracker"] = [{"status": e, "url": "https://tracker/CLAVE"} for e in estados]
    return t


@pytest.mark.parametrize("estados, esperado", [
    (["Success"], "bien"), ([""], ""), ([], ""), (["InfoHash not found."], "borrado"), (["Torrent has been deleted."], "borrado"),
    (["Connection timed out"], "error"), (["Host not found"], "error"), (["InfoHash not found.", "Success"], "bien"),
    (["InfoHash not found.", "Connection failed"], "error")])
def test_que_dice_el_tracker(estados, esperado):
    t = Torrent(con_tracker(tarea_ds("1", "seeding", "x", ("a", 5)), *estados))
    assert t.tracker == esperado and "CLAVE" not in str(t.a_dict())


def test_eliminar_solo_lo_que_no_tiene_arreglo(ds):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    quitadas = []
    motor.gestor().quitar = lambda id_: quitadas.append(id_)
    (descargas / "perdido.mkv").symlink_to("/no/existe.mkv")
    crear(descargas / "bien.mkv")
    crear(descargas / "muerto.mkv")
    grande(base / "Peliculas" / "Hallada.mkv", tamano=GRANDE)
    nas.tareas = [tarea_ds("1", "seeding", destino, ("perdido.mkv", 99)), tarea_ds("2", "seeding", destino, ("bien.mkv", 5)),
                  con_tracker(tarea_ds("3", "seeding", destino, ("muerto.mkv", 5)), "Torrent has been deleted."),
                  tarea_ds("4", "seeding", destino, ("hallable.mkv", GRANDE))]
    r = motor.torrents.quitar(["1", "2", "3", "4", "99"])
    assert quitadas == ["1", "3"] and r["hechos"] == 2 and len(r["errores"]) == 3
    assert not os.path.lexists(descargas / "perdido.mkv") and (descargas / "muerto.mkv").exists()


def test_dice_si_tienes_el_archivo(ds):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    borrado = lambda *a, **k: con_tracker(tarea_ds(*a, **k), "InfoHash not found.")  # noqa: E731
    dura = grande(base / "Peliculas" / "Dune (2021).mkv", b"1", GRANDE)
    os.link(dura, descargas / "dura.mkv")
    blanda = grande(base / "Peliculas" / "Alien (1979).mkv", b"2", GRANDE + 1)
    (descargas / "blanda.mkv").symlink_to(blanda)
    grande(descargas / "suelta.mkv", b"3", GRANDE + 2)
    movida = grande(base / "Peliculas" / "Movida (2001).mkv", b"4", GRANDE + 3)
    nas.tareas = [borrado("1", "seeding", destino, ("dura.mkv", GRANDE)), borrado("2", "seeding", destino, ("blanda.mkv", GRANDE + 1)),
                  borrado("3", "seeding", destino, ("suelta.mkv", GRANDE + 2)), borrado("4", "seeding", destino, ("movida.mkv", GRANDE + 3)),
                  borrado("5", "seeding", destino, ("Dune.2021.2160p-X.mkv", GRANDE + 4)), tarea_ds("6", "seeding", destino, ("nada.mkv", GRANDE + 5)),
                  borrado("7", "downloading", destino, ("bajando.mkv", GRANDE), bajado=.4)]
    v = {t["id"]: t for t in motor.torrents.lista()["problemas"]}
    assert {i: (t["archivo"]["estado"], t["archivo"]["donde"]) for i, t in v.items()} == {
        "1": ("tienes", str(dura)), "2": ("tienes", str(blanda)), "3": ("descargas", str(descargas / "suelta.mkv")),
        "4": ("tienes", str(movida)), "5": ("otra", str(dura)), "6": ("no", ""), "7": ("medias", "")}
    assert v["4"]["eliminable"] and not v["4"]["rescatable"]


def test_rehace_el_enlace_si_mueves_la_pelicula(listo):  # noqa: F811
    base, descargas, motor, nas, nuevo, custodias = listo
    largo = VIDEO * 22                                     # más de 20 MB: lo que se busca en los discos
    a = crear(base / "Peliculas" / "Dune.mkv", largo)
    (descargas / "d.mkv").symlink_to(a)
    crear(base / "Archivo" / "otra.mkv", os.urandom(len(largo)))       # mismo tamaño, otra película
    nas.tareas = [tarea_ds("1", "hash_checking", os.path.relpath(descargas, base), ("d.mkv", len(largo)))]
    motor.gestor().fuente = lambda id_: torrent("d.mkv", (None, largo))
    assert motor.torrents.vigilar() == []
    movida = base / "Archivo" / "Cine" / "Dune.mkv"
    movida.parent.mkdir()
    a.rename(movida)
    motor.torrents._discos = (0, {})
    avisos = motor.torrents.vigilar()
    assert len(avisos) == 1 and "Enlace rehecho" in avisos[0] and (descargas / "d.mkv").samefile(movida)


def test_no_rehace_nada_si_quitaste_la_descarga(listo):  # noqa: F811
    base, descargas, motor, nas, nuevo, custodias = listo
    grande(base / "Peliculas" / "Dune.mkv")
    nas.tareas = [tarea_ds("1", "seeding", os.path.relpath(descargas, base), ("d.mkv", MITAD))]
    motor.torrents.vigilar()
    assert not os.path.lexists(descargas / "d.mkv")


def test_recarga_solo_los_atascados_y_se_rinde(listo, monkeypatch):  # noqa: F811
    base, descargas, motor, nas, nuevo, custodias = listo
    crear(descargas / "a.mkv")
    t = tarea_ds("1", "error", os.path.relpath(descargas, base), ("a.mkv", 5))
    t["status_extra"] = {"error_detail": "torrent_duplicate"}
    nas.tareas, veces = [t], []
    monkeypatch.setattr(motor.torrents, "recargar", lambda id_: veces.append(id_))
    motor.config.actualizar({"ds_recargar_solo": False})
    motor.torrents.vigilar()
    assert not veces
    motor.config.actualizar({"ds_recargar_solo": True})
    for _ in range(5):
        motor.torrents.vigilar()
    assert veces == ["1", "1"]


def test_limpiar_descargas(ds, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    with pytest.raises(ErrorOperacion, match="ningún torrent"):
        motor.limpieza.revisar()
    peli = grande(base / "Peliculas" / "Dune.mkv", b"dune")
    os.link(peli, descargas / "dune.enlazada.mkv")
    grande(descargas / "dune.copia.mkv", b"dune")
    grande(descargas / "unica.mkv", b"nadie mas")
    grande(descargas / "renombrada.iso", b"iso", MITAD + 7)            # es lo que le falta al torrent 3
    crear(descargas / "restos" / "info.nfo")
    crear(descargas / "libro.epub")
    (descargas / "viejo.mkv").symlink_to(peli)
    grande(descargas / "usada.mkv", b"dune")
    crear(descargas / "Pack" / "e1.mkv")
    crear(descargas / "Pack" / "extra.nfo")
    nas.tareas = [tarea_ds("1", "paused", destino, ("usada.mkv", MITAD)), tarea_ds("2", "seeding", destino, ("Pack/e1.mkv", 5), titulo="Pack"),
                  tarea_ds("3", "seeding", destino, ("falta.iso", MITAD + 7))]
    assert [r["nombre"] for r in motor.limpieza.revisar()] == ["dune.enlazada.mkv", "viejo.mkv"]          # lo reciente, no
    envejecer(descargas, monkeypatch)
    v = {r["nombre"]: r for r in motor.limpieza.revisar()}
    assert {n: r["tipo"] for n, r in v.items()} == {"dune.enlazada.mkv": "copia", "dune.copia.mkv": "copia", "unica.mkv": "unica",
                                                    "restos": "restos", "libro.epub": "unica", "viejo.mkv": "enlace"}
    assert v["dune.enlazada.mkv"]["libera"] == 0 and v["dune.copia.mkv"]["libera"] == MITAD
    motor.limpieza.borrar([r["ruta"] for r in v.values()] + [str(descargas / "usada.mkv"), str(descargas / "Pack")])
    esperar(motor)
    r = motor.repetidos.resultado
    assert r["hechas"] == 4 and r["liberado"] == MITAD and len(r["errores"]) == 4
    assert sorted(os.listdir(descargas)) == ["Pack", "libro.epub", "renombrada.iso", "unica.mkv", "usada.mkv"] and peli.exists()
    for malo in (str(peli), str(descargas), str(descargas / "Pack" / "e1.mkv"), "/etc/passwd"):
        with pytest.raises(ErrorOperacion):
            motor.limpieza.borrar([malo], unicas=True)
    motor.limpieza.borrar([str(descargas / "unica.mkv")], unicas=True)
    esperar(motor)
    assert not (descargas / "unica.mkv").exists()
    unica = next(c for c in motor.papelera.lista() if c["nombre"] == "unica.mkv")
    motor.papelera.restaurar(unica["id"])
    assert (descargas / "unica.mkv").exists()


def test_no_da_por_repetido_lo_que_difiere_en_un_byte(ds, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    grande(base / "Peliculas" / "a.mkv", b"x")
    b = grande(descargas / "b.mkv", b"x")
    with open(b, "r+b") as f:
        f.seek(1_000_000)          # entre dos fragmentos de la huella rápida
        f.write(b"!")
    nas.tareas = [tarea_ds("1", "seeding", destino, ("otro.mkv", 5))]
    envejecer(descargas, monkeypatch)
    motor.limpieza.borrar([str(b)])
    esperar(motor)
    assert b.exists() and "no es idéntico" in motor.repetidos.resultado["errores"][0]


def test_repetidas(ds):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    P = base / "Peliculas"
    limpia, punto = grande(P / "Dune.mkv", b"1"), grande(P / "Dune.1.mkv", b"1")
    os.link(punto, descargas / "dune.torrent.mkv")                    # la usa un torrent
    halo, halo2 = grande(P / "Halo.mkv", b"2"), grande(base / "Series" / "Halo.mkv", b"2")
    (descargas / "halo.torrent.mkv").symlink_to(halo2)
    os.link(halo, P / "Halo otro nombre.mkv")                         # enlace duro: no es una repetida
    grande(P / "Distinta.mkv", b"3")
    motor.repetidos.buscar()
    esperar(motor)
    g = motor.repetidos.grupos
    assert len(g) == 2 and all(len(x["copias"]) == 2 for x in g)
    dune = next(x for x in g if "Dune" in x["copias"][0])
    assert dune["copias"] == [str(limpia), str(punto)]
    inodo = os.stat(punto).st_ino
    motor.repetidos.borrar([{"id": dune["id"], "conservar": str(limpia)},
                            {"id": next(x["id"] for x in g if x is not dune), "conservar": str(halo)}])
    esperar(motor)
    assert {k: v for k, v in motor.repetidos.resultado.items() if k != "fase"} == {
        "hechas": 2, "liberado": 0, "errores": [], "texto": "2 quitadas · en la papelera"} and motor.repetidos.grupos == []
    cosas = {c["origen"]: c for c in motor.papelera.lista()}              # cada una volvería al sitio de la que se quitó
    assert set(cosas) == {str(punto), str(halo2)} and not list(P.glob("*.vieja"))
    assert motor.papelera.restaurar(cosas[str(punto)]["id"]) == str(punto) and punto.read_bytes() == limpia.read_bytes()
    punto.unlink()
    assert not punto.exists() and os.stat(limpia).st_ino == inodo == os.stat(descargas / "dune.torrent.mkv").st_ino
    assert not halo2.exists() and (descargas / "halo.torrent.mkv").samefile(halo)
    with pytest.raises(ErrorOperacion, match="Vuelve a buscar"):
        motor.repetidos.borrar([{"id": dune["id"], "conservar": "/etc/passwd"}])


def test_quitar_copia_se_niega_si_no_es_igual(ds):  # noqa: F811
    base, descargas, motor, *_ = ds
    a, b = grande(base / "Peliculas" / "a.mkv", b"1"), grande(base / "Peliculas" / "b.mkv", b"2")
    with pytest.raises(ErrorOperacion, match="no son idénticas"):
        motor.repetidos.quitar_copia(str(a), str(b))
    os.link(a, base / "Peliculas" / "c.mkv")
    with pytest.raises(ErrorOperacion, match="mismo archivo"):
        motor.repetidos.quitar_copia(str(a), str(base / "Peliculas" / "c.mkv"))
    assert a.exists() and b.exists() and operaciones


def test_la_sesion_sobrevive_al_reinicio(tmp_path):
    ruta = str(tmp_path / "s.json")
    token = Sesiones(ruta).crear()
    otra = Sesiones(ruta)
    assert otra.valida(token) and token not in open(ruta).read() and os.stat(ruta).st_mode & 0o777 == 0o600
    otra.cerrar_todas()
    assert not Sesiones(ruta).valida(token)


def test_repetidas_no_depende_del_orden_del_disco(ds, monkeypatch):  # noqa: F811
    base, descargas, motor, *_ = ds
    P = base / "Peliculas"
    halo = grande(P / "Halo.mkv", b"2")
    os.link(halo, P / "Halo otro nombre.mkv")
    grande(base / "Series" / "Halo.1.mkv", b"2")
    andar = os.walk
    for orden in (False, True):
        monkeypatch.setattr("app.repetidos.os.walk", lambda b, o=orden: ((r, d, sorted(f, reverse=o)) for r, d, f in andar(b)))
        motor.repetidos.buscar()
        esperar(motor)
        assert motor.repetidos.grupos[0]["copias"] == [str(halo), str(base / "Series" / "Halo.1.mkv")]


def test_carpetas_vacias_de_series(ds, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    cap = crear(base / "Series" / "Dark" / "Dark - S01E01.mkv")
    for c in ("Dark.S01/Extras", "Vieja.S02/Season 2/Subs", "Vieja.S02/@eaDir", "Compartiendo", "Bajando.S03", "Con.nfo", "Dark.S04/Sample"):
        (descargas / c).mkdir(parents=True)
    os.symlink(cap, descargas / "Dark.S01" / "e1.mkv")                 # File Station la enseña vacía, pero comparte
    crear(descargas / "Con.nfo" / "a.nfo")
    os.symlink(cap, descargas / "Dark.S04" / "suelto.mkv")
    nas.tareas = [tarea_ds("1", "seeding", destino, ("e1.mkv", 5), titulo="Dark.S01"),
                  tarea_ds("2", "waiting", "Otra/parte", ("Bajando.S03/e.mkv", 5), titulo="Bajando.S03")]
    assert motor.limpieza.vacias() == []                               # recién creadas, no
    envejecer(descargas, monkeypatch)
    assert [os.path.relpath(r, descargas) for r in motor.limpieza.vacias()] == ["Dark.S01/Extras", "Dark.S04/Sample", "Vieja.S02"]
    assert not any(r["nombre"] == "Vieja.S02" for r in motor.limpieza.revisar())
    assert motor.limpieza.borrar_vacias() == 3 and motor.limpieza.vacias() == []
    assert sorted(os.listdir(descargas)) == ["Bajando.S03", "Compartiendo", "Con.nfo", "Dark.S01", "Dark.S04"]
    assert (descargas / "Dark.S01" / "e1.mkv").is_symlink() and cap.exists()
