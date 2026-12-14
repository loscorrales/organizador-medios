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
- Títulos en castellano desde **TMDB** y nombres en el formato que Plex
  reconoce: `Película (Año)/Película (Año) - 2160p.mkv`,
  `Serie (Año)/Temporada 01/Serie (Año) - S01E02 - Título.mkv`.
- Entiende los nombres de los trackers españoles (`[Cap.205]`,
  `Temporada 2 Capítulo 5`, `3x12`…). Mueve también los subtítulos.

Sin dependencias: solo Python 3 estándar. La imagen se publica en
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
   Series), qué hacer y cuándo. Pulsa «Ver qué haría» para comprobarlo antes.

### Sobre los enlaces duros

Solo funcionan si el origen y el destino están **en el mismo disco** y dentro
del **mismo montaje** del contenedor. Por eso conviene montar el disco entero
(`/volume5/Disco5`) y no subcarpetas sueltas. Si no es posible, activa «Si el
enlace duro no es posible, copiar».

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
