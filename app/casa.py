"""Buscar en lo que ya tienes: qué versiones, en qué disco y si se comparten."""
from __future__ import annotations

import os

from .comparar import normalizar

MAXIMO = 60


class Casa:
    def __init__(self, motor):
        self.motor = motor

    def buscar(self, texto: str) -> dict:
        m, palabras = self.motor, normalizar(texto).split()
        if not palabras:
            return {"titulos": [], "mirado": True}
        coincide = lambda titulo: all(p in normalizar(titulo) for p in palabras)  # noqa: E731
        tamanos, discos, titulos = m.peliculas._con_torrent(), m.espacio.ultimo or m.espacio.discos(), {}
        disco = lambda ruta: (m.espacio.de(ruta, discos) or {}).get("nombre", "")  # noqa: E731
        for ruta, a in m.peliculas.archivos.items():
            if not coincide(a["titulo"]) or not os.path.isfile(ruta):
                continue
            t = titulos.setdefault(("p", normalizar(a["titulo"]), a["anio"]), {"tipo": "pelicula", "titulo": a["titulo"], "anio": a["anio"], "copias": []})
            t["copias"].append({"disco": disco(ruta), "ruta": ruta, "tamano": a["tamano"], "media": a["media"],
                                "comparte": None if tamanos is None else a["tamano"] in tamanos})
        for ruta, a in m.series.archivos.items():
            if not coincide(a["titulo"]) or not os.path.isfile(ruta):
                continue
            t = titulos.setdefault(("s", normalizar(a["titulo"])), {"tipo": "serie", "titulo": a["titulo"], "anio": a["anio"], "temporadas": {}})
            x = t["temporadas"].setdefault(str(a["temporada"]), {"episodios": 0, "tamano": 0, "disco": disco(ruta), "comparte": 0})
            x["episodios"] += len(a["episodios"])
            x["tamano"] += a["tamano"]
            x["comparte"] += tamanos is not None and a["tamano"] in tamanos
        orden = sorted(titulos.values(), key=lambda t: (normalizar(t["titulo"]) != " ".join(palabras), len(t["titulo"]), t["titulo"]))
        return {"titulos": orden[:MAXIMO], "mirado": bool(m.peliculas.archivos or m.series.archivos)}
