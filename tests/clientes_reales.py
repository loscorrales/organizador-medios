"""Prueba contra un gestor de torrents de verdad, arrancado en Docker.

    python tests/clientes_reales.py GESTOR URL USUARIO CONTRASEÑA CARPETA

CARPETA es la que el gestor ve como /downloads. Recorre lo mismo que haría un usuario.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cual, url, usuario, clave, raiz = sys.argv[1:6]
raiz = os.path.realpath(raiz)
os.environ["RAICES"] = raiz

from app.configuracion import Configuracion  # noqa: E402
from app.historial import Historial  # noqa: E402
from app.motor import Motor  # noqa: E402
from app.red import ErrorFuente  # noqa: E402
from app.resembrar import Ficha  # noqa: E402
from app.servidor import App, ErrorHTTP  # noqa: E402
from app.tmdb import TMDB  # noqa: E402
from tests.test_motor import respuestas_falsas  # noqa: E402
from tests.test_resembrar import torrent  # noqa: E402

descargas, pelis, series = (os.path.join(raiz, d) for d in ("Descargas", "Peliculas", "Series"))
for d in (descargas, pelis, series):
    os.makedirs(d, exist_ok=True)
config = Configuracion(os.path.join("/tmp", f"cfg-{cual}-{os.getpid()}"))
config.actualizar({"tmdb_clave": "clave", "ds_dias_minimos": 0, "archivos_avanzado": True})
motor = Motor(config, Historial(os.path.join(config.carpeta, "h.db")))
motor.tmdb = lambda: TMDB("clave", "es-ES", descargar=respuestas_falsas)
app = App(config, motor.historial, motor)
tarea = config.guardar_tarea({"nombre": "T", "origen": descargas, "destino_peliculas": pelis, "destino_series": series, "modo": "enlace_duro", "espera_minutos": 0,
                              "tamano_minimo_mb": 0, "notificar": False, "actualizar_plex": False})


def esperar(que, cond, limite=90):
    fin = time.time() + limite
    while time.time() < fin:
        try:
            if cond():
                print("  ✓", que, flush=True)
                return
        except ErrorFuente as e:
            print("   ", e)
        time.sleep(1)
    print([{k: v for k, v in vars(t).items()} for t in motor.gestor().torrents(fresco=True)])
    raise SystemExit(f"✗ {que}")


def de(nombre):
    return next((t for t in motor.gestor().torrents(fresco=True) if t.titulo == nombre), None)


conexion = {"gestor": cual, "url": url, "usuario": usuario, "contrasena": clave}
fin = time.time() + 120
while True:                                                    # el contenedor tarda en estar listo
    try:
        print(app.guardar_gestor({}, conexion, {}), flush=True)
        break
    except ErrorHTTP as e:
        if time.time() > fin:
            raise
        print("   esperando:", e, flush=True)
        time.sleep(4)
if clave:
    try:
        app.guardar_gestor({}, {**conexion, "contrasena": "mala"}, {})
        raise SystemExit("✗ aceptó una contraseña mala")
    except ErrorHTTP as e:
        print("  ✓ contraseña mala:", e)

g = motor.gestor()
contenido, extra = os.urandom(1000) * 3000, os.urandom(1000) * 500
suelta = torrent("Dune.Part.Two.2024.mkv", (None, contenido))
carpeta = torrent("The.Last.of.Us.S02E03", ("The.Last.of.Us.S02E03.mkv", extra), ("info.nfo", b"hola"))
with open(os.path.join(descargas, "Dune.Part.Two.2024.mkv"), "wb") as f:
    f.write(contenido)
os.makedirs(os.path.join(descargas, "The.Last.of.Us.S02E03"), exist_ok=True)
for n, c in (("The.Last.of.Us.S02E03.mkv", extra), ("info.nfo", b"hola")):
    with open(os.path.join(descargas, "The.Last.of.Us.S02E03", n), "wb") as f:
        f.write(c)
os.system(f"chmod -R a+rwX {raiz}")

# Sin torrents no se puede deducir nada: la equivalencia se escribe, como haría el usuario.
app.guardar_gestor({}, {**conexion, "rutas": f"/downloads = {raiz}"}, {})
g = motor.gestor()
g.anadir(suelta, descargas)
g.anadir(carpeta, descargas)
esperar("los dos comparten sin descargar nada", lambda: all((t := de(n)) and t.estado == "seeding" for n in ("Dune.Part.Two.2024.mkv", "The.Last.of.Us.S02E03")))
t = de("The.Last.of.Us.S02E03")
assert sorted(a[0] for a in t.archivos) == ["The.Last.of.Us.S02E03/The.Last.of.Us.S02E03.mkv", "The.Last.of.Us.S02E03/info.nfo"], t.archivos
assert t.carpeta == descargas and t.tamano == Ficha(carpeta).total and t.completo, vars(t)
print("  ✓ archivos, carpeta y tamaño")
try:
    g.anadir(suelta, descargas)
    time.sleep(2)
    assert sum(x.titulo == "Dune.Part.Two.2024.mkv" for x in g.torrents(fresco=True)) == 1
except ErrorFuente as e:
    print("  ✓ repetido:", e)

r = app.guardar_gestor({}, conexion, {})                         # ahora sí: se averigua sola
assert r["rutas"] == [["/downloads", raiz]] and not r["sin_ver"], r
print("  ✓ carpetas deducidas:", r["rutas"])
r = motor.ejecutar(tarea)
assert r["hechos"] == 2 and not r["errores"], r
lista = motor.torrents.lista()
assert len(lista["compartiendo"]) == 2 and not lista["problemas"], lista
print("  ✓ ordenados y siguen compartiendo")
assert motor.limpieza.sobran() == [] if hasattr(motor.limpieza, "sobran") else True

g = motor.gestor()
g.pausar([t.id])
esperar("pausa", lambda: de("The.Last.of.Us.S02E03").estado == "finished")
g.reanudar([t.id])
esperar("reanuda", lambda: de("The.Last.of.Us.S02E03").estado == "seeding")
if g.da_torrent:
    assert Ficha(g.fuente(t.id)).nombre == "The.Last.of.Us.S02E03" and motor.respaldo.revisar(time.time()) == 2
    print("  ✓ recupera el .torrent")
g.quitar(t.id)
esperar("quita la tarea", lambda: de("The.Last.of.Us.S02E03") is None)
assert os.path.isfile(os.path.join(descargas, "The.Last.of.Us.S02E03", "The.Last.of.Us.S02E03.mkv")), "ha borrado el archivo"
print("  ✓ sin borrar el archivo")
nuevo = torrent("Nada.2020.mkv", (None, os.urandom(1000) * 100))
g.anadir(nuevo, descargas)
esperar("uno sin archivo no cuenta como terminado", lambda: (x := de("Nada.2020.mkv")) and not x.completo and x.estado in ("downloading", "waiting", "paused"))
g.pausar([de("Nada.2020.mkv").id])
esperar("queda en pausa", lambda: de("Nada.2020.mkv").estado == "paused")
g.quitar(de("Nada.2020.mkv").id)
print(f"{cual}: todo bien")
