"""Consulta real a las fuentes que no necesitan clave. No es una prueba de pytest."""
import tempfile

from app import musica
from app.analizador import Analisis
from app.fuentes import AniDB, TVmaze


def comprobar(nombre, funcion):
    try:
        print(f"{nombre}: {funcion()}")
    except Exception as e:  # noqa: BLE001
        print(f"{nombre}: FALLO {type(e).__name__}: {e}")


f = TVmaze()
comprobar("TVmaze", lambda: (c := f.identificar(Analisis("serie", "Breaking Bad", 2008)), f.episodio(c.id, 1, 1)))
m = musica.MusicBrainz()
comprobar("MusicBrainz", lambda: m.por_texto(musica.Cancion("Paco de Lucía", album="Fuente y caudal", titulo="Entre dos aguas")))
a = AniDB(carpeta=tempfile.mkdtemp())
comprobar("AniDB", lambda: (a.probar(), a.identificar(Analisis("serie", "Jujutsu Kaisen", temporada=2))))
comprobar("AcoustID (clave falsa)", lambda: musica.AcoustID("x").probar())
