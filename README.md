# Organizador de medios

Ordena tus descargas para Plex, como FileBot, pero en castellano, con una web
sencilla y con las programaciones dentro del propio contenedor.

- **Vista previa antes de tocar nada**: ves el nombre original y cómo quedará,
  con el póster y lo seguro que está de haber acertado. Puedes corregir a mano.
- **Elige qué hacer con cada tarea**: mover, mover y dejar acceso directo
  (como FileBot), enlace duro (no ocupa el doble y el torrent sigue
  compartiendo), copiar o acceso directo en la biblioteca.
- **Programaciones**: solo cuando lo pidas, vigilando la carpeta cada X
  minutos u horas, o a una hora fija (con días de la semana).
- **Seguro por defecto**: contraseña en la web, solo toca las carpetas que
  montes, no mueve lo dudoso por su cuenta y espera a que las descargas
  terminen.
- **Historial con «Deshacer»** para cualquier movimiento.
- **Avisos por Telegram** y **actualización automática de Plex**.
- **Tú eliges los nombres** con formatos como los de FileBot, plantillas listas
  para Plex y Jellyfin y ejemplos al momento.
- **Varias fuentes, todas opcionales** salvo la que elijas: TMDB, TheTVDB,
  AniDB, TVmaze, OMDb, AcoustID y MusicBrainz.
- **Anime y música**, cada uno a su carpeta, y **subtítulos** de OpenSubtitles.
- **MediaInfo**: resolución, códecs, HDR e idiomas reales del archivo.
- Entiende los nombres de los trackers españoles (`[Cap.205]`,
  `Temporada 2 Capítulo 5`, `3x12`…). Mueve también los subtítulos.

Solo Python 3 estándar, más MediaInfo y `fpcalc` incluidos en la imagen. La imagen se publica en
`ghcr.io/loscorrales/organizador-medios`.

## Instalación (Portainer)

1. Crea un stack con el contenido de [`docker-compose.yml`](docker-compose.yml)
   y ajusta los discos que montas. **Monta cada disco con la misma ruta dentro
   y fuera** (`/volume5/Disco5:/volume5/Disco5`).
2. Abre `http://IP-del-NAS:8765`, elige una contraseña y entra.
3. En **Ajustes** pon tu clave de TMDB (gratis en
   [themoviedb.org](https://www.themoviedb.org/settings/api)) y, si quieres,
   Telegram y Plex. Cada uno tiene un botón «Probar».
4. Crea una **tarea**: origen (Descargas), destinos (Películas, Películas 4K,
   Series, Anime, Música), qué hacer y cuándo. Pulsa «Ver qué haría» para comprobarlo antes.

## Fuentes

| Fuente | Para | ¿Clave? | Notas |
|---|---|---|---|
| TMDB | Películas, series, anime | Gratis | Predeterminada. Títulos en castellano |
| TheTVDB | Series, anime, películas | Sí, a veces con PIN | Orden de emisión, DVD o absoluto |
| AniDB | Anime | No; cliente propio para los títulos de episodio | Numeración absoluta. Se guarda en disco para no abusar |
| TVmaze | Series | No | Títulos en inglés |
| OMDb | Películas, series | Gratis | Datos de IMDb, en inglés |
| AcoustID + MusicBrainz | Música | AcoustID, gratis | Reconoce la canción por el sonido. Sin clave, busca por artista y título |
| OpenSubtitles | Subtítulos | Gratis | Por el hash del vídeo, para que vayan sincronizados |

Se eligen en **Ajustes**, por separado para películas, series, anime y música.
«Probar en las demás fuentes» usa el resto como respaldo.

## Formatos de nombre

En **Nombres** hay plantillas y un campo libre para cada tipo:

```
{ny}/{ny}{' - '+vf}                                   Dune (2021)/Dune (2021) - 2160p.mkv
{n}/Season {s}/{n} - {sxe}{' - '+t}                   Friends/Season 3/Friends - 3x12 - ….mkv
{n}/{n} - {absoluto.pad(3) ?: s00e00}{' - '+t}        One Piece/One Piece - 1085 - ….mkv
{n}/{album}{' ('+y+')'}/{pi.pad(2)+' - '}{t}          Triana/El patio (1975)/01 - ….flac
```

- `/` separa carpetas y la extensión se añade sola.
- Si falta un dato, desaparecen sus llaves enteras: `{' - '+vf}` no deja un
  guion suelto.
- `a ?: b` usa `b` cuando no hay `a`.
- Funciones: `pad`, `upper`, `lower`, `upperInitial`, `space`, `replace`,
  `ascii`, `truncate`, `take`, `acronym`, `sortName`.
- Valen los nombres habituales de FileBot (`{n}`, `{y}`, `{t}`, `{s00e00}`,
  `{vf}`, `{vc}`, `{ac}`…), pero no su código Groovy.

Al actualizar desde la versión 1 los nombres siguen saliendo igual.

### Sobre los enlaces duros

Solo funcionan si el origen y el destino están **en el mismo disco** y dentro
del **mismo montaje** del contenedor. Por eso conviene montar el disco entero
(`/volume5/Disco5`) y no subcarpetas sueltas. Si no es posible, activa «Si el
enlace duro no es posible» puedes copiar, o mover dejando un acceso directo.

### Seguir compartiendo en Download Station

- **Enlace duro** es lo más fiable: el cliente ve un archivo normal.
- **Mover y dejar acceso directo** nunca deja Descargas sin el archivo: si no
  puede crear el acceso directo, no mueve nada.
- **Historial → Revisar torrents** encuentra accesos directos rotos o perdidos
  (también los de FileBot), los repara y los cambia por enlaces duros cuando
  se puede. Después, pulsa «Reanudar» en Download Station.

## Variables

| Variable | Por defecto | Para qué |
|---|---|---|
| `PUERTO` | `8765` | Puerto de la web |
| `CONFIG_DIR` | `/config` | Ajustes (`ajustes.json`) e historial (`historial.db`) |
| `RAICES` | los `/volume*` montados | Carpetas que se pueden tocar, separadas por comas |
| `TZ` | `Europe/Madrid` | Zona horaria de las programaciones |

## Desarrollo

```bash
python -m pytest -q          # pruebas
CONFIG_DIR=./config RAICES=/ruta/de/pruebas python -m app
```
