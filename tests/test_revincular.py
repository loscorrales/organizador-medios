"""Versión 2.17: varios trackers, enlaces con su torrent y torrents sin semillas."""
import json
import os

import pytest

from app import operaciones
from app.configuracion import Configuracion
from app.descargas import Torrent
from app.red import ErrorFuente
from app.tracker import Tracker, Trackers
from tests.test_archivos import esperar
from tests.test_motor import crear, entorno  # noqa: F401
from tests.test_mover import TrackerFalso, del_tracker
from tests.test_resembrar import torrent
from tests.test_servidor import cliente  # noqa: F401
from tests.test_torrents import ds, tarea_ds  # noqa: F401

MB = 1024 * 1024


def varios(**listas):
    """{nombre: [torrents]} → (Trackers, {nombre: TrackerFalso})"""
    falsos = {n: TrackerFalso(*lista) for n, lista in listas.items()}
    t = Trackers([(n, n.upper(), Tracker(f"{n}.example", "SECRETA", descargar=f)) for n, f in falsos.items()])
    return t, falsos


def test_varios_trackers_a_la_vez():
    t, falsos = varios(uno=[del_tracker("10", "Dune 1080p", 2, ("d.mkv", 5))], dos=[del_tracker("10", "Dune 2160p", 2, ("e.mkv", 9), resolucion="2160p")])
    assert {(x["id"], x["tracker"]) for x in t.encontrar("dune")} == {("uno-10", "UNO"), ("dos-10", "DOS")}
    bajados = []
    for clave, _, x in t.lista:
        x._archivo = lambda enlace, clave=clave: bajados.append(clave) or b"x"
    falsos["dos"].lista[0]["attributes"]["download_link"] = "https://dos.example/d/10"
    t.bajar("dos-10")
    assert bajados == ["dos"]
    falsos["uno"].lista[0]["attributes"]["download_link"] = "https://dos.example/d/10"          # cada clave, solo a su tracker
    with pytest.raises(ErrorFuente, match="válido"):
        t.bajar("uno-10")
    with pytest.raises(ErrorFuente, match="ya no está"):
        t.bajar("tres-10")
    assert [x["id"] for x in t.encontrar("https://dos.example/torrents/10")] == ["dos-10"]
    t.lista[0][2]._descargar = lambda *a: (_ for _ in ()).throw(ErrorFuente("caído"))
    assert [x["id"] for x in t.buscar(fresco=True, name="dune")] == ["dos-10"]                  # si uno falla, valen los demás
    t.lista[1][2]._descargar = t.lista[0][2]._descargar
    with pytest.raises(ErrorFuente, match="caído"):
        t.buscar(fresco=True, name="dune")
    with pytest.raises(ErrorFuente, match="Añade"):
        Trackers([]).buscar(name="x")


def test_se_conserva_el_tracker_de_antes(tmp_path):
    (tmp_path / "ajustes.json").write_text("{}")
    nombre = os.path.basename(Configuracion(str(tmp_path)).ruta)
    (tmp_path / nombre).write_text(json.dumps({"tracker_url": "https://t.example", "tracker_token": "CLAVE"}))
    c = Configuracion(str(tmp_path))
    assert [(t["url"], t["token"], t["nombre"]) for t in c.get("trackers")] == [("https://t.example", "CLAVE", "t.example")]
    assert c.get("usar_trackers") is True and Configuracion(str(tmp_path / "nueva")).get("usar_trackers") is False
    assert "CLAVE" not in json.dumps(c.publicos()) and c.publicos()["trackers"][0]["token_puesta"] is True
    t = Trackers([("t1", "x", Tracker("t.example", "S", descargar=TrackerFalso(del_tracker("10", "Dune", 2, ("d.mkv", 5)))))])
    t.lista[0][2]._archivo = lambda e: b"bien"
    assert t.bajar("10") == b"bien"                                                             # lo hallado con versiones anteriores sigue valiendo


def test_minimo_de_cada_tracker(ds):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    motor.config.actualizar({"ds_dias_minimos": 7, "trackers": [{"id": "a", "nombre": "A", "url": "https://uno.example", "token": "x", "dias": 2}, {"id": "b", "nombre": "B", "url": "https://dos.org", "token": "x", "dias": None}]})

    def pendiente(url):
        t = tarea_ds("1", "seeding", destino, ("a.mkv", 5))
        t["additional"]["tracker"] = [{"url": url, "status": "Success"}]
        t = Torrent(t)
        assert "CLAVE" not in str(vars(t))
        return motor.torrents.pendiente(t) // 86400
    assert pendiente("https://announce.uno.example/CLAVE/announce") == 2 and pendiente("https://dos.org/CLAVE") == 7 and pendiente("udp://otro.net/CLAVE") == 7


@pytest.fixture
def taller(ds, monkeypatch):  # noqa: F811
    """Descargas con enlaces rotos y un tracker que conoce sus torrents."""
    base, descargas, motor, tarea, nas, destino = ds
    contenido = {n: os.urandom(1000) * (23000 if n == "c" else 22000) for n in "abc"}
    fuentes = {"10": torrent("a.mkv", (None, contenido["a"])), "11": torrent("b.mkv", (None, contenido["b"])), "12": torrent("c.mkv", (None, contenido["c"]))}
    t, falsos = varios(uno=[del_tracker(i, f"Peli {n}", 2, (f"{n}.mkv", len(contenido[n])), semillas=s) for i, n, s in (("10", "a", 5), ("11", "b", 0), ("12", "c", 1))])
    for _, _, x in t.lista:
        x.bajar = lambda id_: fuentes[id_]
    motor.tracker = lambda: t
    puestos = []
    motor.download_station().anadir = lambda datos, d: puestos.append(datos)
    motor.download_station().reanudar = lambda ids: puestos.append(("sigue", *ids))
    monkeypatch.setattr(motor.torrents, "custodiar", lambda *a, **k: "compartiendo")
    return base, descargas, motor, nas, destino, contenido, fuentes, puestos, falsos["uno"]


def test_enlace_roto_con_su_torrent(taller):
    base, descargas, motor, nas, destino, contenido, fuentes, puestos, falso = taller
    crear(base / "Peliculas" / "Con otro nombre (2020).mkv", contenido["a"])            # nadie sabe que es «a.mkv»
    (descargas / "a.mkv").symlink_to("/no/existe/a.mkv")
    (descargas / "nadie.mkv").symlink_to("/no/existe/nadie.mkv")
    r = motor.revincular
    antes = {p["origen"]: p for p in r.problemas()}
    assert not antes[str(descargas / "a.mkv")]["accion"] and not antes[str(descargas / "a.mkv")]["torrent"]
    r.detectar()
    esperar(motor)
    assert motor.repetidos.resultado["hechas"] == 1 and {os.path.basename(p["origen"]): bool(p["torrent"]) for p in r.problemas()} == {"a.mkv": True, "nadie.mkv": False}
    n = len(falso.pedidos)
    r.detectar()
    esperar(motor)
    assert len(falso.pedidos) == n                                                      # no pregunta dos veces lo mismo
    assert r.reparar([str(descargas / "a.mkv"), str(descargas / "nadie.mkv")], "auto") == 1
    esperar(motor)
    assert motor.repetidos.resultado["hechas"] == 1 and puestos == [fuentes["10"]], motor.repetidos.resultado
    assert (descargas / "a.mkv").samefile(base / "Peliculas" / "Con otro nombre (2020).mkv")
    assert [os.path.basename(p["origen"]) for p in r.problemas()] == ["nadie.mkv"]


def test_si_no_se_puede_el_enlace_queda_como_estaba(taller):
    base, descargas, motor, nas, destino, contenido, fuentes, puestos, falso = taller
    crear(base / "Peliculas" / "Parecida (2020).mkv", contenido["b"])                    # mismo tamaño, otro contenido
    (descargas / "a.mkv").symlink_to("/no/existe/a.mkv")
    motor.revincular.detectar()
    esperar(motor)
    motor.revincular.reparar([str(descargas / "a.mkv")], "auto")
    esperar(motor)
    assert motor.repetidos.resultado["hechas"] == 0 and "no es igual" in motor.repetidos.resultado["errores"][0] and not puestos
    assert os.readlink(descargas / "a.mkv") == "/no/existe/a.mkv"


def test_si_el_torrent_sigue_en_download_station_no_se_repite(taller):
    base, descargas, motor, nas, destino, contenido, fuentes, puestos, falso = taller
    crear(base / "Peliculas" / "Con otro nombre (2020).mkv", contenido["a"])
    (descargas / "a.mkv").symlink_to("/no/existe/a.mkv")
    nas.tareas = [tarea_ds("7", "error", destino, ("a.mkv", len(contenido["a"])))]
    motor.revincular.detectar()
    esperar(motor)
    motor.revincular.reparar([str(descargas / "a.mkv")], "auto")
    esperar(motor)
    assert puestos == [("sigue", "7")] and (descargas / "a.mkv").samefile(base / "Peliculas" / "Con otro nombre (2020).mkv"), motor.repetidos.resultado


def test_torrents_sin_semillas(taller):
    base, descargas, motor, nas, destino, contenido, fuentes, puestos, falso = taller
    for n in "ab":
        crear(base / "Peliculas" / f"Mía {n} (2020).mkv", contenido[n])
    r = motor.revincular
    r.buscar_semillas()
    esperar(motor)
    assert [t["id"] for t in r.faltos()] == ["uno-11"] and {"dead", "dying"} <= {c for p in falso.pedidos for c in p}      # «a» tiene 5 semillas y «c» no la tengo
    with pytest.raises(operaciones.ErrorOperacion):
        r.compartir(["uno-10"], "auto")
    assert r.compartir(["uno-11"], "auto") == 1
    esperar(motor)
    assert puestos == [fuentes["11"]] and (descargas / "b.mkv").samefile(base / "Peliculas" / "Mía b (2020).mkv"), motor.repetidos.resultado
    nas.tareas = [tarea_ds("1", "seeding", destino, ("b.mkv", len(contenido["b"])))]
    assert r.faltos() == []


def test_recorrer_paginas():
    pedidos = []

    def responde(url, cabeceras, datos=None):
        pedidos.append(url)
        n = len(pedidos)
        return {"data": [del_tracker(str(n), "X", 2, ("x", 5))], "links": {"next": f"https://malo.example/otra?page={n + 1}" if n < 3 else None}}
    t = Tracker("t.example", "S", descargar=responde)
    assert [x["id"] for x in t.recorrer(10, dead=1)] == ["1", "2", "3"] and all(u.startswith("https://t.example/api/") and "dead=1" in u for u in pedidos)
    pedidos.clear()
    assert len(list(t.recorrer(2, dead=1))) == 2


def test_web_de_trackers(cliente, monkeypatch):  # noqa: F811
    web, _ = cliente
    web("POST", "/api/primera-vez", {"contrasena": "secreta12"})
    usados = []
    monkeypatch.setattr(Tracker, "probar", lambda s: usados.append((s.url, s.token)) or "ok")
    assert web("POST", "/api/trackers", {"url": "", "token": "x"})[0] == 400
    assert web("POST", "/api/trackers", {"url": "uno.example", "token": "CLAVE1"})[0] == 200 and web("POST", "/api/trackers", {"url": "dos.example", "token": "CLAVE2", "nombre": "Dos", "dias": "3"})[0] == 200
    assert web("POST", "/api/trackers", {"url": "https://uno.example/", "token": "z"})[0] == 400
    codigo, a = web("GET", "/api/ajustes")
    assert [(t["nombre"], t["dias"], t["token_puesta"]) for t in a["trackers"]] == [("uno.example", None, True), ("Dos", 3, True)] and "CLAVE" not in json.dumps(a)
    id_ = a["trackers"][0]["id"]
    assert web("POST", "/api/trackers", {"id": id_, "url": "https://uno.example", "nombre": "Uno"})[0] == 200 and usados[-1] == ("https://uno.example", "CLAVE1")
    n = len(usados)
    assert web("POST", "/api/trackers", {"id": id_, "url": "https://otro.example"})[0] == 400 and len(usados) == n        # la clave no viaja a otra web
    web("PUT", "/api/ajustes", {"trackers": []})
    assert web("GET", "/api/resumen")[1]["tracker"] is False and web("POST", "/api/enlaces/detectar", {})[0] == 409     # apagado: no se consulta nada
    assert web("GET", "/api/torrents/buscar?texto=dune")[0] == 409
    web("PUT", "/api/ajustes", {"usar_trackers": True})
    assert len(web("GET", "/api/ajustes")[1]["trackers"]) == 2 and web("GET", "/api/resumen")[1]["tracker"] is True
    assert web("DELETE", f"/api/trackers/{id_}", {})[0] == 200 and len(web("GET", "/api/ajustes")[1]["trackers"]) == 1
    assert web("GET", "/api/enlaces")[1] == {"problemas": [], "tracker": True} and web("GET", "/api/semillas")[1]["torrents"] == []
    assert web("POST", "/api/enlaces/reparar", {"origenes": ["/etc/passwd"]})[0] == 409 and web("POST", "/api/semillas/compartir", {"ids": ["x"]})[0] == 409
