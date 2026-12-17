import hashlib
import json
import os
import shutil

import pytest

from app import operaciones
from app.operaciones import ErrorOperacion
from app.resembrar import Ficha, TorrentNoValido
from tests.test_motor import crear, entorno  # noqa: F401
from tests.test_torrents import ds, tarea_ds  # noqa: F401

LARGO = 16384


def benc(v):
    if isinstance(v, int):
        return b"i%de" % v
    if isinstance(v, str):
        v = v.encode()
    if isinstance(v, bytes):
        return b"%d:%s" % (len(v), v)
    if isinstance(v, list):
        return b"l" + b"".join(map(benc, v)) + b"e"
    return b"d" + b"".join(benc(k) + benc(v[k]) for k in sorted(v)) + b"e"


def torrent(nombre, *archivos):
    todo = b"".join(c for _, c in archivos)
    info = {"name": nombre, "piece length": LARGO,
            "pieces": b"".join(hashlib.sha1(todo[i:i + LARGO]).digest() for i in range(0, len(todo), LARGO))}
    if len(archivos) == 1 and archivos[0][0] is None:
        info["length"] = len(todo)
    else:
        info["files"] = [{"length": len(c), "path": n.split("/")} for n, c in archivos]
    return benc({"announce": "https://tracker/clave-secreta", "info": info})


class NASNuevo:
    """Añade a la imitación la subida de .torrent de DSM 7."""

    def __init__(self, nas, acepta=True):
        self.nas, self.acepta, self.subidas, self.pausadas = nas, acepta, [], []

    def __call__(self, url, cabeceras, datos):
        if "multipart" in cabeceras["Content-Type"]:
            assert url.endswith("/webapi/entry.cgi") and "S1" not in url
            if cabeceras.get("Cookie") != "id=S1":                           # visto en un DSM 7 real
                return {"success": False, "error": {"code": 119}}
            self.subidas.append(datos)
            return {"success": self.acepta, "data": {"task_id": ["dbid_9"]}, "error": {"code": 120}}
        if b"method=pause" in datos:
            self.pausadas.append(datos)
            return {"success": True}
        r = self.nas(url, cabeceras, datos)
        if b"method=query" in datos:
            r["data"]["SYNO.DownloadStation2.Task"] = {"path": "entry.cgi"}
        return r


@pytest.fixture
def listo(ds, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    nuevo = NASNuevo(nas)
    servicio = motor.gestor()
    servicio._descargar = nuevo
    custodias = []
    monkeypatch.setattr(motor.torrents, "custodiar", lambda *a: custodias.append(a))
    return base, descargas, motor, nas, nuevo, custodias


VIDEO = os.urandom(LARGO * 60 + 777)


def test_renombrado_en_la_biblioteca_vuelve_a_compartirse(listo):
    base, descargas, motor, nas, nuevo, custodias = listo
    peli = crear(base / "Peliculas" / "Dune (2021)" / "Dune (2021).mkv", VIDEO)
    crear(base / "Peliculas" / "Otra.mkv", os.urandom(len(VIDEO)))     # mismo tamaño, otro contenido
    t = torrent("Dune.2021.1080p-GRUPO.mkv", (None, VIDEO))
    r = motor.torrents.resembrar(t, str(descargas))
    assert r["posible"] and r["archivos"][0]["encontrado"] == str(peli) and os.listdir(descargas) == [] and not nuevo.subidas
    r = motor.torrents.resembrar(t, str(descargas), aplicar=True)
    assert r["anadido"] and os.path.samefile(descargas / "Dune.2021.1080p-GRUPO.mkv", peli)
    assert t in nuevo.subidas[0] and f'"{base.name}/Descargas"'.encode() in nuevo.subidas[0]
    assert custodias and "clave-secreta" not in json.dumps(motor.historial._filas("SELECT * FROM operaciones"), default=str)


def test_carpeta_con_extras_que_ya_no_estan(listo):
    base, descargas, motor, nas, nuevo, custodias = listo
    otro = os.urandom(LARGO * 40)
    a, b = crear(base / "Series" / "S" / "e1.mkv", VIDEO), crear(base / "Series" / "S" / "e2.mkv", otro)
    r = motor.torrents.resembrar(torrent("Serie.S01", ("uno.mkv", VIDEO), ("info.nfo", b"n" * 50), ("Sub/dos.mkv", otro)),
                                 str(descargas), aplicar=True)
    assert r["falta"] == 50 and os.path.samefile(descargas / "Serie.S01" / "uno.mkv", a)
    assert os.path.samefile(descargas / "Serie.S01" / "Sub" / "dos.mkv", b)


def test_rechaza_lo_que_no_es_igual(listo, monkeypatch):
    base, descargas, motor, nas, nuevo, custodias = listo
    peli = crear(base / "Peliculas" / "a.mkv", b"editado" + VIDEO[7:])
    t = torrent("a.mkv", (None, VIDEO))
    r = motor.torrents.resembrar(t, str(descargas))
    assert not r["posible"] and "modificado" in r["motivo"]
    with pytest.raises(ErrorOperacion):
        motor.torrents.resembrar(t, str(descargas), aplicar=True)
    peli.unlink()
    assert "No está" in motor.torrents.resembrar(t, str(descargas))["motivo"]
    peli.write_bytes(VIDEO)
    crear(descargas / "a.mkv", b"a medias")
    assert "ya hay otro" in motor.torrents.resembrar(t, str(descargas))["motivo"]
    assert (descargas / "a.mkv").read_bytes() == b"a medias" and not nuevo.subidas
    nas.tareas = [tarea_ds("1", "paused", "x", ("a.mkv", len(VIDEO)))]
    with pytest.raises(ErrorOperacion, match="ya está en Download Station"):
        motor.torrents.resembrar(t, str(descargas))
    with pytest.raises(ErrorOperacion, match="Elige"):
        motor.torrents.resembrar(t, "/etc")


def test_si_no_lo_acepta_lo_cuenta(listo):
    base, descargas, motor, nas, nuevo, custodias = listo
    crear(base / "Peliculas" / "a.mkv", VIDEO)
    nuevo.acepta = False
    r = motor.torrents.resembrar(torrent("b.mkv", (None, VIDEO)), str(descargas), aplicar=True)
    assert not r["anadido"] and "a mano" in r["aviso"] and (descargas / "b.mkv").exists() and not custodias


@pytest.mark.parametrize("estados, final, pausas", [
    ([("hash_checking", 0), ("hash_checking", .5), ("seeding", 1)], "compartiendo", 0),
    ([("waiting", 0), ("downloading", .02)], "pausado", 1),
    ([("downloading", 0), ("hash_checking", 0), ("seeding", 1)], "compartiendo", 0),
    ([("downloading", 0), ("downloading", 0)], "pausado", 1),
    ([("hash_checking", 0), ("downloading", .995)], "casi", 0),
])
def test_custodia(ds, estados, final, pausas):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    nuevo = NASNuevo(nas)
    motor.gestor()._descargar = nuevo
    motor.novedades.enviar = lambda texto, **k: None
    pendientes = iter(estados)
    original = nuevo.nas

    def avanzar(url, cab, datos):
        if b"method=list" in datos:
            e, b = next(pendientes)
            original.tareas = [tarea_ds("viejo", "seeding", destino, ("x.mkv", 1000)), tarea_ds("9", e, destino, ("x.mkv", 1000), bajado=b)]
        return original(url, cab, datos)
    nuevo.nas = avanzar
    assert motor.torrents.custodiar({"viejo"}, "x.mkv", 1000, 1000, pausa=0) == final
    assert len(nuevo.pausadas) == pausas
    if pausas:
        assert b"id=9" in nuevo.pausadas[0] and "ratio" in motor.torrents._notas["9"]


@pytest.mark.parametrize("malo", [b"", b"hola", b"d4:infod4:name2:..6:lengthi5e12:piece lengthi5e6:pieces20:" + b"x" * 20 + b"ee",
                                  b"l" * 5000, b"d4:infode", b"99999999999:a"])
def test_torrents_no_validos(malo):
    with pytest.raises(TorrentNoValido):
        Ficha(malo)


def test_no_se_escapa_de_la_carpeta():
    with pytest.raises(TorrentNoValido):
        Ficha(benc({"info": {"name": "a", "piece length": LARGO, "pieces": b"x" * 20, "files": [{"length": 5, "path": ["..", "b"]}]}}))


@pytest.mark.parametrize("modo", ["enlace_duro", "mover_y_enlazar", "copiar"])
def test_borrar_la_descarga_no_toca_la_biblioteca(tmp_path, modo):
    origen, destino = crear(tmp_path / "Descargas" / "Dune" / "a.mkv", VIDEO), tmp_path / "Peliculas" / "a.mkv"
    operaciones.aplicar(str(origen), str(destino), modo)
    shutil.rmtree(tmp_path / "Descargas" / "Dune")
    assert destino.read_bytes() == VIDEO and not destino.is_symlink()
    with pytest.raises(ErrorOperacion) if modo != "mover_y_enlazar" else pytest.MonkeyPatch.context():
        operaciones.deshacer(str(origen), str(destino), modo)
    assert (destino if modo != "mover_y_enlazar" else origen).read_bytes() == VIDEO


def test_deshacer_no_borra_el_unico_bueno(tmp_path):
    origen, destino = crear(tmp_path / "D" / "a.mkv", VIDEO), tmp_path / "P" / "a.mkv"
    operaciones.aplicar(str(origen), str(destino), "enlace_duro")
    origen.unlink()
    origen.write_bytes(b"a medias")
    with pytest.raises(ErrorOperacion, match="único bueno"):
        operaciones.deshacer(str(origen), str(destino), "enlace_duro")
    origen.unlink()
    origen.symlink_to(destino)
    with pytest.raises(ErrorOperacion, match="único bueno"):
        operaciones.deshacer(str(origen), str(destino), "enlace_duro")
    assert destino.read_bytes() == VIDEO


def esperar(motor):
    with motor._lock:
        pass


@pytest.mark.parametrize("forma", ["enlace_duro", "acceso_directo", "copiar"])
def test_elegir_como_vincularlo(listo, forma):
    base, descargas, motor, nas, nuevo, custodias = listo
    peli = crear(base / "Peliculas" / "Dune.mkv", VIDEO)
    r = motor.torrents.resembrar(torrent("b.mkv", (None, VIDEO)), str(descargas), aplicar=True, forma=forma)
    esperar(motor)
    b = descargas / "b.mkv"
    assert r.get("en_curso") if forma == "copiar" else r["anadido"]
    assert b.read_bytes() == VIDEO and b.is_symlink() == (forma == "acceso_directo") and len(nuevo.subidas) == len(custodias) == 1
    assert b.samefile(peli) == (forma != "copiar") and motor.torrents.proceso == ""
    with pytest.raises(ErrorOperacion):
        motor.torrents.resembrar(torrent("c.mkv", (None, VIDEO)), str(descargas), aplicar=True, forma="mover")


def test_enlace_duro_imposible_no_hace_otra_cosa(listo, monkeypatch):
    base, descargas, motor, nas, nuevo, custodias = listo
    crear(base / "Peliculas" / "Dune.mkv", VIDEO)

    def no(*a, **k):
        raise OSError(18, "EXDEV")
    monkeypatch.setattr(operaciones.os, "link", no)
    with pytest.raises(ErrorOperacion, match="acceso directo o copia"):
        motor.torrents.resembrar(torrent("b.mkv", (None, VIDEO)), str(descargas), aplicar=True, forma="enlace_duro")
    assert not (descargas / "b.mkv").exists() and not nuevo.subidas and not motor._lock.locked()


def test_elegir_el_archivo_a_mano(listo, tmp_path_factory):
    base, descargas, motor, nas, nuevo, custodias = listo
    otro = crear(base / "Otra" / "carpeta" / "x.mkv", VIDEO)        # fuera de las bibliotecas de las tareas
    falso = crear(base / "Otra" / "falso.mkv", os.urandom(len(VIDEO)))
    t = torrent("b.mkv", (None, VIDEO))
    ver = lambda en: motor.torrents.resembrar(t, str(descargas), buscar_en=str(en))  # noqa: E731
    assert not ver("")["posible"]
    assert ver(otro)["archivos"][0]["encontrado"] == str(otro) and ver(base / "Otra")["posible"]
    assert "modificado" in ver(falso)["motivo"]                     # mismo tamaño, pero no es el mismo
    with pytest.raises(ErrorOperacion, match="no ocupa lo mismo"):
        ver(crear(base / "Otra" / "corto.mkv", b"x"))
    fuera = crear(tmp_path_factory.mktemp("fuera") / "x.mkv", VIDEO)
    (base / "Otra" / "enlace.mkv").symlink_to(fuera)
    for malo in (fuera, base / "Otra" / "enlace.mkv"):
        with pytest.raises(ErrorOperacion, match="permitidas"):
            ver(malo)


def test_rescatar_eligiendo_archivo_y_forma(ds):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    nas.tareas = [tarea_ds("1", "finished", destino, ("a.mkv", len(VIDEO)))]
    otro = crear(base / "Otra" / "x.mkv", VIDEO)
    assert motor.torrents.rescatar("1")["pendientes"] == ["a.mkv"]
    with pytest.raises(ErrorOperacion, match="no ocupa lo mismo"):
        motor.torrents.rescatar("1", {str(descargas / "a.mkv"): str(crear(base / "Otra" / "y.mkv"))})
    r = motor.torrents.rescatar("1", {str(descargas / "a.mkv"): str(otro)}, "acceso_directo")
    assert r["reanudado"] and (descargas / "a.mkv").is_symlink() and (descargas / "a.mkv").samefile(otro)


def test_volver_a_cargar_uno_atascado(listo, monkeypatch):
    base, descargas, motor, nas, nuevo, custodias = listo
    monkeypatch.setattr(type(motor.torrents), "PAUSA_RECARGA", 0)
    t, quitadas, original = torrent("a.mkv", (None, VIDEO)), [], nuevo.nas
    atasco = tarea_ds("1", "error", os.path.relpath(descargas, base), ("a.mkv", len(VIDEO)))
    atasco["status_extra"] = {"error_detail": "torrent_duplicate"}
    nas.tareas = [atasco]

    def red(url, cab, datos):
        if b"method=delete" in datos:
            quitadas.append(datos)
            nas.tareas = []
            return {"success": True, "data": [{"id": "1", "error": 0}]}
        return original(url, cab, datos)
    nuevo.nas = red
    monkeypatch.setattr(motor.gestor(), "fuente", lambda id_: t)
    pendientes = lambda: [f for f in os.listdir(motor.config.carpeta) if f.startswith("pendiente-")]  # noqa: E731
    crear(descargas / "a.mkv", b"roto")
    with pytest.raises(ErrorOperacion, match="No se ha tocado nada"):
        motor.torrents.recargar("1")
    assert not quitadas and not pendientes()
    (descargas / "a.mkv").write_bytes(VIDEO)
    assert motor.torrents.recargar("1") == {"ok": True}
    assert len(quitadas) == len(nuevo.subidas) == len(custodias) == 1 and not pendientes()
    nas.tareas, nuevo.acepta = [atasco], False
    with pytest.raises(ErrorOperacion, match="pendiente-"):
        motor.torrents.recargar("1")
    assert open(os.path.join(motor.config.carpeta, pendientes()[0]), "rb").read() == t      # nunca se pierde
    assert (descargas / "a.mkv").read_bytes() == VIDEO


def test_un_finalizado_se_vuelve_a_enlazar_solo(listo, monkeypatch):
    base, descargas, motor, nas, nuevo, custodias = listo
    monkeypatch.setattr(type(motor.torrents), "PAUSA_RECARGA", 0)
    carpeta, cuerpos, original, quitadas = os.path.relpath(descargas, base), {}, nuevo.nas, []
    for id_, n in (("1", "a.mkv"), ("2", "b.mkv")):
        peli = crear(base / "Peliculas" / f"bien {n}", VIDEO)
        os.symlink(os.path.relpath(peli, descargas), descargas / n)         # como lo deja «mover y enlazar»
        cuerpos[id_] = torrent(n, (None, VIDEO))
    nas.tareas = [tarea_ds("1", "finished", carpeta, ("a.mkv", len(VIDEO))), tarea_ds("2", "finished", carpeta, ("b.mkv", len(VIDEO))),
                  tarea_ds("3", "paused", carpeta, ("a.mkv", len(VIDEO)), titulo="pausado por ti")]
    nas.tareas[0]["additional"]["detail"]["seedelapsed"] = 500

    def red(url, cab, datos):
        if b"method=delete" in datos:
            id_ = dict(p.split("=") for p in datos.decode().split("&"))["id"]
            quitadas.append(id_)
            nas.tareas = [t for t in nas.tareas if t["id"] != id_]
            return {"success": True, "data": [{"id": id_, "error": 0}]}
        return original(url, cab, datos)
    nuevo.nas = red
    monkeypatch.setattr(motor.gestor(), "fuente", lambda id_: cuerpos[id_])
    assert motor.torrents.vigilar() == [] and nas.reanudadas == ["1", "2"] and not quitadas      # primero, reanudar
    for t in nas.tareas[:2]:
        t["status"] = "finished"
    avisos = motor.torrents.vigilar()
    assert quitadas == ["1"] and len(avisos) == 1 and "vuelto a enlazar" in avisos[0]             # de uno en uno
    assert motor.compartiendo.previos["a.mkv"] == 500 and (descargas / "a.mkv").is_symlink()
    nas.tareas.append(tarea_ds("9", "hash_checking", carpeta, ("a.mkv", len(VIDEO))))
    assert motor.torrents.vigilar() == [] and quitadas == ["1"]                                   # espera a que acabe
    nas.tareas[-1]["status"] = "seeding"
    motor.torrents.vigilar()
    assert quitadas == ["1", "2"] and nas.reanudadas == ["1", "2"]
    nas.tareas.append(tarea_ds("10", "finished", carpeta, ("a.mkv", len(VIDEO))))                 # repetido de uno que comparte
    motor.torrents.vigilar()
    motor.torrents.vigilar()
    assert quitadas == ["1", "2"] and nas.reanudadas == ["1", "2"]


def test_en_otros_gestores_no_se_toca_tu_pausa(listo, monkeypatch):
    base, descargas, motor, nas, nuevo, custodias = listo
    crear(descargas / "a.mkv", VIDEO)
    nas.tareas = [tarea_ds("1", "finished", os.path.relpath(descargas, base), ("a.mkv", len(VIDEO)))]
    monkeypatch.setattr(motor.gestor(), "absoluto", True)
    motor.torrents.vigilar()
    assert nas.reanudadas == []


def test_tras_mover_se_comprueba_enseguida(listo, monkeypatch):
    from app.planificador import TRAS_MOVER, Planificador
    base, descargas, motor, nas, nuevo, custodias = listo
    vueltas = []
    monkeypatch.setattr(motor.torrents, "vigilar", lambda: vueltas.append(1) or [])
    p = Planificador(motor.config, motor.historial, motor)
    p.mantener(1e9)
    assert len(vueltas) == 1
    motor.movido = 1e9 + 5
    p.mantener(1e9 + 60)
    assert len(vueltas) == 1
    p.mantener(1e9 + 6 + TRAS_MOVER)
    p.mantener(1e9 + 30 + TRAS_MOVER)
    assert len(vueltas) == 2 and motor.movido == 0
