import json

from app import actualizar, novedades
from tests.test_mejoras import bot  # noqa: F401
from tests.test_motor import entorno  # noqa: F401
from tests.test_version_2_24 import conectar


def test_cada_aviso_por_su_bot_y_preguntando(entorno, bot):  # noqa: F811
    motor = entorno[2]
    conectar(motor)
    motor.puente.visto = motor.reloj()
    n = motor.novedades
    motor.config.actualizar({"avisos": {"torrents": "preguntar", "espacio": "preguntar"}, "avisos_bot": {"torrents": "descargas", "inventado": "descargas", "nuevo": "otro"}})
    assert n.modo("espacio") == "ya" and n.canal("torrents") == "descargas" and n.canal("nuevo") == "novedades"
    llamadas = len(bot.llamadas)
    n.enviar("⚠️ Parado", tipo="torrents", botones=[("▶️ Reanudar", {"accion": "reanudar", "tid": "dbid_1"}), ("Dejarlo", {"accion": "nada"})])
    x = motor.puente.listos[-1]
    assert len(bot.llamadas) == llamadas and x["texto"] == "⚠️ Parado" and [b["texto"] for b in x["botones"]] == ["▶️ Reanudar", "Dejarlo"]
    assert "dbid_1" not in json.dumps(x)                          # al bot solo le llegan ids
    reanudados = []
    motor.gestor = lambda: type("G", (), {"reanudar": lambda self, ids: reanudados.extend(ids)})()
    assert n.pulsar(x["botones"][0]["id"]) == ("▶️ Reanudado.", True) and reanudados == ["dbid_1"]
    assert n.pulsar(x["botones"][0]["id"])[0].startswith("Eso ya está hecho") and n.pulsar("inventado")[1]
    n.enviar("💾 Poco sitio", tipo="espacio", botones=[("x", {"accion": "nada"})])      # «espacio» no pregunta: sale normal
    assert bot.llamadas[-1][0] == "sendMessage" and "reply_markup" not in bot.llamadas[-1][1]
    motor.puente.visto = 0                                         # el bot está dormido: sale por el de novedades
    n.enviar("⚠️ Otro", tipo="torrents")
    assert bot.llamadas[-1][1]["text"] == "⚠️ Otro"


def test_lo_de_la_manana_por_cada_bot(entorno, bot):  # noqa: F811
    motor = entorno[2]
    conectar(motor)
    motor.puente.visto = motor.reloj()
    n = motor.novedades
    motor.config.actualizar({"avisos": {"torrents": "manana", "limpieza": "manana"}, "avisos_bot": {"torrents": "descargas"}, "avisos_hora": "00:00"})
    n.enviar("a", tipo="torrents", breve="parado")
    n.enviar("b", tipo="limpieza", breve="limpio")
    assert n.revisar_manana(10_000_000_000)
    assert "parado" in motor.puente.listos[-1]["texto"] and "limpio" not in motor.puente.listos[-1]["texto"]
    assert "limpio" in bot.llamadas[-1][1]["text"] and "parado" not in bot.llamadas[-1][1]["text"]


def test_version_nueva_se_avisa_una_vez(entorno, bot):  # noqa: F811
    motor = entorno[2]
    motor.config.actualizar({"avisos": {"version": "preguntar"}, "portainer_url": "http://p:9000", "portainer_clave": "k"})
    motor.version.nueva = {"version": "9.9.9", "cambios": ["Algo <nuevo>"]}
    from app.planificador import Planificador
    p = Planificador.__new__(Planificador)
    p.motor, p.config = motor, motor.config
    antes = len(bot.llamadas)
    p._avisar_version()
    p._avisar_version()
    nuevos = [l for l in bot.llamadas[antes:] if l[0] == "sendMessage"]
    assert len(nuevos) == 1 and "9.9.9" in nuevos[0][1]["text"] and "&lt;nuevo&gt;" in nuevos[0][1]["text"]
    assert "Actualizar" in nuevos[0][1]["reply_markup"]


def test_actualizar_con_portainer(entorno, monkeypatch):  # noqa: F811
    motor = entorno[2]
    pedidas = []

    class Resp:
        def __init__(self, datos):
            self.datos = json.dumps(datos).encode()

        def read(self):
            return self.datos

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def abrir(peticion, timeout=0):
        pedidas.append((peticion.get_method(), peticion.full_url, peticion.data and json.loads(peticion.data), peticion.get_header("X-api-key")))
        if peticion.full_url.endswith("/api/stacks"):
            return Resp([{"Id": 5, "Name": "organizador-medios", "EndpointId": 3, "Env": [{"name": "A", "value": "1"}]}, {"Id": 7, "Name": "bot", "EndpointId": 3}])
        if peticion.full_url.endswith("/file"):
            return Resp({"StackFileContent": "services: {}"})
        return Resp({})
    monkeypatch.setattr(actualizar.urllib.request, "urlopen", abrir)
    a = motor.actualizador
    assert not a.configurado
    motor.config.actualizar({"portainer_url": "http://p:9000", "portainer_clave": "clave", "portainer_bot": "bot"})
    assert "«organizador-medios» y «bot»" in a.probar()
    hilos = []
    monkeypatch.setattr(actualizar.threading, "Thread", lambda target, **k: type("H", (), {"start": lambda self: hilos.append(target)})())
    assert "Actualizando" in a.actualizar() and a.actualizar() == "Ya se está actualizando."
    hilos[0]()
    puts = [p for p in pedidas if p[0] == "PUT"]
    assert [p[1] for p in puts] == ["http://p:9000/api/stacks/7?endpointId=3", "http://p:9000/api/stacks/5?endpointId=3"]      # primero el bot
    assert puts[1][2] == {"stackFileContent": "services: {}", "env": [{"name": "A", "value": "1"}], "prune": False, "pullImage": True}
    assert all(p[3] == "clave" for p in pedidas) and not a.en_curso and not a.error
    motor.config.actualizar({"portainer_stack": "otro"})
    a.actualizar()
    hilos[-1]()
    assert "no hay ningún stack «otro»" in a.error


def test_modos_y_bots_en_ajustes(entorno):  # noqa: F811
    assert novedades.Novedades.modos("espacio") == ("ya", "manana", "no") and "preguntar" in novedades.Novedades.modos("dudas")


def test_lo_pedido_por_el_bot_llega_por_el_de_novedades(entorno, bot):  # noqa: F811
    from tests.test_motor import crear
    base, descargas, motor, tarea = entorno
    p = conectar(motor)
    tarea = motor.config.guardar_tarea({**tarea, "notificar": True})
    p.seguir("Dune.Part.Two.2024.1080p.mkv")
    crear(descargas / "Dune.Part.Two.2024.1080p.mkv")
    assert motor.ejecutar(tarea)["hechos"] == 1
    x, = p.novedades([])
    assert x["callar"] and x["nombre"] == "Dune.Part.Two.2024.1080p.mkv" and not x["texto"]       # el bot deja de esperarlo
    assert "Dune" in bot.llamadas[-1][1].get("caption", bot.llamadas[-1][1].get("text", ""))
