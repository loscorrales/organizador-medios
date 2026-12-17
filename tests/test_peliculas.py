import base64
import io
import json
import os
import sqlite3
import time
import zipfile

import pytest

from app import espacio, mediainfo
from app.operaciones import ErrorOperacion
from app.peliculas import encaja
from app.tmdb import TMDB
from tests.test_archivos import con_tracker, esperar, grande
from tests.test_motor import crear, entorno  # noqa: F401
from tests.test_servidor import cliente  # noqa: F401
from tests.test_torrents import ds, tarea_ds  # noqa: F401

FICHAS = {1: ("Conspiración en El Cairo", 2022, 126), 2: ("Irati", 2022, 114), 3: ("El mediador", 2022, 104), 4: ("Robin Hood", 1991, 143),
          5: ("Robin Hood", 2010, 140), 6: ("Robin Hood", 2018, 116), 7: ("El señor de los anillos", 2001, 178), 8: ("Larga", 2015, 150),
          9: ("Saga", 2014, 101), 10: ("El caso Perez", 2019, 131)}


def tmdb_falso(url, cabeceras):
    ficha = lambda i: {"id": i, "title": FICHAS[i][0], "original_title": FICHAS[i][0], "release_date": f"{FICHAS[i][1]}-01-01",  # noqa: E731
                       "popularity": 9, "runtime": FICHAS[i][2]}
    if "/search/movie" in url:
        from urllib.parse import parse_qs, urlsplit
        q = parse_qs(urlsplit(url).query)
        return {"results": [ficha(i) for i, f in FICHAS.items() if q["query"][0].lower() in f[0].lower() and q.get("year", [str(f[1])])[0] == str(f[1])]}
    return ficha(int(url.split("/movie/")[1].split("?")[0]))


@pytest.fixture
def cine(ds, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    minutos: dict = {}
    motor.tmdb = lambda t=TMDB("clave", "es-ES", descargar=tmdb_falso): t
    leer = lambda ruta: {"segundos": minutos.get(os.path.basename(ruta), 0) * 60 or None, "resolucion": "2160p" if "4K" in ruta else "1080p",  # noqa: E731
                         "idiomas_audio": ["ES"]}
    monkeypatch.setattr(mediainfo, "leer", leer)

    def analizar():
        motor.peliculas.analizar()
        esperar(motor)
        return motor.peliculas.estado()
    return base, descargas, motor, nas, destino, minutos, analizar


def solo(v, *quedan, **carpetas):
    """Acciones para quedarse con esas copias y quitar el resto."""
    return [{"id": v["id"], "acciones": {c["ruta"]: "dejar" if c["ruta"] in map(str, quedan) else "quitar" for c in v["copias"]}}]


def test_duracion():
    assert encaja(114, 126) is False and encaja(120, 125) is True and encaja(None, 120) is None and encaja(90, None) is None
    assert encaja(96, 100) and encaja(120.5, 125)            # 25 fotogramas por segundo


def test_nombre_equivocado_y_renombrar_sin_cortar_el_torrent(cine):
    base, descargas, motor, nas, destino, minutos, analizar = cine
    mala = grande(base / "Peliculas" / "Conspiración en El Cairo (2022)" / "Conspiración en El Cairo (2022).mkv")
    crear(mala.with_suffix(".es.srt"))
    enlace = descargas / "Irati (2022) [BDRemux 1080p].mkv"
    enlace.symlink_to(os.path.relpath(mala, descargas))
    minutos[mala.name] = 114
    grande(base / "Peliculas" / "Larga (2015)" / "Larga (2015).mkv", b"8")
    minutos["Larga (2015).mkv"] = 151
    nas.tareas = [tarea_ds("1", "seeding", destino, (enlace.name, mala.stat().st_size))]
    motor.historial.registrar(tarea=None, origen=str(enlace), destino=str(mala), modo="mover_y_enlazar", tipo="pelicula", titulo="x",
                              tamano=mala.stat().st_size, estado="hecho")
    e = analizar()
    assert [n["titulo"] for n in e["nombres"]] == ["Conspiración en El Cairo"] and "Irati" in e["nombres"][0]["motivo"]
    assert e["nombres"][0]["propuesta"]["id"] == 2
    nueva = motor.peliculas.renombrar(str(mala), 2)
    assert os.path.basename(nueva).startswith("Irati (2022)") and enlace.samefile(nueva) and enlace.is_symlink()
    assert not mala.parent.exists() and os.path.exists(nueva[:-4] + ".es.srt")
    assert motor.historial.lista(1)[0]["destino"] == nueva and motor.torrents.vigilar() == []
    assert motor.peliculas.estado()["nombres"] == [] and analizar()["nombres"] == []


def test_misma_pelicula_de_otro_ano_y_dejarla(cine):
    base, descargas, motor, nas, destino, minutos, analizar = cine
    a = grande(base / "Peliculas" / "Robin Hood (1991).mkv")
    minutos[a.name] = 116
    n = analizar()["nombres"][0]
    assert n["propuesta"]["anio"] == 2018 and n["motivo"].startswith("Dura 116 min")
    grande(base / "Peliculas" / "Robin Hood (2018)" / "Robin Hood (2018) - 1080p.mkv", b"z")
    motor.config.actualizar({"formato_pelicula": "{ny}/{ny} - {vf}"})
    with pytest.raises(ErrorOperacion, match="Ya existe"):
        motor.peliculas.renombrar(str(a), 6)
    assert a.exists()
    motor.peliculas.dejar(n["clave"])
    assert motor.peliculas.estado()["nombres"] == []


def test_si_falla_un_enlace_todo_queda_igual(cine, monkeypatch):
    base, descargas, motor, nas, destino, minutos, analizar = cine
    a = grande(base / "Peliculas" / "Robin Hood (1991).mkv")
    (descargas / "r.mkv").symlink_to(a)
    analizar()
    from app import operaciones
    real = operaciones.sustituir_por_enlace
    monkeypatch.setattr(operaciones, "sustituir_por_enlace", lambda o, d, duro: real(o, d, duro) if d == str(a) else (_ for _ in ()).throw(OSError(5, "fallo")))
    with pytest.raises(ErrorOperacion, match="No se pudo"):
        motor.peliculas.renombrar(str(a), 5)
    assert a.exists() and (descargas / "r.mkv").samefile(a) and not list((base / "Peliculas").rglob("*2010*.mkv"))


def test_varias_versiones(cine):
    base, descargas, motor, nas, destino, minutos, analizar = cine
    buena = grande(base / "Peliculas4K" / "El mediador (2022) 4K.mkv", b"4")
    con_symlink = grande(base / "Peliculas" / "El mediador (2022)" / "El mediador (2022).mkv", b"1")
    duro = grande(base / "Peliculas" / "El mediador (2022).mkv", b"2")
    suelta = grande(base / "Otras" / "El mediador (2022).mkv", b"3")
    os.link(suelta, base / "Otras" / "El mediador (2022) otra vez.mkv")           # mismo archivo: no es otra versión
    (descargas / "med.symlink.mkv").symlink_to(con_symlink)
    os.link(duro, descargas / "med.duro.mkv")
    suelta_pesa = suelta.stat().st_size
    e = analizar()
    v = e["versiones"][0]
    assert len(e["versiones"]) == 1 and v["copias"][0]["ruta"] == str(buena) and len(v["copias"]) == 4
    assert sorted(c["torrent"] for c in v["copias"]) == [False, False, True, True]
    with pytest.raises(ErrorOperacion, match="ha cambiado"):
        motor.peliculas.quitar([{"id": v["id"], "acciones": {"/otra": "quitar"}}])
    with pytest.raises(ErrorOperacion, match="al menos una"):
        motor.peliculas.quitar(solo(v))
    motor.config.actualizar({"papelera_dias": 0})
    motor.peliculas.quitar(solo(v, buena))
    esperar(motor)
    r = motor.repetidos.resultado
    assert r["hechas"] == 3 and r["liberado"] == suelta_pesa and r["errores"][0].startswith("2 siguen en Descargas")
    assert buena.exists() and not con_symlink.parent.exists() and not duro.exists() and not list((base / "Otras").iterdir())
    quedo = descargas / "med.symlink.mkv"
    assert not quedo.is_symlink() and quedo.read_bytes()[:1] == b"1" and (descargas / "med.duro.mkv").read_bytes()[:1] == b"2"
    motor.repetidos.resultado = None


def test_no_quita_lo_que_un_torrent_comparte_desde_ahi(cine):
    base, descargas, motor, nas, destino, minutos, analizar = cine
    a, b = grande(base / "Peliculas" / "Irati (2022).mkv", b"1"), grande(base / "Peliculas4K" / "Irati (2022) 4K.mkv", b"2")
    nas.tareas = [tarea_ds("1", "seeding", "Peliculas", (a.name, a.stat().st_size))]
    v = analizar()["versiones"][0]
    motor.peliculas.quitar(solo(v, b))
    esperar(motor)
    assert a.exists() and "un torrent la comparte" in motor.repetidos.resultado["errores"][0]


def test_tiempo_minimo_del_tracker(ds, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    quitadas = []
    motor.download_station().quitar = lambda id_: quitadas.append(id_)
    motor.config.actualizar({"ds_dias_minimos": 7})
    nas.tareas = [tarea_ds("1", "seeding", destino, ("a.mkv", 5)), tarea_ds("2", "seeding", destino, ("b.mkv", 5)),
                  con_tracker(tarea_ds("3", "seeding", destino, ("c.mkv", 5)), "InfoHash not found.")]
    nas.tareas[0]["additional"]["detail"]["seedelapsed"] = 2 * 86400
    nas.tareas[1]["additional"]["detail"]["seedelapsed"] = 8 * 86400
    v = {t["id"]: t["pendiente"] for t in motor.torrents.lista()["problemas"]}
    assert v == {"1": 5 * 86400, "2": 0, "3": 0}
    r = motor.torrents.quitar(["1", "2", "3"])
    assert quitadas == ["2", "3"] and "tiempo mínimo" in r["errores"][0]
    os.link(grande(base / "Peliculas" / "Dune.mkv"), descargas / "dune.mkv")
    real = time.time
    monkeypatch.setattr("app.limpieza.time.time", lambda: real() + 3 * 86400)
    assert motor.limpieza.revisar() == [] and motor.limpieza.recientes == 1
    monkeypatch.setattr("app.limpieza.time.time", lambda: real() + 8 * 86400)
    assert len(motor.limpieza.revisar()) == 1 and motor.limpieza.recientes == 0


def test_aviso_de_disco_lleno(ds, monkeypatch, tmp_path):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    disco = {"libre": 50, "total": 100}
    monkeypatch.setattr(os, "statvfs", lambda r: type("S", (), {"f_blocks": disco["total"], "f_bavail": disco["libre"], "f_frsize": 1024 ** 3})())
    assert motor.espacio.revisar() == []
    nas.tareas = [tarea_ds("1", "downloading", destino, ("x.mkv", 120 * 1024 ** 3), bajado=.5)]
    m = motor.espacio.revisar()
    assert len(m) == 1 and "60 GB" in m[0] and "50 GB" in m[0] and motor.espacio.revisar() == []
    nas.tareas = []
    disco["libre"] = 4
    assert motor.espacio.revisar() == []                      # ya estaba avisado: solo ha dejado de empeorar
    disco["libre"] = 30
    motor.espacio.revisar()
    disco["libre"] = 4
    assert "quedan 4 GB libres (4 %)" in motor.espacio.revisar()[0]
    motor.config.actualizar({"espacio_minimo": 0})
    assert all(not d["estado"] for d in motor.espacio.discos())
    tabla = tmp_path / "mountinfo"
    tabla.write_text("1 2 0:1 / / rw\n3 1 0:2 /@x /volume1/Disco\\0401 rw - btrfs /dev/a rw\n4 1 0:3 / /config rw\n")
    assert espacio._montajes(["/volume1"], str(tabla)) == ["/volume1/Disco 1"]


def test_copias_y_restaurar(cliente):  # noqa: F811
    c, base = cliente
    c("POST", "/api/primera-vez", {"contrasena": "secreta12"})
    t = {"nombre": "Una", "origen": str(base / "Descargas"), "destino_peliculas": str(base / "Peliculas"), "modo": "enlace_duro"}
    c("POST", "/api/tareas", t)
    c("PUT", "/api/ajustes", {"tmdb_clave": "CLAVE", "ds_dias_minimos": "10"})
    assert c("PUT", "/api/ajustes", {"ds_dias_minimos": "x"})[0] == 400
    nombre = c("POST", "/api/copias", {})[1]["copias"][0]["nombre"]
    ruta = base / "config" / "copias" / nombre
    assert oct(ruta.stat().st_mode)[-3:] == "600"
    contenido = c("GET", f"/api/copias/{nombre}")[1]
    with zipfile.ZipFile(io.BytesIO(contenido)) as z:
        ajustes = json.loads(z.read("ajustes.json"))
        assert "contrasena" not in ajustes and ajustes["tmdb_clave"] == "CLAVE" and set(z.namelist()) == {"version.txt", "ajustes.json", "historial.db"}
    c("POST", "/api/tareas", {**t, "nombre": "Otra"})
    c("PUT", "/api/ajustes", {"ds_dias_minimos": 1})
    r = c("POST", "/api/copias/restaurar", {"archivo": base64.b64encode(contenido).decode()})
    assert r[0] == 200 and r[1]["anterior"] != nombre
    assert [x["nombre"] for x in c("GET", "/api/resumen")[1]["tareas"]] == ["Una"] and c("GET", "/api/ajustes")[1]["ds_dias_minimos"] == 10
    c("POST", "/api/copias/restaurar", {"nombre": r[1]["anterior"]})
    assert len(c("GET", "/api/resumen")[1]["tareas"]) == 2
    c("POST", "/api/salir", {})
    assert c("GET", f"/api/copias/{nombre}")[0] == 401 and c("POST", "/api/entrar", {"contrasena": "secreta12"})[0] == 200
    roto = io.BytesIO()
    with zipfile.ZipFile(roto, "w") as z:
        z.writestr("ajustes.json", '{"tareas": []}')
        z.writestr("historial.db", "esto no es sqlite" * 100)
    for malo in (b"nada", roto.getvalue()):
        assert c("POST", "/api/copias/restaurar", {"archivo": base64.b64encode(malo).decode()})[0] == 400
    assert len(c("GET", "/api/resumen")[1]["tareas"]) == 2
    assert c("GET", "/api/copias/..%2Fajustes.zip")[0] == 404


def test_copia_semanal_y_solo_ocho(entorno):  # noqa: F811
    motor = entorno[2]
    ahora = time.time()
    motor.copias.revisar(ahora)
    motor.copias.revisar(ahora)
    assert len(motor.copias.lista()) == 1
    motor.copias.revisar(ahora + 8 * 86400)
    for _ in range(9):
        motor.copias.crear()
    assert len(motor.copias.lista()) == 8 and not [n for n in os.listdir(motor.copias.carpeta) if n.startswith(".")]
    assert sqlite3.connect(motor.historial._con.execute("PRAGMA database_list").fetchone()[2])


def test_no_junta_peliculas_distintas(cine, monkeypatch):
    base, descargas, motor, nas, destino, minutos, analizar = cine
    for i, (n, m) in enumerate({"Saga (2014)": 101, "Saga Capítulo 3 - Final (2019)": 131, "Saga Vendetta (2014)": 97, "Saga Capítulo final (2014)": 106,
                                "Saga 2 (2015)": 101, "Saga (2014) 4K": 103, "El caso Perez (2019)": 131, "Perez (2019)": 131}.items()):
        grande(base / "Peliculas" / f"{n}.mkv", bytes([i + 1]))
        minutos[f"{n}.mkv"] = m
    falso = motor.tmdb()
    real = falso.identificar                                   # en el peor caso: TMDB dice que todas son la misma
    monkeypatch.setattr(falso, "identificar", lambda info: real(type(info)("pelicula", "El caso Perez" if "Perez" in info.titulo else "Saga", None)))
    v = {tuple(sorted(os.path.basename(c["ruta"]) for c in x["copias"])) for x in analizar()["versiones"]}
    assert v == {("Saga (2014) 4K.mkv", "Saga (2014).mkv"), ("El caso Perez (2019).mkv", "Perez (2019).mkv")}


def test_reidentifica_lo_analizado_con_reglas_antiguas(cine, monkeypatch):
    base, descargas, motor, nas, destino, minutos, analizar = cine
    a = grande(base / "Peliculas" / "Irati (2022).mkv")
    minutos[a.name] = 114
    analizar()
    datos = json.loads(open(motor.peliculas.ruta).read())
    datos.pop("formato")
    open(motor.peliculas.ruta, "w").write(json.dumps(datos))
    monkeypatch.setattr(mediainfo, "leer", lambda r: pytest.fail("no hace falta volver a leer el vídeo"))
    from app.peliculas import Peliculas
    motor.peliculas = Peliculas(motor)
    assert not motor.peliculas.hecho and analizar()["total"] == 1 and motor.peliculas.archivos[str(a)]["id"] == 2


def test_criterio_de_versiones(cine):
    base, descargas, motor, nas, destino, minutos, analizar = cine
    P, K = base / "Peliculas", base / "Otras"
    cuatro, _, peque = grande(P / "Irati (2022) 4K.mkv", b"1"), grande(P / "Irati (2022).mkv", b"2", 90 * 1024 * 1024), grande(K / "Irati (2022) b.mkv", b"3", 70 * 1024 * 1024)
    analizar()
    medias = {r: a["media"] for r, a in motor.peliculas.archivos.items()}

    def con(**regla):
        motor.config.actualizar({"criterio_versiones": {"quedan": "una", "prefiero": "2160p", "tamano": "grande", "idioma": True, "torrents": False, **regla}})
        c = motor.peliculas.estado()["versiones"][0]["criterio"]
        return c["duda"] or {os.path.basename(r)[12:-4].strip(): os.path.basename(a) for r, a in c["acciones"].items()}
    assert con() == {"4K": "dejar", "": "quitar", "b": "quitar"}
    assert con(prefiero="1080p") == {"4K": "quitar", "": "dejar", "b": "quitar"}
    assert con(prefiero="1080p", tamano="pequena") == {"4K": "quitar", "": "quitar", "b": "dejar"}
    assert con(quedan="dos") == {"4K": "Peliculas4K", "": "dejar", "b": "quitar"}                       # cada una a su carpeta
    medias[str(cuatro)]["idiomas_audio"] = ["EN"]
    assert con() == {"4K": "quitar", "": "dejar", "b": "quitar"} and con(idioma=False)["4K"] == "dejar"     # el idioma manda
    assert con(quedan="dos") == {"4K": "quitar", "": "dejar", "b": "quitar"}
    for m in medias.values():
        m["idiomas_audio"] = ["EN"]
    assert con() == {"4K": "dejar", "": "quitar", "b": "quitar"}                                         # si ninguna lo tiene, la mejor
    (descargas / "t.mkv").symlink_to(peque)
    assert con(torrents=True) == {"4K": "dejar", "": "quitar", "b": "dejar"} and con()["b"] == "quitar"
    medias[str(peque)]["idiomas_audio"] = []
    assert "idioma" in con() and con(idioma=False)["4K"] == "dejar"
    medias[str(peque)]["resolucion"] = None
    assert "calidad" in con(idioma=False)
    medias[str(peque)].update(resolucion="1080p", idiomas_audio=["EN"])
    for r, n in ((cuatro, 120), (peque, 60)):
        motor.peliculas.archivos[str(r)]["minutos"] = n
    v = motor.peliculas.estado()["versiones"]
    assert all(x["criterio"]["duda"] or "dejar" in x["criterio"]["acciones"].values() for x in v)           # siempre queda alguna


def test_aplicar_el_criterio(cine):
    base, descargas, motor, nas, destino, minutos, analizar = cine
    a, b = grande(base / "Peliculas" / "Irati (2022).mkv", b"1"), grande(base / "Peliculas" / "Irati (2022) 4K.mkv", b"2")
    v = analizar()["versiones"][0]
    motor.peliculas.quitar([{"id": v["id"], "acciones": v["criterio"]["acciones"]}])
    esperar(motor)
    assert b.exists() and not a.exists() and [c["origen"] for c in motor.papelera.lista()] == [str(a)]
