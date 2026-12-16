import pytest

from app import avisos
from app.configuracion import Configuracion
from app.historial import Historial
from app.plex import Plex, carpeta_en_plex, limpiar_token, limpiar_url
from app.red import ErrorFuente
from tests.test_motor import crear, entorno  # noqa: F401


class ServidorPlex:
    def __init__(self):
        self.pedidas, self.listo, self.aceptado = [], False, False

    def __call__(self, url, cabeceras, datos=None):
        self.pedidas.append(url)
        assert "Token" not in url and cabeceras["X-Plex-Client-Identifier"] == "c"
        if url.endswith("/pins"):
            return {"id": 7, "code": "abc"}
        if "/pins/7" in url:
            return {"authToken": "CUENTA" if self.aceptado else None}
        if "/resources" in url:
            return [{"provides": "player"}, {"provides": "server", "owned": True, "name": "NAS", "accessToken": "SERV", "connections": [
                {"uri": "https://x.plex.direct:32400", "address": "192.168.1.99", "port": 32400, "local": True}]}]
        if cabeceras.get("X-Plex-Token") != "SERV":
            raise ErrorFuente("no", 401)
        if "/all" in url:
            return {"MediaContainer": {"Metadata": [{"title": "Dune: Parte dos", "year": 2024, "summary": "Arena.", "audienceRating": 8.3,
                                                     "thumb": "/t/1", "Media": [{"Part": [{"file": "/movies/D/Dune - Parte dos (2024) - 1080p.mkv"}]}]}]
                                       if self.listo else []}}
        if url.endswith("/library/sections"):
            return {"MediaContainer": {"Directory": [
                {"key": "1", "title": "Películas", "type": "movie", "Location": [{"path": "/movies/Peliculas"}]},
                {"key": "2", "title": "Series", "type": "show", "Location": [{"path": "/tv"}]}]}}
        return None


def test_plex_conectar_sin_copiar_token():
    s = ServidorPlex()
    p = Plex("", "", "c", descargar=s)
    c = p.empezar_conexion()
    assert c["pin"] == 7 and "clientID=c" in c["url"] and "code=abc" in c["url"]
    assert p.terminar_conexion(7, "abc") is None
    s.aceptado = True
    assert p.terminar_conexion(7, "abc") == {"url": "http://192.168.1.99:32400", "token": "SERV", "servidor": "NAS"}


def test_plex_actualiza_solo_la_carpeta():
    s = ServidorPlex()
    p = Plex("192.168.1.99", "SERV", "c", descargar=s)
    assert "Películas, Series" in p.probar()
    s.pedidas.clear()
    assert p.actualizar([("/volume5/Disco5/Peliculas/Dune/d.mkv", "pelicula"), ("/volume5/Disco5/Peliculas/Dune/e.mkv", "pelicula")]) == 1
    assert s.pedidas[-1].endswith("/library/sections/1/refresh?path=%2Fmovies%2FPeliculas%2FDune")
    p.actualizar([("/volume5/Disco5/Series/Dark/d.mkv", "serie")])     # no sabe dónde la ve Plex: biblioteca entera
    assert s.pedidas[-1].endswith("/library/sections/2/refresh")
    with pytest.raises(ErrorFuente, match="Conectar con Plex"):
        Plex("192.168.1.99", "VIEJO", "c", descargar=s).probar()


def test_plex_limpia_lo_que_se_pega():
    assert limpiar_token("https://x:32400/a?X-Plex-Token=abc-1_2&b=1") == "abc-1_2" and limpiar_token(" 'tok' ") == "tok"
    assert limpiar_url("192.168.1.99") == limpiar_url("http://192.168.1.99:32400/web/index.html#!/") == "http://192.168.1.99:32400"
    assert limpiar_url("ftp://x") == "" and limpiar_url("") == ""
    assert carpeta_en_plex("/v/P/A", ["/v/P"]) == "/v/P/A" and carpeta_en_plex("/v/P/A", ["/otra"]) is None


def hecho(**k):
    return {"tipo": "serie", "nombre": "Dark", "detalle": {"titulo": "Dark <3", "anio": 2017, "fuente": "tmdb", "id": 5, "tipo": "serie"},
            "temporada": 1, "episodios": [1], "media": {}, "tamano": 2**30, "modo": "enlace_duro", "destino": "/x", **k}


def test_fichas():
    grupos = avisos.agrupar([hecho(episodios=[i]) for i in (1, 2, 3)] + [hecho(temporada=2)])
    assert [len(g) for g in grupos] == [3, 1]
    texto = avisos.ficha(grupos[0])
    assert "Dark &lt;3" in texto and "3 episodios (1 al 3)" in texto and "3,0 GB" in texto and "tv/5" in texto
    largo = hecho(tipo="pelicula", detalle={"titulo": "A & B" * 20, "sinopsis": "<&> palabra " * 400})
    assert len(avisos.ficha([largo])) <= avisos.MAX_PIE


def preparar(entorno, monkeypatch, quien):  # noqa: F811
    base, descargas, motor, tarea = entorno
    motor.config.actualizar({"telegram_token": "t", "telegram_chat": "1", "quien_avisa": quien})
    tarea = motor.config.guardar_tarea({**tarea, "notificar": True, "actualizar_plex": True, "modo": "enlace_duro"})
    s, enviados = ServidorPlex(), []
    p = Plex("http://p", "SERV", "c", descargar=s)
    monkeypatch.setattr(p, "caratula", lambda ruta: b"\xff\xd8\xffimagen")
    motor.plex = lambda: p
    monkeypatch.setattr(avisos, "telegram", lambda token, chat, texto, foto=None: enviados.append((texto, foto)))
    crear(descargas / "Dune.Part.Two.2024.1080p.mkv")
    motor.ejecutar(tarea)
    return motor, s, enviados


def test_avisa_el_organizador(entorno, monkeypatch):  # noqa: F811
    motor, s, enviados = preparar(entorno, monkeypatch, "organizador")
    assert len(enviados) == 1 and "Dune: Parte dos" in enviados[0][0] and "Sigue compartiendo" in enviados[0][0]
    assert any("/refresh" in u for u in s.pedidas)


def test_avisa_plex_cuando_ya_se_ve(entorno, monkeypatch):  # noqa: F811
    from app.novedades import Novedades
    motor, s, enviados = preparar(entorno, monkeypatch, "plex")
    assert enviados == [] and motor.novedades.revisar_plex(1e10 - 5e9) == 1  # pasado el plazo avisa igualmente
    enviados.clear()
    motor, s, enviados = motor, s, enviados
    motor.novedades.pendientes = [{"desde": 1000.0, "hechos": [hecho(tipo="pelicula", destino="/a/Dune - Parte dos (2024) - 1080p.mkv")]}]
    motor.novedades._guardar()
    motor.novedades = Novedades(motor)               # sobrevive a un reinicio
    assert motor.novedades.revisar_plex(1100) == 0 and enviados == []
    s.listo = True
    assert motor.novedades.revisar_plex(1130) == 0   # no pregunta más de una vez por minuto
    assert motor.novedades.revisar_plex(1200) == 1
    texto, foto = enviados[0]
    assert "Dune: Parte dos" in texto and "Arena." in texto and "⭐ 8,3" in texto and "ver en Plex" in texto and foto.startswith(b"\xff\xd8")
    assert motor.novedades.pendientes == []


def test_nadie_avisa(entorno, monkeypatch):  # noqa: F811
    assert preparar(entorno, monkeypatch, "nadie")[2] == []


def test_ajustes_e_historial_estropeados(tmp_path):
    c = Configuracion(str(tmp_path))
    c.poner_contrasena("uno")
    c.actualizar({"idioma": "en-US"})
    (tmp_path / "ajustes.json").write_text("{a medias")
    assert Configuracion(str(tmp_path)).get("contrasena") == "uno"
    (tmp_path / "ajustes.json").write_text("{a medias")
    (tmp_path / "ajustes.json.anterior").write_text("x")
    with pytest.raises(SystemExit):                  # nunca se queda abierta sin contraseña
        Configuracion(str(tmp_path))
    (tmp_path / "h.db").write_bytes(b"basura" * 1000)
    assert Historial(str(tmp_path / "h.db")).lista() == []
    assert any(".estropeado-" in f.name for f in tmp_path.iterdir())


def test_extras_se_activan_si_ya_se_usaban(tmp_path):
    (tmp_path / "ajustes.json").write_text('{"tareas": [{"nombre": "a", "destino_musica": "/m"}], "omdb_clave": "x"}')
    assert Configuracion(str(tmp_path)).get("extras") == ["musica", "fuentes"]
