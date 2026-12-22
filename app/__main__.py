"""Arranque: python -m app"""
import logging
import os
import signal
import sys

from . import __version__
from .configuracion import Configuracion, DIR_CONFIG
from .historial import Historial
from .motor import Motor, raices_permitidas
from .guardian import Guardian
from .planificador import Planificador
from .servidor import App, RegistroEnMemoria, crear_servidor


def main() -> None:
    registro = RegistroEnMemoria(ruta=os.path.join(DIR_CONFIG, "registro.jsonl"))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
                        stream=sys.stdout)
    logging.getLogger().addHandler(registro)
    log = logging.getLogger("organizador")

    config = Configuracion(DIR_CONFIG)
    if os.environ.get("SIN_DOS_PASOS") == "1" and config.get("dos_pasos_secreto"):      # por si se pierde el móvil
        config.actualizar({"dos_pasos_secreto": "", "dos_pasos_repuesto": []})
        log.warning("Doble verificación quitada con SIN_DOS_PASOS. Quita ya esa variable y vuelve a activarla.")
    historial = Historial(os.path.join(DIR_CONFIG, "historial.db"))
    motor = Motor(config, historial)
    app = App(config, historial, motor, registro)
    guardian = Guardian(lambda: Planificador(config, historial, motor), motor)
    guardian.start()
    motor.botones.start()

    puerto = int(os.environ.get("PUERTO", "8765"))
    servidor = crear_servidor(app, "0.0.0.0", puerto)

    def al_recibir_sigterm(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, al_recibir_sigterm)
    log.info("Organizador de medios %s en el puerto %s. Carpetas permitidas: %s",
             __version__, puerto, ", ".join(raices_permitidas()))
    if not config.get("contrasena"):
        log.info("Primera vez: abre la web para crear la contraseña.")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        log.info("Parando…")
    finally:
        # Se termina el archivo que esté a medias; los siguientes quedan para otra vez.
        motor.parando.set()
        guardian.parar()
        motor.botones.parar()
        motor._lock.acquire(timeout=8)
        servidor.server_close()


if __name__ == "__main__":
    main()
