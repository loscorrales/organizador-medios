import gzip
import io
import json
import os
import urllib.error

import pytest

from app import mediainfo, musica, red, subtitulos
from app.analizador import Analisis, analizar
from app.fuentes import OMDb, AniDB, TVDB, TVmaze
from app.red import ErrorFuente
from app.tmdb import TMDB
from tests.test_motor import crear, entorno  # noqa: F401


# ---------------------------------------------------------------- respuestas
def tvdb_falso(url, cabeceras, datos=None):
    if url.endswith("/login"):
        assert json.loads(datos) == {"apikey": "k", "pin": "p"}
        return {"data": {"token": "T"}}
    assert cabeceras["Authorization"] == "Bearer T"
    if "/search" in url:
        return {"data": [{"tvdb_id": "81797", "name": "ワンピース", "translations": {"spa": "One Piece", "eng": "One Piece"},
                          "year": "1999", "primary_language": "jpn", "genres": ["Anime"], "aliases": ["OP"]}]}
    ep = lambda id_, s, e, a, n: {"id": id_, "seasonNumber": s, "number": e, "absoluteNumber": a, "name": n,  # noqa: E731
                                  "aired": f"2023-11-{e:02d}"}
    if "/official/eng" in url:
        return {"data": {"episodes": [ep(2, 21, 2, 1085, "Last Wish")]}, "links": {}}
    if "/official/" in url:
        if "page=0" in url:
            return {"data": {"episodes": [ep(1, 21, 1, 1084, "Uno")]}, "links": {"next": "x"}}
        return {"data": {"episodes": [ep(2, 21, 2, 1085, None)]}, "links": {"next": None}}
    if "/absolute/" in url:
        return {"data": {"episodes": [ep(1, 1, 1084, None, "Uno"), ep(2, 1, 1085, None, None)]}, "links": {}}
    if "/dvd/" in url:
        return {"data": {"episodes": []}, "links": {}}
    return {}


def test_tvdb_numeracion_y_orden():
    f = TVDB("k", "p", descargar=tvdb_falso)
    info = analizar("[Grupo] One Piece - 1085 [1080p].mkv")
    c = f.identificar(info)
    assert (c.id, c.titulo, c.anio, c.anime) == ("81797", "One Piece", 1999, True) and c.confianza >= 95
    e = f.episodio(c.id, absoluto=1085)
    assert (e["temporada"], e["episodio"], e["titulo"]) == (21, 2, "Last Wish")  # sin traducción, en inglés
    assert f.episodio(c.id, fecha="2023-11-01")["titulo"] == "Uno"
    absoluto = TVDB("k", "p", orden="absolute", descargar=tvdb_falso).episodio(c.id, temporada=21, episodio=2)
    assert (absoluto["temporada"], absoluto["episodio"]) == (1, 1085)
    dvd = TVDB("k", "p", orden="dvd", descargar=tvdb_falso).episodio(c.id, temporada=21, episodio=2)
    assert (dvd["temporada"], dvd["episodio"]) == (21, 2)  # no está en DVD: se queda el de emisión


def test_tvdb_renueva_el_permiso():
    estado = {"entradas": 0}

    def descargar(url, cabeceras, datos=None):
        if url.endswith("/login"):
            estado["entradas"] += 1
            return {"data": {"token": f"T{estado['entradas']}"}}
        if cabeceras["Authorization"] == "Bearer T1":
            raise ErrorFuente("caducado", 401)
        return {"data": []}
    assert TVDB("k", descargar=descargar).buscar("serie", "x") == [] and estado["entradas"] == 2


def test_tvmaze():
    def descargar(url, cabeceras):
        if "/search/shows" in url:
            return [{"show": {"id": 169, "name": "Breaking Bad", "premiered": "2008-01-20", "weight": 99}}]
        return [{"season": 1, "number": 1, "name": "Pilot", "airdate": "2008-01-20"}]
    f = TVmaze(descargar=descargar)
    f.pausa = 0
    assert f.identificar(Analisis("serie", "Breaking Bad")).id == 169
    assert f.episodio(169, 1, 1)["titulo"] == "Pilot"
    assert f.episodio(169, 9, 9) is None


def test_omdb():
    def descargar(url, cabeceras):
        if "s=Up" in url:
            return {"Response": "False", "Error": "Too many results."}
        if "t=Up" in url:
            return {"Response": "True", "Title": "Up", "Year": "2009", "imdbID": "tt1049413", "Poster": "N/A"}
        if "mala" in url:
            return {"Response": "False", "Error": "Invalid API key!"}
        return {"Response": "True", "Search": [{"Title": "Heat", "Year": "1995", "imdbID": "tt0113277", "Poster": "N/A"}]}
    f = OMDb("k", descargar=descargar)
    assert f.identificar(Analisis("pelicula", "Heat", 1995)).id == "tt0113277"
    assert f.buscar("pelicula", "Up")[0]["anio"] == 2009
    with pytest.raises(ErrorFuente, match="clave"):
        OMDb("mala", descargar=descargar).buscar("pelicula", "x")
    with pytest.raises(ErrorFuente):
        f.detalle("pelicula", "../x")


TITULOS = """<?xml version="1.0"?><animetitles>
<anime aid="1"><title xml:lang="x-jat" type="main">Jujutsu Kaisen</title></anime>
<anime aid="2"><title xml:lang="x-jat" type="main">Jujutsu Kaisen (2023)</title>
  <title xml:lang="en" type="official">Jujutsu Kaisen 2nd Season</title></anime>
<anime aid="3"><title xml:lang="x-jat" type="main">Sousou no Frieren</title>
  <title xml:lang="es" type="official">Frieren: Más allá del fin del viaje</title><title xml:lang="en" type="short">Frieren</title></anime>
</animetitles>""".encode()
FICHA = """<anime id="3"><startdate>2023-09-29</startdate><picture>a.jpg</picture>
<titles><title xml:lang="x-jat" type="main">Sousou no Frieren</title><title xml:lang="es" type="official">Frieren</title></titles>
<episodes><episode><epno type="3">C1</epno><title xml:lang="en">Opening</title></episode>
<episode><epno type="1">12</epno><airdate>2023-12-01</airdate><title xml:lang="en">A Real Hero</title></episode></episodes></anime>""".encode()


def test_anidb_guarda_en_disco_y_no_insiste(tmp_path):
    peticiones = []

    def bajar(url):
        peticiones.append(url)
        return TITULOS if "titles" in url else FICHA
    f = AniDB("cliente", "1", carpeta=str(tmp_path), descargar=bajar)
    c = f.identificar(Analisis("serie", "Frieren", anime=True))
    assert (c.id, c.anio) == (3, 2023)
    assert f.episodio(3, absoluto=12)["titulo"] == "A Real Hero"
    assert f.episodio(3, fecha="2023-12-01")["episodio"] == 12
    AniDB("cliente", "1", carpeta=str(tmp_path), descargar=bajar).buscar("serie", "Frieren")
    assert len(peticiones) == 2  # una lista y una ficha, aunque se pregunte varias veces


def test_anidb_temporadas_sin_cliente(tmp_path):
    f = AniDB(carpeta=str(tmp_path), descargar=lambda url: TITULOS)
    assert f.identificar(Analisis("serie", "Jujutsu Kaisen", temporada=2)).id == 2
    assert f.identificar(Analisis("serie", "Jujutsu Kaisen", temporada=4)).confianza <= 60
    assert f.episodio(2, temporada=2, episodio=5)["episodio"] == 5


def test_anidb_tras_un_fallo_espera(tmp_path):
    veces = []

    def bajar(url):
        veces.append(url)
        return b"<error>Banned</error>"
    f = AniDB(carpeta=str(tmp_path), descargar=bajar)
    for _ in range(3):
        with pytest.raises(ErrorFuente):
            f.buscar("serie", "x")
    assert len(veces) == 1


def test_tmdb_absoluto_y_fecha():
    def descargar(url, cabeceras):
        if "/season/2" in url:
            return {"episodes": [{"episode_number": n, "name": f"T2-{n}", "air_date": f"2021-01-{n:02d}"} for n in (1, 2, 3)]}
        if "/season/1" in url:
            return {"episodes": [{"episode_number": n, "name": f"T1-{n}", "air_date": f"2020-01-{n:02d}"} for n in (1, 2)]}
        return {"seasons": [{"season_number": 0, "episode_count": 5}, {"season_number": 1, "episode_count": 2, "air_date": "2020-01-01"},
                            {"season_number": 2, "episode_count": 3, "air_date": "2021-01-01"}]}
    f = TMDB("k", descargar=descargar)
    assert (f.episodio(1, absoluto=4)["temporada"], f.episodio(1, absoluto=4)["titulo"]) == (2, "T2-2")
    assert f.episodio(1, fecha="2020-01-02")["titulo"] == "T1-2"
    assert f.episodio(1, absoluto=99) is None


# ---------------------------------------------------------------------- red
def test_red_errores_sin_claves_y_reintento(monkeypatch):
    intentos = []

    class Respuesta(io.BytesIO):
        pass

    def abrir(peticion, timeout):
        intentos.append(peticion.full_url)
        if len(intentos) == 1:
            raise urllib.error.HTTPError(peticion.full_url, 503, "x", {"Retry-After": "0"}, io.BytesIO())
        return Respuesta(gzip.compress(b"{}"))
    monkeypatch.setattr(red.urllib.request, "urlopen", abrir)
    assert red.pedir("X", "http://x/?clave=SECRETA") == b"{}" and len(intentos) == 2

    def falla(peticion, timeout):
        raise urllib.error.HTTPError(peticion.full_url, 500, "x", {}, io.BytesIO(b"detalle"))
    monkeypatch.setattr(red.urllib.request, "urlopen", falla)
    with pytest.raises(ErrorFuente) as e:
        red.pedir("X", "http://x/?clave=SECRETA")
    assert "SECRETA" not in str(e.value) and e.value.codigo == 500


# ---------------------------------------------------------------- mediainfo
def test_mediainfo():
    r = mediainfo.interpretar({"media": {"track": [
        {"@type": "General", "Duration": "9960.5", "Title": "x"},
        {"@type": "Video", "Format": "HEVC", "Width": "3840", "Height": "1600", "BitDepth": "10",
         "HDR_Format": "Dolby Vision / SMPTE ST 2086", "HDR_Format_Compatibility": "HDR10 / HDR10"},
        {"@type": "Audio", "Format": "E-AC-3", "Format_AdditionalFeatures": "JOC", "Channels": "6", "Language": "es"},
        {"@type": "Audio", "Format": "DTS", "Format_AdditionalFeatures": "XLL", "Channels": "8", "Language": "en"},
        {"@type": "Text", "Language": "es-ES"}]}})
    assert (r["resolucion"], r["codec_video"], r["hdr"], r["bits"]) == ("2160p", "HEVC", "DV HDR10", "10bit")
    assert (r["codec_audio"], r["canales"], r["atmos"], r["idiomas_audio"]) == ("EAC3", "5.1", "Atmos", ["ES", "EN"])
    assert r["idiomas_subtitulos"] == ["ES"] and r["minutos"] == 166
    assert [mediainfo.resolucion(*x) for x in ((1920, 800), (1440, 1080), (1280, 528), (720, 576), (640, 480))] == \
        ["1080p", "1080p", "720p", "576p", "480p"]
    assert mediainfo.interpretar({})["etiquetas"]["artista"] is None


# ------------------------------------------------------------------- motor
def test_anime_va_a_su_carpeta(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    (base / "Anime").mkdir()
    motor.config.actualizar({"fuente_anime": "tvdb", "formato_anime": "{n}/{n} - {absoluto.pad(4) ?: s00e00}{' - '+t}"})
    original = motor.fuente
    motor.fuente = lambda n: TVDB("k", "p", descargar=tvdb_falso) if n == "tvdb" else original(n)
    tarea = motor.config.guardar_tarea({**tarea, "destino_anime": str(base / "Anime")})
    crear(descargas / "[Grupo] One Piece - 1085 [1080p].mkv")
    crear(descargas / "[Grupo] One Piece - 5000 [1080p].mkv")
    items = {i["nombre"][20:24]: i for i in motor.vista_previa(tarea)["items"]}
    assert items["1085"]["estado"] == "listo"
    assert items["1085"]["destino"] == str(base / "Anime" / "One Piece" / "One Piece - 1085 - Last Wish.mkv")
    assert items["5000"]["estado"] == "revisar" and "temporada" in items["5000"]["motivo"]
    assert motor.ejecutar(tarea)["hechos"] == 1


def test_respaldo_y_aviso_de_clave(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    crear(descargas / "Breaking.Bad.S01E01.mkv")
    motor.config.actualizar({"fuente_series": "tvdb"})
    previa = motor.vista_previa(tarea)
    assert previa["items"][0]["estado"] == "revisar" and "TheTVDB" in previa["items"][0]["motivo"]
    assert any("TheTVDB" in a for a in previa["avisos"])

    def maze(url, cabeceras):
        if "/search" in url:
            return [{"show": {"id": 169, "name": "Breaking Bad", "premiered": "2008-01-20"}}]
        return [{"season": 1, "number": 1, "name": "Pilot", "airdate": "2008-01-20"}]
    original, f = motor.fuente, TVmaze(descargar=maze)
    motor.fuente = lambda n: f if n == "tvmaze" else original(n)
    motor.config.actualizar({"probar_otras_fuentes": True})
    item = motor.vista_previa(tarea)["items"][0]
    assert item["estado"] == "listo" and item["coincidencia"]["fuente"] == "tvmaze"
    assert item["destino"].endswith("Breaking Bad (2008) - S01E01 - Pilot.mkv")


def test_formato_con_datos_del_archivo(entorno, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea = entorno
    monkeypatch.setattr(mediainfo, "leer", lambda ruta: {"resolucion": "2160p", "codec_video": "HEVC"})
    motor.config.actualizar({"formato_pelicula": "{n} ({y}) [{vf} {vc}] {'{tmdb-'+tmdbid+'}'}"})
    crear(descargas / "Dune.Part.Two.2024.mkv")
    item = motor.vista_previa(tarea)["items"][0]
    # Sin resolución en el nombre, la del archivo decide también la carpeta 4K.
    assert item["destino"] == str(base / "Peliculas4K" / "Dune - Parte dos (2024) [2160p HEVC] {tmdb-693134}.mkv")


# ------------------------------------------------------------------- música
MBID = "11111111-1111-1111-1111-111111111111"
GRABACION = {"id": MBID, "title": "Entre dos aguas", "artist-credit": [{"name": "Paco de Lucía"}], "genres": [{"name": "flamenco", "count": 3}],
             "releases": [
                 {"title": "Recopilatorio", "status": "Official", "date": "1970", "media": [{"position": 2, "tracks": [{"position": 9}]}],
                  "release-group": {"primary-type": "Album", "secondary-types": ["Compilation"]}},
                 {"title": "Fuente y caudal", "status": "Official", "date": "1990", "artist-credit": [{"name": "Paco de Lucía"}],
                  "media": [{"position": 1, "tracks": [{"position": 1}]}],
                  "release-group": {"primary-type": "Album", "first-release-date": "1973-01-01"}}]}


def servicios_musica(clave="k"):
    def acoustid(url, cabeceras, datos):
        assert cabeceras["Acoustid-App-Key"] == "k" and cabeceras["Acoustid-User-Key"] == "u"
        return {"status": "ok", "results": [{"score": 0.4}, {"score": 0.97, "recordings": [{"id": MBID, "title": "x"}]}]}

    def brainz(url, cabeceras):
        return GRABACION if MBID in url else {"recordings": [GRABACION]}
    a = musica.AcoustID(clave, "u", descargar=acoustid, huella=lambda ruta: (240, "HUELLA"))
    return a, musica.MusicBrainz(descargar=brainz)


def test_musica_completa(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    (base / "Musica").mkdir()
    crear(descargas / "disco" / "01 pista.flac")
    crear(descargas / "disco" / "Cover.jpg")
    assert motor.vista_previa(tarea)["items"] == []  # sin carpeta de música no se toca el audio
    tarea = motor.config.guardar_tarea({**tarea, "destino_musica": str(base / "Musica"), "tamano_minimo_mb": 50})
    a, m = servicios_musica()
    motor.acoustid, motor.musicbrainz = lambda: a, lambda: m
    item = motor.vista_previa(tarea)["items"][0]
    destino = base / "Musica" / "Paco de Lucía" / "Fuente y caudal (1973)" / "01 - Entre dos aguas.flac"
    assert (item["estado"], item["destino"]) == ("listo", str(destino))
    assert motor.ejecutar(tarea)["hechos"] == 1
    assert destino.exists() and (destino.parent / "cover.jpg").exists() and not (descargas / "disco").exists()
    motor.deshacer(motor.historial.lista()[0]["id"])
    assert (descargas / "disco" / "01 pista.flac").exists() and not (base / "Musica" / "Paco de Lucía").exists()


def test_musica_el_album_del_archivo_manda():
    a, m = servicios_musica(clave="")
    etiquetas = {"artista": "Paco de Lucía", "titulo": "Entre dos aguas"}
    c, aviso = musica.identificar("/x/01.flac", etiquetas, a, m)
    assert c.album == "Fuente y caudal" and c.confianza <= 70 and "suposición" in aviso
    c, aviso = musica.identificar("/x/01.flac", {**etiquetas, "album": "Fuente y Caudal"}, a, m)
    assert (c.fuente, c.confianza, c.anio, aviso) == ("musicbrainz", 100, 1973, "")
    c, aviso = musica.identificar("/x/01.flac", {**etiquetas, "album": "En directo en Tokio"}, a, m)
    assert (c.fuente, c.album) == ("etiquetas", "En directo en Tokio")


def test_musica_a_mano_y_sin_red(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    tarea = motor.config.guardar_tarea({**tarea, "destino_musica": str(base / "Musica")})

    def sin_red(*_):
        raise ErrorFuente("Sin conexión.")
    motor.musicbrainz = lambda: musica.MusicBrainz(descargar=sin_red)
    ruta = crear(descargas / "03 - Triana - Abre la puerta.mp3")
    item = motor.vista_previa(tarea)["items"][0]
    assert item["estado"] == "revisar" and item["coincidencia"]["artista"] == "Triana"
    item = motor.preparar(tarea, str(ruta), 5, forzar={"artista": "Triana", "album": "El patio", "titulo": "Abre la puerta",
                                                     "pista": "1", "anio": ""})
    assert item["estado"] == "listo" and item["destino"].endswith("Triana/El patio/01 - Abre la puerta.mp3")


# --------------------------------------------------------------- subtítulos
def test_hash_conocido(tmp_path):
    # Ceros: el hash es justo el tamaño del archivo.
    ruta = crear(tmp_path / "a.mkv", b"\0" * 200000)
    assert subtitulos.hash_video(str(ruta)) == f"{200000:016x}"
    datos = bytearray(200000)
    datos[0], datos[-8] = 5, 7
    ruta.write_bytes(datos)
    assert subtitulos.hash_video(str(ruta)) == f"{200012:016x}"
    assert subtitulos.hash_video(str(crear(tmp_path / "b.mkv", b"x"))) is None


def opensubtitles_falso(registro, enlace="https://www.opensubtitles.com/download/x"):
    def descargar(url, cabeceras, datos=None):
        registro.append(url)
        assert cabeceras["Api-Key"] == "k"
        if url.endswith("/login"):
            return {"token": "T", "base_url": "vip-api.opensubtitles.com"}
        if url.endswith("/download"):
            assert "vip-api" in url and cabeceras["Authorization"] == "Bearer T"
            return {"link": enlace}
        return {"data": [
            {"attributes": {"moviehash_match": True, "ai_translated": True, "files": [{"file_id": 1}]}},
            {"attributes": {"moviehash_match": True, "download_count": 5, "files": [{"file_id": 2}]}}]}
    return subtitulos.OpenSubtitles("k", "yo", "c", descargar=descargar, bajar=lambda url: b"1\n00:00:01 --> 00:00:02\nHola\n")


def test_subtitulos_al_ordenar_y_deshacer(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    registro = []
    servicio = opensubtitles_falso(registro)
    motor.opensubtitles = lambda: servicio
    tarea = motor.config.guardar_tarea({**tarea, "descargar_subtitulos": True})
    crear(descargas / "Dune.Part.Two.2024.1080p.mkv", b"v" * 200000)
    resumen = motor.ejecutar(tarea)
    sub = base / "Peliculas" / "Dune - Parte dos (2024)" / "Dune - Parte dos (2024) - 1080p.es.srt"
    assert resumen["subtitulos"] == 1 and "Hola" in sub.read_text()
    op = motor.historial.lista()[0]
    antes = len(registro)
    assert motor.subtitulos_de(op["id"]) == {"creados": [], "avisos": []} and len(registro) == antes  # ya lo tiene
    motor.deshacer(op["id"])
    assert not sub.parent.exists()


def test_subtitulos_enlace_ajeno_se_rechaza(tmp_path):
    video = crear(tmp_path / "a.mkv", b"v" * 200000)
    servicio = opensubtitles_falso([], "http://malo.example/x")
    creados, avisos = subtitulos.completar(str(video), {}, servicio, ["es"])
    assert creados == [] and "válido" in avisos[0]
    assert os.listdir(tmp_path) == ["a.mkv"]
