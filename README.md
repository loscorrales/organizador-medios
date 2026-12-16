# Organizador de medios

[![Imagen Docker](https://github.com/loscorrales/organizador-medios/actions/workflows/docker.yml/badge.svg)](https://github.com/loscorrales/organizador-medios/actions/workflows/docker.yml)

Servicio autoalojado que identifica, renombra y clasifica descargas para Plex,
Jellyfin o Emby **sin interrumpir los torrents**. Alternativa a FileBot con
interfaz web en castellano, tareas programadas e integración con Synology
Download Station.

![Inicio](docs/inicio.png)

## Características

| Área | Qué hace |
|---|---|
| **Identificación** | TMDB por defecto; TheTVDB, AniDB, TVmaze y OMDb opcionales. Puntúa cada coincidencia y solo procesa las que superan un umbral |
| **Nombres** | Plantillas con sintaxis similar a la de FileBot y vista previa |
| **Seeding** | Enlaces duros o simbólicos, con verificación posterior a cada operación |
| **Download Station** | No procesa torrents incompletos, vigila su estado, reanuda los que fallan y rescata los que han perdido su archivo |
| **Plex** | Inicio de sesión sin copiar tokens y análisis parcial de las carpetas modificadas |
| **Avisos** | Ficha en Telegram con carátula, al ordenar o cuando el título ya está disponible en Plex |
| **Extras** | Anime, música (AcoustID y MusicBrainz), subtítulos (OpenSubtitles) y 4K en carpeta propia |
| **Historial** | Todas las operaciones se pueden deshacer |

Escrito en Python sin dependencias de terceros. Imagen para `amd64` y `arm64`.

## Instalación

Requisitos: Docker con Compose, o Portainer.

**1.** Crea un *stack* con este contenido y cambia `user` y la ruta del disco:

```yaml
services:
  organizador-medios:
    image: ghcr.io/loscorrales/organizador-medios:latest
    container_name: organizador-medios
    restart: unless-stopped
    user: "1026:100"
    ports:
      - "8765:8765"
    volumes:
      - organizador-config:/config
      - /volume5/Disco5:/volume5/Disco5

volumes:
  organizador-config:
```

**2.** Abre `http://IP-DEL-NAS:8765` y crea la contraseña.

**3.** En **Ajustes** conecta TMDB y, si los usas, Download Station, Plex y
Telegram. Después crea una tarea y comprueba el resultado con «Ver qué haría».

[`docker-compose.yml`](docker-compose.yml) contiene la versión recomendada, que
además restringe los privilegios del contenedor.

### Volúmenes

El formato es `ruta_en_el_host:ruta_en_el_contenedor`. **Las dos rutas deben
coincidir**; `/volume5/Disco5:/volume5/Disco5` no es una errata. Un enlace
simbólico guarda una ruta como texto, y Download Station y Plex la resuelven
fuera del contenedor: si no coincide, el enlace queda roto.

Monta el disco o la carpeta compartida completa, no subcarpetas por separado.
Cada montaje cuenta como un sistema de archivos distinto y entre ellos no se
pueden crear enlaces duros.

### Usuario

`user` es el `PUID:PGID` propietario de los archivos. Se obtiene ejecutando
`id` en el NAS y debe tener permiso de escritura en Descargas y en la biblioteca.

### Variables de entorno

| Variable | Valor por defecto | Descripción |
|---|---|---|
| `PUERTO` | `8765` | Puerto de escucha |
| `TZ` | `Europe/Madrid` | Zona horaria de las programaciones |
| `RAICES` | `/volume*` montados | Rutas permitidas, separadas por comas |
| `CONFIG_DIR` | `/config` | Ajustes, historial y caché |

### Actualización

```sh
docker compose pull && docker compose up -d
```

En Portainer: *Stack → Editor → Update the stack*, con *Re-pull image*. Los
ajustes y el historial se conservan en el volumen `organizador-config`.

## Cómo se protege el seeding

Un cliente BitTorrent comparte mientras encuentre cada archivo en su ruta
original y con el mismo contenido.

| Modo | Descargas | Espacio | Requisito |
|---|---|---|---|
| **Enlace duro** (recomendado) | Archivo normal, mismo inodo | ×1 | Mismo sistema de archivos |
| **Enlace simbólico** | Puntero a la biblioteca | ×1 | Rutas coincidentes |
| **Copia** | Archivo original | ×2 | — |
| **Mover** | Nada | ×1 | El torrent deja de compartirse |

Si no se puede crear un enlace duro, la tarea aplica la alternativa elegida:
mover dejando un enlace simbólico, copiar o no hacer nada.

Garantías de cada operación:

- El enlace se crea con un nombre temporal y sustituye al original de forma
  atómica. Si falla, la operación se revierte.
- Al terminar se comprueba que el archivo se puede leer desde su ruta original y
  conserva su tamaño.
- Los subtítulos incluidos en el torrent reciben el mismo tratamiento que el vídeo.
- Al deshacer, el archivo sustituye a su enlace en un solo paso.
- No se crea un enlace simbólico si el disco tiene otra ruta en el host, porque
  Download Station no podría seguirlo.
- Las copias se escriben como `.parcial`, se verifican y se renombran al final.

En el editor de tareas, **Comprobar con mis carpetas** crea un archivo de prueba,
lo enlaza, lo lee y lo borra, e indica qué tipo de enlace admite cada destino.

> Un enlace duro es el mismo archivo con dos nombres. Si editas el vídeo de la
> biblioteca (etiquetas o pistas), también cambia para el torrent.

Con Download Station conectado, además:

- Se omiten los torrents que se están descargando o verificando.
- En modo «Mover», los archivos que pertenecen a un torrent se enlazan.
- Cada 10 minutos se revisan los torrents, se reparan los enlaces rotos y se
  reanudan los que muestran un error. Si alguno deja de compartir, se avisa.

### Rescatar torrents sin archivo

**Torrents → Con problemas** muestra los que han perdido su archivo. El archivo
se localiza en la biblioteca por su **tamaño exacto en bytes**, se enlaza en la
ruta original y se reanuda el torrent, que Download Station verifica antes de
compartir. Si hay varios candidatos, decides tú. No se borra ni se mueve nada.

### Volver a compartir con un .torrent

Para atender una petición de resiembra de algo que ya no está en Download
Station. En **Torrents → Volver a compartir**, elige el `.torrent` del tracker:

1. Busca los archivos por tamaño en la biblioteca y en Descargas, aunque estén
   renombrados.
2. Compara su contenido con las huellas SHA-1 del `.torrent`, en 24 puntos
   repartidos por cada archivo. Otra versión o un archivo modificado se descartan.
3. Los enlaza en Descargas con su nombre original y añade el torrent.
4. Vigila la verificación. Si Download Station empieza a descargarlos de nuevo,
   pausa el torrent y avisa.

El `.torrent` contiene tu clave del tracker: no se guarda ni se registra.

### Borrar una descarga antigua

| Modo | Al borrar la descarga |
|---|---|
| Enlace duro, copia o mover | La biblioteca no cambia |
| Mover y dejar acceso directo | La biblioteca no cambia; solo desaparece el enlace |
| Acceso directo en la biblioteca | **Se pierde el archivo**: el real está en Descargas |

La aplicación no borra nada de la biblioteca cuando desaparece una descarga, y
«Deshacer» se niega si en Descargas no queda el archivo completo.

### Conexión con Download Station

Usa la cuenta de DSM con la que añades los torrents: cada usuario ve solo los
suyos. Admite verificación en dos pasos; el código se pide una única vez.

## Formatos de nombre

| Plantilla | Resultado |
|---|---|
| `{ny}/{ny}{' - '+vf}` | `Dune (2021)/Dune (2021) - 2160p.mkv` |
| `{n}/Season {s}/{n} - {sxe}{' - '+t}` | `Dark/Season 1/Dark - 1x02 - Mentiras.mkv` |
| `{n}/{n} - {absoluto.pad(3) ?: s00e00}` | `One Piece/One Piece - 1085.mkv` |
| `{n}/{album}{' ('+y+')'}/{pi.pad(2)+' - '}{t}` | `Triana/El patio (1975)/01 - Abre la puerta.flac` |

- `/` separa carpetas. La extensión se añade automáticamente.
- Si falta una variable, se omite el bloque `{…}` completo.
- `a ?: b` devuelve `b` cuando `a` no tiene valor.
- Funciones: `pad`, `upper`, `lower`, `upperInitial`, `space`, `replace`, `ascii`,
  `truncate`, `take`, `acronym` y `sortName`.

La lista completa de variables está en **Ajustes → Nombres**. Se admiten las
habituales de FileBot, pero no expresiones Groovy.

## Seguridad

- El proceso no se ejecuta como root y solo accede a los volúmenes montados. Las
  rutas se resuelven antes de operar para impedir que un enlace salga de ellos.
- Contraseña con PBKDF2-SHA256 (600 000 iteraciones), límite de intentos y
  cookie de sesión `HttpOnly` y `SameSite=Strict`.
- Las credenciales se guardan en `/config/ajustes.json` con permisos `0600`, sin
  cifrar. La web nunca las muestra.
- Pensado para la red local. Para acceder desde fuera, usa una VPN o un proxy
  inverso con HTTPS.
- La imagen se reconstruye cada semana con los parches del sistema base.

## Solución de problemas

| Síntoma | Causa y solución |
|---|---|
| «Sin permisos» | `user` no coincide con el propietario de las carpetas |
| El enlace duro no es posible | Descargas y biblioteca están en carpetas compartidas, discos o montajes distintos |
| Torrent finalizado que no comparte | **Torrents → Con problemas**. Si no falta ningún archivo, revisa el límite de ratio o tiempo en Download Station |
| No aparece ningún torrent | La cuenta de DSM no es la que los añadió |
| Plex no acepta el token | **Ajustes → Plex → Conectar** |

El registro está en **Ajustes → Registro** y en `docker logs organizador-medios`.

## Desarrollo

```sh
pip install pytest && python -m pytest -q
CONFIG_DIR=./config RAICES=/ruta/de/pruebas python -m app
```

Cada cambio se prueba en GitHub Actions arrancando la imagen y creando enlaces
reales, en el mismo disco y entre discos distintos, antes de publicarla.
