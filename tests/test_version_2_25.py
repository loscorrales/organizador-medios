"""Versión 2.25: velocidad, estabilidad, «lo borré yo», reglas de limpieza y cross-seed."""
import json
import logging
import os
import time
import types

import pytest

from app import recorrido, red
from app.cruzado import limpio
from app.descargas import DownloadStation
from app.guardian import Guardian
from app.operaciones import ErrorOperacion
from app.red import Corte, ErrorFuente
from app.servidor import RegistroEnMemoria
from tests.test_archivos import esperar, grande
from tests.test_motor import crear, entorno  # noqa: F401
from tests.test_peliculas import cine  # noqa: F401
from tests.test_torrents import NAS, ds, tarea_ds  # noqa: F401


# ---- velocidad -------------------------------------------------------------------
def test_si_no_contesta_no_se_le_espera_cada_vez(monkeypatch, caplog):
    llamadas = []

    def pedir(*a, **k):
        llamadas.append(1)
        raise ErrorFuente("No se pudo conectar con Download Station.")
    monkeypatch.setattr("app.descargas.pedir", pedir)
    d = DownloadStation("nas:5000", "yo", "secreta")
    with caplog.at_level(logging.WARNING):
        for _ in range(5):
            with pytest.raises(ErrorFuente):
                d.torrents()
    assert len(llamadas) == 1 and sum("no responde" in r.message for r in caplog.records) == 1
    d.corte.hasta = 0                                                      # pasado el rato, se vuelve a probar
    with pytest.raises(ErrorFuente):
        d.torrents()
    assert len(llamadas) == 2


def test_corte_se_cierra_cuando_vuelve(caplog):
    c = Corte("X")
    c.resultado(ErrorFuente("No se pudo conectar con X."))
    with pytest.raises(ErrorFuente, match="no responde"):
        c.antes()
    c.hasta = 0
    with caplog.at_level(logging.INFO):
        c.resultado(None)
    assert not c.caido and "vuelve a responder" in caplog.text
    c.resultado(ErrorFuente("X no acepta la clave."))                       # un error de verdad no lo corta
    c.antes()


def test_preguntas_a_la_vez_comparten_la_lista():
    nas = NAS(tarea_ds("1", "seeding", "D", ("a.mkv", 5)))
    pedidas = []
    d = DownloadStation("nas:5000", "yo", "secreta", descargar=lambda u, c, x: pedidas.append(x) or nas(u, c, x))
    d.FRESCO = 4
    d.torrents(fresco=True)
    antes = len(pedidas)
    d.torrents(fresco=True)
    d.torrents(fresco=True)
    assert len(pedidas) == antes
    d._lista = (time.monotonic() - 5, d._lista[1])
    d.torrents(fresco=True)
    assert len(pedidas) == antes + 1


def test_recorrido_aprovecha_lo_que_no_cambia(tmp_path):
    recorrido.olvidar()
    crear(tmp_path / "a" / "x.mkv", b"12345")
    crear(tmp_path / "b" / "y.mkv")
    crear(tmp_path / ".oculta" / "z.mkv")
    primera = sorted(r for r, *_ in recorrido.archivos(str(tmp_path), {".mkv"}))
    vistas = recorrido.estadistica["aprovechadas"]
    assert primera == sorted([str(tmp_path / "a" / "x.mkv"), str(tmp_path / "b" / "y.mkv")])
    assert sorted(r for r, *_ in recorrido.archivos(str(tmp_path), {".mkv"})) == primera
    assert recorrido.estadistica["aprovechadas"] >= vistas + 3
    time.sleep(0.01)
    crear(tmp_path / "a" / "nuevo.mkv")
    assert str(tmp_path / "a" / "nuevo.mkv") in [r for r, *_ in recorrido.archivos(str(tmp_path), {".mkv"})]
    descargas = [r for r, *_ in recorrido.archivos(str(tmp_path), {".mkv"}, siempre=(str(tmp_path / "b"),))]
    assert len(descargas) == 3


# ---- estabilidad -------------------------------------------------------------------
def test_registro_sobrevive_al_reinicio_y_junta_repetidos(tmp_path):
    ruta = str(tmp_path / "registro.jsonl")
    r = RegistroEnMemoria(ruta=ruta)
    log = logging.getLogger("prueba-registro")
    log.addHandler(r)
    log.setLevel(logging.INFO)
    try:
        for _ in range(5):
            log.warning("Download Station no responde")
        log.info("otra cosa")
    finally:
        log.removeHandler(r)
    assert [x["texto"] for x in r.lineas] == ["Download Station no responde", "otra cosa"] and r.lineas[0]["veces"] == 5
    assert [x["texto"] for x in RegistroEnMemoria(ruta=ruta).lineas] == ["Download Station no responde", "otra cosa"]
    with open(ruta, "a", encoding="utf-8") as f:
        f.write("basura\n")
    assert len(RegistroEnMemoria(ruta=ruta).lineas) == 2


def test_registro_rota_al_crecer(tmp_path):
    ruta = str(tmp_path / "r.jsonl")
    r = RegistroEnMemoria(ruta=ruta)
    r.TOPE = 200
    for i in range(30):
        r.emit(logging.LogRecord("x", logging.INFO, "", 0, f"línea {i}", None, None))
    assert os.path.getsize(ruta) < 400 and os.path.exists(ruta + ".1")


class Falso:
    def __init__(self, latido):
        self.latido, self.parado, self.arrancado = latido, False, False

    def is_alive(self):
        return True

    def parar(self):
        self.parado = True

    def start(self):
        self.arrancado = True


def test_guardian_releva_al_colgado_y_al_final_reinicia(caplog):
    creados, salidas = [], []

    def crear_p():
        creados.append(Falso(0))
        return creados[-1]
    motor = types.SimpleNamespace(salud=types.SimpleNamespace(comprobar=lambda: []))
    g = Guardian(crear_p, motor, salir=salidas.append)
    ahora = 10_000
    creados[0].latido = ahora - 60
    g.revisar(ahora)
    assert len(creados) == 1                                          # late bien
    with caplog.at_level(logging.ERROR):
        g.revisar(ahora + 3600)
    assert len(creados) == 2 and creados[0].parado and creados[1].arrancado and "sin responder" in caplog.text
    g.revisar(ahora + 7200)
    g.revisar(ahora + 9000)
    assert salidas == [3]


def test_comprobacion_dice_lo_que_falta(ds):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    assert motor.salud.comprobar() == []
    os.rmdir(base / "Series")
    nas.caido = True
    textos = [p["texto"] for p in motor.salud.comprobar()]
    assert any("Series" in t and "no existe" in t for t in textos) and any("Download Station" in t for t in textos)


# ---- «lo borré yo» ---------------------------------------------------------------------
def test_olvidar_lo_que_ya_no_esta(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    tarea = motor.config.guardar_tarea({**tarea, "modo": "mover_y_enlazar"})
    f = crear(descargas / "Dune.Part.Two.2024.1080p.mkv")
    motor.ejecutar(tarea)
    os.remove(next((base / "Peliculas").rglob("Dune*.mkv")))
    os.remove(f)
    falta = [p for p in motor.revisar_enlaces() if p["estado"] == "falta"]
    assert len(falta) == 1
    assert motor.olvidar_enlaces(["/no/existe", falta[0]["origen"]]) == 1
    assert not [p for p in motor.revisar_enlaces() if p["estado"] == "falta"]


# ---- reglas de limpieza -------------------------------------------------------------------
def test_regla_sin_condiciones_no_vale(entorno):  # noqa: F811
    with pytest.raises(ErrorOperacion, match="al menos una"):
        entorno[2].reglas.guardar({"nombre": "Todo"})


def test_regla_coge_solo_la_peor_y_la_quita_sin_cortar_el_torrent(cine):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    vieja = grande(base / "Peliculas" / "Irati (2022).mkv", b"1")
    nueva = grande(base / "Peliculas4K" / "Irati (2022) 4K.mkv", b"2")
    (descargas / "irati.mkv").symlink_to(vieja)
    analizar()
    r = motor.reglas.guardar({"nombre": "Peores", "hay_mejor": True})
    assert motor.reglas.lista()[0]["texto"] == "tienes otra versión mejor"
    c = motor.reglas.mirar(r["id"])
    assert [x["ruta"] for x in c] == [str(vieja)]
    assert motor.reglas.mirar(motor.reglas.guardar({**r, "hay_mejor": False, "mas_de_gb": 500})["id"]) == []
    motor.reglas.mirar(motor.reglas.guardar({**r, "hay_mejor": True})["id"])
    with pytest.raises(ErrorOperacion):
        motor.reglas.aplicar(r["id"], [str(nueva)])                      # solo lo que la regla ha cogido
    assert motor.reglas.aplicar(r["id"], [str(vieja)]) == 1
    esperar(motor)
    assert not vieja.exists() and nueva.exists() and (descargas / "irati.mkv").read_bytes()[:1] == b"1"


def test_regla_nocturna(cine):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    vieja = grande(base / "Peliculas" / "Irati (2022).mkv", b"1")
    grande(base / "Peliculas4K" / "Irati (2022) 4K.mkv", b"2")
    analizar()
    motor.reglas.guardar({"nombre": "Noche", "hay_mejor": True, "accion": "papelera"})
    cuatro = time.mktime((2026, 3, 10, 4, 10, 0, 0, 0, -1))
    motor.reglas.revisar(cuatro - 3600)
    assert vieja.exists()
    motor.reglas.revisar(cuatro)
    esperar(motor)
    assert not vieja.exists()


# ---- cross-seed -------------------------------------------------------------------------
def test_titulo_limpio():
    assert limpio("Dune.Part.Two.2024.2160p.UHD.BluRay.mkv") == "Dune Part Two 2024"
    assert limpio("The Bear S03 1080p WEB") == "The Bear"


def test_cross_seed_encuentra_solo_lo_identico(ds, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    t = tarea_ds("1", "seeding", destino, ("Dune.2024.mkv", 500), titulo="Dune.2024.mkv")
    t["additional"]["tracker"] = [{"status": "Success", "url": "https://uno.example/announce/CLAVE"}]
    nas.tareas = [t]
    preguntado = []

    def buscar(**f):
        preguntado.append(f)
        return [{"id": "7", "nombre": "Dune 2024 2160p", "tamano": 500, "archivos": [("Dune.2024.mkv", 500)], "semillas": 3},
                {"id": "8", "nombre": "Dune 2024 otra", "tamano": 501, "archivos": [], "semillas": 9}]
    otro = types.SimpleNamespace(buscar=buscar)
    suyo = types.SimpleNamespace(buscar=lambda **f: pytest.fail("no se busca en el suyo"))
    motor.tracker = lambda: types.SimpleNamespace(lista=[("a", "Uno", suyo), ("b", "Dos", otro)])
    monkeypatch.setattr(motor.torrents, "tracker_de", lambda x: {"id": "a"})
    c = motor.cruzado
    assert c.posible
    c.buscar()
    esperar(motor)
    assert [x["id"] for x in c.encontrados] == ["b-7"] and preguntado == [{"name": "Dune 2024"}]
    c.buscar()
    esperar(motor)
    assert len(preguntado) == 1                                         # no se repite en dos semanas
    c.descartar(["b-7"])
    assert not motor.cruzado.encontrados
    motor.tracker = lambda: types.SimpleNamespace(lista=[("a", "Uno", suyo)])
    with pytest.raises(ErrorOperacion, match="dos trackers"):
        c.buscar()


def test_iso_repetidas(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    a = grande(base / "ISO" / "Skyline (2010).iso", b"s")
    grande(base / "ISO" / "Skyline (2010) [HIBRIDO].iso", b"s")
    motor.repetidos.buscar()
    esperar(motor)
    grupos = motor.repetidos.estado()["grupos"]
    assert str(a) in json.dumps(grupos, ensure_ascii=False)


def test_sospecha_de_titulos_que_no_cuadran():
    from types import SimpleNamespace as N
    from app.motor import Motor
    assert "solo un número" in Motor._sospecha("2016 DOLBY ATMOS DEMO DISC.iso", N(anio=None), N(titulo="2016", anio=2010))
    assert "año" in Motor._sospecha("Dune 2021.mkv", N(anio=2021), N(titulo="Dune", anio=1984))
    assert Motor._sospecha("1917 (2019).mkv", N(anio=2019), N(titulo="1917", anio=2019)) == ""
    assert Motor._sospecha("Avatar El sentido del agua (2022).iso", N(anio=2022), N(titulo="Avatar", anio=2022)) == ""


def test_salud_del_nas():
    from app.descargas import DownloadStation
    d = DownloadStation("nas:5000", "yo", "secreta", descargar=lambda *a: {})
    respuestas = {"SYNO.Storage.CGI.Storage": {"disks": [{"longName": "Disco 1", "vendor": "WDC ", "model": "WD80", "temp": 41, "status": "normal", "smart_status": "normal", "size_total": "8000000000000"},
                                                         {"name": "Disco 2", "temp": 58, "status": "crashed", "smart_status": "failing"}],
                                               "volumes": [{"display_name": "Volumen 1", "status": "normal", "device_type": "shr_without_disk_protect"}]},
                  "SYNO.Core.System": {"sys_temp": 47, "model": "DS920+"}}
    d._ajuste = lambda api, v, m, **k: respuestas.get(api, {})
    s = d.salud_nas()
    assert s["temp_sistema"] == 47 and s["discos"][0]["bien"] and s["discos"][0]["temp"] == 41 and not s["discos"][1]["bien"]
    assert s["volumenes"][0]["bien"] and s["volumenes"][0]["raid"] == "SHR_WITHOUT_DISK_PROTECT"
    d._ajuste = lambda *a, **k: {}
    assert "administradora" in d.salud_nas()["error"]
