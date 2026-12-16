import os
import time

import pytest

from app import operaciones
from app.compartiendo import NOMBRE
from app.operaciones import ErrorOperacion
from app.red import ErrorFuente
from app.tracker import Tracker
from tests.test_archivos import con_tracker, esperar, grande
from tests.test_motor import crear, entorno  # noqa: F401
from tests.test_peliculas import cine, solo  # noqa: F401
from tests.test_resembrar import torrent  # noqa: F401
from tests.test_torrents import ds, tarea_ds  # noqa: F401


@pytest.fixture
def dos_discos(monkeypatch, tmp_path):
    """«Disco2» se comporta como otro disco: no admite enlaces duros ni cambios de nombre desde fuera."""
    otro = str(tmp_path / "Disco2")
    os.makedirs(otro)
    fuera = lambda a, b: str(a).startswith(otro) != str(b).startswith(otro)  # noqa: E731
    for n in ("link", "rename", "replace"):
        real = getattr(os, n)

        def falsa(a, b, *r, real=real, **k):
            if fuera(a, b):
                raise OSError(18, "Invalid cross-device link")
            return real(a, b, *r, **k)
        monkeypatch.setattr(os, n, falsa)
    real_stat = os.stat

    def stat(r, *a, **k):
        s = real_stat(r, *a, **k)
        if isinstance(r, (str, os.PathLike)) and os.path.realpath(r).startswith(otro):
            return type("S", (), {**{c: getattr(s, c) for c in dir(s) if c.startswith("st_")}, "st_dev": s.st_dev + 1})()
        return s
    monkeypatch.setattr("app.mover.os.stat", stat)
    return tmp_path / "Disco2"


def mover(motor, *pedidos):
    motor.mover.lanzar([{"ruta": str(r), "carpeta": str(c)} for r, c in pedidos])
    esperar(motor)
    return motor.repetidos.resultado


def test_mover_en_el_mismo_disco(cine):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    a = grande(base / "Peliculas" / "Irati (2022)" / "Irati (2022).mkv")
    crear(a.with_suffix(".es.srt"))
    (descargas / "i.mkv").symlink_to(a)
    d = grande(base / "Peliculas" / "Larga (2015).mkv", b"9")
    os.link(d, descargas / "l.mkv")
    analizar()
    destino4k = base / "Peliculas4K"
    r = mover(motor, (a, destino4k), (d, destino4k), (d, destino4k), ("/etc/passwd", destino4k))
    nueva = destino4k / "Irati (2022)" / "Irati (2022).mkv"
    assert r["hechas"] == 2 and len(r["errores"]) == 2 and (descargas / "i.mkv").samefile(nueva) and nueva.with_suffix(".es.srt").exists()
    assert not a.parent.exists() and (descargas / "l.mkv").samefile(destino4k / "Larga (2015).mkv")
    for malo in ("/tmp", str(base / "no existe"), str(destino4k)):
        assert mover(motor, (nueva, malo))["hechas"] == 0 and nueva.exists()


def test_mover_a_otro_disco_sin_cortar_torrents(cine, dos_discos, monkeypatch):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    blanda, dura, biblio = (grande(base / "Peliculas" / f"{n} (2022).mkv", s) for n, s in (("Irati", b"1"), ("El mediador", b"2"), ("Saga", b"3")))
    (descargas / "blanda.mkv").symlink_to(blanda)
    os.link(dura, descargas / "dura.mkv")
    os.link(biblio, base / "Peliculas" / "otro nombre.mkv")
    analizar()
    r = mover(motor, (blanda, dos_discos), (dura, dos_discos), (biblio, dos_discos))
    assert r["hechas"] == 2 and "otro nombre" in r["errores"][0] and biblio.exists(), r
    for n, v in (("blanda", blanda), ("dura", dura)):
        assert not v.exists() and (descargas / f"{n}.mkv").is_symlink() and (descargas / f"{n}.mkv").samefile(dos_discos / v.name)
    # si la copia sale mal, todo queda como estaba
    otra = grande(base / "Peliculas" / "Larga (2015).mkv", b"5")
    os.link(otra, descargas / "otra.mkv")
    analizar()
    monkeypatch.setattr(motor.repetidos, "iguales", lambda a, b: False)
    assert "no ha salido idéntica" in mover(motor, (otra, dos_discos))["errores"][0]
    assert otra.exists() and (descargas / "otra.mkv").samefile(otra) and not (dos_discos / otra.name).exists()
    monkeypatch.setattr(motor.mover, "_cabe", lambda *a: (_ for _ in ()).throw(ErrorOperacion("no cabe")))
    assert mover(motor, (otra, dos_discos))["errores"] and otra.exists()


def test_si_falla_un_enlace_al_cambiar_de_disco(cine, dos_discos, monkeypatch):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    a = grande(base / "Peliculas" / "Irati (2022).mkv")
    os.link(a, descargas / "duro.mkv")
    (descargas / "blando.mkv").symlink_to(a)
    analizar()
    real = operaciones.sustituir_por_enlace
    monkeypatch.setattr(operaciones, "sustituir_por_enlace",
                        lambda o, d, duro: (_ for _ in ()).throw(OSError(5, "fallo")) if o.endswith("duro.mkv") and not duro else real(o, d, duro))
    assert mover(motor, (a, dos_discos))["hechas"] == 0
    assert a.exists() and all((descargas / n).samefile(a) for n in ("duro.mkv", "blando.mkv")) and not list(dos_discos.iterdir())
    assert not (descargas / "duro.mkv").is_symlink()


def test_4k_y_separar_versiones(cine):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    fuera = grande(base / "Peliculas" / "Irati (2022) 4K.mkv", b"1")
    dentro = grande(base / "Peliculas4K" / "Larga (2015).mkv", b"2")
    cuatro, normal = grande(base / "Peliculas" / "El mediador (2022) 4K.mkv", b"3"), grande(base / "Otras" / "El mediador (2022).mkv", b"4")
    analizar()
    motor.peliculas.archivos[str(dentro)]["media"]["resolucion"] = "1080p"
    e = motor.peliculas.estado()
    assert {(os.path.basename(x["ruta"]), os.path.basename(x["destino"])) for x in e["cuatrok"]} == {
        (fuera.name, "Peliculas4K"), (cuatro.name, "Peliculas4K"), (dentro.name, "Peliculas")}
    v = e["versiones"][0]
    motor.peliculas.quitar([{"id": v["id"], "acciones": {str(cuatro): str(base / "Peliculas4K"), str(normal): str(base / "Peliculas")}}])
    esperar(motor)
    assert (base / "Peliculas4K" / cuatro.name).exists() and (base / "Peliculas" / normal.name).exists()
    assert motor.repetidos.resultado["texto"] == "2 movidas" and motor.peliculas.estado()["versiones"] == []


def test_papelera(cine, monkeypatch):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    a, b = grande(base / "Peliculas" / "Irati (2022).mkv", b"1"), grande(base / "Peliculas4K" / "Irati (2022) 4K.mkv", b"2")
    v = analizar()["versiones"][0]
    motor.peliculas.quitar(solo(v, b))
    esperar(motor)
    c = motor.papelera.lista()[0]
    assert not a.exists() and c["origen"] == str(a) and motor.repetidos.resultado["liberado"] == 0 and "papelera" in motor.repetidos.resultado["texto"]
    assert analizar()["total"] == 1                                # los recorridos no entran en la papelera
    crear(a)
    with pytest.raises(ErrorOperacion, match="ya hay otro"):
        motor.papelera.restaurar(c["id"])
    a.unlink()
    from app.papelera import Papelera
    otra = Papelera(motor)                                         # sigue ahí tras reiniciar
    assert otra.restaurar(c["id"]) == str(a) and a.read_bytes()[:1] == b"1" and otra.lista() == []
    assert not [x for x in base.rglob(".papelera*") if x.is_dir()]
    otra.tirar(str(a))
    otra.caducar(time.time() + 6 * 86400)
    assert otra.lista()
    otra.caducar(time.time() + 8 * 86400)
    assert not otra.lista() and not list(base.rglob("Irati (2022).mkv"))
    motor.config.actualizar({"papelera_dias": 0})
    assert otra.tirar(str(b)) == 60 * 1024 * 1024 and not b.exists()


def test_papelera_no_borra_si_no_puede_moverla(cine, monkeypatch):  # noqa: F811
    base, descargas, motor, *_ = cine
    a = grande(base / "Peliculas" / "Irati (2022).mkv")
    monkeypatch.setattr("app.papelera.os.rename", lambda *a: (_ for _ in ()).throw(OSError(13, "permiso")))
    with pytest.raises(OSError):
        motor.papelera.tirar(str(a))
    assert a.exists() and not motor.papelera.lista()


def test_repartir(cine, monkeypatch):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    grande(base / "Peliculas" / "Irati (2022).mkv", b"1")
    grande(base / "Peliculas" / "Larga (2015).mkv", b"2", 120 * 1024 * 1024)
    vacio = base / "Vacio" / "Peliculas"
    for i in range(3):
        grande(vacio / f"Saga ({2014 + i}).mkv", bytes([i + 5]))
    analizar()
    gb = 1024 ** 2 * 1000
    discos = [{"nombre": "lleno", "rutas": [str(base)], "total": gb, "libre": gb * 0, "bajando": 0, "estado": ""},
              {"nombre": "vacio", "rutas": [str(base / "Vacio")], "total": gb, "libre": gb // 2, "bajando": 0, "estado": ""}]
    monkeypatch.setattr(motor.espacio, "discos", lambda: [dict(d) for d in discos])
    r = motor.mover.repartir()
    assert [p["titulo"] for p in r["propuestas"]] == ["Larga"] and r["propuestas"][0]["carpeta"] == str(vacio)
    discos[1]["libre"] = 0
    assert "casi llenos" in motor.mover.repartir()["motivo"]


# ---- tracker -----------------------------------------------------------
class TrackerFalso:
    def __init__(self, *lista):
        self.lista, self.pedidos, self.cabeceras = list(lista), [], []

    def __call__(self, url, cabeceras, datos=None):
        from urllib.parse import parse_qs, urlsplit
        self.cabeceras.append(cabeceras)
        assert "SECRETA" not in url
        q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        self.pedidos.append(q)
        if "/filter" not in url:
            id_ = url.rsplit("/", 1)[1]
            return {"data": next(t for t in self.lista if t["id"] == id_)}
        return {"data": [t for t in self.lista if ("tmdbId" not in q or str(t["attributes"]["tmdb_id"]) == q["tmdbId"])
                         and ("name" not in q or q["name"].lower() in t["attributes"]["name"].lower())
                         and ("file_name" not in q or any(q["file_name"] in f["name"] for f in t["attributes"]["files"]))]}


def del_tracker(id_, nombre, tmdb, *archivos, resolucion="1080p", semillas=5):
    return {"id": id_, "attributes": {"name": nombre, "tmdb_id": tmdb, "resolution": resolucion, "seeders": semillas, "size": sum(n for _, n in archivos),
                                      "files": [{"name": a, "size": n} for a, n in archivos], "details_link": f"https://t.example/torrents/{id_}",
                                      "download_link": f"https://t.example/torrent/download/{id_}.RSS"}}


def poner_tracker(motor, *lista):
    falso = TrackerFalso(*lista)
    t = Tracker("t.example", "SECRETA", descargar=falso)
    motor.tracker = lambda: t
    return t, falso


def test_tracker_busca_lo_que_no_se_comparte(cine, monkeypatch):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    contenido = os.urandom(1000) * 60 * 1100
    a = crear(base / "Peliculas" / "Irati (2022).mkv", contenido)
    b = grande(base / "Peliculas" / "Larga (2015).mkv", b"2")
    grande(base / "Peliculas" / "El mediador (2022).mkv", b"3", 70 * 1024 * 1024)
    nas.tareas = [tarea_ds("1", "seeding", destino, ("med.mkv", 70 * 1024 * 1024))]
    t, falso = poner_tracker(motor, del_tracker("10", "Irati 1080p", 2, ("Irati.2022.mkv", len(contenido))), del_tracker("11", "Irati 4K", 2, ("i.mkv", 5)),
                             del_tracker("12", "Larga", 8, ("l.mkv", b.stat().st_size + 1)))
    analizar()
    motor.peliculas.cotejar()
    esperar(motor)
    e = motor.peliculas.estado()
    assert {x["titulo"]: (x["tracker"] or {}).get("id") for x in e["sin_torrent"]} == {"Irati": "10", "Larga": None}
    assert all(c["Authorization"] == "Bearer SECRETA" for c in falso.cabeceras) and "RSS" not in open(motor.peliculas.ruta).read()
    n = len(falso.pedidos)
    motor.peliculas.cotejar()
    esperar(motor)
    assert len(falso.pedidos) == n                                 # no se repite lo ya preguntado
    puestos = []
    motor.download_station().anadir = lambda datos, d: puestos.append(d)
    monkeypatch.setattr(motor.torrents, "custodiar", lambda *a, **k: "compartiendo")
    bajado = torrent("Irati.2022.mkv", (None, contenido))
    t._archivo = lambda enlace: bajado
    motor.peliculas.compartir([str(a)], "acceso_directo")
    esperar(motor)
    assert motor.repetidos.resultado["errores"] == [] and puestos == [destino] and (descargas / "Irati.2022.mkv").samefile(a)
    # otro contenido con el mismo tamaño: no se añade
    (descargas / "Irati.2022.mkv").unlink()
    motor.peliculas.archivos[str(a)]["tracker"] = {"id": "10"}
    bajado = torrent("Irati.2022.mkv", (None, os.urandom(len(contenido))))
    motor.peliculas.compartir([str(a)], "auto")
    esperar(motor)
    assert len(puestos) == 1 and "otra versión" in motor.repetidos.resultado["errores"][0]


def test_tracker_dice_que_pelicula_es(cine):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    a = grande(base / "Peliculas" / "Conspiración en El Cairo (2022).mkv")
    minutos[a.name] = 60
    poner_tracker(motor, del_tracker("20", "Conspiración en El Cairo engaña", 2, ("x.mkv", a.stat().st_size)))
    n = analizar()["nombres"][0]
    motor.peliculas.dejar("d" + n["clave"][1:])
    assert motor.peliculas.estado()["nombres"][0]["no_se"]
    motor.peliculas.rastrear([str(a)])
    esperar(motor)
    n = motor.peliculas.estado()["nombres"][0]
    assert n["confirmado"] and n["propuesta"]["titulo"] == "Irati"
    motor.peliculas.renombrar(str(a), 2)
    assert motor.peliculas.estado()["nombres"] == []                # lo confirma el tracker: la duración ya no importa


def test_mejorar_calidad(cine, monkeypatch):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    a = grande(base / "Peliculas" / "Irati (2022).mkv")
    analizar()
    motor.peliculas.archivos[str(a)]["media"]["resolucion"] = "480p"
    poner_tracker(motor, del_tracker("1", "Irati 1080p ENG", 2, ("x", 9)), del_tracker("2", "Irati 1080p ES EN", 2, ("x", 9), semillas=0),
                  del_tracker("3", "Irati 720p ES", 2, ("x", 9), resolucion="720p"))
    motor.peliculas.cotejar()
    esperar(motor)
    assert motor.peliculas.estado()["mejorar"][0]["mejor"]["id"] == "3"
    with pytest.raises(ErrorOperacion):
        motor.peliculas.bajar_mejor("/otra")


def test_tracker_seguro():
    with pytest.raises(ErrorFuente, match="https"):
        Tracker("http://t.example", "x", descargar=lambda *a: {}).probar()
    malo = del_tracker("1", "x", 1, ("a", 1))
    malo["attributes"]["download_link"] = "https://otra.example/robar"
    t = Tracker("https://t.example", "x", descargar=lambda *a: {"data": malo})
    for id_ in ("1", "../1", ""):
        with pytest.raises(ErrorFuente):
            t.bajar(id_)


# ---- compartiendo ------------------------------------------------------
@pytest.fixture
def mudanza(ds, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    motor.compartiendo.PAUSA = 0
    motor.config.actualizar({"enlaces_en": "compartiendo"})
    servicio, textos, resultado = motor.download_station(), {}, {"custodia": "compartiendo"}
    servicio.fuente = lambda id_: textos[id_]
    servicio.quitar = lambda id_: nas.tareas.__setitem__(slice(None), [t for t in nas.tareas if t["id"] != id_])
    servicio.anadir = lambda datos, d: resultado.setdefault("puestos", []).append(d)
    monkeypatch.setattr(motor.torrents, "custodiar", lambda *a, **k: resultado["custodia"])

    def poner(id_, nombre, *archivos, estado="seeding"):
        datos = [(n, c) for n, c in archivos]
        textos[id_] = torrent(nombre, *datos)
        rutas = [(f"{nombre}/{n}" if n else nombre, len(c)) for n, c in datos]
        t = con_tracker(tarea_ds(id_, estado, destino, *rutas, titulo=nombre), "Success")
        t["additional"]["detail"]["seedelapsed"] = 5000
        nas.tareas.append(t)
    return base, descargas, motor, nas, destino, poner, resultado


def test_pasa_a_compartiendo_lo_ordenado(mudanza):
    base, descargas, motor, nas, destino, poner, resultado = mudanza
    x, y, z = os.urandom(3000), os.urandom(2000), os.urandom(50)
    peli = crear(base / "Peliculas" / "A.mkv", x)
    crear(descargas / "Pack" / "e1.mkv", y)                        # enlace duro: en Descargas es un archivo normal
    crear(descargas / "Pack" / "leeme.nfo", z)
    (descargas / "a.mkv").symlink_to(os.path.relpath(peli, descargas))
    crear(descargas / "sin ordenar.mkv", y)
    poner("1", "a.mkv", (None, x))
    poner("2", "Pack", ("e1.mkv", y), ("leeme.nfo", z))
    poner("3", "sin ordenar.mkv", (None, y))
    for o, d, n in ((descargas / "a.mkv", peli, 3000), (descargas / "Pack" / "e1.mkv", base / "Series" / "e1.mkv", 2000)):
        motor.historial.registrar(tarea=None, origen=str(o), destino=str(d), modo="mover_y_enlazar", tipo="x", titulo="x", tamano=n, estado="hecho")
    for _ in range(4):
        motor.compartiendo.avanzar()
        for _ in range(100):
            if not motor.compartiendo.en_curso:
                break
            time.sleep(.01)
    c = descargas / NOMBRE
    assert resultado["puestos"] == [f"{destino}/{NOMBRE}"] * 2 and not motor.compartiendo.error
    assert (c / "a.mkv").is_symlink() and (c / "a.mkv").samefile(peli) and (c / "Pack" / "e1.mkv").read_bytes() == y and (c / "Pack" / "leeme.nfo").exists()
    assert sorted(os.listdir(descargas)) == [NOMBRE, "sin ordenar.mkv"] and [t["id"] for t in nas.tareas] == ["3"]
    assert motor.historial.ya_procesado(str(c / "a.mkv"), 3000) and motor.compartiendo.previos["Pack"] == 5000
    tarea = motor.config.tareas()[0]
    assert [os.path.basename(r) for r, _ in motor.archivos_candidatos(tarea)[0]] == ["sin ordenar.mkv"]
    assert not [f for f in os.listdir(motor.config.carpeta) if f.startswith("pendiente")]


def test_compartiendo_se_para_si_algo_falla(mudanza):
    base, descargas, motor, nas, destino, poner, resultado = mudanza
    x = os.urandom(3000)
    peli = crear(base / "Peliculas" / "A.mkv", x)
    for n in ("a.mkv", "b.mkv"):
        (descargas / n).symlink_to(os.path.relpath(peli, descargas))
        poner(n, n, (None, x))
    veces = []

    def anadir(datos, d):
        veces.append(d)
        if len(veces) == 1:
            raise ErrorFuente("no lo acepta")
    motor.download_station().anadir = anadir
    motor.compartiendo.avanzar()
    assert veces == [f"{destino}/{NOMBRE}", destino] and "como estaba" in motor.compartiendo.error
    assert (descargas / "a.mkv").samefile(peli) and not os.path.lexists(descargas / NOMBRE / "a.mkv")
    motor.compartiendo.avanzar()
    assert len(veces) == 2                                         # parado hasta que lo revise una persona
    motor.compartiendo.reintentar()
    resultado["custodia"] = "pausado"
    motor.compartiendo.avanzar()
    time.sleep(.1)
    assert "no ha vuelto a compartir" in motor.compartiendo.error


def test_compartiendo_si_download_station_borra_no_se_vuelve_a_bajar(mudanza):
    base, descargas, motor, nas, destino, poner, resultado = mudanza
    x = os.urandom(3000)
    crear(descargas / "a.mkv", x)
    motor.historial.registrar(tarea=None, origen=str(descargas / "a.mkv"), destino="/x", modo="copiar", tipo="x", titulo="x", tamano=3000, estado="hecho")
    poner("1", "a.mkv", (None, x))
    motor.download_station().quitar = lambda id_: (descargas / "a.mkv").unlink()
    motor.compartiendo.avanzar()
    assert "puestos" not in resultado and "ha borrado" in motor.compartiendo.error
    assert [f for f in os.listdir(motor.config.carpeta) if f.startswith("pendiente")]


def test_compartiendo_apagado_no_hace_nada(mudanza):
    base, descargas, motor, nas, destino, poner, resultado = mudanza
    motor.config.actualizar({"enlaces_en": "descargas"})
    x = os.urandom(3000)
    (descargas / "a.mkv").symlink_to(crear(base / "Peliculas" / "A.mkv", x))
    poner("1", "a.mkv", (None, x))
    motor.compartiendo.avanzar()
    assert "puestos" not in resultado and motor.compartiendo.carpeta(str(descargas)) == str(descargas) and not (descargas / NOMBRE).exists()


def test_vincular_varios_y_reparar_con_copia(ds):  # noqa: F811
    base, descargas, motor, tarea, nas, destino = ds
    tam = 21 * 1024 * 1024
    a, b = grande(base / "Peliculas" / "a.mkv", b"1", tam), grande(base / "Peliculas" / "b.mkv", b"2", tam + 1)
    nas.tareas = [tarea_ds("1", "seeding", destino, ("x.mkv", tam)), tarea_ds("2", "seeding", destino, ("y.mkv", tam + 1))]
    motor.torrents.vincular_varios(["1", "2", "no"], "copiar")
    esperar(motor)
    assert motor.repetidos.resultado["hechas"] == 2 and not (descargas / "x.mkv").is_symlink() and not (descargas / "x.mkv").samefile(a)
    (descargas / "z.mkv").symlink_to(b)
    assert motor.reparar_enlaces([str(descargas / "z.mkv")], "copiar") == {"hechos": 1, "errores": []}
    assert not (descargas / "z.mkv").is_symlink() and (descargas / "z.mkv").stat().st_size == tam + 1


def test_regla_4k_de_madrugada(cine, monkeypatch):  # noqa: F811
    base, descargas, motor, nas, destino, minutos, analizar = cine
    a = grande(base / "Peliculas" / "Irati (2022) 4K.mkv")
    de_noche = time.mktime((2026, 12, 17, 4, 5, 0, 0, 0, -1))
    motor.peliculas.reglas(de_noche)
    assert not motor.peliculas.archivos
    motor.config.actualizar({"regla_4k": True})
    for minuto in (0, 10, 20, 30):
        motor.peliculas.reglas(de_noche + minuto * 60)
        esperar(motor)
        time.sleep(.02)
    assert not a.exists() and (base / "Peliculas4K" / a.name).exists()
