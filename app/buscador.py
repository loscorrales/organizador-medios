"""Busca un título en todo a la vez: biblioteca, Descargas y Download Station."""
from __future__ import annotations

import os

from .analizador import analizar
from .comparar import normalizar

MAXIMO = 60


def buscar(motor, texto: str) -> dict:
    """{grupos: [{titulo, anio, tipo, id, copias, torrents}], mas}."""
    palabras = normalizar(texto).split()
    if not palabras or len("".join(palabras)) < 2:
        return {"grupos": [], "mas": False}
    peliculas, series, vigilante, ds = motor.peliculas, motor.series, motor.torrents, motor.download_station()
    vigilante._en_discos({-1})                            # lo que hay en los discos; se recuerda un rato
    rutas = dict.fromkeys([*list(peliculas.archivos), *list(series.archivos), *(r for lista in list(vigilante._discos[1].values()) for r in lista)])
    grupos: dict[tuple, dict] = {}
    por_inodo: dict[tuple, dict] = {}

    def coincide(*nombres: str) -> bool:
        junto = f" {normalizar(' '.join(nombres))} "
        return all(f" {p}" in junto for p in palabras)

    def grupo(nombre: str, carpeta: str = "", conocida: dict | None = None) -> dict:
        a = analizar(nombre, carpeta)
        serie = a.tipo == "serie"
        titulo, anio = (conocida["titulo"], conocida["anio"]) if conocida else (a.titulo or nombre, None if serie else a.anio)
        clave = (serie, normalizar(titulo), str(anio or ""))
        return grupos.setdefault(clave, {"titulo": titulo, "anio": anio, "tipo": "serie" if serie else "pelicula", "id": None, "copias": [], "torrents": []})

    for ruta in rutas:
        ficha, nombre = peliculas.archivos.get(ruta), os.path.basename(ruta)
        if not coincide(nombre, ficha["titulo"] if ficha else "", os.path.basename(os.path.dirname(ruta))):
            continue
        try:
            st = os.stat(ruta)
        except OSError:
            continue
        if (st.st_dev, st.st_ino) in por_inodo:
            continue
        g = grupo(nombre, os.path.basename(os.path.dirname(ruta)), ficha)
        media = (ficha or {}).get("media") or {"resolucion": analizar(nombre).resolucion}
        g["id"] = g["id"] or (ficha or {}).get("id")
        copia = {"ruta": ruta, "tamano": st.st_size, "media": media, "conocida": bool(ficha), "base": peliculas.base(ruta) if ficha else "", "torrents": []}
        g["copias"].append(copia)
        por_inodo[(st.st_dev, st.st_ino)] = copia
    for t in ds.torrents() if ds.configurado else []:
        dato = {**t.a_dict(), "pendiente": vigilante.pendiente(t)}
        usa = []
        for ruta, _ in vigilante.rutas(t):
            try:
                st = os.stat(ruta)
            except OSError:
                continue
            if (c := por_inodo.get((st.st_dev, st.st_ino))) and c not in usa:
                usa.append(c)
        for c in usa:
            c["torrents"].append(dato)
        if not usa and coincide(t.titulo):
            grupo(t.titulo)["torrents"].append(dato)
    lista = sorted(grupos.values(), key=lambda g: (normalizar(g["titulo"]) != " ".join(palabras), normalizar(g["titulo"]), str(g["anio"])))
    for g in lista:
        g["copias"].sort(key=lambda c: c["ruta"])
        g["cuantas"], g["copias"] = len(g["copias"]), g["copias"][:40]
    return {"grupos": lista[:MAXIMO], "mas": len(lista) > MAXIMO, "carpetas": [c["ruta"] for c in motor.mover.carpetas()], "tracker": motor.tracker().configurado}
