import pytest

from app.red import ErrorFuente


@pytest.fixture(autouse=True)
def sin_github(monkeypatch):
    """Las pruebas no salen a internet para ver si hay una versión nueva."""
    def falla(*a, **k):
        raise ErrorFuente("sin red")
    monkeypatch.setattr("app.version.pedir", falla)


@pytest.fixture(autouse=True)
def _listas_siempre_frescas(monkeypatch):
    """En las pruebas el gestor falso cambia al instante: «fresco» tiene que ser fresco de verdad."""
    from app.descargas import DownloadStation
    from app.gestores import Gestor
    monkeypatch.setattr(DownloadStation, "FRESCO", 0)
    monkeypatch.setattr(Gestor, "FRESCO", 0)


@pytest.fixture(autouse=True)
def _libros_sin_internet(monkeypatch):
    """Las pruebas no salen a Open Library ni a Google Books."""
    from app import libros
    monkeypatch.setattr(libros.Fuentes, "completar", lambda self, b, isbn="": b)
