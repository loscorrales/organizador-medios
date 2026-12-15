"""Compara títulos y elige la mejor coincidencia, igual para todas las fuentes."""
from __future__ import annotations

import unicodedata
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher

from .analizador import Analisis


@dataclass
class Coincidencia:
    id: int | str
    fuente: str
    tipo: str
    titulo: str
    anio: int | None
    confianza: int
    poster: str | None = None
    titulo_original: str | None = None
    anime: bool = False

    def a_dict(self) -> dict:
        d = asdict(self)
        d["tmdb_id"] = self.id if self.fuente == "tmdb" else None
        return d


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c)).lower()
    texto = texto.replace("&", " y ")
    texto = "".join(c if c.isalnum() else " " for c in texto)
    palabras = [p for p in texto.split() if p not in {"the", "el", "la", "los", "las", "a", "an"}]
    return " ".join(palabras)


def parecido(a: str, b: str) -> float:
    na, nb = normalizar(a), normalizar(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    return SequenceMatcher(None, na, nb).ratio()


def mejor(fuente: str, info: Analisis, resultados: list[dict]) -> Coincidencia | None:
    elegido, mejor_nota = None, -1.0
    for r in resultados:
        titulos = [r["titulo"], r.get("titulo_original") or "", *(r.get("alias") or [])]
        nota = max(parecido(info.titulo, t) for t in titulos)
        if info.anio and r["anio"]:
            diferencia = abs(info.anio - r["anio"])
            nota += 0.15 if diferencia == 0 else 0.05 if diferencia == 1 else -0.25
        nota += min(r.get("popularidad") or 0, 100) / 2000  # desempata a favor de lo conocido
        if nota > mejor_nota:
            elegido, mejor_nota = r, nota
    if not elegido:
        return None
    return Coincidencia(elegido["id"], fuente, info.tipo, elegido["titulo"], elegido["anio"],
                        max(0, min(100, round(mejor_nota * 100))), elegido.get("poster"),
                        elegido.get("titulo_original"), bool(elegido.get("anime")))


def anio_de(fecha) -> int | None:
    try:
        return int(str(fecha or "")[:4])
    except ValueError:
        return None
