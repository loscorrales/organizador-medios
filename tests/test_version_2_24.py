"""Versión 2.24: avisos a elegir, nombres en bloque, lo aprendido, línea de tiempo, arreglarlo todo y el bot."""
import time

import pytest

from app import avisos
from app.aprendido import Aprendido
from app.novedades import Novedades
from app.operaciones import ErrorOperacion
from app.puente import Puente
from tests.test_archivos import esperar, grande
from tests.test_mejoras import bot  # noqa: F401
from tests.test_motor import crear, entorno  # noqa: F401
from tests.test_peliculas import cine  # noqa: F401
from tests.test_servidor import cliente  # noqa: F401
from tests.test_torrents import ds, tarea_ds  # noqa: F401

CLAVE = "x" * 43
HORA = lambda h, m=0, dia=10: time.mktime((2026, 3, dia, h, m, 0, 0, 0, -1))  # noqa: E731


# ---- avisos ------------------------------------------------------------------
def test_cada_aviso_va_por_donde_dices(entorno, bot):  # noqa: F811
    motor = entorno[2]
    n, textos = motor.novedades, lambda: [d["text"] for m, d in bot.llamadas if m == "sendMessage"]
    motor.config.actualizar({"avisos": {"torrents": "no", "espacio": "manana"}})
    n.enviar("uno", tipo="torrents")
    n.enviar("dos", tipo="espacio", breve="· queda poco")
    n.enviar("tres", tipo="dudas")
    n.enviar("cuatro")
    assert textos() == ["tres", "cuatro"]
    n = motor.novedades = Novedades(motor)                        # sobrevive a un reinicio
    assert not n.revisar_manana(HORA(8)) and n.revisar_manana(HORA(9, 1))
    assert "queda poco" in textos()[-1] and len(textos()) == 3
    n.enviar("cinco", tipo="espacio")
    assert not n.revisar_manana(HORA(12)) and n.revisar_manana(HORA(9, 5, 11))      # uno al día


def test_de_noche_se_junta(entorno, bot):  # noqa: F811
    motor = entorno[2]
    motor.config.actualizar({"avisos_silencio": True})
    motor.novedades.enviar("de noche", tipo="dudas", ahora=HORA(23, 30))
    motor.novedades.enviar("de madrugada", tipo="dudas", ahora=HORA(4))
    assert not bot.llamadas
    motor.novedades.enviar("de día", tipo="dudas", ahora=HORA(13))
    assert len(bot.llamadas) == 1


# ---- aprender ------------------------------------------------------------------
def test_aprende_y_olvida(entorno):  # noqa: F811
    motor = entorno[2]
    a = motor.aprendido
    a.aprender("pelicula", "Cosa Rara", 2010, {"id": 1, "fuente": "tmdb", "titulo": "Dune", "anio": 1984})
    a = Aprendido(motor)
    assert a.buscar("pelicula", "cosa  rara", 2010)["id"] == 1 and not a.buscar("pelicula", "Cosa Rara", 2011) and not a.buscar("serie", "Cosa Rara", 2010)
    a.olvidar(a.lista()[0]["clave"])
    assert not Aprendido(motor).lista()


def test_una_correccion_vale_para_la_siguiente(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    f = crear(descargas / "Cosa.Rara.2010.mkv")
    item = motor.preparar(tarea, str(f), 5, forzar={"tipo": "pelicula", "id": 1, "fuente": "tmdb"})
    assert motor.aplicar(tarea, [item])["hechos"] == 1
    crear(descargas / "Cosa.Rara.2010.720p.mkv", b"otra")
    assert motor.vista_previa(tarea)["items"][0]["coincidencia"]["id"] == 1


# ---- en bloque -------------------------------------------------------------------
def test_nombres_en_bloque_y_deshacer(cine):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    a = grande(base / "Peliculas" / "irati.2022.1080p.mkv", b"1")
    (descargas / "i.mkv").symlink_to(a)
    analizar()
    e = motor.enbloque
    e.mirar()
    esperar(motor)
    c = e.estado()["grupos"][0]["cambios"]
    assert len(c) == 1 and a.exists()                              # mirar no toca nada
    with pytest.raises(ErrorOperacion):
        e.aplicar(["/etc/passwd"])
    e.aplicar([c[0]["ruta"]])
    esperar(motor)
    nueva = base / "Peliculas" / c[0]["ahora"]
    assert nueva.exists() and not a.exists() and (descargas / "i.mkv").samefile(nueva)
    e.deshacer()
    esperar(motor)
    assert a.exists() and not nueva.exists() and (descargas / "i.mkv").samefile(a)


def test_arreglar_todo_termina_sin_fallos(ds):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    nas.tareas = [tarea_ds("1", "seeding", destino, ("a.mkv", 5))]
    crear(descargas / "a.mkv")
    motor.arreglar.lanzar()
    esperar(motor)
    assert motor.arreglar.cuando and not motor.arreglar.fallos, motor.arreglar.fallos


def test_linea_de_tiempo(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    crear(descargas / "Dune.Part.Two.2024.1080p.mkv")
    motor.ejecutar(tarea)
    d = motor.historial.por_dias([])
    assert len(d) == 1 and any("Dune" in x for x in d[0]["entran"])


# ---- el bot de descargas ------------------------------------------------------------
def conectar(motor):
    p = motor.puente
    p.abrir()
    p.permitir(p.emparejar(CLAVE, "Casa")["codigo"])
    return p


def test_solo_entra_con_permiso(cliente):  # noqa: F811
    c, base = cliente
    c("POST", "/api/primera-vez", {"contrasena": "secreta1"})
    pedir = lambda clave=CLAVE: c("POST", "/api/bot/emparejar", {"clave": clave, "nombre": "Casa"})  # noqa: E731
    assert pedir()[0] == 403                                          # la puerta está cerrada
    c("POST", "/api/puente/abrir", {})
    assert pedir("corta")[0] == 403
    cod = pedir()[1]["codigo"]
    assert c("POST", "/api/bot/hola", {})[0] == 401
    assert c("GET", "/api/puente")[1]["pide"] == {"codigo": cod, "nombre": "Casa"}
    assert c("POST", "/api/puente/permitir", {"codigo": "nada"})[0] == 400
    assert c("POST", "/api/puente/permitir", {"codigo": cod})[1]["conectado"]
    assert pedir()[1] == {"conectado": True} and pedir("y" * 43)[0] == 403       # y se vuelve a cerrar
    assert "bot_huella" not in c("GET", "/api/ajustes")[1] and CLAVE not in (base / "config" / "ajustes.json").read_text()
    c("POST", "/api/salir", {})
    assert c("GET", "/api/puente")[0] == 401 and c("POST", "/api/puente/abrir", {})[0] == 401


def test_dice_lo_que_ya_tienes(cine, monkeypatch):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    grande(base / "Peliculas" / "Irati (2022).mkv", b"1")
    analizar()
    p = motor.puente
    assert "1080p" in p.consultar({"nombre": "Irati 2022 2160p UHD", "tmdb": 2})["tengo"][0]
    assert p.consultar({"nombre": "Irati.2022.2160p"})["tengo"] and not p.consultar({"nombre": "Otra 2020", "tmdb": 77})["tengo"]
    motor.series.archivos = {str(grande(base / "Series" / f"Serie S01E0{i}.mkv", bytes([i]))): {"titulo": "Serie", "temporada": 1, "episodios": [i], "tamano": 1} for i in (1, 2)}
    assert p.consultar({"nombre": "Serie S01E02 1080p"})["tengo"] == ["1x02"] and not p.consultar({"nombre": "Serie S01E05"})["tengo"]
    assert p.consultar({"nombre": "Serie S01 2160p"})["tengo"] == ["Temporada 1: 2 episodios"]


def test_lo_pedido_lo_cuenta_el_bot_y_lo_demas_el_organizador(entorno, bot):  # noqa: F811
    base, descargas, motor, tarea = entorno
    p = conectar(motor)
    tarea = motor.config.guardar_tarea({**tarea, "notificar": True})
    motor.config.actualizar({"avisos": {"nuevo": "no"}, "avisos_bot": {"nuevo": "descargas"}})   # lo pedido se contesta aunque lo demás esté callado
    p.seguir("Dune.Part.Two.2024.1080p.mkv")
    crear(descargas / "Dune.Part.Two.2024.1080p.mkv")
    assert motor.ejecutar(tarea)["hechos"] == 1
    x, = p.novedades([])
    assert "Dune" in x["texto"] and x["nombre"] == "Dune.Part.Two.2024.1080p.mkv" and not bot.llamadas
    assert len(Puente(motor).novedades([])) == 1 and not p.novedades([x["id"]])


def test_si_el_bot_se_cae_avisa_el_organizador(entorno, bot):  # noqa: F811
    base, descargas, motor, tarea = entorno
    p = conectar(motor)
    motor.config.actualizar({"avisos_bot": {"nuevo": "descargas"}})
    tarea = motor.config.guardar_tarea({**tarea, "notificar": True})
    p.seguir("Dune.Part.Two.2024.1080p.mkv")
    crear(descargas / "Dune.Part.Two.2024.1080p.mkv")
    motor.ejecutar(tarea)
    p.revisar(time.time() + 60)
    assert not bot.llamadas
    p.revisar(time.time() + 700)
    assert len(bot.llamadas) == 1 and not p.listos
    p.visto = 0                                                          # dormido desde antes: ni se le espera
    p.seguir("The.Last.of.Us.S02E03.1080p.WEB-DL.mkv")
    crear(descargas / "The.Last.of.Us.S02E03.1080p.WEB-DL.mkv")
    motor.ejecutar(tarea)
    assert len(bot.llamadas) == 2 and not p.listos


def test_quitar_la_otra_version_sin_cortar_su_torrent(cine):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    p = conectar(motor)
    motor.config.actualizar({"avisos_bot": {"nuevo": "descargas"}})
    vieja, otra = grande(base / "Peliculas" / "Irati (2022).mkv", b"1"), grande(base / "Peliculas" / "Larga (2015).mkv", b"2")
    (descargas / "irati.mkv").symlink_to(vieja)
    analizar()
    nueva = grande(base / "Peliculas4K" / "Irati (2022) 4K.mkv", b"3")
    p.seguir("pack")
    h = {"tipo": "pelicula", "detalle": {"id": 2, "fuente": "tmdb", "titulo": "Irati", "anio": 2022}, "media": {}, "tamano": 1, "modo": "mover", "nombre": "Irati",
         "origen": str(descargas / "pack" / "x.mkv"), "destino": str(nueva)}
    motor.novedades.ficha([h])
    boton, = p.novedades([])[0]["otras"]
    assert "1080p" in boton["texto"]
    nueva.rename(base / "fuera.mkv")                                      # sin la nueva, la vieja no se toca
    with pytest.raises(ErrorOperacion, match="No he quitado nada"):
        p.quitar(boton["id"])
    (base / "fuera.mkv").rename(nueva)
    assert "sigue compartiendo" in p.quitar(boton["id"]) and not vieja.exists() and nueva.exists() and otra.exists()
    assert (descargas / "irati.mkv").read_bytes()[:1] == b"1"
    with pytest.raises(ErrorOperacion, match="ya está hecho"):
        p.quitar(boton["id"])


def test_cambiar_avisos_desde_el_bot(entorno):  # noqa: F811
    p = conectar(entorno[2])
    assert next(x for x in p.avisos("nuevo") if x["id"] == "nuevo")["modo"] == "manana" and len(p.avisos("inventado")) == 11
    assert avisos.MAX_PIE == 1024
