import pytest

from app.red import ErrorFuente


@pytest.fixture(autouse=True)
def sin_github(monkeypatch):
    """Las pruebas no salen a internet para ver si hay una versión nueva."""
    def falla(*a, **k):
        raise ErrorFuente("sin red")
    monkeypatch.setattr("app.version.pedir", falla)
