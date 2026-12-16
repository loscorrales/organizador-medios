"""Contraseña de la web y sesiones."""
from __future__ import annotations

import hashlib
import hmac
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
    def __init__(self):
        self._sesiones: dict[str, float] = {}
        self._fallos: dict[str, list[float]] = {}
        self._lock = threading.Lock()
        self.turno = threading.Semaphore(2)   # comprobar contraseñas es costoso a propósito

    def crear(self) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            ahora = time.time()
            self._sesiones = {t: c for t, c in self._sesiones.items() if c > ahora}
            self._sesiones[token] = time.time() + DURACION_SESION
        return token

    def valida(self, token: str | None) -> bool:
        if not token:
            return False
        with self._lock:
            caduca = self._sesiones.get(token)
            if caduca and caduca > time.time():
                return True
            self._sesiones.pop(token, None)
            return False

    def cerrar(self, token: str | None) -> None:
        with self._lock:
            self._sesiones.pop(token or "", None)

    def cerrar_todas(self) -> None:
        with self._lock:
            self._sesiones.clear()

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
