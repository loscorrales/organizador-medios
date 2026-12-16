import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from app.configuracion import Configuracion
from app.historial import Historial
from app.motor import Motor
from app.servidor import App, crear_servidor
from app.tmdb import TMDB
from tests.test_motor import respuestas_falsas


class Cliente:
    def __init__(self, base):
        self.base, self.galleta = base, None

    def __call__(self, metodo, ruta, datos=None, tipo="application/json"):
        cuerpo = json.dumps(datos).encode() if datos is not None else None
        peticion = urllib.request.Request(self.base + ruta, data=cuerpo, method=metodo)
        if cuerpo is not None:
            peticion.add_header("Content-Type", tipo)
        if self.galleta:
            peticion.add_header("Cookie", self.galleta)
        try:
            with urllib.request.urlopen(peticion) as r:
                codigo, texto, cabecera = r.status, r.read(), r.headers.get("Set-Cookie")
        except urllib.error.HTTPError as e:
            codigo, texto, cabecera = e.code, e.read(), e.headers.get("Set-Cookie")
        if cabecera:
            self.galleta = cabecera.split(";")[0]
        try:
            return codigo, json.loads(texto)
        except ValueError:
            return codigo, texto


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    monkeypatch.setenv("RAICES", str(tmp_path))
    for d in ("Descargas", "Peliculas", "Series"):
        (tmp_path / d).mkdir()
    config = Configuracion(str(tmp_path / "config"))
    historial = Historial(str(tmp_path / "config" / "h.db"))
    motor = Motor(config, historial)
    motor.tmdb = lambda: TMDB("clave", "es-ES", descargar=respuestas_falsas)
    servidor = crear_servidor(App(config, historial, motor), "127.0.0.1", 0)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield Cliente(f"http://127.0.0.1:{servidor.server_address[1]}"), tmp_path
    servidor.shutdown()


def test_flujo_completo(cliente):
    c, base = cliente
    assert c("GET", "/api/estado")[1] == {"configurada": False, "sesion": False, "version": "2.10.0"}
    assert c("GET", "/api/resumen")[0] == 401
    assert c("POST", "/api/primera-vez", {"contrasena": "123"})[0] == 400
    assert c("POST", "/api/primera-vez", {"contrasena": "secreta1"})[0] == 200
    assert c("GET", "/api/resumen")[0] == 200
    # Sin JSON no se acepta (protección contra formularios de otras webs)
    assert c("POST", "/api/salir", {}, tipo="text/plain")[0] == 415

    codigo, tarea = c("POST", "/api/tareas", {
        "nombre": "Descargas", "origen": str(base / "Descargas"), "destino_peliculas": str(base / "Peliculas"),
        "destino_series": str(base / "Series"), "modo": "enlace_duro", "espera_minutos": 0,
        "tamano_minimo_mb": 0, "notificar": False, "actualizar_plex": False})
    assert codigo == 200, tarea
    codigo, error = c("POST", "/api/tareas", {"nombre": "Mala", "origen": "/etc", "destino_peliculas": "/tmp",
                                             "modo": "mover"})
    assert codigo == 400 and "fuera" in error["error"]

    (base / "Descargas" / "Dune.Part.Two.2024.1080p.mkv").write_bytes(b"x")
    codigo, previa = c("POST", f"/api/tareas/{tarea['id']}/vista-previa", {})
    assert codigo == 200 and previa["items"][0]["estado"] == "listo"
    assert c("POST", f"/api/tareas/{tarea['id']}/aplicar", {"items": previa["items"]})[0] == 200
    for _ in range(50):
        resumen = c("GET", "/api/resumen")[1]
        if not resumen["en_curso"] and resumen["tareas"][0]["resultado"]:
            break
        time.sleep(0.05)
    assert resumen["tareas"][0]["resultado"]["resumen"]["hechos"] == 1
    ops = c("GET", "/api/historial")[1]["operaciones"]
    assert ops[0]["estado"] == "hecho"
    assert c("POST", f"/api/historial/{ops[0]['id']}/deshacer", {})[1]["estado"] == "deshecho"

    carpetas = c("GET", "/api/carpetas")[1]
    assert carpetas["carpetas"][0]["ruta"] == str(base)
    assert c("GET", "/api/carpetas?ruta=/etc")[0] == 403

    codigo, pagina = c("GET", "/")
    assert codigo == 200 and b"Organizador" in pagina
    assert c("POST", "/api/salir", {})[0] == 200
    assert c("GET", "/api/resumen")[0] == 401
    assert c("POST", "/api/entrar", {"contrasena": "mala"})[0] == 401
    assert c("POST", "/api/entrar", {"contrasena": "secreta1"})[0] == 200


def test_ajustes_y_formatos(cliente):
    c, base = cliente
    c("POST", "/api/primera-vez", {"contrasena": "secreta1"})
    codigo, a = c("PUT", "/api/ajustes", {"tvdb_clave": "abc", "fuente_series": "tvdb", "subtitulos_idiomas": "ES, en;zz9",
                                          "formato_pelicula": "{n} ({y})"})
    assert codigo == 200 and a["tvdb_clave"] == "" and a["tvdb_clave_puesta"] and a["subtitulos_idiomas"] == "es,en,zz"
    assert a["formato_pelicula"] == "{n} ({y})"
    assert c("PUT", "/api/ajustes", {"fuente_series": "anidb"})[0] == 400
    codigo, error = c("PUT", "/api/ajustes", {"formato_serie": "{n}"})
    assert codigo == 400 and "mismo nombre" in error["error"]
    assert not c("PUT", "/api/ajustes", {"tvdb_clave": None})[1]["tvdb_clave_puesta"]
    assert c("POST", "/api/formatos/probar", {"tipo": "serie", "formato": "{n} {sxe}"})[1]["ejemplos"][0] == "The Last of Us 2x03.mkv"
    assert "variable" in c("POST", "/api/formatos/probar", {"tipo": "serie", "formato": "{zzz}"})[1]["error"]
    assert c("GET", "/api/formatos")[1]["plantillas"]["musica"]
    assert c("POST", "/api/probar/nada", {})[0] == 404
    assert c("POST", "/api/historial/99/subtitulos", {})[0] == 400


def test_endurecimiento(cliente):
    import http.client
    c, base = cliente
    puerto = int(c.base.rsplit(":", 1)[1])
    assert c("POST", "/api/primera-vez", {"contrasena": "corta"})[0] == 400

    def crudo(metodo, ruta, cuerpo=b"{}", **cab):
        h = http.client.HTTPConnection("127.0.0.1", puerto, timeout=5)
        h.putrequest(metodo, ruta)
        for k, v in {"Content-Type": "application/json", "Content-Length": str(len(cuerpo)), **cab}.items():
            h.putheader(k.replace("_", "-"), v)
        h.endheaders(cuerpo)
        r = h.getresponse()
        return r.status, r.read().decode()
    assert crudo("POST", "/api/primera-vez", b'{"contrasena":"de-prueba"}', Sec_Fetch_Site="cross-site")[0] == 403
    assert crudo("POST", "/api/entrar", b"", Content_Length="-5")[0] == 400
    assert crudo("POST", "/api/entrar", b"[" * 100000)[0] == 400
    assert crudo("GET", "/api/resumen")[0] == 401
    assert crudo("GET", "/estaticos/..%2f..%2fconfiguracion.py")[0] == 404
    assert c("POST", "/api/primera-vez", {"contrasena": "de-prueba"})[0] == 200
    assert c("POST", "/api/primera-vez", {"contrasena": "otra-mas-larga"})[0] == 403
    assert c("GET", "/api/torrents")[1] == {"configurado": False}
