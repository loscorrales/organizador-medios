import calendar
import json
import os
import time

import pytest

from app import vigia
from app.operaciones import ErrorOperacion
from app.planificador import Planificador
from app.red import ErrorFuente
from tests.test_motor import crear, entorno  # noqa: F401
from tests.test_servidor import cliente  # noqa: F401
from tests.test_torrents import ds, tarea_ds  # noqa: F401


def a_las(h, m=0):
    return time.mktime((2026, 5, 5, h, m, 0, 0, 0, -1))


def test_subida_segun_la_hora_y_plex(ds, monkeypatch):  # noqa: F811
    motor, puestas = ds[2], []
    monkeypatch.setattr(motor.gestor(), "limitar_subida", lambda kb: puestas.append(kb) or True)
    plex = type("P", (), {"configurado": True, "n": 0, "viendo": lambda s: s.n})()
    monkeypatch.setattr(motor, "plex", lambda: plex)
    motor.ritmo.revisar(a_las(12))
    assert puestas == []                                             # apagado de serie
    motor.config.actualizar({"ritmo_activo": True, "ritmo_dia": 10, "ritmo_noche": 0, "ritmo_desde": "23:30", "ritmo_hasta": "08:00", "ritmo_plex": 2.5})
    for hora in (a_las(12), a_las(12, 2), a_las(23, 31), a_las(23, 59)):
        motor.ritmo.revisar(hora)
    assert puestas == [10000, 0]                                     # solo cuando cambia
    plex.n = 1
    motor.ritmo.revisar(a_las(23, 59) + 120)
    plex.n = 0
    motor.ritmo.revisar(a_las(23, 59) + 240)
    assert puestas == [10000, 0, 2500, 0]
    monkeypatch.setattr(motor.gestor(), "limitar_subida", lambda kb: False)
    motor.ritmo.revisar(a_las(12) + 86400)
    assert "administradora" in motor.ritmo.error


def test_modo_lite_apaga_de_verdad(ds, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    hechas = []
    for quien, que in ((motor.torrents, "vigilar"), (motor.torrents, "vistazo"), (motor.espacio, "discos"), (motor.version, "revisar"), (motor.resumen, "revisar"),
                       (motor.ritmo, "revisar"), (motor.deseos, "revisar"), (motor.respaldo, "revisar"), (motor.copias, "revisar"), (motor, "aprender_rutas")):
        monkeypatch.setattr(quien, que, lambda *a, q=que, n=type(quien).__name__: hechas.append(f"{n}.{q}") or [])
    p = Planificador(motor.config, motor.historial, motor)
    motor.config.actualizar({"modo_lite": True, "telegram_botones": True, "telegram_token": "x", "telegram_chat": "1"})
    p.mantener(1e9)
    assert hechas == ["Copias.revisar"] and not motor.botones.activo
    motor.config.actualizar({"modo_lite": False})
    p.mantener(1e9 + 700)
    assert len(hechas) > 8


def test_buscar_en_casa(ds):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    a, b = crear(base / "Peliculas" / "Dune (2021).mkv", b"a" * 9), crear(base / "Peliculas" / "Dune 4K.mkv", b"b" * 11)
    e = crear(base / "Series" / "Dune La profecía 1x01.mkv", b"c" * 7)
    nas.tareas = [tarea_ds("1", "seeding", destino, ("x.mkv", 11))]
    media = {"resolucion": "1080p"}
    motor.peliculas.archivos = {str(a): {"titulo": "Dune", "anio": 2021, "tamano": 9, "media": media}, str(b): {"titulo": "Dune", "anio": 2021, "tamano": 11, "media": media},
                                "/no/esta.mkv": {"titulo": "Dune", "anio": 1984, "tamano": 1, "media": {}}}
    motor.series.archivos = {str(e): {"titulo": "Dune La profecía", "anio": None, "temporada": 1, "episodios": [1], "tamano": 7}}
    r = motor.casa.buscar("dune")["titulos"]
    assert [t["titulo"] for t in r] == ["Dune", "Dune La profecía"] and [c["comparte"] for c in r[0]["copias"]] == [False, True]
    assert r[1]["temporadas"]["1"]["episodios"] == 1 and [t["tipo"] for t in motor.casa.buscar("profecia DUNE")["titulos"]] == ["serie"]
    assert motor.casa.buscar("  ")["titulos"] == [] == motor.casa.buscar("otra")["titulos"]


def suyo(nombre, **k):
    return {"id": "a-1", "nombre": nombre, "tamano": 5, "resolucion": "2160p", "semillas": 3, "serie": False, "castellano": True, **k}


def test_lista_de_deseos(ds, monkeypatch):  # noqa: F811
    motor, enviados, bajados, hay = ds[2], [], [], []
    tracker = type("T", (), {"configurado": True, "buscar": lambda s, fresco=False, **f: [t for t in hay if t["serie"] == ("seasonNumber" in f)]})()
    monkeypatch.setattr(motor, "tracker", lambda: tracker)
    monkeypatch.setattr(motor.novedades, "enviar", lambda t, **k: enviados.append(t))
    monkeypatch.setattr(motor.coleccion, "bajar", lambda i, n: bajados.append(i))
    d = motor.deseos
    d.anadir({"tmdb": 7, "titulo": "Dune <3", "calidad": "2160p", "bajar": True})
    for malo in ({"tmdb": 7, "titulo": "x"}, {"tmdb": 0, "titulo": "x"}, {"tmdb": 8, "titulo": "x", "calidad": "9K"}):
        with pytest.raises(ErrorOperacion):
            d.anadir(malo)
    assert not d.activo
    d.revisar(1e9)
    assert d._hilo is None                                           # con los trackers apagados no trabaja
    motor.config.actualizar({"usar_trackers": True})
    hay[:] = [suyo("a", resolucion="1080p"), suyo("b", castellano=False), suyo("c", semillas=0)]
    assert d.activo and d.mirar() == []
    hay.append(suyo("Dune 2160p"))
    d._mirado = 0
    d.revisar(1e9)
    d._hilo and d._hilo.join()
    assert bajados == ["a-1"] and "Dune &lt;3: se está bajando" in enviados[0] and d.mirar() == []
    assert type(d)(motor).lista[0]["hallado"]["bajado"]              # se guarda
    d.quitar(d.lista[0]["id"])
    assert d.lista == []


def test_temporadas_completas(ds, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    nas.tareas = [tarea_ds(str(i), "seeding", destino, (f"Dark.S02E0{i}.1080p.mkv", i)) for i in (1, 2, 3)] + [tarea_ds("9", "seeding", destino, ("Otra.S01E01.mkv", 5))]
    motor.series.fichas = {"dark": {"id": 70523}}
    pedidos = []
    tracker = type("T", (), {"configurado": True, "buscar": lambda s, fresco=False, **f: pedidos.append(f) or [suyo("Dark S02E04 1080p", serie=True), suyo("Dark S02 [PACK]", serie=True)]})()
    monkeypatch.setattr(motor, "tracker", lambda: tracker)
    d = motor.deseos
    assert len(d.mirar_temporadas()) == 1 and d.temporadas[0]["nombre"] == "Dark S02 [PACK]" and d.temporadas[0]["sueltos"] == 3
    assert pedidos == [{"tmdbId": 70523, "seasonNumber": 2}] and d.mirar_temporadas() == []
    d.quitar(d.temporadas[0]["clave"])
    assert d.mirar_temporadas() == [] and len(pedidos) == 1          # descartada: no se vuelve a proponer


def test_a_que_ritmo_se_llena(ds):  # noqa: F811
    e, hoy = ds[2].espacio, int(time.time() // 86400)
    d = {"rutas": ["/x"], "libre": 400}
    e.diario = {"/x": {str(hoy - 10): 1000}}
    e._apuntar([d])
    assert d["se_llena"] == 6 and type(e)(ds[2]).diario["/x"][str(hoy)] == 400
    e.diario = {"/x": {str(hoy - 1): 1000}}
    e._apuntar([d])
    assert d["se_llena"] is None


def test_regla_de_la_mejor_version(ds, monkeypatch):  # noqa: F811
    p, pedidos = ds[2].peliculas, []
    version = lambda i, duda, accion: {"id": i, "criterio": {"duda": duda, "acciones": {"/a": "dejar", "/b": accion}}}  # noqa: E731
    monkeypatch.setattr(p, "estado", lambda: {"versiones": [version("1", "", "quitar"), version("2", "Duran distinto.", "quitar"), version("3", "", "dejar")]})
    monkeypatch.setattr(p, "quitar", lambda x: pedidos.extend(x) or len(x))
    assert p._regla_versiones() == 0 and pedidos == []
    ds[2].config.actualizar({"regla_versiones": True})
    assert p._regla_versiones() == 1 and [x["id"] for x in pedidos] == ["1"]


def test_resumen_de_lo_subido(ds):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    nas.tareas = [tarea_ds("1", "seeding", destino, ("x.mkv", 5 * 1024 ** 3))]
    assert not any("Subido" in x for x in motor.resumen._ratio())
    nas.tareas[0]["additional"]["transfer"]["size_uploaded"] += 7 * 1024 ** 3
    assert "Subido esta semana: 7 GB" in motor.resumen._ratio()[0]


def test_modo_familia(cliente):  # noqa: F811
    web, _ = cliente
    web("POST", "/api/primera-vez", {"contrasena": "secreta12"})
    a = web("PUT", "/api/ajustes", {"familia": True})[1]
    ruta, galleta, web.galleta = f"/familia/{a['familia_clave']}", web.galleta, None
    codigo, html = web("GET", ruta)
    assert codigo == 200 and "Lo nuevo en casa".encode() in html and web("GET", ruta + "x")[0] == 404 == web("GET", "/familia/")[0]
    web.galleta = galleta
    web("PUT", "/api/ajustes", {"familia": False})
    assert web("GET", ruta)[0] == 404
    assert web("PUT", "/api/ajustes", {"ritmo_dia": "12,5", "ritmo_desde": "23:00"})[1]["ritmo_dia"] == 12.5
    assert web("PUT", "/api/ajustes", {"ritmo_desde": "25:00"})[0] == 400 == web("PUT", "/api/ajustes", {"ritmo_dia": "mucho"})[0]


def test_familia_no_ensena_rutas():
    from app.familia import pagina
    ahora = calendar.timegm((2026, 5, 5, 12, 0, 0))
    op = lambda t, f, e="hecho": {"estado": e, "titulo": t, "tipo": "pelicula", "fecha": f, "destino": "/volume2/secreto"}  # noqa: E731
    html = pagina([op("<Dune>", ahora), op("<Dune>", ahora), op("Rota", ahora, "error"), op("Ayer", ahora - 86400)], ahora)
    assert html.count("&lt;Dune&gt;") == 1 and "secreto" not in html and "Rota" not in html and "Hoy" in html


def test_vigia(tmp_path, monkeypatch):
    avisos, responde = [], [False]
    monkeypatch.setattr(vigia, "responde", lambda u: responde[0])
    monkeypatch.setattr(vigia.avisos, "telegram", lambda t, c, x: avisos.append(x))
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path))
    (tmp_path / "ajustes.json").write_text(json.dumps({"telegram_token": "t", "telegram_chat": "1"}))
    n = 0
    for _ in range(8):
        n = vigia.vuelta("x", n)
    assert len(avisos) == 1 and "no responde" in avisos[0]
    responde[0] = True
    assert vigia.vuelta("x", n) == 0 and "vuelve" in avisos[1] and vigia.vuelta("x", 2) == 0 and len(avisos) == 2
    os.remove(tmp_path / "ajustes.json")
    vigia.avisar("x")
