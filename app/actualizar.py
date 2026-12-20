"""Actualizar el organizador (y, si quieres, el bot de descargas) desde la web, a través de Portainer.

Se usa la API de Portainer con un token de acceso que creas tú (Mi cuenta → Access tokens). Se hace lo mismo que
«Update the stack» con «Re-pull image»: se baja la imagen nueva y se vuelve a crear el contenedor. Los datos de
/config no se tocan."""
from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from .red import ErrorFuente

log = logging.getLogger("actualizar")


class Actualizador:
    def __init__(self, motor):
        self.motor, self.config = motor, motor.config
        self.en_curso, self.error, self.ultima = False, "", 0.0

    @property
    def configurado(self) -> bool:
        return bool(self.config.get("portainer_url") and self.config.get("portainer_clave") and self.config.get("portainer_stack"))

    def _pedir(self, v, metodo: str, ruta: str, cuerpo=None, espera: int = 30):
        url = str(v("portainer_url") or "").rstrip("/") + ruta
        if not url.startswith(("http://", "https://")):
            raise ErrorFuente("Pon la dirección de Portainer, por ejemplo http://IP:9000.")
        peticion = urllib.request.Request(url, json.dumps(cuerpo).encode() if cuerpo is not None else None, method=metodo,
                                          headers={"X-API-Key": str(v("portainer_clave") or ""), "Content-Type": "application/json", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(peticion, timeout=espera) as r:
                crudo = r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise ErrorFuente("Portainer no acepta el token. Créalo en Portainer → tu usuario → Access tokens.") from None
            try:
                detalle = json.loads(e.read().decode()).get("message", "")
            except Exception:  # noqa: BLE001
                detalle = ""
            raise ErrorFuente(f"Portainer contestó con un error ({e.code}) {detalle}".strip()) from None
        except (urllib.error.URLError, OSError, ValueError):
            raise ErrorFuente("No se pudo conectar con Portainer. Revisa la dirección.") from None
        try:
            return json.loads(crudo.decode() or "null")
        except ValueError:
            raise ErrorFuente("Portainer envió una respuesta que no se entiende.") from None

    def _stack(self, v, nombre: str) -> dict:
        lista = self._pedir(v, "GET", "/api/stacks") or []
        s = next((x for x in lista if isinstance(x, dict) and x.get("Name") == nombre), None)
        if not s:
            nombres = ", ".join(sorted(str(x.get("Name")) for x in lista if isinstance(x, dict)))[:200]
            raise ErrorFuente(f"En Portainer no hay ningún stack «{nombre}». Hay: {nombres or 'ninguno'}.")
        return s

    def probar(self, valor=None) -> str:
        v = valor or self.config.get
        nombres = [n for n in (v("portainer_stack"), v("portainer_bot")) if n]
        if not nombres:
            raise ErrorFuente("Pon el nombre del stack del organizador.")
        for n in nombres:
            self._stack(v, n)
        return "Portainer contesta y encuentra " + " y ".join(f"«{n}»" for n in nombres) + ". No se ha actualizado nada."

    def _volver_a_crear(self, nombre: str) -> None:
        v = self.config.get
        s = self._stack(v, nombre)
        archivo = (self._pedir(v, "GET", f"/api/stacks/{int(s['Id'])}/file") or {}).get("StackFileContent")
        if not archivo:
            raise ErrorFuente(f"Portainer no da el compose de «{nombre}». ¿Es un stack creado desde fuera de Portainer?")
        self._pedir(v, "PUT", f"/api/stacks/{int(s['Id'])}?endpointId={int(s['EndpointId'])}",
                    {"stackFileContent": archivo, "env": s.get("Env") or [], "prune": False, "pullImage": True}, espera=600)

    def actualizar(self) -> str:
        """Empieza a actualizar y contesta enseguida: el contenedor se reinicia a mitad."""
        if not self.configurado:
            raise ErrorFuente("Conecta antes Portainer en Ajustes → Conexiones → Actualizar desde aquí.")
        if self.en_curso:
            return "Ya se está actualizando."
        self.en_curso, self.error, self.ultima = True, "", time.time()

        def trabajo():
            try:
                if self.config.get("portainer_bot"):          # primero el bot: el organizador se reinicia y corta lo que quede
                    try:
                        self._volver_a_crear(self.config.get("portainer_bot"))
                    except ErrorFuente as e:
                        log.warning("El bot de descargas no se ha podido actualizar: %s", e)
                log.info("Actualizando el organizador: se bajará la imagen nueva y se reiniciará.")
                self._volver_a_crear(self.config.get("portainer_stack"))
            except ErrorFuente as e:
                self.error = str(e)
                log.warning("No se ha podido actualizar: %s", e)
            finally:
                self.en_curso = False
        threading.Thread(target=trabajo, daemon=True, name="actualizar").start()
        return "⬆️ Actualizando. En un par de minutos vuelve con la versión nueva; los torrents no se tocan."

    def estado(self) -> dict:
        return {"configurado": self.configurado, "en_curso": self.en_curso, "error": self.error}
