"""Versión 2.15: buscar torrents, copia de los .torrent, buscador y aviso de versión."""
import io
import json
import os
import stat
import time
import zipfile

import pytest

from app.buscador import buscar
from app.operaciones import ErrorOperacion
from app.red import ErrorFuente
from app.respaldo import Respaldo
from app.tracker import interpretar
from app.version import Version, leer
from tests.test_archivos import con_tracker, esperar, grande
from tests.test_motor import crear, entorno  # noqa: F401
from tests.test_mover import del_tracker, poner_tracker
from tests.test_peliculas import cine  # noqa: F401
from tests.test_resembrar import torrent
from tests.test_servidor import cliente  # noqa: F401
from tests.test_torrents import ds, tarea_ds  # noqa: F401


def test_interpretar():
    assert interpretar("The Bear S03E02 1080p") == ("The Bear", {"seasonNumber": 3, "episodeNumber": 2}, "1080p")
    assert interpretar("Dune 4K") == ("Dune", {}, "2160p") and interpretar("Dark temporada 2") == ("Dark", {"seasonNumber": 2}, "")


def test_buscar_torrents(cine, monkeypatch):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    grande(base / "Peliculas" / "Irati (2022).mkv")
    analizar()
    serie = del_tracker("13", "Irati S01 1080p ES", 2, ("i.mkv", 7))
    t, falso = poner_tracker(motor, del_tracker("10", "Irati 1080p", 2, ("i.mkv", 5)), del_tracker("11", "Irati 2160p ES", 2, ("i.mkv", 9), resolucion="2160p"), serie)
    nas.tareas = [tarea_ds("1", "seeding", destino, ("i.mkv", 9))]
    c = motor.coleccion
    r = c.buscar_torrents("irati")["torrents"]
    assert [x["id"] for x in r] == ["11", "13", "10"] and [x["puesto"] for x in r] == [True, False, False]       # castellano y calidad, primero
    assert r[0]["tengo"] == ["1080p"] and r[1]["tengo"] == [] and "RSS" not in json.dumps(r)                      # la serie no es esa película
    assert [x["id"] for x in c.buscar_torrents("irati 4k")["torrents"]] == ["11"]
    for texto, pide in (("The Bear S03E02", {"name": "The Bear", "seasonNumber": "3", "episodeNumber": "2"}), ("https://www.imdb.com/es-es/title/tt0068646/", {"imdbId": "68646"}),
                        ("https://www.themoviedb.org/movie/238-x", {"tmdbId": "238"}), ("https://t.example/torrents/similar/1.238", {"tmdbId": "238", "categories[]": "1"})):
        c.buscar_torrents(texto)
        assert pide.items() <= falso.pedidos[-1].items(), texto
    t._get = lambda ruta, **k: {"data": del_tracker("77", "X", 2, ("i.mkv", 5))} if ruta == "/api/torrents/77" else {}
    assert [x["id"] for x in c.buscar_torrents("https://t.example/torrents/77")["torrents"]] == ["77"]
    n = len(falso.pedidos)
    for malo in ("https://otro.example/torrents/77", "4k", "", "https://t.example/torrents/78"):
        with pytest.raises(ErrorFuente):
            c.buscar_torrents(malo)
    assert len(falso.pedidos) == n                                            # a otra web no se le pregunta nada


def test_no_se_baja_dos_veces_ni_lo_que_no_cabe(cine, monkeypatch):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    puestos, datos = [], torrent("Peli.mkv", (None, b"12345"))
    motor.download_station().anadir = lambda d, a: puestos.append(a)
    nas.tareas = [tarea_ds("1", "seeding", destino, ("Peli.mkv", 5))]
    with pytest.raises(ErrorOperacion, match="ya está en Download Station"):
        motor.coleccion.anadir(datos)
    nas.tareas = []
    assert motor.coleccion.anadir(datos) == "Peli.mkv" and len(puestos) == 1
    monkeypatch.setattr(motor.mover, "_cabe", lambda *a: (_ for _ in ()).throw(ErrorOperacion("no cabe")))
    with pytest.raises(ErrorOperacion, match="no cabe"):
        motor.coleccion.anadir(datos)
    assert len(puestos) == 1


# ---- copia de los .torrent -------------------------------------------------
def test_copia_y_recuperacion(ds, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    servicio, puestos, pedidos = motor.download_station(), [], []
    contenido = {n: os.urandom(1000) * 3000 for n in ("a", "b", "c", "d")}
    fuentes = {n: torrent(f"{n}.mkv", (None, c)) for n, c in contenido.items()}
    servicio.fuente = lambda id_: (pedidos.append(id_), fuentes[id_])[1]
    servicio.anadir = lambda datos, d: puestos.append((datos, d))
    monkeypatch.setattr(motor.torrents, "custodiar", lambda *a, **k: "compartiendo")
    crear(descargas / "a.mkv", contenido["a"])                                   # sigue en su carpeta
    crear(base / "Peliculas" / "Otra cosa (2020).mkv", contenido["b"])           # solo en la biblioteca, con otro nombre
    t = lambda n: tarea_ds(n, "seeding", destino, (f"{n}.mkv", len(contenido[n])))  # noqa: E731
    nas.tareas = [t("a"), t("b"), t("c"), con_tracker(t("d"), "Torrent has been deleted.")]
    nas.tareas[0]["additional"]["detail"]["seedelapsed"] = 5000
    r, ahora = motor.respaldo, time.time()
    monkeypatch.setattr("app.respaldo.POR_PASADA", 3)
    assert r.revisar(ahora) == 3 and r.revisar(ahora) == 1 and r.revisar(ahora) == 0 and len(pedidos) == 4
    ficheros = [p for p in os.listdir(r.carpeta) if p.endswith(".torrent")]
    assert len(ficheros) == 4 and all(stat.S_IMODE(os.stat(os.path.join(r.carpeta, p)).st_mode) == 0o600 for p in ficheros)
    assert r.estado()["guardados"] == 4 and r.estado()["faltan"] == []
    assert sorted(zipfile.ZipFile(io.BytesIO(r.zip())).namelist()) == ["a.mkv.torrent", "b.mkv.torrent", "c.mkv.torrent", "d.mkv.torrent"]
    nas.tareas = []                                                              # Download Station pierde la lista
    motor.respaldo = r = Respaldo(motor)
    assert r.revisar(ahora + 999 * 86400) == 0 and len(r.fichas) == 4            # y no por eso se borran las copias
    faltan = r.estado()["faltan"]
    assert [f["titulo"] for f in faltan] == ["a.mkv", "b.mkv", "c.mkv"]          # el borrado del tracker no se ofrece
    assert r.lanzar([f["clave"] for f in faltan] + ["inventada"]) == 3
    esperar(motor)
    fin = motor.repetidos.resultado
    assert fin["hechas"] == 2 and "c.mkv" in fin["errores"][0] and {p[0] for p in puestos} == {fuentes["a"], fuentes["b"]}, fin
    assert (descargas / "b.mkv").samefile(base / "Peliculas" / "Otra cosa (2020).mkv") and motor.compartiendo.previos["a.mkv"] == 5000
    nas.tareas = [t("a")]
    r.olvidar("b.mkv")                                                           # lo has quitado tú
    assert [f["titulo"] for f in r.estado()["faltan"]] == ["c.mkv"]
    r.revisar(ahora + 100 * 86400)
    assert list(f["titulo"] for f in r.fichas.values()) == ["a.mkv"]


def test_copia_si_download_station_no_lo_da(ds):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    veces = []
    motor.download_station().fuente = lambda id_: (veces.append(1), (_ for _ in ()).throw(ErrorFuente("no")))[0]
    nas.tareas = [tarea_ds("1", "seeding", destino, ("a.mkv", 5))]
    assert [motor.respaldo.revisar(time.time()) for _ in range(6)] == [0] * 6 and len(veces) == 3      # no insiste siempre


# ---- buscador --------------------------------------------------------------
def test_buscar_en_todo(cine):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    a = grande(base / "Peliculas" / "Irati (2022).mkv", b"1")
    b = grande(base / "Peliculas4K" / "Irati (2022) 4K.mkv", b"2")
    grande(base / "Series" / "Dark (2017)" / "Dark - 1x01.mkv", b"3")
    (descargas / "irati.bd.mkv").symlink_to(a)
    nas.tareas = [tarea_ds("1", "seeding", destino, ("irati.bd.mkv", a.stat().st_size)), tarea_ds("2", "seeding", destino, ("Irati.2022.PERDIDA.mkv", 77)), tarea_ds("3", "seeding", destino, ("Otra.2020.mkv", 78))]
    sin_analizar = buscar(motor, "irati")
    assert sum(len(g["copias"]) for g in sin_analizar["grupos"]) == 2 and not any(c["conocida"] for g in sin_analizar["grupos"] for c in g["copias"])
    analizar()
    r = buscar(motor, "IRATI 2022")
    assert len(r["grupos"]) == 1, r
    g = r["grupos"][0]
    assert [c["ruta"] for c in g["copias"]] == [str(a), str(b)] and g["id"] == 2 and all(c["conocida"] for c in g["copias"])
    assert [t["id"] for t in g["copias"][0]["torrents"]] == ["1"] and g["copias"][1]["torrents"] == [] and [t["id"] for t in g["torrents"]] == ["2"]
    serie = buscar(motor, "dark")["grupos"]
    assert len(serie) == 1 and serie[0]["tipo"] == "serie" and buscar(motor, "x")["grupos"] == [] and buscar(motor, "nada de nada")["grupos"] == []


# ---- versión e instalación en el móvil -------------------------------------
def test_aviso_de_version(monkeypatch):
    texto = "# N\n\n## 2.16.0\n\n- Uno\n- Dos\n\n## 2.15.10\n\n- Tres\n\n## 2.15.2\n\n- Vieja\n"
    assert leer(texto, "2.15.2") == {"version": "2.16.0", "cambios": ["Uno", "Dos", "Tres"]}
    assert leer(texto, "2.16.0") is None and leer(texto, "3.0.0") is None and leer("<html>", "1.0.0") is None
    veces, ajustes = [], {"avisar_version": True}
    monkeypatch.setattr("app.version.pedir", lambda *a, **k: (veces.append(1), "## 99.0.0\n- X".encode())[1])
    v = Version(type("C", (), {"get": lambda s, c, d=None: ajustes.get(c, d)})())
    v.revisar(1e9)
    v.revisar(1e9 + 100)
    assert len(veces) == 1 and v.nueva["version"] == "99.0.0"
    ajustes["avisar_version"] = False
    v.revisar(2e9)
    assert v.nueva is None and len(veces) == 1


def test_novedades_al_dia():
    from app import __version__
    with open(os.path.join(os.path.dirname(__file__), "..", "NOVEDADES.md"), encoding="utf-8") as f:
        assert leer(f.read(), "0.0.1")["version"] == __version__


def test_rutas_de_la_2_15(cliente):  # noqa: F811
    web, _ = cliente
    for ruta in ("/api/encontrar?texto=x", "/api/torrents/copia", "/api/torrents/copia.zip"):
        assert web("GET", ruta)[0] == 401
    web("POST", "/api/primera-vez", {"contrasena": "secreta12"})
    assert web("GET", "/api/encontrar?texto=algo")[1]["grupos"] == [] and web("GET", "/api/torrents/copia")[1]["configurado"] is False
    assert web("GET", "/api/torrents/copia.zip")[0] == 200 and web("POST", "/api/torrents/copia/recuperar", {"claves": []})[0] == 400
    assert web("POST", "/api/torrents/copia/recuperar", {"claves": ["../../x"]})[0] == 409
    assert web("PUT", "/api/ajustes", {"avisar_version": False})[0] == 200
    assert web("GET", "/api/torrents/buscar?texto=dune")[0] == 409                # sin tracker, lo dice
    assert web("GET", "/api/resumen")[1]["nueva"] is None
    manifiesto = web("GET", "/estaticos/app.webmanifest")[1]
    assert all(web("GET", i["src"])[0] == 200 for i in manifiesto["icons"])
