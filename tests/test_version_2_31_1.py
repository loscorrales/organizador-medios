"""Avisos que esperan en lugar de perderse, y el sitio que se gana de verdad."""
import os

import pytest

from app import avisos
from app.novedades import SEGUIDOS, Novedades

from test_motor import entorno  # noqa: F401
from test_version_2_31 import casa  # noqa: F401


@pytest.fixture
def buzon(entorno, monkeypatch):  # noqa: F811
    motor = entorno[2]
    motor.config.actualizar({"telegram_token": "t", "telegram_chat": "7"})
    b = {"salen": [], "error": None}

    def llamar(token, metodo, datos, imagen=None, espera=30):
        if b["error"]:
            raise b["error"]
        b["salen"].append((metodo, datos.get("text") or datos.get("caption")))
    monkeypatch.setattr(avisos, "_llamar", llamar)
    return motor, b


def error(espera, codigo=429):
    e = avisos.ErrorAviso("no")
    e.espera, e.codigo = espera, codigo
    return e


def test_el_rechazado_espera_y_sobrevive_al_reinicio(buzon):
    motor, b = buzon
    n = motor.novedades
    b["error"] = error(28)
    n.enviar("uno", "http://foto")
    n.enviar("dos")
    b["error"] = None
    ahora = n.cola[0]["fecha"]
    assert n.revisar_cola(ahora + 10) == 0 and not b["salen"]          # Telegram pidió 28 s
    otro = Novedades(motor)
    assert [x["texto"] for x in otro.cola] == ["uno", "dos"]
    assert n.revisar_cola(ahora + 40) == 1 and not n.cola
    assert len(b["salen"]) == 1 and "uno" in b["salen"][0][1] and "dos" in b["salen"][0][1]
    assert Novedades(motor).cola == []
    n.enviar("tres", "http://foto")                                     # y vuelve a salir al momento, con su carátula
    assert b["salen"][-1] == ("sendPhoto", "tres")


def test_si_vuelve_a_fallar_no_se_pierde_nada(buzon):
    motor, b = buzon
    n = motor.novedades
    b["error"] = error(60, None)
    n.enviar("uno")
    ahora = n.cola[0]["fecha"]
    assert n.revisar_cola(ahora + 70) == 0 and len(n.cola) == 1
    assert n.revisar_cola(ahora + 100) == 0
    b["error"] = None
    assert n.revisar_cola(ahora + 140) == 1 and not n.cola
    b["error"] = error(0, 400)                                          # esto no se arregla esperando
    n.enviar("malo")
    assert not n.cola


def test_muchos_seguidos_van_juntos(buzon):
    motor, b = buzon
    n = motor.novedades
    for i in range(SEGUIDOS + 10):
        n.enviar(f"aviso-{i}-" + "x" * 900)
    assert len(b["salen"]) == SEGUIDOS and len(n.cola) == 10
    n.cola[0]["botones"] = [{"id": "a", "texto": "Sí"}]                 # el que pregunta va solo
    assert n.revisar_cola(n.cola[0]["fecha"] + 60) == 4
    juntos = b["salen"][SEGUIDOS:]
    assert all(len(t) <= 4096 for _, t in juntos) and [t.count("aviso-") for _, t in juntos] == [1, 4, 4, 1]


def test_sitio_que_se_gana_de_verdad(casa):  # noqa: F811
    motor, _, viejo, *_, descargas = casa
    motor.config.actualizar({"ds_dias_minimos": 1})
    for t in viejo.t.values():
        t.update(semillas=300)
    biblio = descargas.parent / "aparte"
    biblio.mkdir()
    os.link(descargas / "Uno.mkv", biblio / "Uno.mkv")                  # enlace duro
    os.rename(descargas / "Dos.mkv", biblio / "Dos.mkv")
    os.symlink(biblio / "Dos.mkv", descargas / "Dos.mkv")               # acceso directo
    r = motor.torrents.ayuda_ratio()
    assert [(x["titulo"], x["libera"]) for x in r["sobran"]] == [("Tres.mkv", 60000), ("Dos.mkv", 0), ("Uno.mkv", 0)]
    assert r["libera"] == 60000 and r["total_sobran"] == 3
