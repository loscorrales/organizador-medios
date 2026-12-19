"""Versión 2.28: lectores de libros, mandar al lector, series que faltan, buscador, estadísticas y Sin castellano."""
import smtplib
import time

import pytest

from app.lectores import Servidor
from app.operaciones import ErrorOperacion
from tests.test_libros import epub
from tests.test_motor import crear, entorno  # noqa: F401
from tests.test_servidor import cliente  # noqa: F401
from tests.test_torrents import ds, tarea_ds  # noqa: F401


def libros_en(entorno):
    base, descargas, motor, tarea = entorno
    (base / "Libros").mkdir()
    tarea = motor.config.guardar_tarea({**tarea, "destino_libros": str(base / "Libros")})
    return base, descargas, motor, tarea


def test_series_que_faltan_y_lo_ultimo(entorno):  # noqa: F811
    base, descargas, motor, tarea = libros_en(entorno)
    for n in (1, 2, 4):
        epub(base / "Libros" / "Mikel Santiago" / f"Libro {n}.epub", f"Libro {n}", "Mikel Santiago")
    import zipfile
    for n in (1, 2, 4):          # con su serie en los metadatos
        ruta = base / "Libros" / "Mikel Santiago" / f"Libro {n}.epub"
        with zipfile.ZipFile(ruta, "a") as z:
            pass
    motor.lectores.fichas = {}
    d = motor.lectores.estado()
    assert d["total"] == 3 and not d["correo"]
    for x in d["libros"]:
        motor.lectores.fichas[x["ruta"]].update(serie="Illumbe", numero=x["titulo"][-1])
    m = motor.lectores
    original = m.estado

    def con_series():
        guardadas = dict(m.fichas)
        r = original()
        m.fichas.update(guardadas)
        return r
    marca = {r: f["marca"] for r, f in m.fichas.items()}
    for r in m.fichas:
        m.fichas[r]["marca"] = marca[r]
    d = con_series()
    assert d["faltan"] == [{"autor": "Mikel Santiago", "serie": "Illumbe", "tengo": [1, 2, 4], "faltan": [3]}]


def test_avisar_a_kavita_komga_y_calibre(entorno, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea = libros_en(entorno)
    (base / "ingesta").mkdir()
    motor.config.actualizar({"kavita_url": "http://k:5000", "kavita_clave": "K", "komga_url": "http://g:25600", "komga_clave": "G",
                             "cwa_carpeta": str(base / "ingesta")})
    pedidas = []

    def descargar(self, url, cab, datos=None):
        pedidas.append((url, cab.get("x-api-key") or cab.get("X-API-Key")))
        return [{"id": "L1"}] if url.endswith("/api/v1/libraries") else {}
    monkeypatch.setattr(Servidor, "_http", descargar)
    libro = epub(base / "Libros" / "A" / "B.epub", "B", "A")
    assert motor.lectores.avisar([str(libro)]) == []
    assert ("http://k:5000/api/Library/scan-all", "K") in pedidas and ("http://g:25600/api/v1/libraries/L1/scan", "G") in pedidas
    assert (base / "ingesta" / "B.epub").is_file() and libro.is_file()


def test_mandar_al_lector(entorno, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea = libros_en(entorno)
    libro = epub(base / "Libros" / "A" / "B.epub", "B", "A")
    with pytest.raises(ErrorOperacion, match="Configura"):
        motor.lectores.enviar(str(libro))
    motor.config.actualizar({"smtp_servidor": "smtp.x", "smtp_puerto": 587, "smtp_usuario": "yo", "smtp_contrasena": "c", "smtp_remitente": "yo@x.es", "lector_correo": "yo@kindle.com"})
    enviados = []

    class Falso:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self, **k):
            enviados.append("tls")

        def login(self, u, c):
            enviados.append(("login", u))

        def send_message(self, m):
            enviados.append((m["To"], m.get_payload()[1].get_filename()))
    monkeypatch.setattr(smtplib, "SMTP", Falso)
    assert "yo@kindle.com" in motor.lectores.enviar(str(libro))
    assert enviados == ["tls", ("login", "yo"), ("yo@kindle.com", "B.epub")]
    fuera = crear(base / "Descargas" / "otro.epub")
    with pytest.raises(ErrorOperacion, match="carpeta de libros"):
        motor.lectores.enviar(str(fuera))


def test_estadisticas_por_tracker_y_semana(ds):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    t = tarea_ds("1", "seeding", destino, ("a.mkv", 100))
    t["additional"]["tracker"] = [{"status": "Success", "url": "https://uno.example/announce/CLAVE"}]
    nas.tareas = [t]
    e = motor.estadisticas
    lunes = time.mktime((2026, 3, 2, 12, 0, 0, 0, 0, -1))
    e.revisar(lunes)
    t["additional"]["transfer"]["size_uploaded"] = 500
    e.revisar(lunes + 7 * 86400)
    r = e.resumen()
    assert r["trackers"][0]["nombre"] == "uno.example" and r["trackers"][0]["ratio"] == 5.0
    assert r["semanas"] == [{"semana": "2026-11", "subido": 300}]
    assert "CLAVE" not in str(r)


def test_buscar_en_todo_y_ignorar_idioma(cliente):  # noqa: F811
    c, base = cliente
    c("POST", "/api/primera-vez", {"contrasena": "secreta1"})
    r = c("GET", "/api/buscar-todo?q=dune")[1]
    assert set(r) == {"biblioteca", "torrents", "historial", "libros"}
    assert c("POST", "/api/peliculas/luego", {"clave": "x"})[0] == 400
    assert c("POST", "/api/peliculas/luego", {"clave": "i:123"})[1] == {"ok": True}
