import datetime as dt
import os
import time

import pytest

from app import mediainfo
from app.operaciones import ErrorOperacion
from app.plex import Plex
from app.tmdb import TMDB
from tests.test_archivos import con_tracker, esperar, grande
from tests.test_motor import entorno  # noqa: F401
from tests.test_mover import del_tracker, poner_tracker
from tests.test_peliculas import cine  # noqa: F401
from tests.test_resembrar import torrent
from tests.test_torrents import ds, tarea_ds  # noqa: F401


def test_sagas_incompletas(cine):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    grande(base / "Peliculas" / "Irati (2022).mkv", b"1")
    grande(base / "Peliculas" / "Larga (2015).mkv", b"2")
    analizar()
    for a in motor.peliculas.archivos.values():
        a.pop("saga")                                               # como si se hubiera analizado con la 2.11
    t = motor.tmdb()
    detalle = t.detalle
    t.detalle = lambda tipo, id_: {**detalle(tipo, id_), "saga": 99 if id_ == 2 else None}
    futuro = (dt.date.today() + dt.timedelta(days=30)).isoformat()
    t.coleccion = lambda id_: {"nombre": "Saga Irati", "partes": [{"id": 2, "titulo": "Irati", "anio": 2022, "fecha": "2022-01-01"},
                                                                  {"id": 77, "titulo": "Irati 2", "anio": 2024, "fecha": "2024-01-01"},
                                                                  {"id": 78, "titulo": "Irati 3", "anio": 2027, "fecha": futuro}, {"id": 79, "titulo": "X", "anio": None, "fecha": ""}]}
    motor.coleccion.buscar_sagas()
    esperar(motor)
    s = motor.coleccion.sagas_incompletas()
    assert len(s) == 1 and [p["titulo"] for p in s[0]["faltan"]] == ["Irati 2"] and [p["titulo"] for p in s[0]["tengo"]] == ["Irati"]
    motor.peliculas.dejar(s[0]["clave"])
    assert motor.coleccion.sagas_incompletas() == []


def test_coleccion_de_tmdb():
    def responde(url, cabeceras):
        if "/collection/" in url:
            return {"name": "S", "parts": [{"id": 2, "title": "B", "release_date": "2005-01-01"}, {"id": 1, "title": "A", "release_date": "2001-01-01"}, {"id": 3, "title": "C"}]}
        return {"seasons": [{"season_number": 0, "episode_count": 3}, {"season_number": 1, "episode_count": 8, "air_date": "2020-01-01"}]}
    t = TMDB("x", descargar=responde)
    assert [p["titulo"] for p in t.coleccion(5)["partes"]] == ["A", "B", "C"] and t.temporadas(1) == [{"temporada": 1, "episodios": 8, "fecha": "2020-01-01"}]


def test_archivos_danados(cine, monkeypatch):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    monkeypatch.setattr(mediainfo, "disponible", lambda: True)
    bien, cortada, ilegible = (grande(base / "Peliculas" / f"{n}.mkv", s) for n, s in (("Irati (2022)", b"1"), ("Larga (2015)", b"2"), ("El mediador (2022)", b"3")))
    minutos.update({bien.name: 114, cortada.name: 60})
    bueno = os.urandom(1000) * 3000
    malo = bytearray(bueno)
    malo[0:1000] = bytes(1000)
    for n, c in (("sano.mkv", bueno), ("roto.mkv", bytes(malo))):
        (base / "Peliculas" / f"{n}").write_bytes(c)
        (descargas / n).symlink_to(base / "Peliculas" / n)
    nas.tareas = [tarea_ds(n, "seeding", destino, (n, len(bueno))) for n in ("sano.mkv", "roto.mkv")]
    motor.download_station().fuente = lambda id_: torrent(id_, (None, bueno))
    analizar()
    motor.coleccion.buscar_danados()
    esperar(motor)
    d = {x["nombre"]: x["motivo"] for x in motor.coleccion.danados}
    assert set(d) == {cortada.name, ilegible.name, "roto.mkv"} and "cortado" in d[cortada.name] and "No se puede leer" in d[ilegible.name] and ".torrent" in d["roto.mkv"]
    assert motor.coleccion.revisados["torrents"] == 2


def test_sin_castellano(cine):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    r = {n: grande(base / "Peliculas" / f"{n}.mkv", bytes([i]), 60 * 1024 * 1024 + i) for i, n in enumerate(("Irati (2022)", "Larga (2015)", "El mediador (2022)", "Saga (2014)"))}
    (base / "Peliculas" / "Saga (2014).es.srt").write_text("x")
    analizar()
    a = motor.peliculas.archivos
    for n, audio, subs in (("Larga (2015)", ["EN"], ["EN"]), ("El mediador (2022)", ["EN"], ["ES"]), ("Saga (2014)", ["EN"], None)):
        a[str(r[n])]["media"].update(idiomas_audio=audio, idiomas_subtitulos=subs)
    s = motor.coleccion.sin_idioma()
    assert [x["titulo"] for x in s["sin"]] == ["Larga"] and {x["titulo"] for x in s["con"]} == {"El mediador", "Saga"} and s["pendientes"] == 1
    motor.coleccion.leer_subtitulos()
    esperar(motor)
    assert motor.coleccion.sin_idioma()["pendientes"] == 0


def test_lo_que_nadie_ve(cine):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    r = {n: grande(base / "Peliculas" / f"{n}.mkv", bytes([i]), 60 * 1024 * 1024 + i) for i, n in enumerate(("Irati (2022)", "Larga (2015)", "El mediador (2022)", "Saga (2014)"))}
    (descargas / "irati.mkv").symlink_to(r["Irati (2022)"])
    analizar()
    viejo, ahora = int(time.time() - 500 * 86400), int(time.time())
    peli = lambda k, n, cuando, **x: {"ratingKey": k, "title": n[:-7], "year": 2000, "addedAt": cuando, **x,  # noqa: E731
                                      "Media": [{"Part": [{"file": f"/otra/ruta/{n}.mkv", "size": r[n].stat().st_size}]}]}

    def plex(url, cabeceras, datos=None):
        if "/history/" in url:
            return {"MediaContainer": {"Metadata": [{"ratingKey": "2"}]}}              # la vio otra persona de la casa
        if url.endswith("/library/sections"):
            return {"MediaContainer": {"Directory": [{"key": 1, "type": "movie", "title": "P"}, {"key": 2, "type": "show"}]}}
        return {"MediaContainer": {"Metadata": [peli("1", "Irati (2022)", viejo), peli("2", "Larga (2015)", viejo), peli("3", "El mediador (2022)", ahora),
                                                peli("4", "Saga (2014)", viejo, viewCount=1)]}}
    servicio = Plex("192.168.1.50", "T", "c", descargar=plex)
    motor.plex = lambda: servicio
    motor.coleccion.buscar_olvidadas()
    esperar(motor)
    o = motor.coleccion.olvidadas_ahora()
    assert [(x["titulo"], x["torrent"]) for x in o] == [("Irati", True)]
    motor.coleccion.quitar([o[0]["ruta"]])
    esperar(motor)
    assert not r["Irati (2022)"].exists() and (descargas / "irati.mkv").is_file() and not (descargas / "irati.mkv").is_symlink()
    motor.coleccion.quitar([str(r["Larga (2015)"])])
    esperar(motor)
    assert [c["nombre"] for c in motor.papelera.lista()] == ["Larga (2015).mkv"] and motor.coleccion.olvidadas_ahora() == []
    with pytest.raises(ErrorOperacion):
        motor.coleccion.quitar(["/etc/passwd"])


def test_que_dejar_de_compartir(ds):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    motor.config.actualizar({"ds_dias_minimos": 7})
    quitadas = []
    motor.download_station().quitar = lambda id_: quitadas.append(id_)

    def poner(id_, dias, subido, semillas, estado="seeding", dice="Success"):
        t = con_tracker(tarea_ds(id_, estado, destino, (f"{id_}.mkv", 1000)), dice)
        t["additional"]["detail"]["seedelapsed"] = dias * 86400
        t["additional"]["transfer"]["size_uploaded"] = subido
        t["additional"]["tracker"][0]["seeds"] = semillas
        nas.tareas.append(t)
    poner("si", 8, 1500, 20)
    poner("pronto", 2, 1500, 20)
    poner("debe", 8, 900, 20)
    poner("pocas", 8, 1500, 3)
    poner("nose", 8, 1500, -1)
    poner("parado", 8, 1500, 20, "paused")
    peli = grande(base / "Peliculas" / "a.mkv", tamano=1000)
    (descargas / "si.mkv").symlink_to(peli)
    assert [x["id"] for x in motor.torrents.soltables()] == ["si"]
    r = motor.torrents.soltar(["si", "debe"])
    assert quitadas == ["si"] and len(r["errores"]) == 1 and peli.exists() and not os.path.lexists(descargas / "si.mkv")


def test_series(cine):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    s = base / "Series" / "Mi serie"
    a = grande(s / "Mi serie 1x01 - Uno.mkv", b"1")
    grande(s / "Mi serie 1x03 - Tres.mkv", b"2")
    peor = grande(base / "Series" / "otra" / "Mi serie 1x01.mkv", b"3", 30 * 1024 * 1024)
    os.link(a, s / "Mi serie 1x01 otra vez.mkv")                    # el mismo archivo no es un repetido
    grande(s / "Mi serie 0x01 - Especial.mkv", b"4")
    manana = (dt.date.today() + dt.timedelta(days=3)).isoformat()

    def responde(url, cabeceras):
        if "/search/tv" in url:
            return {"results": [{"id": 50, "name": "Mi serie", "original_name": "Mi serie", "first_air_date": "2020-01-01", "popularity": 5}]}
        if "/season/1" in url:
            return {"episodes": [{"episode_number": n, "air_date": f} for n, f in ((1, "2020-01-01"), (2, "2020-01-08"), (3, "2020-01-15"), (4, manana), (5, None))]}
        return {"seasons": [{"season_number": n, "episode_count": 5, "air_date": f} for n, f in ((0, "2020-01-01"), (1, "2020-01-01"), (2, "2021-01-01"), (3, manana))]}
    t = TMDB("x", descargar=responde)
    motor.tmdb = lambda: t
    motor.series.analizar()
    esperar(motor)
    e = motor.series.estado()
    assert e["faltan"][0]["sueltos"] == [{"temporada": 1, "episodios": [2]}] and e["faltan"][0]["enteras"] == [2] and e["total"] == 1
    r = e["repetidos"][0]
    assert len(e["repetidos"]) == 1 and r["episodio"] == "1x01" and len(r["copias"]) == 2 and r["copias"][1]["ruta"] == str(peor)
    with pytest.raises(ErrorOperacion):
        motor.series.quitar([{"id": r["id"], "conservar": "/x"}])
    motor.series.quitar([{"id": r["id"], "conservar": r["copias"][0]["ruta"]}])
    esperar(motor)
    assert a.exists() and not peor.exists() and [c["nombre"] for c in motor.papelera.lista()] == [peor.name]
    assert motor.series.estado()["repetidos"] == []


def test_buscar_y_bajar_del_tracker(cine):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    t, falso = poner_tracker(motor, del_tracker("1", "Peli 2160p EN", 5, ("a", 9), resolucion="2160p"), del_tracker("2", "Peli 1080p ES", 5, ("a", 9)), del_tracker("3", "Otra ES", 6, ("a", 9)))
    assert [o["id"] for o in motor.coleccion.opciones("pelicula", 5)] == ["2", "1"]
    motor.coleccion.opciones("serie", 5, 2)
    assert falso.pedidos[-1]["seasonNumber"] == "2"
    puestos = []
    motor.download_station().anadir = lambda datos, d: puestos.append(d)
    t._archivo = lambda enlace: b"<html>esto no es un torrent</html>"
    with pytest.raises(ErrorOperacion):
        motor.coleccion.bajar("2", 9)
    t._archivo = lambda enlace: torrent("a", (None, b"123456789"))
    motor.coleccion.bajar("2", 9)
    assert len(puestos) == 1


def test_resumen_semanal(cine):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    enviados = []
    motor.novedades.enviar = lambda texto, foto=None: enviados.append(texto)
    lunes = time.mktime((2026, 12, 21, 9, 5, 0, 0, 0, -1))
    motor.config.actualizar({"telegram_token": "x", "telegram_chat": "1"})
    assert not motor.resumen.revisar(lunes - 86400) and not motor.resumen.revisar(lunes - 3600)
    motor.historial.registrar(tarea=None, origen="/a", destino="/b", modo="x", tipo="pelicula", titulo="Dune <2>", tamano=1, estado="hecho")
    motor.historial._ejecutar("UPDATE operaciones SET fecha=?", (lunes - 1000,))
    motor.resumen.apuntar_vaciado(5 * 1024 ** 3)
    assert motor.resumen.revisar(lunes) and not motor.resumen.revisar(lunes + 600)
    assert "Dune &lt;2&gt;" in enviados[0] and "Vaciados 5 GB" in enviados[0] and "Espacio libre" in enviados[0]
    motor.config.actualizar({"aviso_semanal": False})
    assert not motor.resumen.revisar(lunes + 7 * 86400)
