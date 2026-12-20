"""Versión 2.13: probar, deshacer, pausar lo que no cabe, elegir disco y botones de Telegram."""
import json
import os

import pytest

from app import avisos
from app.analizador import analizar as leer_nombre
from app.botones import Botones
from app.operaciones import RESERVA, ErrorOperacion
from app.peliculas import Peliculas, es_pelicula
from tests.test_archivos import esperar, grande
from tests.test_motor import crear, entorno  # noqa: F401
from tests.test_mover import dos_discos, mover  # noqa: F401
from tests.test_peliculas import cine, solo  # noqa: F401
from tests.test_servidor import cliente  # noqa: F401
from tests.test_torrents import ds, tarea_ds  # noqa: F401

GB = 1024 ** 3


def foto(base):
    """Todo lo que hay en disco: para comprobar que probar no toca nada."""
    return sorted((str(p), p.lstat().st_ino, p.lstat().st_mtime_ns) for p in base.rglob("*") if "config" not in p.parts)


# ---- nombres ---------------------------------------------------------------
@pytest.mark.parametrize("nombre", ["SERIE DE PRUEBA T06X01 (2016) BDremux 1080p.mkv", "Serie T6x01 (2016).mkv", "Serie 6x01 (2016).mkv", "Serie S06E01 (2016).mkv"])
def test_temporada_con_t(nombre):
    a = leer_nombre(nombre, "Descargas")
    assert (a.tipo, a.temporada, a.episodios) == ("serie", 6, [1]) and "T0" not in a.titulo.upper()


def test_una_carpeta_de_temporada_no_es_de_peliculas(cine):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    for c in ("6ª Temporada", "Temporada 3", "Season 01", "S02"):
        assert not es_pelicula(f"/v/Serie/{c}/Algo (2016).mkv"), c
    assert es_pelicula("/v/Peliculas/Una temporada perfecta (2016)/Una temporada perfecta (2016).mkv") and es_pelicula("/v/S1m0ne (2002)/S1m0ne (2002).mkv")
    a = grande(base / "Peliculas" / "Irati (2022).mkv")
    analizar()
    p = motor.peliculas
    p.archivos[str(base / "Otra" / "Serie T06X01 (2016).mkv")] = dict(p.archivos[str(a)])
    p._guardar()
    assert list(Peliculas(motor).archivos) == [str(a)]            # lo mal leído por versiones anteriores desaparece


# ---- probar ----------------------------------------------------------------
def test_probar_no_toca_nada_y_acierta(cine, dos_discos, monkeypatch):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    a, b = grande(base / "Peliculas" / "Irati (2022).mkv", b"1"), grande(base / "Peliculas4K" / "Irati (2022) 4K.mkv", b"2")
    c, d = grande(base / "Peliculas" / "Larga (2015).mkv", b"3"), grande(base / "Peliculas" / "El mediador (2022).mkv", b"4")
    (descargas / "irati.mkv").symlink_to(a)
    os.link(d, base / "Peliculas" / "otro nombre.mkv")
    v = analizar()["versiones"][0]
    antes, m = foto(base), motor.mover
    pedidos = [{"ruta": str(x), "carpeta": str(y)} for x, y in ((c, dos_discos), (c, base / "Peliculas4K"), (a, dos_discos), (d, dos_discos), ("/etc/passwd", dos_discos), (c, base / "Peliculas"))]
    r = m.simular(pedidos)
    assert "otro disco" in r[0]["texto"] and "inmediato" in r[1]["texto"] and "sigue compartiendo" in r[2]["texto"]
    assert [bool(x["problema"]) for x in r] == [False, False, False, True, True, True]
    q = motor.peliculas.simular(solo(v, b))
    assert len(q) == 1 and "pasa a Descargas" in q[0]["texto"] and not q[0]["problema"]
    assert "papelera 7 días" in motor.coleccion.simular([str(c)])[0]["texto"]
    assert foto(base) == antes
    # tiene en cuenta lo que ocuparían las anteriores
    libre = c.stat().st_size + a.stat().st_size // 2 + RESERVA
    monkeypatch.setattr("app.mover.shutil.disk_usage", lambda r: type("D", (), {"free": libre})())
    r = m.simular([pedidos[0], pedidos[2]])
    assert not r[0]["problema"] and "no cabe" in r[1]["problema"]


def test_probar_quitar_una_y_mover_otra_a_su_sitio(cine):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    a, b = grande(base / "Peliculas" / "Irati (2022).mkv", b"1"), grande(base / "Otras" / "Irati (2022).mkv", b"2")
    v = analizar()["versiones"][0]
    pedido = [{"id": v["id"], "acciones": {str(a): "quitar", str(b): str(base / "Peliculas")}}]
    assert [x["problema"] for x in motor.peliculas.simular(pedido)] == ["", ""]
    motor.peliculas.quitar(pedido)
    esperar(motor)
    assert not motor.repetidos.resultado["errores"] and a.read_bytes()[:1] == b"2" and not b.exists()


# ---- deshacer --------------------------------------------------------------
def test_deshacer_mover_y_renombrar(cine, dos_discos):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    a = grande(base / "Peliculas" / "Irati (2022)" / "Irati (2022).mkv", b"1")
    crear(a.with_suffix(".es.srt"))
    (descargas / "i.mkv").symlink_to(a)
    analizar()
    mover(motor, (a, base / "Peliculas4K"))
    fuera = base / "Peliculas4K" / "Irati (2022)" / "Irati (2022).mkv"
    mover(motor, (fuera, dos_discos))
    lejos = dos_discos / "Irati (2022)" / "Irati (2022).mkv"
    ultimo, primero = motor.historial.cambios()
    assert (descargas / "i.mkv").samefile(lejos) and (ultimo["tipo"], ultimo["ahora"]) == ("movida", str(lejos))
    with pytest.raises(ErrorOperacion, match="deshaz primero"):
        motor.mover.deshacer(primero["id"])
    assert motor.mover.deshacer(ultimo["id"]) is True                 # otro disco: de fondo
    esperar(motor)
    assert motor.repetidos.resultado["texto"] == "Deshecho" and fuera.exists() and not lejos.parent.exists()
    assert motor.mover.deshacer(primero["id"]) is False
    assert (descargas / "i.mkv").samefile(a) and a.with_suffix(".es.srt").exists() and not fuera.parent.exists()
    with pytest.raises(ErrorOperacion, match="ya no se puede"):
        motor.mover.deshacer(primero["id"])
    nueva = motor.peliculas.renombrar(str(a), 3)                      # y un nombre corregido
    c = motor.historial.cambios(1)[0]
    assert c["tipo"] == "renombrada" and not a.exists() and (descargas / "i.mkv").samefile(nueva)
    crear(a, b"otra")
    with pytest.raises(ErrorOperacion, match="mismo nombre"):
        motor.mover.deshacer(c["id"])
    a.unlink()
    assert motor.mover.deshacer(c["id"]) is False and (descargas / "i.mkv").samefile(a) and str(a) in motor.peliculas.archivos


# ---- pausar lo que no cabe -------------------------------------------------
@pytest.fixture
def lleno(ds, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    servicio, hechas, disco = motor.gestor(), [], {"libre": 100 * GB + RESERVA}
    estado = lambda ids, e: [t.update(status=e) for t in nas.tareas if t["id"] in ids]  # noqa: E731
    servicio.pausar = lambda ids: (hechas.append(("pausa", *ids)), estado(ids, "paused"))
    servicio.reanudar = lambda ids: (hechas.append(("sigue", *ids)), estado(ids, "downloading"))
    monkeypatch.setattr("app.espacio._montajes", lambda r: [str(base)])
    monkeypatch.setattr("app.espacio.os.statvfs", lambda r: type("S", (), {"f_blocks": 1000 * GB, "f_frsize": 1, "f_bavail": disco["libre"]})())

    def t(id_, gb, cuando, estado="downloading", bajado=0.0, nombre=None):
        x = tarea_ds(id_, estado, destino, (nombre or f"peli{id_}.mkv", gb * GB), bajado=bajado)
        x["additional"]["detail"]["create_time"] = cuando
        return x
    return base, descargas, motor, nas, hechas, disco, t


def test_pausa_la_ultima_y_la_reanuda(lleno):
    base, descargas, motor, nas, hechas, disco, t = lleno
    e = motor.espacio
    nas.tareas = [t("a", 60, 1), t("c", 50, 3), t("b", 30, 2, "waiting"), t("s", 900, 4, "seeding", 1.0)]
    assert "pelic" in e.frenar()[0] and hechas == [("pausa", "c")]            # la más reciente; con las otras dos basta
    assert e.discos()[0]["bajando"] == 90 * GB and e.revisar() == []           # y deja de contar como que no cabe
    assert e.frenar() == [] and len(hechas) == 1
    from app.espacio import Espacio
    motor.espacio = e = Espacio(motor)                                         # se acuerda tras reiniciar
    disco["libre"] += 50 * GB
    assert "Sigue bajando" in e.frenar()[0] and hechas[-1] == ("sigue", "c") and e.pausadas == []
    disco["libre"] -= 50 * GB
    assert e.frenar() and e.pausadas == ["c"]
    nas.tareas[1]["status"] = "downloading"                                    # la reanudas tú: se respeta
    n = len(hechas)
    assert e.pausadas == ["c"] and all("peliC" not in m for m in e.frenar()) and e.respetar == ["c"]
    assert ("pausa", "c") not in hechas[n:]


def test_no_pausa_lo_que_vuelve_a_compartir_ni_reanuda_lo_tuyo(lleno):
    base, descargas, motor, nas, hechas, disco, t = lleno
    crear(descargas / "entera.mkv")
    nas.tareas = [t("r", 500, 9, "waiting", 0, "entera.mkv"), t("v", 500, 8, "hash_checking", 1.0), t("mia", 5, 1, "paused")]
    assert motor.espacio.frenar() == [] and hechas == [] and motor.espacio.discos()[0]["bajando"] == 5 * GB
    nas.tareas.append(t("x", 400, 10))
    assert motor.espacio.frenar() and hechas == [("pausa", "x")]
    motor.config.actualizar({"pausar_sin_sitio": False})                       # al quitarlo, sigue lo que paró
    assert motor.espacio.frenar() == [] and hechas[-1] == ("sigue", "x") and not motor.espacio.pausadas


# ---- elegir disco ----------------------------------------------------------
def test_elige_el_disco_con_mas_sitio(entorno, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea = entorno
    otra = base / "Disco2" / "Peliculas"
    otra.mkdir(parents=True)
    monkeypatch.setattr(motor.mover, "carpetas", lambda: [{"ruta": str(base / "Peliculas"), "cuatrok": False, "cuantas": 9}, {"ruta": str(otra), "cuatrok": False, "cuantas": 9}])
    discos = [{"nombre": "1", "rutas": [str(base / "Peliculas")], "libre": 10 * GB, "bajando": 0}, {"nombre": "2", "rutas": [str(base / "Disco2")], "libre": 50 * GB, "bajando": 0}]
    monkeypatch.setattr(motor.espacio, "discos", lambda: discos)
    f, f4 = crear(descargas / "Dune.Part.Two.2024.1080p.mkv"), crear(descargas / "Dune.Part.Two.2024.2160p.mkv")
    d = lambda: {i["nombre"]: i["destino"] for i in motor.vista_previa(tarea)["items"]}  # noqa: E731
    assert d()[f.name].startswith(str(base / "Peliculas") + "/")               # desactivado: como siempre
    tarea = motor.config.guardar_tarea({**tarea, "elegir_disco": True})
    assert d()[f.name].startswith(str(otra)) and d()[f4.name].startswith(str(base / "Peliculas4K"))
    motor._discos = (-1e9, [], [], {})
    discos[1]["bajando"] = 45 * GB                                             # lo que aún tiene que bajar cuenta
    assert d()[f.name].startswith(str(base / "Peliculas") + "/")
    motor._discos = (-1e9, [], [], {})
    discos[1]["bajando"] = 0
    f4.unlink()
    destino = d()[f.name]
    r = motor.ejecutar(tarea)
    assert r["hechos"] == 1 and os.path.exists(destino) and destino.startswith(str(otra))
    crear(descargas / "Dune.Part.Two.2024.1080p.mkv", b"repe")                 # ya está en ese disco: no se duplica en el otro
    discos[0]["libre"] = 900 * GB
    motor._discos = (-1e9, [], [], {})
    assert d()[f.name] == destino


# ---- botones de Telegram ---------------------------------------------------
class Bot:
    def __init__(self):
        self.llamadas, self.cola = [], []

    def __call__(self, token, metodo, datos, imagen=None, espera=30):
        self.llamadas.append((metodo, datos))
        if metodo == "getUpdates":
            if isinstance(self.cola, Exception):
                raise self.cola
            r, self.cola = self.cola, []
            return r
        return {}

    def pulsar(self, datos, chat=7):
        self.cola = [{"update_id": 5, "callback_query": {"id": "q", "data": datos, "message": {"message_id": 3, "chat": {"id": chat}}}}]


@pytest.fixture
def bot(entorno, monkeypatch):  # noqa: F811
    b = Bot()
    monkeypatch.setattr(avisos, "_llamar", b)
    entorno[2].config.actualizar({"telegram_token": "t", "telegram_chat": "7", "telegram_botones": True})
    return b


def test_elegir_desde_telegram(entorno, bot):  # noqa: F811
    base, descargas, motor, tarea = entorno
    f = crear(descargas / "Dune.Part.Two.2024.mkv")
    item = {"origen": str(f), "nombre": "<Dune> Part Two 2024.mkv", "motivo": "Dudoso", "analisis": {"tipo": "pelicula", "titulo": "Dune"}, "coincidencia": None}
    assert motor.botones.preguntar(tarea, [item]) == 1 and motor.botones.preguntar(tarea, [item]) == 0     # una sola vez
    datos = bot.llamadas[0][1]
    botones = [x[0] for x in json.loads(datos["reply_markup"])["inline_keyboard"]]
    botones.sort(key=lambda x: "1984" not in x["text"])
    assert len(botones) >= 2 and "Ninguna" in botones[-1]["text"] and "&lt;Dune&gt;" in datos["text"] and all(len(x["callback_data"].encode()) <= 64 for x in botones)
    bot.pulsar(botones[0]["callback_data"], chat=99)                           # otro chat: ni caso
    motor.botones.escuchar()
    assert f.exists() and bot.llamadas[-1][0] == "getUpdates"
    otro = Botones(motor)                                                      # se acuerda tras reiniciar
    bot.pulsar(botones[0]["callback_data"])
    otro.escuchar()
    assert not f.exists() and bot.llamadas[-1][0] == "sendMessage" and "Ordenado" in bot.llamadas[-1][1]["text"]
    assert bot.llamadas[-2][0] == "editMessageReplyMarkup"                      # se quitan los botones
    bot.pulsar(botones[0]["callback_data"])
    otro.escuchar()
    assert "ya está hecho" in bot.llamadas[-1][1]["text"]
    for raro in ("", "x:0", "../..:no", botones[0]["callback_data"].split(":")[0] + ":99"):
        bot.pulsar(raro)
        otro.escuchar()


def test_si_otro_programa_usa_el_bot_se_apaga(entorno, bot):  # noqa: F811
    motor, b = entorno[2], entorno[2].botones
    error = avisos.ErrorAviso("409")
    error.codigo, bot.cola = 409, error
    b._alto.wait = lambda s: s == 20 and b._alto.set()       # 20: ya no escucha
    b.run()
    assert not b.escucha and "otro programa" in bot.llamadas[-1][1]["text"]
    assert motor.botones.preguntar(entorno[3], [{"origen": "/x"}]) == 0


# ---- web -------------------------------------------------------------------
def test_rutas_nuevas(cliente):  # noqa: F811
    web, base = cliente
    assert web("GET", "/api/pendiente")[0] == 401
    web("POST", "/api/primera-vez", {"contrasena": "secreta12"})
    estado, d = web("GET", "/api/pendiente")[:2]
    assert estado == 200 and len(d["pendiente"]) <= 4
    assert web("GET", "/api/cambios")[1] == {"cambios": []}
    for que, lista in (("mover", [{"ruta": "/etc/passwd", "carpeta": str(base / "Peliculas")}]), ("quitar", ["/etc/passwd"])):
        assert web("POST", f"/api/simular/{que}", {"elegidos": lista})[1]["lineas"][0]["problema"]
    assert web("POST", "/api/simular/mover", {"elegidos": "x"})[0] == 400 and web("POST", "/api/simular/mover", {"elegidos": ["x"]})[0] == 400
    assert web("POST", "/api/simular/compartiendo", {})[0] in (200, 409) and web("POST", "/api/cambios/9/deshacer", {})[0] == 409
    assert web("PUT", "/api/ajustes", {"pausar_sin_sitio": False, "telegram_botones": True})[0] == 200


def test_modo_avanzado(cliente):  # noqa: F811
    web, _ = cliente
    web("POST", "/api/primera-vez", {"contrasena": "secreta12"})
    assert web("GET", "/api/archivos")[1]["avanzado"] is False and not any("naliza" in x["texto"] for x in web("GET", "/api/pendiente")[1]["pendiente"])
    assert web("PUT", "/api/ajustes", {"archivos_avanzado": True})[0] == 200
    assert web("GET", "/api/archivos")[1]["avanzado"] is True and web("GET", "/api/ajustes")[1]["pausar_sin_sitio"] is True
    web("PUT", "/api/ajustes", {"tmdb_clave": "x"})
    assert web("GET", "/api/archivos")[1]["avanzado"] is True and any("naliza" in x["texto"] for x in web("GET", "/api/pendiente")[1]["pendiente"])


# ---- interruptores generales -------------------------------------------------
def test_interruptores(entorno, monkeypatch):  # noqa: F811
    from app.planificador import Planificador
    base, descargas, motor, tarea = entorno
    motor.config.guardar_tarea({**tarea, "activa": True, "programacion": {"tipo": "intervalo", "cada": 1, "unidad": "minutos"}})
    assert motor.config.modulos() == {"lite": False, "ordenar": True, "torrents": True, "ficheros": True, "archivos": False, "discos": True, "trackers": False, "registro": False}
    hecho = []
    for quien, que in ((motor.torrents, "vigilar"), (motor.compartiendo, "avanzar"), (motor.respaldo, "revisar"), (motor.peliculas, "reglas")):
        monkeypatch.setattr(quien, que, lambda *a, q=que: hecho.append(q) or [])
    monkeypatch.setattr(motor, "ejecutar", lambda t, d: hecho.append("ordenar") or {"hechos": 0, "errores": 0})

    def pasa(**ajustes):
        motor.config.actualizar(ajustes)
        hecho.clear()
        p = Planificador(motor.config, motor.historial, motor)
        p.revisar(2e9)
        p.mantener(2e9)
        return set(hecho)
    assert pasa() == {"ordenar", "vigilar", "avanzar", "revisar"}
    assert pasa(usar_torrents=False) == {"ordenar"} and pasa(usar_ordenar=False) == set() and pasa(archivos_avanzado=True) == {"reglas"}
    assert pasa(usar_torrents=True, usar_ordenar=True, usar_trackers=True, modo_lite=True) == {"ordenar"} and motor.tracker().configurado is False
    assert pasa(modo_lite=False) == {"ordenar", "vigilar", "avanzar", "revisar", "reglas"}          # vuelve tal como estaba


def test_sin_torrents_se_siguen_protegiendo(ds):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    motor.config.actualizar({"modo_lite": True})
    f = crear(descargas / "Dune.Part.Two.2024.mkv")
    nas.tareas = [tarea_ds("1", "downloading", destino, (f.name, 5), bajado=.5)]
    assert motor.vista_previa(tarea)["items"] == []
    nas.tareas = [tarea_ds("1", "seeding", destino, (f.name, 5))]
    assert motor.ejecutar(tarea)["hechos"] == 1 and f.exists()


def test_apagar_discos_reanuda_lo_pausado(lleno):
    base, descargas, motor, nas, hechas, disco, t = lleno
    nas.tareas = [t("a", 60, 1), t("c", 50, 3)]
    assert motor.espacio.frenar() and hechas == [("pausa", "c")]
    motor.config.actualizar({"usar_discos": False})
    assert motor.espacio.frenar() == [] and hechas[-1] == ("sigue", "c") and motor.espacio.revisar() == []
