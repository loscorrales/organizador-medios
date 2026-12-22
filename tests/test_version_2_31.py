"""H&R, ayuda al ratio, cómics, audiolibros, doble verificación, HTTPS, pausa, informe y mudanza de gestor."""
import hashlib
import json
import os
import ssl
import time
import urllib.error
import urllib.request
import zipfile

import pytest

from app import audiolibros, comics, dos_pasos, operaciones, resembrar
from app.gestores import Gestor
from app.novedades import Parado
from app.red import ErrorFuente
from tests.test_motor import crear, entorno  # noqa: F401
from tests.test_servidor import cliente  # noqa: F401


# ---- cómics y audiolibros ----------------------------------------------------
@pytest.mark.parametrize(("nombre", "serie", "numero", "tomo", "anio"), [
    ("Watchmen 07 (de 12) (1986) (Digital) (Grupo).cbz", "Watchmen", "7", "", 1986),
    ("Akira v03 (1984).cbr", "Akira", "", "3", 1984),
    ("One.Piece.Tomo.105.cbz", "One Piece", "", "105", None),
    ("Saga #12.5.cbz", "Saga", "12.5", "", None),
    ("Batman - Año Uno (1987).cbz", "Batman - Año Uno", "", "", 1987),
    ("Tomo 03.cbz", "", "", "3", None),
    ("Spy x Family Vol. 2 [Grupo].cbz", "Spy x Family", "", "2", None),
    ("300 (1998).cbz", "", "300", "", 1998),
])
def test_comic_por_el_nombre(nombre, serie, numero, tomo, anio):
    c = comics.del_nombre(nombre)
    assert (c.serie, c.numero, c.tomo, c.anio) == (serie, numero, tomo, anio)


def test_comics_se_ordenan(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    (base / "Comics").mkdir()
    tarea = motor.config.guardar_tarea({**tarea, "destino_comics": str(base / "Comics")})
    crear(descargas / "Akira" / "Tomo 03.cbz", b"no es un zip")
    with zipfile.ZipFile(descargas / "raro.cbz", "w") as z:
        z.writestr("ComicInfo.xml", "<ComicInfo><Series>Watchmen</Series><Number>7</Number><Volume>1986</Volume><Year>1986</Year></ComicInfo>")
        z.writestr("001.jpg", b"\xff\xd8\xff" + b"0" * 20)
    r = motor.ejecutar(tarea)
    assert r["hechos"] == 2, r
    assert (base / "Comics" / "Akira" / "Akira v03.cbz").is_file() and (base / "Comics" / "Watchmen" / "Watchmen 007.cbz").is_file()
    assert comics.portada(str(base / "Comics" / "Watchmen" / "Watchmen 007.cbz"))[:3] == b"\xff\xd8\xff"


def test_audiolibros_se_ordenan_y_la_musica_no(entorno):  # noqa: F811
    base, descargas, motor, tarea = entorno
    for d in ("Audiolibros", "Musica"):
        (base / d).mkdir()
    tarea = motor.config.guardar_tarea({**tarea, "destino_audiolibros": str(base / "Audiolibros"), "destino_musica": ""})
    crear(descargas / "Mikel Santiago - El mentiroso.m4b")
    crear(descargas / "Dolores Redondo - El guardian invisible (Audiolibro)" / "Capitulo 01.mp3")
    crear(descargas / "Dolores Redondo - El guardian invisible (Audiolibro)" / "Capitulo 02.mp3")
    cancion = crear(descargas / "Triana - Abre la puerta.mp3")
    motor.ejecutar(tarea)
    hay = sorted(os.path.relpath(os.path.join(r, f), base / "Audiolibros") for r, _, a in os.walk(base / "Audiolibros") for f in a)
    assert hay == ["Dolores Redondo/El guardian invisible/El guardian invisible - 01.mp3", "Dolores Redondo/El guardian invisible/El guardian invisible - 02.mp3",
                   "Mikel Santiago/El mentiroso/El mentiroso.m4b"]
    assert cancion.is_file() and not cancion.is_symlink()                  # ante la duda, es música: sin carpeta para ella, no se toca


def test_audiolibro_por_etiquetas_y_discos(tmp_path):
    a = crear(tmp_path / "Libro" / "CD2" / "03.mp3")
    b, parte, disco = audiolibros.identificar(str(a), {"album": "El mentiroso", "artista": "Santiago, Mikel", "pista": 3, "genero": "Audiobook"}, str(tmp_path))
    assert (b.autor, b.titulo, parte, disco) == ("Mikel Santiago", "El mentiroso", 3, 2)
    assert audiolibros.es("/x/03.mp3", lambda: {"genero": "Audiobook"}) and not audiolibros.es("/x/03.mp3", lambda: {"genero": "Rock"})


# ---- un gestor de mentira ------------------------------------------------------
class Falso(Gestor):
    servicio, da_torrent, DURACION_LISTA = "Falso", True, 0

    def __init__(self, url="http://viejo"):
        super().__init__(url, "", "", [])
        self.t, self.torrentes, self.roto, self.mudo, self.pasos = {}, {}, False, False, []

    def poner(self, id_, carpeta, nombre, tamano, estado="seeding", **mas):
        self.t[id_] = {"nombre": nombre, "estado": estado, "carpeta": str(carpeta), "tamano": tamano, **mas}

    def _leer(self):
        if self.mudo:
            raise ErrorFuente("no contesta")
        return [self._tarea(i, x["nombre"], x["estado"], x["carpeta"], x["tamano"], x.get("bajado", x["tamano"]), [(x["nombre"], x["tamano"], x["tamano"])], subido=x.get("subido", 0),
                            compartido=x.get("compartido", 0), trackers=[{"url": "https://t.uno/a", "status": "Success", "seeds": x.get("semillas", 5), "peers": x.get("piden", 0)}])
                for i, x in self.t.items()]

    def fuente(self, id_):
        return self.torrentes[id_]

    def anadir(self, torrent, destino, rapido=False):
        h, f = resembrar.huella_info(torrent), resembrar.Ficha(torrent)
        self.pasos.append(("añade", f.nombre))
        self.poner(h, destino, f.nombre, f.total, "downloading" if self.roto else "seeding", bajado=0 if self.roto else f.total)

    def reanudar(self, ids):
        for i in ids:
            self.pasos.append(("sigue", i))
            self.t[i]["estado"] = "seeding"

    def pausar(self, ids):
        for i in ids:
            self.pasos.append(("pausa", i))
            self.t[i]["estado"] = "paused"

    def quitar(self, id_):
        self.pasos.append(("quita", id_))
        self.t.pop(id_)


def torrent(nombre, datos, sal=b""):
    trozo = 16384
    h = b"".join(hashlib.sha1(datos[i:i + trozo]).digest() for i in range(0, len(datos), trozo))
    c = lambda b: str(len(b)).encode() + b":" + b  # noqa: E731
    return b"d8:announce13:http://t.uno/4:infod6:lengthi" + str(len(datos)).encode() + b"e4:name" + c(nombre.encode()) + b"12:piece lengthi16384e6:pieces" + c(h) + b"6:source" + c(sal or b"a") + b"ee"


@pytest.fixture
def casa(entorno, monkeypatch):  # noqa: F811
    base, descargas, motor, tarea = entorno
    viejo, nuevo = Falso(), Falso("http://nuevo")
    actual = [viejo]
    motor.gestor = lambda: actual[0]
    motor.cambiar_gestor = lambda a: actual.__setitem__(0, nuevo if a["gestor"] == "transmission" else viejo)
    for i, n in enumerate(("Uno.mkv", "Dos.mkv", "Tres.mkv"), 1):
        datos = os.urandom(20000 * i)
        crear(descargas / n, datos)
        viejo.poner(f"dbid_{i}", descargas, n, len(datos), compartido=3 * 86400, subido=5000)
        viejo.torrentes[f"dbid_{i}"] = torrent(n, datos)
    m = motor.mudanza
    m.PAUSA = 0
    monkeypatch.setattr("app.mudanza.GESTORES", {"ds": (lambda *a: viejo, "Viejo", "", True, ""), "transmission": (lambda *a: nuevo, "Nuevo", "", True, "")})
    monkeypatch.setattr(Falso, "puede_rapido", False)
    motor.repetidos.lanzar = lambda fase, trabajo: trabajo()
    nuevo.probar = lambda: ""
    m._preparar = lambda: m.preparar("transmission", "http://nuevo", "", "", False, [])
    return motor, m, viejo, nuevo, actual, descargas


def test_mudanza_entera_y_vuelta_atras(casa):
    motor, m, viejo, nuevo, actual, descargas = casa
    # `GESTORES[...][0].puede_rapido` se mira en estado(): las funciones de la prueba no lo tienen
    m.estado = lambda: {}
    m._preparar()
    m.lanzar()
    assert motor.repetidos.resultado["hechas"] == 3 and actual[0] is nuevo and m.d["fase"] == "hecha"
    assert all(t["estado"] == "paused" for t in viejo.t.values()) and all(t["estado"] == "seeding" for t in nuevo.t.values())
    # Antes de añadir cada uno, el viejo ya estaba en pausa: nunca comparte en los dos a la vez.
    assert viejo.pasos == [("pausa", "dbid_1"), ("pausa", "dbid_2"), ("pausa", "dbid_3")]
    assert motor.compartiendo.previos["Uno.mkv"] == 3 * 86400 and motor.compartiendo.subidos["Uno.mkv"] == 5000      # el tiempo del tracker no se pierde
    m.deshacer()
    assert actual[0] is viejo and not nuevo.t and all(t["estado"] == "seeding" for t in viejo.t.values()) and not m.d
    assert all((descargas / n).is_file() for n in ("Uno.mkv", "Dos.mkv", "Tres.mkv"))


def test_mudanza_si_el_nuevo_no_los_reconoce_no_se_pierde_nada(casa):
    motor, m, viejo, nuevo, actual, _ = casa
    m.estado = lambda: {}
    m._preparar()
    nuevo.roto = True
    m.lanzar()
    assert actual[0] is viejo and not nuevo.t and all(t["estado"] == "seeding" for t in viejo.t.values())
    assert m.d["fase"] == "lista" and not m.activa and "no reconoce" in motor.repetidos.resultado["errores"][1]
    assert len([p for p in nuevo.pasos if p[0] == "añade"]) == 1                                  # con el primero basta para saberlo


def test_mudanza_con_un_archivo_cambiado_y_cross_seed(casa):
    motor, m, viejo, nuevo, actual, descargas = casa
    m.estado = lambda: {}
    datos = (descargas / "Dos.mkv").read_bytes()
    viejo.poner("dbid_9", descargas, "Dos.mkv", len(datos), compartido=86400, subido=10)           # el mismo, en otro tracker
    viejo.torrentes["dbid_9"] = torrent("Dos.mkv", datos, b"otro")
    crear(descargas / "Tres.mkv", os.urandom(60000))
    m._preparar()
    m.lanzar()
    assert len(nuevo.t) == 3 and actual[0] is viejo and m.activa and m.d["fallos"] == {"Tres.mkv": "un archivo ha cambiado y no es el del torrent"}
    assert viejo.t["dbid_3"]["estado"] == "seeding" and viejo.t["dbid_9"]["estado"] == "paused"
    assert motor.compartiendo.previos["Dos.mkv"] == 86400                                         # de los dos, el que menos llevaba
    with pytest.raises(operaciones.ErrorOperacion):
        m.olvidar()
    m.cambiar()
    assert actual[0] is nuevo
    m.limpiar()
    assert set(viejo.t) == {"dbid_3"} and not m.d and (descargas / "Uno.mkv").is_file()


def test_mudanza_se_corta_a_medias_y_se_recupera(casa):
    motor, m, viejo, nuevo, actual, _ = casa
    m.estado = lambda: {}
    m._preparar()
    real = nuevo.anadir

    def se_cae(*a, **k):
        real(*a, **k)
        nuevo.mudo = True
    nuevo.anadir = se_cae
    m.lanzar()
    assert m.activa and m.d["en_medio"] and viejo.t["dbid_1"]["estado"] == "paused" and "a medias" in motor.repetidos.resultado["errores"][0]
    otra = type(m)(motor)                                          # se reinicia el contenedor
    otra.PAUSA, nuevo.mudo, nuevo.anadir = 0, False, real
    otra.lanzar()
    assert len(nuevo.t) == 3 and actual[0] is nuevo and otra.d["fase"] == "hecha"


# ---- H&R y ratio -----------------------------------------------------------------
def test_hr_por_ratio_parado_y_quitado(casa):
    motor, _, viejo, *_ = casa
    motor.config.actualizar({"ds_dias_minimos": 7, "ds_ratio_minimo": 1})
    viejo.t["dbid_1"]["subido"] = viejo.t["dbid_1"]["tamano"]
    p = {t.id: motor.torrents.pendiente(t) for t in viejo.torrents()}
    assert p == {"dbid_1": 0, "dbid_2": 4 * 86400, "dbid_3": 4 * 86400}
    motor.torrents.vigilar()
    viejo.pausar(["dbid_2"])
    viejo.quitar("dbid_3")
    viejo.quitar("dbid_1")                                         # ya había cumplido: no pasa nada
    datos = viejo.t["dbid_2"]
    avisos = motor.torrents.vigilar()
    assert [a.tid for a in avisos if isinstance(a, Parado)] == ["dbid_2"] and len(avisos) == 1 and "4 días" in avisos[0]
    viejo.t["dbid_7"] = {**viejo.t.pop("dbid_2"), "estado": "seeding"}                  # vuelto a cargar: otro número, mismo torrent
    avisos = motor.torrents.vigilar()
    assert len(avisos) == 1 and "Tres.mkv" in avisos[0] and "se ha quitado" in avisos[0] and datos
    assert motor.torrents.vigilar() == []


def test_ayuda_al_ratio(casa):
    motor, _, viejo, *_ = casa
    motor.config.actualizar({"ds_dias_minimos": 1})
    viejo.t["dbid_1"].update(semillas=2, piden=6)
    viejo.t["dbid_2"].update(semillas=1)
    viejo.t["dbid_3"].update(semillas=300)
    r = motor.torrents.ayuda_ratio()
    assert [x["id"] for x in r["mantener"]] == ["dbid_1", "dbid_2"] and [x["id"] for x in r["sobran"]] == ["dbid_3"] and r["unicas"] == 1


# ---- pausa e informe ----------------------------------------------------------------
def test_pausar_todo(entorno):  # noqa: F811
    from app.planificador import Planificador
    _, descargas, motor, tarea = entorno
    motor.config.guardar_tarea({**tarea, "programacion": {"tipo": "intervalo", "cada": 1, "unidad": "minutos"}})
    crear(descargas / "Dune.Part.Two.2024.1080p.mkv")
    p = Planificador(motor.config, motor.historial, motor)
    motor.config.actualizar({"pausa_hasta": time.time() + 3600})
    assert p.revisar(time.time() + 600) == []
    motor.config.actualizar({"pausa_hasta": time.time() - 1})
    assert len(p.revisar(time.time() + 600)) == 1


def test_informe_del_mes(entorno):  # noqa: F811
    _, descargas, motor, tarea = entorno
    crear(descargas / "Dune.Part.Two.2024.1080p.mkv", b"x" * 1000)
    motor.ejecutar(tarea)
    motor.papelera.tirar(str(crear(descargas / "sobra.mkv", b"y" * 500)))
    motor.informe.revisar(time.time())
    r = motor.informe.de("")
    assert (r["anadidas"], r["anadido"], r["borradas"], r["borrado"]) == (1, 1000, 1, 500) and r["cambio"] == 0 and "Dune" in r["ultimos"][0]
    assert motor.informe.de("2020-01")["anadidas"] == 0 and motor.informe.de("../x")["mes"] == time.strftime("%Y-%m")


# ---- doble verificación y https -------------------------------------------------------
def test_codigos():
    s = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"                         # el ejemplo de la norma
    assert dos_pasos.codigo(s, 1) == "287082" and dos_pasos.codigo(s, 37037036) == "081804"
    assert dos_pasos.comprobar(s, "287 082", ahora=59) == 1 and not dos_pasos.comprobar(s, "287082", ultima=1, ahora=59) and not dos_pasos.comprobar(s, "287082", ahora=200)


def test_doble_verificacion_en_la_web(cliente, monkeypatch):  # noqa: F811
    c, _ = cliente
    monkeypatch.setattr("app.servidor.time.sleep", lambda s: None)
    c("POST", "/api/primera-vez", {"contrasena": "secreta1"})
    assert c("POST", "/api/dos-pasos/empezar", {"contrasena": "otra1234"})[0] == 400
    r = c("POST", "/api/dos-pasos/empezar", {"contrasena": "secreta1"})[1]
    ahora = int(time.time() // 30)
    assert c("POST", "/api/dos-pasos/activar", {"codigo": "000000"})[0] in (400,)
    repuesto = c("POST", "/api/dos-pasos/activar", {"codigo": dos_pasos.codigo(r["secreto"], ahora)})[1]["repuesto"]
    a = c("GET", "/api/ajustes")[1]
    assert a["dos_pasos_secreto_puesta"] and not a["dos_pasos_secreto"] and not a["dos_pasos_repuesto"]
    c("PUT", "/api/ajustes", {"dos_pasos_secreto": None})          # así no se quita
    c("POST", "/api/salir", {})
    c.galleta = None
    assert c("POST", "/api/entrar", {"contrasena": "secreta1"})[1] == {"falta_codigo": True} and c("GET", "/api/resumen")[0] == 401
    assert c("POST", "/api/entrar", {"contrasena": "secreta1", "codigo": dos_pasos.codigo(r["secreto"], ahora)})[0] == 401      # ya usado
    assert c("POST", "/api/entrar", {"contrasena": "secreta1", "codigo": repuesto[0]})[0] == 200 and c("GET", "/api/resumen")[0] == 200
    assert c("POST", "/api/entrar", {"contrasena": "secreta1", "codigo": repuesto[0]})[0] == 401
    assert c("POST", "/api/dos-pasos/quitar", {"codigo": repuesto[1]})[0] == 200
    assert c("POST", "/api/entrar", {"contrasena": "secreta1"})[1] == {"ok": True}


def test_https_en_el_mismo_puerto(cliente):  # noqa: F811
    c, _ = cliente
    c("POST", "/api/primera-vez", {"contrasena": "secreta1"})
    assert c("POST", "/api/https/encender", {})[1]["activo"]
    seguro = c.base.replace("http://", "https://")
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE

    def pedir(ruta, datos=None, galleta=None):
        p = urllib.request.Request(seguro + ruta, json.dumps(datos).encode() if datos is not None else None, {"Content-Type": "application/json", **({"Cookie": galleta} if galleta else {})})
        with urllib.request.urlopen(p, context=ctx) as r:
            return json.loads(r.read()), r.headers.get("Set-Cookie")
    assert pedir("/api/estado")[0]["configurada"] and c("GET", "/api/resumen")[0] == 200            # las dos a la vez
    galleta = pedir("/api/entrar", {"contrasena": "secreta1"})[1]
    assert galleta.startswith("sesion_s=") and "Secure" in galleta
    assert c("POST", "/api/https/obligar", {})[0] == 409                                         # desde http no: podrías quedarte fuera
    assert pedir("/api/https/obligar", {}, galleta.split(";")[0])[0]["obligatorio"]
    assert c("GET", "/api/resumen")[0] == 403 and c("GET", "/api/estado")[0] == 200

    class Quieto(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.build_opener(Quieto).open(c.base + "/")
    assert e.value.code == 307 and e.value.headers["Location"] == seguro + "/"
    with pytest.raises(urllib.error.HTTPError) as e:
        pedir("/api/https/certificado", {"certificado": "x", "clave": "y"}, galleta.split(";")[0])
    assert e.value.code == 400 and pedir("/api/estado")[0]["configurada"]                           # sigue con el de antes


def test_los_botones_del_bot_llegan(cliente):  # noqa: F811
    c, _ = cliente
    assert c("POST", "/api/bot/boton", {"id": "x"})[0] in (401, 403)                              # antes era 404: la ruta no existía
