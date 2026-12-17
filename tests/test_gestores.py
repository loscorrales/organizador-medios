"""Otros gestores de torrents. Los protocolos se prueban con cada programa de verdad (clientes_reales.py)."""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app import operaciones
from app.descargas import DownloadStation
from app.gestores import GESTORES, Gestor, QBittorrent, Transmission, deducir_rutas
from app.operaciones import ErrorOperacion
from app.red import ErrorFuente
from app.servidor import nombrar
from tests.test_archivos import grande
from tests.test_motor import crear, entorno  # noqa: F401
from tests.test_servidor import cliente  # noqa: F401

MB = 1024 * 1024


class Falso(Gestor):
    """Un gestor que llama «/downloads» a otra carpeta."""
    servicio = "Falso"

    def __init__(self, rutas=None):
        super().__init__("http://falso", "", "", rutas)
        self.suyos, self.hecho = [], []

    def poner(self, id_, carpeta, nombre, tamano, estado="seeding", bajado=None):
        bajado = tamano if bajado is None else bajado
        self.suyos.append((id_, nombre, estado, carpeta, tamano, bajado, [(nombre, tamano, bajado)]))

    def _leer(self):
        return [self._tarea(*t) for t in self.suyos]

    def anadir(self, torrent, destino):
        self.hecho.append(self.a_suya(destino))

    def reanudar(self, ids):
        self.hecho.append(("sigue", *ids))


@pytest.fixture
def con_gestor(entorno, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea = entorno
    monkeypatch.setattr(operaciones, "vigilante_de_enlaces", None)

    def poner(g):
        g.DURACION_LISTA = 0
        motor.gestor = lambda: g
        monkeypatch.setattr(operaciones, "vigilante_de_enlaces", g.seguiria)
        return g
    return base, descargas, motor, tarea, poner


def test_traducir_carpetas():
    g = Falso([["/downloads", "/volume2/Datos/Descargas"], ["/data", "/volume2/Datos"]])
    assert g.a_mia("/downloads/pelis/") == "/volume2/Datos/Descargas/pelis" and g.a_suya("/volume2/Datos/Descargas/pelis") == "/downloads/pelis"
    assert g.a_mia("/downloads2/x") == "/downloads2/x" and g.a_suya("/volume2/Datos/Cine") == "/data/Cine" and g.a_mia("/data") == "/volume2/Datos"


def test_averigua_las_carpetas(con_gestor):
    base, descargas, motor, tarea, poner = con_gestor
    crear(descargas / "a.mkv", b"12345")
    crear(descargas / "series" / "b.mkv", b"1234567")
    g = Falso()
    g.poner("1", "/downloads", "a.mkv", 5)
    g.poner("2", "/downloads/series", "b.mkv", 7)
    g.poner("3", "/otra", "no.mkv", 9)
    g.poner("4", "/media", "bajando.mkv", 9, "downloading", 1)
    pares, sin_ver = deducir_rutas(g, [str(descargas)])
    assert pares == [["/downloads", str(descargas)]] and sin_ver == ["/otra"]
    g = Falso()
    g.poner("1", str(descargas), "a.mkv", 5)
    assert deducir_rutas(g, [str(descargas)]) == ([], [])                    # se llama igual: no hace falta nada


def test_ordena_sin_cortar_el_torrent(con_gestor):
    base, descargas, motor, tarea, poner = con_gestor
    g = poner(Falso([["/downloads", str(descargas)]]))
    f = crear(descargas / "Dune.Part.Two.2024.mkv")
    g.poner("1", "/downloads", f.name, 5, "downloading", 2)
    assert motor.vista_previa(tarea)["items"] == []
    g.suyos.clear()
    g.poner("1", "/downloads", f.name, 5)
    r = motor.ejecutar(tarea)
    assert r["hechos"] == 1 and f.exists() and motor.historial.lista(1)[0]["modo"] == "enlace_duro"
    assert len(motor.torrents.lista()["compartiendo"]) == 1


def test_no_deja_un_acceso_directo_que_el_gestor_no_ve(con_gestor):
    base, descargas, motor, tarea, poner = con_gestor
    tarea = motor.config.guardar_tarea({**tarea, "modo": "mover_y_enlazar"})
    g = poner(Falso([["/downloads", str(descargas)]]))                       # solo tiene montada la carpeta de Descargas
    f = crear(descargas / "Dune.Part.Two.2024.mkv")
    g.poner("1", "/downloads", f.name, 5)
    r = motor.ejecutar(tarea)
    assert r["errores"] == 1 and "no ve la biblioteca" in r["errores_detalle"][0] and f.is_file() and not f.is_symlink()
    assert not list((base / "Peliculas").rglob("*.mkv"))
    poner(Falso([["/data", str(base)]])).poner("1", f"/data/{descargas.name}", f.name, 5)      # ve las dos: entonces sí
    assert motor.ejecutar(tarea)["hechos"] == 1 and f.is_symlink() and not os.path.isabs(os.readlink(f))


def test_si_no_se_sabe_donde_estan_se_protege_todo(con_gestor):
    base, descargas, motor, tarea, poner = con_gestor
    g = poner(Falso())
    f, libre = crear(descargas / "x.mkv", b"12345"), crear(descargas / "libre.mkv", b"123")
    g.poner("1", "/no-se-sabe", "x.mkv", 5)
    for r in (f, libre):
        os.utime(r, (time.time() - 90 * 86400,) * 2)
    usados, perdidos = motor.limpieza._usados()
    assert 5 in perdidos and 3 not in perdidos
    peli = grande(base / "Peliculas" / "y.mkv")
    g.poner("2", "/no-se-sabe", "y.mkv", peli.stat().st_size)
    assert motor.peliculas.compartida_ahi([str(peli)]) and not motor.peliculas.compartida_ahi([str(libre)])
    assert motor.torrents._destino_ds(str(descargas)) is None                # no adivina dónde descargar
    with pytest.raises(ErrorOperacion, match="Más opciones"):
        motor.coleccion._destino(0)
    g.poner("3", str(descargas), "libre.mkv", 3)
    assert motor.torrents._destino_ds(str(descargas)) == str(descargas)


def test_aprende_las_carpetas_cuando_llegan_torrents(entorno, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea = entorno
    monkeypatch.setattr(operaciones, "vigilante_de_enlaces", None)
    crear(descargas / "a.mkv", b"12345")
    suyos = []
    monkeypatch.setattr(Transmission, "_leer", lambda s: [s._tarea(*t) for t in suyos])
    monkeypatch.setattr(Transmission, "DURACION_LISTA", 0)
    motor.config.actualizar({"gestor": "transmission", "gestor_url": "http://x"})
    motor.aprender_rutas()
    assert motor.config.get("gestor_rutas") == []
    suyos.append(("1", "a.mkv", "seeding", "/downloads", 5, 5, [("a.mkv", 5, 5)]))
    motor.aprender_rutas()
    assert motor.config.get("gestor_rutas") == [["/downloads", str(descargas)]] and motor.gestor().torrents()[0].carpeta == str(descargas)


def test_los_mensajes_llevan_el_nombre_del_gestor():
    d = {"error": "Download Station no responde", "ruta": "/v/Download Station/a.mkv", "l": ["en Download Station"], "gestores": [{"nombre": "Synology Download Station"}], "n": 3}
    assert nombrar(d, "Download Station") is d
    assert nombrar(d, "Deluge") == {"error": "Deluge no responde", "ruta": "/v/Download Station/a.mkv", "l": ["en Deluge"], "gestores": d["gestores"], "n": 3}


@pytest.fixture
def transmission():
    """Lo justo de Transmission: sesión, contraseña y lista vacía."""
    pedidos = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            cuerpo = self.rfile.read(int(self.headers["Content-Length"]))
            pedidos.append(self.headers.get("Authorization") or "")
            if self.headers.get("X-Transmission-Session-Id") != "S":
                self.send_response(409)
                self.send_header("X-Transmission-Session-Id", "S")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            mal = self.headers.get("Authorization") != "Basic eW86YnVlbmE="            # yo:buena
            r = b"" if mal else json.dumps({"result": "success", "arguments": {"torrents": []}}).encode()
            assert json.loads(cuerpo)["method"] == "torrent-get"
            self.send_response(401 if mal else 200)
            self.send_header("Content-Length", str(len(r)))
            self.end_headers()
            self.wfile.write(r)
    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}", pedidos
    s.shutdown()


def test_elegir_gestor_en_la_web(cliente, transmission, monkeypatch):  # noqa: F811
    web, base = cliente
    url, pedidos = transmission
    monkeypatch.setattr(operaciones, "vigilante_de_enlaces", None)
    web("POST", "/api/primera-vez", {"contrasena": "secreta12"})
    a = web("GET", "/api/ajustes")[1]
    assert a["gestor"] == "" and {g["id"] for g in a["gestores"]} == set(GESTORES) and "Synology Download Station" in str(a["gestores"])
    assert "tu gestor de torrents" in web("GET", "/estaticos/app.js")[1].decode()
    assert web("POST", "/api/gestor", {"gestor": "otro"})[0] == 400
    codigo, r = web("POST", "/api/gestor", {"gestor": "transmission", "url": url, "usuario": "yo", "contrasena": "mala"})
    assert codigo == 400 and "Transmission: usuario o contraseña" in r["error"] and web("GET", "/api/ajustes")[1]["gestor"] == ""
    pelis = str(base / "Peliculas")
    assert web("POST", "/api/gestor", {"gestor": "transmission", "url": url, "usuario": "yo", "contrasena": "buena", "rutas": "/x = /etc"})[0] == 400
    assert web("POST", "/api/gestor", {"gestor": "transmission", "url": url, "usuario": "yo", "contrasena": "buena", "rutas": f"/x = {pelis}\n"})[0] == 200
    codigo, a = web("GET", "/api/ajustes")
    assert a["gestor"] == "transmission" and a["gestor_rutas"] == [["/x", pelis]] and a["gestor_contrasena"] == "" and a["gestor_contrasena_puesta"] is True
    js = web("GET", "/estaticos/app.js")[1].decode()
    assert "Download Station" not in js and "Transmission" in js
    assert web("POST", "/api/gestor", {"gestor": "transmission", "url": url, "usuario": "yo"})[0] == 200         # la guardada sigue valiendo
    n = len(pedidos)
    web("POST", "/api/gestor", {"gestor": "transmission", "url": url.replace("127.0.0.1", "localhost"), "usuario": "yo"})
    assert all("YnVlbmE" not in p for p in pedidos[n:])                        # pero no se manda a otra dirección
    assert web("POST", "/api/gestor", {"gestor": ""})[0] == 200 and web("GET", "/api/ajustes")[1]["gestor_contrasena_puesta"] is False


def test_una_contrasena_rechazada_no_se_repite(transmission):
    url, pedidos = transmission
    g = Transmission(url, "yo", "mala")
    for _ in range(4):
        with pytest.raises(ErrorFuente, match="incorrectos"):
            g.torrents(fresco=True)
    assert len(pedidos) == 2                                                  # la de la sesión y una


def test_quien_venia_de_synology_sigue_igual(entorno, monkeypatch):  # noqa: F811
    motor = entorno[2]
    assert motor.cual_gestor == "" and not motor.gestor().configurado
    motor.config.actualizar({"ds_url": "http://nas:5000", "ds_usuario": "yo", "ds_contrasena": "x"})
    assert motor.cual_gestor == "ds" and isinstance(motor.gestor(), DownloadStation) and motor.nombre_gestor == "Download Station"
    motor.config.actualizar({"gestor": "qbittorrent", "gestor_url": "http://q:8080"})
    assert isinstance(motor.gestor(), QBittorrent) and operaciones.vigilante_de_enlaces
    monkeypatch.setattr(operaciones, "vigilante_de_enlaces", None)


def test_carpetas_montadas_fuera_de_synology(tmp_path):
    from app.motor import carpetas_montadas
    for d in ("Mis datos", "Mis datos/dentro", "pelis"):
        (tmp_path / d).mkdir()
    b = str(tmp_path)
    tabla = tmp_path / "tabla"
    linea = "36 35 98:0 /x {} rw,noatime - ext4 /dev/sda1 rw\n"
    tabla.write_text("".join(linea.format(r) for r in ("/", "/proc", "/etc/hosts", "/config", b + "/Mis\\040datos", b + "/Mis\\040datos/dentro", b + "/pelis", b + "/no-existe")))
    import app.motor as m
    antes, m.SISTEMA = m.SISTEMA, tuple(x for x in m.SISTEMA if x != "/tmp")
    try:
        assert carpetas_montadas(str(tabla)) == (b + "/Mis datos", b + "/pelis")
    finally:
        m.SISTEMA = antes
