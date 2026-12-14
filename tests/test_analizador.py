import pytest
from app.analizador import analizar

CASOS = [
    ("Dune.Part.Two.2024.2160p.UHD.BluRay.x265-GROUP.mkv", None, "pelicula", "Dune Part Two", 2024, None, [], "2160p"),
    ("The.Last.of.Us.S02E03.1080p.WEB-DL.DDP5.1.H.264.mkv", None, "serie", "The Last of Us", None, 2, [3], "1080p"),
    ("La Casa de Papel - Temporada 2 [HDTV 720p][Cap.205][AC3 5.1 Castellano].mkv", None, "serie", "La Casa de Papel", None, 2, [5], "720p"),
    ("1917.2019.1080p.BluRay.mkv", None, "pelicula", "1917", 2019, None, [], "1080p"),
    ("1917.mkv", None, "pelicula", "1917", None, None, [], None),
    ("S01E02.mkv", "Breaking Bad Season 1 1080p", "serie", "Breaking Bad", None, 1, [2], "1080p"),
    ("pelicula.mkv", "Oppenheimer (2023) [4K UHD]", "pelicula", "Oppenheimer", 2023, None, [], "2160p"),
    ("Doctor.Who.2005.S01E01.Rose.720p.mkv", None, "serie", "Doctor Who", 2005, 1, [1], "720p"),
    ("[www.example.com] Matrix (1999) [BDRemux 1080p][Castellano AC3 5.1].mkv", None, "pelicula", "Matrix", 1999, None, [], "1080p"),
    ("Friends 3x12 720p.mkv", None, "serie", "Friends", None, 3, [12], "720p"),
    ("Mr.Robot.S01E01E02.mkv", None, "serie", "Mr Robot", None, 1, [1, 2], None),
    ("Blade Runner 2049 (2017) 2160p HDR.mkv", None, "pelicula", "Blade Runner 2049", 2017, None, [], "2160p"),
    ("Episodio 4.mkv", "Chernobyl Temporada 1", "serie", "Chernobyl", None, 1, [4], None),
    ("Shogun.2024.S01E10.MicroHD.1080p.mkv", None, "serie", "Shogun", 2024, 1, [10], "1080p"),
    ("El.Hoyo.2.2024.1080p.NF.WEB-DL.mkv", None, "pelicula", "El Hoyo 2", 2024, None, [], "1080p"),
    ("Avatar El sentido del agua 4K.mkv", None, "pelicula", "Avatar El sentido del agua", None, None, [], "2160p"),
    ("Cap.1012.mkv", "Anatomia de Grey Temporada 10", "serie", "Anatomia de Grey", None, 10, [12], None),
    ("Severance - Temporada 1 Capitulo 3.mkv", None, "serie", "Severance", None, 1, [3], None),
    ("2001.A.Space.Odyssey.1968.REMASTERED.1080p.mkv", None, "pelicula", "2001 A Space Odyssey", 1968, None, [], "1080p"),
]


@pytest.mark.parametrize("nombre,carpeta,tipo,titulo,anio,temp,eps,res", CASOS)
def test_analizar(nombre, carpeta, tipo, titulo, anio, temp, eps, res):
    a = analizar(nombre, carpeta)
    assert (a.tipo, a.titulo, a.anio, a.temporada, a.episodios, a.resolucion) == (tipo, titulo, anio, temp, eps, res)
