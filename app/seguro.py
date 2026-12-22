"""HTTPS opcional, en el mismo puerto: cada conexión dice con su primer byte si viene cifrada.

Con un certificado propio (el navegador avisa la primera vez) o con el tuyo. Así no hay que tocar el compose."""
from __future__ import annotations

import ipaddress
import logging
import os
import re
import shutil
import ssl
import subprocess
import tempfile

from . import operaciones

log = logging.getLogger("https")
DIAS = 3650


class Seguro:
    def __init__(self, config):
        self.config = config
        self.carpeta = os.path.join(config.carpeta, "https")
        self.crt, self.key = os.path.join(self.carpeta, "servidor.crt"), os.path.join(self.carpeta, "servidor.key")
        self._contexto: ssl.SSLContext | None = None

    @property
    def activo(self) -> bool:
        return bool(self.config.get("https_activo")) and os.environ.get("SIN_HTTPS") != "1"

    @property
    def obligatorio(self) -> bool:
        return self.activo and bool(self.config.get("https_obligatorio"))

    def contexto(self) -> ssl.SSLContext | None:
        if not self.activo:
            return None
        if self._contexto is None:
            try:
                self._contexto = self._cargar(self.crt, self.key)
            except (OSError, ssl.SSLError) as e:
                log.warning("HTTPS: no se puede usar el certificado: %s", e)
        return self._contexto

    @staticmethod
    def _cargar(crt: str, key: str) -> ssl.SSLContext:
        c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        c.minimum_version = ssl.TLSVersion.TLSv1_2
        c.load_cert_chain(crt, key, password=lambda: "")
        return c

    def _guardar(self, crt: str, key: str) -> None:
        contexto = self._cargar(crt, key)                      # si no vale, se queda el de antes
        os.makedirs(self.carpeta, mode=0o700, exist_ok=True)
        for de, a in ((key, self.key), (crt, self.crt)):
            with open(de, "rb") as f, open(os.open(a + ".tmp", os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "wb") as g:
                g.write(f.read())
            os.replace(a + ".tmp", a)
        self._contexto = contexto

    def crear(self, maquina: str) -> None:
        """Uno propio, para la dirección con la que entras."""
        if not shutil.which("openssl"):
            raise operaciones.ErrorOperacion("Falta openssl en este contenedor: usa la imagen oficial o pega tu certificado.")
        nombres = ["DNS:localhost", "IP:127.0.0.1"]
        maquina = maquina.strip("[]")
        try:
            nombres.append(f"IP:{ipaddress.ip_address(maquina)}")
        except ValueError:
            if re.fullmatch(r"[A-Za-z0-9.-]{1,253}", maquina):
                nombres.append(f"DNS:{maquina}")
        with tempfile.TemporaryDirectory() as t:
            crt, key = os.path.join(t, "c"), os.path.join(t, "k")
            r = subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days", str(DIAS),
                                "-subj", "/CN=Organizador de medios", "-addext", "subjectAltName=" + ",".join(dict.fromkeys(nombres)), "-keyout", key, "-out", crt],
                               capture_output=True, timeout=60, check=False)
            if r.returncode:
                raise operaciones.ErrorOperacion("No se ha podido crear el certificado.")
            self._guardar(crt, key)

    def poner(self, certificado: str, clave: str) -> None:
        with tempfile.TemporaryDirectory() as t:
            crt, key = os.path.join(t, "c"), os.path.join(t, "k")
            for ruta, texto in ((crt, certificado), (key, clave)):
                with open(ruta, "w", encoding="utf-8") as f:
                    f.write(texto.strip() + "\n")
            try:
                self._guardar(crt, key)
            except (OSError, ssl.SSLError, ValueError):
                raise operaciones.ErrorOperacion("Ese certificado y esa clave no valen o no son pareja. Pega los dos enteros, con sus líneas BEGIN y END.") from None

    def encender(self, maquina: str) -> None:
        if not os.path.isfile(self.crt) or not os.path.isfile(self.key):
            self.crear(maquina)
        self.config.actualizar({"https_activo": True})
        if not self.contexto():
            self.config.actualizar({"https_activo": False})
            raise operaciones.ErrorOperacion("No se ha podido encender el HTTPS. Mira el registro.")

    def estado(self) -> dict:
        return {"activo": self.activo, "obligatorio": self.obligatorio, "certificado": os.path.isfile(self.crt)}
