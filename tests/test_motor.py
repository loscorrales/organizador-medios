import os
import time

import pytest

from app import operaciones
from app.configuracion import Configuracion
from app.historial import Historial
from app.motor import Motor
from app.tmdb import TMDB


def respuestas_falsas(url, cabeceras):
    if "/search/movie" in url:
        if "Dune" in url:
            return {"results": [
                {"id": 693134, "title": "Dune: Parte dos", "original_title": "Dune: Part Two",
                 "release_date": "2024-02-27", "popularity": 90, "poster_path": "/p.jpg"},
                {"id": 1, "title": "Dune", "original_title": "Dune", "release_date": "1984-12-14", "popularity": 20},
            ]}
        if "Cosa+Rara" in url:
            return {"results": [{"id": 5, "title": "Otra cosa muy distinta", "original_title": "Different",
                                 "release_date": "2001-01-01", "popularity": 1}]}
        return {"results": []}
    if "/search/tv" in url:
        return {"results": [{"id": 100088, "name": "The Last of Us", "original_name": "The Last of Us",
                             "first_air_date": "2023-01-15", "popularity": 80}]}
    if "/tv/100088/season/2" in url:
        return {"episodes": [{"episode_number": 3, "name": "El camino"}]}
    if "/movie/1" in url:
        return {"id": 1, "title": "Dune", "original_title": "Dune", "release_date": "1984-12-14"}
    return {}


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    monkeypatch.setenv("RAICES", str(tmp_path))
    descargas = tmp_path / "Descargas"
    pelis, pelis4k, series = tmp_path / "Peliculas", tmp_path / "Peliculas4K", tmp_path / "Series"
    for d in (descargas, pelis, pelis4k, series):
        d.mkdir()
    config = Configuracion(str(tmp_path / "config"))
    config.actualizar({"tmdb_clave": "clave"})
    historial = Historial(str(tmp_path / "config" / "historial.db"))
    motor = Motor(config, historial)
    motor.tmdb = lambda: TMDB("clave", "es-ES", descargar=respuestas_falsas)
    tarea = config.guardar_tarea({
        "nombre": "Prueba", "origen": str(descargas), "destino_peliculas": str(pelis),
        "destino_peliculas_4k": str(pelis4k), "destino_series": str(series), "modo": "mover",
        "espera_minutos": 0, "tamano_minimo_mb": 0, "notificar": False, "actualizar_plex": False})
    return tmp_path, descargas, motor, tarea


def crear(ruta, contenido=b"video"):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(contenido)
    return ruta


def test_vista_previa_y_mover(entorno):
    base, descargas, motor, tarea = entorno
    crear(descargas / "Dune.Part.Two.2024.2160p.UHD.BluRay.x265" / "Dune.Part.Two.2024.2160p.UHD.BluRay.x265.mkv")
    crear(descargas / "Dune.Part.Two.2024.2160p.UHD.BluRay.x265" / "Dune.Part.Two.2024.2160p.UHD.BluRay.x265.es.srt")
    crear(descargas / "Dune.Part.Two.2024.2160p.UHD.BluRay.x265" / "info.nfo")
    crear(descargas / "The.Last.of.Us.S02E03.1080p.WEB-DL.mkv")
    previa = motor.vista_previa(tarea)
    items = {i["nombre"]: i for i in previa["items"]}
    dune = items["Dune.Part.Two.2024.2160p.UHD.BluRay.x265.mkv"]
    assert dune["estado"] == "listo"
    assert dune["destino"] == str(base / "Peliculas4K" / "Dune - Parte dos (2024)" / "Dune - Parte dos (2024) - 2160p.mkv")
    tlou = items["The.Last.of.Us.S02E03.1080p.WEB-DL.mkv"]
    assert tlou["destino"] == str(base / "Series" / "The Last of Us (2023)" / "Temporada 02" /
                                  "The Last of Us (2023) - S02E03 - El camino.mkv")

    resumen = motor.ejecutar(tarea)
    assert resumen["hechos"] == 2 and resumen["errores"] == 0
    assert os.path.exists(dune["destino"])
    assert os.path.exists(dune["destino"][:-4] + ".es.srt")
    # La subcarpeta de la descarga se limpia (el .nfo sobra) y desaparece.
    assert not (descargas / "Dune.Part.Two.2024.2160p.UHD.BluRay.x265").exists()

    # Deshacer devuelve el archivo a su sitio.
    op = next(o for o in motor.historial.lista() if o["titulo"].startswith("Dune"))
    motor.deshacer(op["id"])
    assert os.path.exists(dune["origen"])
    assert not os.path.exists(dune["destino"])
    assert not os.path.exists(os.path.dirname(dune["destino"]))  # carpeta vacía eliminada


def test_enlace_duro_no_repite(entorno):
    base, descargas, motor, tarea = entorno
    tarea = motor.config.guardar_tarea({**tarea, "modo": "enlace_duro"})
    origen = crear(descargas / "Dune.Part.Two.2024.1080p.mkv")
    assert motor.ejecutar(tarea)["hechos"] == 1
    destino = base / "Peliculas" / "Dune - Parte dos (2024)" / "Dune - Parte dos (2024) - 1080p.mkv"
    assert destino.exists() and origen.exists()
    assert os.stat(destino).st_ino == os.stat(origen).st_ino  # mismo archivo, sin ocupar el doble
    # La siguiente pasada no vuelve a procesarlo.
    assert motor.vista_previa(tarea)["items"] == []


def test_dudosos_no_se_mueven_solos(entorno):
    base, descargas, motor, tarea = entorno
    crear(descargas / "Cosa.Rara.2010.mkv")
    previa = motor.vista_previa(tarea)
    assert previa["items"][0]["estado"] == "revisar"
    resumen = motor.ejecutar(tarea)
    assert resumen["hechos"] == 0 and resumen["revisar"] == 1
    assert (descargas / "Cosa.Rara.2010.mkv").exists()


def test_correccion_manual(entorno):
    base, descargas, motor, tarea = entorno
    origen = crear(descargas / "Cosa.Rara.2010.mkv")
    item = motor.preparar(tarea, str(origen), 5, motor.tmdb(), forzar={"tmdb_id": 1, "tipo": "pelicula"})
    assert item["estado"] == "listo"
    assert item["destino"].endswith(os.path.join("Dune (1984)", "Dune (1984).mkv"))


def test_archivos_en_descarga_esperan(entorno):
    base, descargas, motor, tarea = entorno
    tarea = motor.config.guardar_tarea({**tarea, "espera_minutos": 10})
    crear(descargas / "Dune.Part.Two.2024.1080p.mkv")
    previa = motor.vista_previa(tarea)
    assert previa["items"] == [] and len(previa["esperando"]) == 1
    viejo = time.time() - 3600
    os.utime(descargas / "Dune.Part.Two.2024.1080p.mkv", (viejo, viejo))
    assert len(motor.vista_previa(tarea)["items"]) == 1


def test_ya_existe(entorno):
    base, descargas, motor, tarea = entorno
    crear(base / "Peliculas" / "Dune - Parte dos (2024)" / "Dune - Parte dos (2024) - 1080p.mkv")
    crear(descargas / "Dune.Part.Two.2024.1080p.mkv")
    assert motor.vista_previa(tarea)["items"][0]["estado"] == "existe"
    tarea = motor.config.guardar_tarea({**tarea, "si_existe": "renombrar"})
    item = motor.vista_previa(tarea)["items"][0]
    assert item["estado"] == "listo" and item["destino"].endswith("1080p (2).mkv")


def test_no_sale_de_las_carpetas(entorno):
    base, descargas, motor, tarea = entorno
    origen = crear(descargas / "a.mkv")
    item = {"origen": str(origen), "destino": str(base / "fuera" / "a.mkv"), "nombre": "a.mkv",
            "analisis": {"tipo": "pelicula", "titulo": "a", "anio": None, "temporada": None,
                         "episodios": [], "resolucion": None}}
    resumen = motor.aplicar(tarea, [item])
    assert resumen["errores"] == 1 and origen.exists()


def test_mover_y_enlazar_y_simbolico(tmp_path):
    origen = crear(tmp_path / "a" / "x.mkv")
    destino = tmp_path / "b" / "y.mkv"
    assert operaciones.aplicar(str(origen), str(destino), "mover_y_enlazar") == "mover_y_enlazar"
    assert os.path.islink(origen) and destino.exists() and not destino.is_symlink()
    operaciones.deshacer(str(origen), str(destino), "mover_y_enlazar")
    assert origen.exists() and not origen.is_symlink() and not destino.exists()

    operaciones.aplicar(str(origen), str(destino), "enlace_simbolico")
    assert destino.is_symlink() and destino.read_bytes() == b"video"
    operaciones.deshacer(str(origen), str(destino), "enlace_simbolico")
    assert not destino.exists() and origen.exists()


def test_planificador_diaria():
    from app.planificador import proxima, describir
    import datetime as dt
    creada = dt.datetime(2026, 12, 14, 10, 0).timestamp()
    tarea = {"activa": True, "creada": creada, "programacion": {"tipo": "diaria", "hora": "03:00", "dias": []}}
    assert dt.datetime.fromtimestamp(proxima(tarea, None)) == dt.datetime(2026, 12, 15, 3, 0)
    tarea["programacion"]["dias"] = [5, 6]  # sábado y domingo
    assert dt.datetime.fromtimestamp(proxima(tarea, None)) == dt.datetime(2026, 12, 19, 3, 0)
    assert describir(tarea["programacion"]) == "Fines de semana a las 03:00"
    tarea["programacion"] = {"tipo": "intervalo", "cada": 2, "unidad": "horas"}
    assert proxima(tarea, creada) == creada + 7200
    assert proxima({**tarea, "activa": False}, creada) is None
