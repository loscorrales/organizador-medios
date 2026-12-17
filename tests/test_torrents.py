import json
import os
import urllib.parse

import pytest

from app import descargas, operaciones
from app.descargas import DownloadStation
from app.operaciones import ErrorOperacion
from app.red import ErrorFuente
from app.torrents import Vigilante
from tests.test_motor import crear, entorno  # noqa: F401

GRANDE = 21 * 1024 * 1024


class NAS:
    """Imita la API de Download Station."""

    def __init__(self, *tareas, dos_pasos=False):
        self.tareas, self.reanudadas, self.entradas, self.sid, self.dos_pasos, self.caido = list(tareas), [], [], "S1", dos_pasos, False

    def __call__(self, url, cabeceras, datos):
        if self.caido:
            raise ErrorFuente("No se pudo conectar con Download Station.")
        assert "passwd" not in url and "secreta" not in url
        p = dict(urllib.parse.parse_qsl(datos.decode()))
        if p["method"] == "query":
            return {"success": True, "data": {"SYNO.API.Auth": {"path": "entry.cgi", "maxVersion": 7},
                                              "SYNO.DownloadStation.Task": {"path": "DownloadStation/task.cgi"}}}
        if p["method"] == "login":
            self.entradas.append(p)
            if p["passwd"] != "secreta":
                return {"success": False, "error": {"code": 400}}
            if self.dos_pasos and not p.get("device_id") and p.get("otp_code") != "123456":
                return {"success": False, "error": {"code": 403}}
            return {"success": True, "data": {"sid": self.sid, "did": "D1"}}
        if p["_sid"] != self.sid:
            return {"success": False, "error": {"code": 106}}
        if p["method"] == "resume":
            self.reanudadas += p["id"].split(",")
            for t in self.tareas:
                if t["id"] in p["id"].split(","):
                    t["status"] = "seeding"
            return {"success": True, "data": []}
        return {"success": True, "data": {"tasks": self.tareas}}


def tarea_ds(id_, estado, carpeta, *archivos, titulo=None, bajado=1.0):
    total = sum(t for _, t in archivos)
    return {"id": id_, "type": "bt", "title": titulo or archivos[0][0], "status": estado, "size": total,
            "additional": {"detail": {"destination": carpeta}, "transfer": {"size_downloaded": int(total * bajado), "size_uploaded": total * 2},
                           "file": [{"filename": n, "size": t, "size_downloaded": int(t * bajado)} for n, t in archivos]}}


@pytest.fixture
def ds(entorno, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea = entorno
    nas = NAS()
    servicio = DownloadStation("nas:5000", "yo", "secreta", descargar=nas)
    servicio.DURACION_LISTA = 0
    motor.gestor = lambda: servicio
    motor.config.actualizar({"ds_dias_minimos": 0})
    destino = os.path.relpath(descargas, base)
    return base, descargas, motor, tarea, nas, destino


def test_sesion_dos_pasos_y_caducidad():
    nas = NAS(dos_pasos=True)
    d = DownloadStation("192.168.1.50:5000", "yo", "secreta", descargar=nas)
    assert d.url == "http://192.168.1.50:5000"
    with pytest.raises(ErrorFuente, match="dos pasos"):
        d.probar()
    assert "Conectado" in d.probar("123456") and d.dispositivo == "D1"
    nas.sid = "S2"                                   # DSM caduca la sesión: entra sola otra vez, sin código
    assert d.torrents(fresco=True) == []
    assert nas.entradas[-1]["device_id"] == "D1" and "otp_code" not in nas.entradas[-1]
    with pytest.raises(ErrorFuente, match="incorrectos"):
        DownloadStation("http://n", "yo", "mala", descargar=nas).probar()


def test_no_toca_lo_que_se_descarga(ds):
    base, descargas, motor, tarea, nas, destino = ds
    f = crear(descargas / "Dune.Part.Two.2024.mkv")
    for estado, bajado in (("downloading", 0.5), ("hash_checking", 1.0), ("waiting", 0.3), ("paused", 0.9), ("error", 0.9)):
        nas.tareas = [tarea_ds("1", estado, destino, (f.name, 5), bajado=bajado)]
        previa = motor.vista_previa(tarea)
        assert previa["items"] == [] and len(previa["esperando"]) == 1, estado
    nas.tareas = [tarea_ds("1", "seeding", destino, (f.name, 5))]
    assert motor.ejecutar(tarea)["hechos"] == 1


def test_mover_nunca_quita_un_archivo_de_un_torrent(ds):
    base, descargas, motor, tarea, nas, destino = ds
    f, libre = crear(descargas / "Dune.Part.Two.2024.mkv"), crear(descargas / "The.Last.of.Us.S02E03.mkv", b"suelto!")
    nas.tareas = [tarea_ds("1", "seeding", destino, (f.name, 5))]
    r = motor.ejecutar(tarea)
    assert tarea["modo"] == "mover" and r["hechos"] == 2
    assert f.exists() and not libre.exists()
    op = next(o for o in motor.historial.lista() if o["origen"] == str(f))
    assert op["modo"] == "enlace_duro" and operaciones.ocupa_doble(op["origen"], op["destino"]) is False


def test_si_el_nas_no_contesta_no_mueve(ds):
    base, descargas, motor, tarea, nas, destino = ds
    f = crear(descargas / "Dune.Part.Two.2024.mkv")
    nas.caido = True
    r = motor.ejecutar(tarea)
    assert r["errores"] == 1 and f.exists()
    tarea = motor.config.guardar_tarea({**tarea, "modo": "enlace_duro"})   # enlazar no tiene riesgo
    assert motor.ejecutar(tarea)["hechos"] == 1 and f.exists()


@pytest.mark.parametrize("modo", ["enlace_duro", "mover_y_enlazar"])
def test_el_torrent_lee_lo_mismo_antes_y_despues(ds, modo):
    base, descargas, motor, tarea, nas, destino = ds
    datos = os.urandom(300_000)
    f, s = crear(descargas / "Dune" / "Dune.Part.Two.2024.mkv", datos), crear(descargas / "Dune" / "Dune.Part.Two.2024.es.srt", b"hola")
    nas.tareas = [tarea_ds("1", "seeding", destino, (f.name, len(datos)), (s.name, 4), titulo="Dune")]
    with open(f, "rb") as abierto:                   # el cliente puede tenerlo abierto
        motor.ejecutar(motor.config.guardar_tarea({**tarea, "modo": modo}))
        assert abierto.read() == datos
    assert f.read_bytes() == datos and s.read_bytes() == b"hola"
    lista = motor.torrents.lista()
    assert [t["id"] for t in lista["compartiendo"]] == ["1"] and not lista["problemas"]


def test_rescatar_un_finalizado_sin_archivo(ds):
    """El symlink falló: Download Station lo da por finalizado y la película solo está en la biblioteca."""
    base, descargas, motor, tarea, nas, destino = ds
    datos = os.urandom(1024) + b"\0" * (GRANDE - 1024)
    peli = crear(base / "Peliculas" / "Dune (2021)" / "Dune (2021) - 1080p.mkv", datos)
    nombre = "Dune.2021.1080p.BluRay-GRUPO.mkv"
    nas.tareas = [tarea_ds("1", "finished", destino, (nombre, GRANDE)),
                  tarea_ds("2", "downloading", destino, ("otra.mkv", 10), bajado=0.4),
                  tarea_ds("3", "finished", destino, ("perdida.mkv", GRANDE + 1))]
    lista = motor.torrents.lista()
    assert [len(lista[g]) for g in ("compartiendo", "descargando", "problemas")] == [0, 1, 2]
    uno, tres = lista["problemas"]
    assert uno["rescatable"] and uno["faltan"][0]["seguro"] and uno["faltan"][0]["candidatos"] == [str(peli)]
    assert not tres["rescatable"]
    with pytest.raises(ErrorOperacion, match="Vincúlalo"):   # reanudar a ciegas volvería a descargar
        motor.torrents.reanudar(["1"])
    r = motor.torrents.rescatar("1")
    assert r == {"hechos": 1, "pendientes": [], "reanudado": True, "aviso": ""} and nas.reanudadas == ["1"]
    vuelto = descargas / nombre
    assert vuelto.read_bytes() == datos and os.path.samefile(vuelto, peli)      # enlazado, sin ocupar más
    assert motor.vista_previa(tarea)["items"] == []                            # y no se ordena otra vez
    r = motor.torrents.rescatar("3")
    assert r["hechos"] == 0 and r["pendientes"] == ["perdida.mkv"] and nas.reanudadas == ["1"]


def test_rescatar_enlace_roto_en_subcarpeta(ds):
    base, descargas, motor, tarea, nas, destino = ds
    cap = [crear(base / "Series" / "Dark" / f"Dark - S01E0{i}.mkv", bytes([i]) * (GRANDE + i)) for i in (1, 2)]
    os.makedirs(descargas / "Dark.S01")
    os.symlink("/volume1/nada.mkv", descargas / "Dark.S01" / "Dark.S01E01.mkv")
    nas.tareas = [tarea_ds("1", "error", destino, ("Dark.S01E01.mkv", GRANDE + 1), ("Dark.S01E02.mkv", GRANDE + 2), titulo="Dark.S01")]
    assert motor.torrents.rescatar("1")["hechos"] == 2
    for i, c in zip((1, 2), cap):
        assert os.path.samefile(descargas / "Dark.S01" / f"Dark.S01E0{i}.mkv", c)


def test_rescate_con_dudas_lo_decide_una_persona(ds):
    base, descargas, motor, tarea, nas, destino = ds
    a = crear(base / "Peliculas" / "A.mkv", b"a" * GRANDE)
    b = crear(base / "Peliculas" / "B.mkv", b"b" * GRANDE)
    nas.tareas = [tarea_ds("1", "finished", destino, ("x.mkv", GRANDE))]
    assert motor.torrents.rescatar("1")["pendientes"] == ["x.mkv"] and nas.reanudadas == []
    ajeno = crear(base / "secreto.txt", b"z")
    with pytest.raises(ErrorOperacion, match="no ocupa lo mismo"):
        motor.torrents.rescatar("1", {str(descargas / "x.mkv"): str(ajeno)})
    assert motor.torrents.rescatar("1", {str(descargas / "x.mkv"): str(b)})["reanudado"]
    assert os.path.samefile(descargas / "x.mkv", b) and a.exists()


def test_rescate_no_pisa_una_descarga_a_medias(ds):
    base, descargas, motor, tarea, nas, destino = ds
    crear(base / "Peliculas" / "A.mkv", b"a" * GRANDE)
    medias = crear(descargas / "x.mkv", b"medias")
    nas.tareas = [tarea_ds("1", "finished", destino, ("x.mkv", GRANDE))]
    assert motor.torrents.rescatar("1")["pendientes"] == ["x.mkv"] and medias.read_bytes() == b"medias"


def test_rutas_del_nas(tmp_path):
    (tmp_path / "volume2" / "Datos" / "Descargas").mkdir(parents=True)
    v5 = str(tmp_path / "volume2")
    for raices in ([v5], [v5 + "/Datos"]):
        assert Vigilante.carpeta_local("Datos/Descargas", raices) == v5 + "/Datos/Descargas"
    assert Vigilante.carpeta_local("../etc", [v5]) is None and Vigilante.carpeta_local("Otra", [v5]) is None


def test_vigilancia(ds):
    base, descargas, motor, tarea, nas, destino = ds
    f = crear(descargas / "Dune.Part.Two.2024.mkv")
    nas.tareas = [tarea_ds("1", "seeding", destino, (f.name, 5))]
    motor.ejecutar(motor.config.guardar_tarea({**tarea, "modo": "mover_y_enlazar"}))
    assert motor.torrents.vigilar() == [] and motor.torrents.estado["compartiendo"] == 1
    nas.tareas[0]["status"] = "error"                # un error pasajero: se reanuda solo
    assert motor.torrents.vigilar() == [] and nas.reanudadas == ["1"]
    motor.torrents.vigilar()
    nas.tareas[0]["status"] = "finished"             # el límite de ratio: se avisa una vez
    motor.config.actualizar({"ds_recargar_solo": False})
    avisos = motor.torrents.vigilar()
    assert len(avisos) == 1 and "ratio" in avisos[0] and motor.torrents.vigilar() == []
    os.remove(f)                                     # el enlace roto se arregla solo
    os.symlink("no-existe", f)
    motor.torrents.vigilar()
    assert f.read_bytes() == b"video"


def test_copia_a_medias_y_disco_lleno(tmp_path, monkeypatch):
    origen, destino = crear(tmp_path / "a.mkv"), tmp_path / "b" / "a.mkv"

    def corta(a, b):
        open(b, "wb").write(b"vi")
    monkeypatch.setattr(operaciones.shutil, "copy2", corta)
    with pytest.raises(ErrorOperacion):
        operaciones.aplicar(str(origen), str(destino), "copiar")
    assert os.listdir(tmp_path / "b") == [] and origen.read_bytes() == b"video"
    monkeypatch.setattr(operaciones.shutil, "disk_usage", lambda r: type("U", (), {"free": 10})())
    with pytest.raises(ErrorOperacion, match="espacio"):
        operaciones.aplicar(str(origen), str(destino), "copiar")


def test_no_sale_de_los_discos_por_un_enlace(entorno, tmp_path_factory):  # noqa: F811
    base, descargas, motor, tarea = entorno
    fuera = tmp_path_factory.mktemp("fuera")
    os.symlink(fuera, base / "Peliculas" / "Dune - Parte dos (2024)")
    crear(descargas / "Dune.Part.Two.2024.mkv")
    assert motor.ejecutar(tarea)["errores"] == 1 and os.listdir(fuera) == []


def test_un_corte_entre_enlazar_y_apuntar(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    tarea = motor.config.guardar_tarea({**tarea, "modo": "enlace_duro"})
    f = crear(descargas / "Dune.Part.Two.2024.mkv")
    destino = motor.vista_previa(tarea)["items"][0]["destino"]
    os.makedirs(os.path.dirname(destino))
    os.link(f, destino)
    motor.ejecutar(tarea)
    assert motor.vista_previa(tarea)["items"] == [] and json.dumps(motor.historial.lista()[0]["modo"]) == '"enlace_duro"'


def test_montaje_con_otro_nombre(tmp_path):
    tabla = tmp_path / "mountinfo"
    tabla.write_text("1 0 0:1 / / rw - overlay o rw\n2 1 0:2 /@syno/Datos /volume2/Datos rw - btrfs d rw\n"
                     "3 1 0:3 /@syno/Copia /volume1 rw - btrfs d rw\n4 1 0:4 / /volume4 rw - ext4 d rw\n")
    ver = lambda r: operaciones.montaje_coincide(r, str(tabla))  # noqa: E731
    assert (ver("/volume2/Datos/a/b"), ver("/volume1/a"), ver("/volume4/a"), ver("/otra")) == (True, False, None, None)


def test_no_deja_un_enlace_que_el_nas_no_entenderia(tmp_path, monkeypatch):
    origen, destino = crear(tmp_path / "D" / "a.mkv"), tmp_path / "P" / "a.mkv"
    monkeypatch.setattr(operaciones, "texto_enlace", lambda o, d: d)
    monkeypatch.setattr(operaciones, "montaje_coincide", lambda r: False)
    with pytest.raises(ErrorOperacion, match="no se ha movido nada.*deben ser iguales"):
        operaciones.aplicar(str(origen), str(destino), "mover_y_enlazar")
    assert origen.read_bytes() == b"video" and not origen.is_symlink() and not destino.exists()


def test_deshacer_nunca_deja_el_hueco(tmp_path, monkeypatch):
    origen, destino = crear(tmp_path / "D" / "a.mkv"), tmp_path / "P" / "a.mkv"
    operaciones.aplicar(str(origen), str(destino), "mover_y_enlazar")
    monkeypatch.setattr(operaciones.os, "remove", lambda r: pytest.fail(f"borra {r}"))
    operaciones.deshacer(str(origen), str(destino), "mover_y_enlazar")
    assert origen.read_bytes() == b"video" and not origen.is_symlink() and not destino.exists()


def test_comprobar_con_carpetas_reales(ds):
    base, descargas, motor, tarea, nas, destino = ds
    r = motor.probar_enlaces(str(descargas), {"destino_peliculas": str(base / "Peliculas")})
    assert r == [{"carpeta": "Películas", "duro": True, "simbolico": True, "motivo": ""}]
    assert os.listdir(descargas) == [] and os.listdir(base / "Peliculas") == []
    with pytest.raises(Exception, match="Descargas"):
        motor.probar_enlaces("/etc", {"destino_peliculas": str(base / "Peliculas")})


def test_limpiar_respeta_lo_de_los_torrents(ds):
    base, descargas, motor, tarea, nas, destino = ds
    crear(descargas / "x" / "Dune.Part.Two.2024.mkv", b"suelto!")
    nfo, basura = crear(descargas / "x" / "info.nfo", b"nfo"), crear(descargas / "x" / "otro.txt", b"t")
    nas.tareas = [tarea_ds("1", "seeding", destino, ("info.nfo", 3), titulo="x")]
    assert motor.ejecutar(tarea)["hechos"] == 1
    assert nfo.exists() and not basura.exists()


def test_no_reanuda_lo_que_no_puede_ver(ds):
    base, descargas, motor, tarea, nas, destino = ds
    nas.tareas = [tarea_ds("1", "seeding", "OtroDisco/Cosas", ("a.mkv", 5))]
    motor.torrents.vigilar()
    nas.tareas[0]["status"] = "error"
    motor.torrents.vigilar()
    with pytest.raises(ErrorOperacion, match="no está montada"):
        motor.torrents.reanudar(["1"])
    assert nas.reanudadas == []


def test_busca_otro_camino_si_el_cortafuegos_corta(monkeypatch, tmp_path):
    tabla = tmp_path / "route"
    tabla.write_text("Iface\tDestination\tGateway\neth0\t00000000\t010015AC\neth0\t000015AC\t00000000\n")
    assert descargas.puertas_de_enlace(str(tabla)) == ["172.21.0.1", "172.17.0.1"]
    monkeypatch.setattr(descargas, "puertas_de_enlace", lambda: ["172.21.0.1", "172.17.0.1"])
    nas, vistas = NAS(), []

    def red(url, cab, datos):
        vistas.append((url, b"passwd" in datos))
        if "172.17.0.1:5000" not in url:
            raise ErrorFuente("No se pudo conectar con Download Station.")
        return nas(url, cab, datos)
    d = DownloadStation("http://192.168.1.50:5000", "yo", "secreta", descargar=red)
    d.probar()
    assert d.url == "http://172.17.0.1:5000" and not any(p and "172.17" not in u for u, p in vistas)
    fuera = DownloadStation("http://nas.ejemplo.com:5000", "yo", "secreta", descargar=red)
    with pytest.raises(ErrorFuente):
        fuera.probar()
    assert fuera.url == "http://nas.ejemplo.com:5000"


def test_no_insiste_con_un_acceso_rechazado():
    nas = NAS(dos_pasos=True)
    d = DownloadStation("192.168.1.50:5000", "yo", "secreta", descargar=nas)
    for _ in range(5):
        with pytest.raises(ErrorFuente, match="dos pasos"):
            d.torrents(fresco=True)
    assert len(nas.entradas) == 1
    d.probar("123456")
    assert d.torrents(fresco=True) == []


def test_encuentra_la_pelicula_en_otro_disco(ds):
    base, descargas_, motor, tarea, nas, destino = ds
    peli = base / "Archivo" / "Cine" / "Heat (1995).mkv"
    peli.parent.mkdir(parents=True)
    with open(peli, "wb") as f:
        f.truncate(GRANDE)
    (descargas_ / "heat.mkv").symlink_to("/volume1/Peliculas/no-existe.mkv")        # lo que dejó FileBot
    nas.tareas = [tarea_ds("1", "seeding", destino, ("heat.mkv", GRANDE))]
    t = motor.torrents.lista()["problemas"][0]
    assert t["rescatable"] and t["faltan"][0]["candidatos"] == [str(peli)]
    assert motor.torrents.rescatar_todos() == {"hechos": 1, "total": 1, "errores": []}
    assert (descargas_ / "heat.mkv").samefile(peli) and nas.reanudadas == []         # ya constaba como compartiendo
    assert motor.torrents.lista()["problemas"] == []


def test_pack_sin_lista_de_archivos_no_se_da_por_perdido(ds):
    base, descargas_, motor, tarea, nas, destino = ds
    crear(descargas_ / "Serie S01" / "e1.mkv")
    t = tarea_ds("1", "error", destino, ("x", 5), titulo="Serie S01")
    t["additional"]["file"], t["status_extra"] = [], {"error_detail": "torrent_duplicate"}
    nas.tareas = [t]
    visto = motor.torrents.lista()["problemas"][0]
    assert visto["faltan"] == [] and visto["repetido"]
    motor.torrents._previos = {"1": "seeding"}
    motor.torrents.vigilar()
    assert nas.reanudadas == []
    with pytest.raises(ErrorOperacion, match="Volver a cargar"):
        motor.torrents.reanudar(["1"])
