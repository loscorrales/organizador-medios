"""Sin carpetas que parecen vacías en Descargas.

Al mover una serie, en Descargas queda su carpeta con accesos directos, y File Station no los enseña: parece vacía.
Aquí esa carpeta pasa a `.enlaces`, y en su sitio queda un acceso directo a ella. El gestor de torrents la encuentra
por el mismo camino de siempre, así que no hay que volver a cargar ni verificar nada.
"""
from __future__ import annotations

import logging
import os
import shutil
import unicodedata
import uuid

log = logging.getLogger("ocultas")
OCULTA = ".enlaces"


def _igualar(nombre: str) -> str:
    return unicodedata.normalize("NFC", nombre)


def _contenido(carpeta: str) -> tuple[list[str], list[str]]:
    """(accesos directos, todo lo demás), con su ruta dentro de la carpeta. Las miniaturas de DSM no cuentan."""
    enlaces, resto = [], []
    for raiz, dirs, archivos in os.walk(carpeta):
        dirs[:] = [d for d in dirs if d != "@eaDir"]
        for n in [*archivos, *(d for d in dirs if os.path.islink(os.path.join(raiz, d)))]:
            ruta = os.path.join(raiz, n)
            (enlaces if os.path.islink(ruta) else resto).append(os.path.relpath(ruta, carpeta))
    return enlaces, resto


def _quitar(carpeta: str) -> None:
    """Borra una carpeta de accesos directos. Si dentro hay un solo archivo de verdad, no borra nada."""
    if os.path.islink(carpeta) or _contenido(carpeta)[1]:
        raise OSError(0, "tiene archivos")
    shutil.rmtree(carpeta)


def solo_enlaces(carpeta: str) -> bool:
    if os.path.islink(carpeta) or not os.path.isdir(carpeta):
        return False
    enlaces, resto = _contenido(carpeta)
    return bool(enlaces) and not resto and all(os.path.isfile(os.path.join(carpeta, e)) for e in enlaces)


def preparar(base: str, nombre: str) -> None:
    """Deja `base/nombre` lista para poner dentro sus accesos directos, sin que se vea. Solo si ahora no existe."""
    ruta, real = os.path.join(base, nombre), os.path.join(base, OCULTA, nombre)
    if os.path.exists(ruta):
        return
    os.makedirs(real, exist_ok=True)
    if not os.path.lexists(ruta):
        os.symlink(os.path.join(OCULTA, nombre), ruta)


def ocultar(base: str, nombre: str) -> bool:
    """Cambia la carpeta por un acceso directo a su copia oculta. Los vídeos no se tocan."""
    ruta, real = os.path.join(base, nombre), os.path.join(base, OCULTA, nombre)
    if not solo_enlaces(ruta):
        return False
    if os.path.lexists(real):
        _quitar(real)
    os.makedirs(real)
    enlaces, _ = _contenido(ruta)
    for e in enlaces:
        nuevo, texto = os.path.join(real, e), os.readlink(os.path.join(ruta, e))
        os.makedirs(os.path.dirname(nuevo), exist_ok=True)
        if not os.path.isabs(texto):              # era relativo a la carpeta de antes
            texto = os.path.relpath(os.path.realpath(os.path.join(ruta, e)), os.path.realpath(os.path.dirname(nuevo)))
        os.symlink(texto, nuevo)
        if not os.path.samefile(nuevo, os.path.join(ruta, e)):
            _quitar(real)
            return False
    vieja = os.path.join(base, OCULTA, f".vieja-{uuid.uuid4().hex[:8]}")
    os.rename(ruta, vieja)
    try:
        os.symlink(os.path.join(OCULTA, nombre), ruta)
    except OSError:
        os.rename(vieja, ruta)
        _quitar(real)
        raise
    _quitar(vieja)
    return True


class Ocultas:
    def __init__(self, motor):
        self.motor = motor

    @property
    def activo(self) -> bool:
        return bool(self.motor.config.get("ocultar_carpetas"))

    def _carpetas(self) -> list[tuple[str, str, bool]]:
        """(Descargas, nombre de la carpeta, si todos sus torrents están compartiendo)."""
        from .motor import raices_permitidas
        vistas: dict[tuple[str, str], bool] = {}
        for t in self.motor.gestor().torrents():
            base = self.motor.torrents.carpeta_local(t.carpeta, raices_permitidas())
            if base and t.titulo and "/" not in t.titulo and t.titulo not in (".", "..", OCULTA):
                clave = (base, t.titulo)
                vistas[clave] = vistas.get(clave, True) and t.estado == "seeding"
        return [(b, n, bien) for (b, n), bien in vistas.items()]

    def pendientes(self) -> list[tuple[str, str]]:
        return [(b, n) for b, n, bien in self._carpetas() if bien and solo_enlaces(os.path.join(b, n))]

    def avanzar(self, probar: bool = False) -> int:
        """Oculta las que tocan y retira lo que ya no usa ningún torrent. Devuelve cuántas ha ocultado.

        `probar`: solo una, aunque esté apagado."""
        if not (self.activo or probar) or self.motor.compartiendo.en_curso or not self.motor._lock.acquire(blocking=False):
            return 0
        try:
            hechas = 0
            for base, nombre in self.pendientes()[:1 if probar else None]:
                try:
                    hechas += ocultar(base, nombre)
                except OSError as e:
                    log.warning("No se puede ocultar «%s»: %s", nombre, e.strerror)
            self._podar()
            if hechas:
                log.info("Carpetas de accesos directos ocultas: %s", hechas)
            return hechas
        finally:
            self.motor._lock.release()

    def _podar(self) -> None:
        """Al quitar un torrent quedan su acceso directo, que ya no lleva a nada, y su carpeta oculta."""
        carpetas = self._carpetas()
        if not carpetas:                          # una lista vacía puede ser un fallo del gestor
            return
        en_uso = {_igualar(n) for _, n, _ in carpetas}
        for base in {b for b, _, _ in carpetas}:
            oculta = os.path.join(base, OCULTA)
            for nombre in os.listdir(oculta) if os.path.isdir(oculta) else []:
                ruta, real = os.path.join(base, nombre), os.path.join(oculta, nombre)
                if _igualar(nombre) in en_uso or nombre.startswith(".") or os.path.lexists(ruta) and any(_contenido(real)):
                    continue                      # si aún tiene accesos directos, la ofrece «Limpiar Descargas»
                try:
                    if os.path.islink(ruta) and os.path.realpath(ruta) == os.path.realpath(real):
                        os.remove(ruta)
                    _quitar(real)
                except OSError as e:
                    log.info("No se ha retirado %s: %s", nombre, e.strerror)
