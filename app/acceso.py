"""Contraseña de la web y sesiones."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time

ITERACIONES = 600_000
DURACION_SESION = 30 * 24 * 3600


def hash_contrasena(contrasena: str) -> str:
    sal = secrets.token_hex(16)
    clave = hashlib.pbkdf2_hmac("sha256", contrasena.encode(), bytes.fromhex(sal), ITERACIONES).hex()
    return f"pbkdf2${ITERACIONES}${sal}${clave}"


def comprobar(contrasena: str, guardado: str) -> bool:
    try:
        _, iteraciones, sal, clave = guardado.split("$")
        calculada = hashlib.pbkdf2_hmac("sha256", contrasena.encode(), bytes.fromhex(sal), int(iteraciones)).hex()
        return hmac.compare_digest(calculada, clave)
    except (ValueError, AttributeError):
        return False


class Sesiones:
    def __init__(self, ruta: str | None = None):
        self._ruta = ruta                        # solo se guarda la huella de cada sesión, nunca la sesión
        self._sesiones: dict[str, float] = {}
        try:
            with open(ruta or "", encoding="utf-8") as f:
                self._sesiones = {str(k): float(v) for k, v in json.load(f).items()}
        except (OSError, ValueError, AttributeError, TypeError):
            pass
        self._fallos: dict[str, list[float]] = {}
        self._lock = threading.Lock()
        self.turno = threading.Semaphore(2)   # comprobar contraseñas es costoso a propósito

    @staticmethod
    def _huella(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def _guardar(self) -> None:
        if not self._ruta:
            return
        try:
            with open(os.open(self._ruta + ".tmp", os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                json.dump(self._sesiones, f)
            os.replace(self._ruta + ".tmp", self._ruta)
        except OSError:
            pass                                 # como mucho, habrá que volver a entrar

    def crear(self) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            ahora = time.time()
            self._sesiones = {t: c for t, c in self._sesiones.items() if c > ahora}
            self._sesiones[self._huella(token)] = time.time() + DURACION_SESION
            self._guardar()
        return token

    def valida(self, token: str | None) -> bool:
        if not token:
            return False
        with self._lock:
            caduca = self._sesiones.get(self._huella(token))
            if caduca and caduca > time.time():
                return True
            self._sesiones.pop(self._huella(token), None)
            return False

    def cerrar(self, token: str | None) -> None:
        with self._lock:
            if self._sesiones.pop(self._huella(token or ""), None):
                self._guardar()

    def cerrar_todas(self) -> None:
        with self._lock:
            self._sesiones.clear()
            self._guardar()

    def bloqueado(self, ip: str) -> bool:
        """Tras 5 intentos fallidos en 10 minutos, espera."""
        ahora = time.time()
        with self._lock:
            self._fallos = {i: r for i, f in self._fallos.items() if (r := [t for t in f if ahora - t < 600])}
            # También en conjunto, por si prueban desde muchas direcciones.
            return len(self._fallos.get(ip, [])) >= 5 or sum(map(len, self._fallos.values())) >= 50

    def fallo(self, ip: str) -> None:
        with self._lock:
            self._fallos.setdefault(ip, []).append(time.time())
