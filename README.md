# Organizador de medios

[![Imagen Docker](https://github.com/loscorrales/organizador-medios/actions/workflows/docker.yml/badge.svg)](https://github.com/loscorrales/organizador-medios/actions/workflows/docker.yml)

Servicio autoalojado que identifica, renombra y clasifica descargas para Plex,
Jellyfin o Emby **sin interrumpir los torrents**. Alternativa a FileBot con
interfaz web en castellano, tareas programadas e integración con tu gestor de torrents:
**qBittorrent, Transmission, Deluge, rTorrent/ruTorrent, BiglyBT y Synology Download Station**.

![Inicio](docs/inicio.png)

## Características

| Área | Qué hace |
|---|---|
| **Identificación** | TMDB por defecto; TheTVDB, AniDB, TVmaze y OMDb opcionales. Puntúa cada coincidencia y solo procesa las que superan un umbral |
| **Nombres** | Plantillas con sintaxis similar a la de FileBot y vista previa |
| **Seeding** | Enlaces duros o simbólicos, con verificación posterior a cada operación |
| **Gestor de torrents** | [Elige el tuyo](#gestor-de-torrents). No procesa torrents incompletos, vigila su estado, reanuda los que fallan y rescata los que han perdido su archivo |
| **Archivos** | [Organizar](#archivos-y-biblioteca): recupera lo que falta, libera espacio, separa las 4K, reparte los discos y corrige películas mal identificadas. Con papelera |
| **Biblioteca** | Episodios y sagas que te faltan, idioma, calidad, archivos dañados y lo que nadie ve |
| **Colección** | Episodios y películas de sagas que faltan, archivos dañados, títulos sin castellano y lo que nadie ve |
| **Tracker** | Busca en un tracker UNIT3D el `.torrent` de lo que ya tienes, o una versión mejor |
| **Resiembra** | [Vuelve a compartir](#volver-a-compartir-con-un-torrent) algo antiguo a partir de su `.torrent`, aunque esté renombrado |
| **Plex** | Inicio de sesión sin copiar tokens y análisis parcial de las carpetas modificadas |
| **Avisos** | Ficha en Telegram con carátula, al ordenar o cuando ya está en Plex. [Eliges cuáles](#avisos) y si llegan al momento o juntos por la mañana |
| **Bot de descargas** | [Se conecta](#bot-de-descargas) con un bot de Telegram en su propio contenedor |
| **Extras** | Anime, música (AcoustID y MusicBrainz), subtítulos (OpenSubtitles), 4K, discos `.iso` y [libros](#libros) en carpeta propia |
| **Sencillo o Avanzado** | Se elige en cada pantalla: lo justo, o todo a la vista |
| **Buscar torrents** | [Desde la web](#buscar-torrents), con la API de tu tracker, y se descargan con un botón |
| **Espacio** | Avisa por Telegram cuando a un disco le queda poco o no cabe lo que se está bajando |
| **Copias** | Guarda cada semana ajustes, tareas e historial, y una copia de cada `.torrent` |
| **Estabilidad** | Si el gestor no contesta no se queda esperando, se recupera sola si algo se atasca y avisa en Inicio si falta un disco o un permiso |
| **Historial** | Cada operación se puede deshacer mientras el archivo siga en su sitio, también lo movido o corregido en Archivos |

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
      - /volume2/Datos:/volume2/Datos

volumes:
  organizador-config:
```

**2.** Abre `http://IP-DEL-NAS:8765` y crea la contraseña.

**3.** En **Ajustes** conecta TMDB y, si los usas, tu gestor de torrents, Plex y
Telegram. Después crea una tarea y comprueba el resultado con «Ver qué haría».

**Fuera de Synology** solo cambian la ruta del disco y el usuario: por ejemplo,
`/mnt/datos:/mnt/datos` y `user: "1000:1000"`.

[`docker-compose.yml`](docker-compose.yml) contiene la versión recomendada, que
además restringe los privilegios del contenedor.

### Volúmenes

El formato es `ruta_en_el_host:ruta_en_el_contenedor`. **Las dos rutas deben
coincidir**; `/volume2/Datos:/volume2/Datos` no es una errata. Un enlace
simbólico guarda una ruta como texto, y el gestor y Plex la resuelven
fuera del contenedor: si no coincide, el enlace queda roto.

Monta el disco o la carpeta compartida completa, no subcarpetas por separado.
Cada montaje cuenta como un sistema de archivos distinto y entre ellos no se
pueden crear enlaces duros.

### En el móvil

Abre la web y elige «Añadir a pantalla de inicio». En iPhone se abre a pantalla completa. En
Android hace falta entrar por HTTPS para eso; por HTTP queda un acceso directo con su icono.

### Usuario

`user` es el `PUID:PGID` propietario de los archivos. Se obtiene ejecutando
`id` en el NAS y debe tener permiso de escritura en Descargas y en la biblioteca.

### Variables de entorno

| Variable | Valor por defecto | Descripción |
|---|---|---|
| `PUERTO` | `8765` | Puerto de escucha |
| `TZ` | `Europe/Madrid` | Zona horaria de las programaciones |
| `RAICES` | Las carpetas montadas | Rutas permitidas, separadas por comas. Solo hace falta para permitir menos |
| `CONFIG_DIR` | `/config` | Ajustes, historial y caché |

### Actualización

```sh
docker compose pull && docker compose up -d
```

En Portainer: *Stack → Editor → Update the stack*, con *Re-pull image*. Los
ajustes y el historial se conservan en el volumen `organizador-config`.

Cuando hay una versión nueva, Inicio lo dice y enseña qué cambia. Se mira en GitHub una vez
al día y se quita en **Ajustes → Avisos**.

#### Elegir versión y volver atrás

| Etiqueta | Qué instala |
|---|---|
| `latest` | La última versión |
| `2.10` | La última de la serie 2.10: solo correcciones |
| `2.10.0` | Esa versión exacta |

Si una actualización falla, cambia `latest` por la versión anterior en la línea
`image:` y actualiza el stack. Las versiones anteriores a la 2.10 no tienen número:
se usan por su código, por ejemplo `sha-eb23721` (2.9.2). Las imágenes con número
se reconstruyen con los parches del sistema base mientras son la versión actual.

Si usas Watchtower, una etiqueta fija evita que cambie de versión por su cuenta.

### Interruptores generales

Arriba en **Ajustes**. El **modo lite** deja la app en lo esencial, al estilo de FileBot: tareas,
vista previa, nombres, correcciones, extras e historial con deshacer. Esconde todo lo demás y
lo recupera tal como estaba al apagarlo.

Lo apagado no trabaja solo y desaparece de los menús; sus ajustes se
conservan.

| Interruptor | De serie | Qué incluye |
|---|---|---|
| **Ordenar descargas** | Sí | Las tareas programadas. Apagado, solo se ejecutan a mano |
| **Torrents** | Sí | Estado en el gestor, avisos, arreglos automáticos y copia de los `.torrent` |
| **Archivos** | Sí | El menú para vincular, limpiar Descargas y la papelera |
| **Biblioteca** | No | Repetidas, versiones, nombres, 4K, series, sagas, idioma, dañados y reglas nocturnas |
| **Discos** | Sí | Avisos de espacio, pausar lo que no cabe, elegir disco y repartir |
| **Trackers** | No | Búsqueda, descarga y resiembra con trackers UNIT3D |

Apagar **Torrents** no quita la protección: con el gestor conectado, nunca se toca un
torrent a medias ni se deja sin archivo a uno que comparte.

El **modo lite** apaga de verdad lo demás: no vigila torrents ni discos, no escucha a
Telegram y no consulta GitHub. Solo ordena, guarda una copia diaria de los ajustes y,
antes de mover algo, pregunta al gestor si un torrent lo usa.

### Copias de seguridad

En **Ajustes → Seguridad → Copias de seguridad**. Se guarda una por semana en `/config/copias`
y se conservan las 8 últimas. También puedes hacer una al momento, descargarla o
restaurar un archivo en otra instalación.

#### Tus .torrent

Guarda una copia de cada `.torrent` del gestor en `/config/torrents`, 25 cada
10 minutos hasta tenerlos todos. Si se pierde la lista, en esa misma pantalla se eligen los
que faltan y se vuelven a añadir: si sus archivos siguen en su carpeta, se usan; si no, se
buscan en los discos. El gestor los verifica enteros, de tres en tres como mucho.

Los que quitas desde la app dejan de guardarse; los que desaparecen por otra causa se
conservan 90 días. Para llevarlos a otro NAS, descárgalos en un `.zip`. **Llevan tu clave
del tracker.**

#### Ajustes e historial

Incluyen ajustes, tareas e historial, no las películas. Al restaurar se guarda
antes lo que hay, y la contraseña de la web no cambia. **Contienen las claves de
tus servicios**: guárdalas en un sitio seguro.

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
  el gestor no podría seguirlo.
- Las copias se escriben como `.parcial`, se verifican y se renombran al final.

En el editor de tareas, **Comprobar con mis carpetas** crea un archivo de prueba,
lo enlaza, lo lee y lo borra, e indica qué tipo de enlace admite cada destino.

> Un enlace duro es el mismo archivo con dos nombres. Si editas el vídeo de la
> biblioteca (etiquetas o pistas), también cambia para el torrent.

Con el gestor conectado, además:

- Se omiten los torrents que se están descargando o verificando.
- En modo «Mover», los archivos que pertenecen a un torrent se enlazan.
- Cada 10 minutos se revisan los torrents, se reparan los enlaces rotos y se
  reanudan los que muestran un error. Si alguno deja de compartir, se avisa.

### Estado real de cada torrent

El gestor puede mostrar «compartiendo» aunque falte el archivo. Por eso se
usa la respuesta del tracker: **Confirmado** significa que el tracker lo acepta.

### Qué se arregla solo

Cada 10 minutos, a los dos minutos de mover algo y, en Download Station, en cuanto un
torrent se para (se mira cada minuto), con aviso por Telegram:

| Situación | Qué hace |
|---|---|
| Has movido la película a otro disco y el enlace se ha roto | La busca, comprueba el contenido con el `.torrent` y rehace el enlace. Si el disco se recorrió hace poco, puede tardar hasta 3 horas |
| Torrent atascado (*torrent duplicate*) | Lo vuelve a cargar, como mucho dos veces. Se desactiva en **Ajustes → Conexiones → Gestor de torrents** |
| Has borrado de Descargas la carpeta o el acceso directo de un torrent que sigue en el gestor | Comprueba el contenido y rehace los accesos directos. Si quieres dejar de compartirlo, quítalo del gestor |
| Torrent «finalizado» en Download Station con su archivo o acceso directo bien | Lo reanuda. Si sigue parado, lo vuelve a enlazar con su `.torrent`, de uno en uno y como mucho dos veces. Se desactiva en el mismo sitio |
| Un torrent deja de compartir o el tracker lo borra | Solo avisa |

### Torrents atascados

El error *torrent duplicate* y algunos «finalizado» no se arreglan reanudando. En
**Torrents → Parados**, **Volver a cargar**:

1. Recupera el `.torrent` que guarda el gestor.
2. Comprueba que los archivos de Descargas son los del torrent.
3. Quita la tarea, sin borrar los archivos, y la añade otra vez.
4. La pausa si empieza a descargar.

No reinicies el gestor para arreglarlo: puede perder el progreso y volver
a descargar.

### Volver a compartir con un .torrent

Para atender una petición de resiembra de algo que bajaste hace tiempo y ya no
está en el gestor. No importa que la película esté renombrada.

<img src="docs/volver-a-compartir.png" alt="Volver a compartir" width="320">

**Requisitos:** el gestor conectado, una tarea con su carpeta de Descargas
y el archivo original, sin recodificar ni editar.

**Pasos:**

1. Descarga el `.torrent` desde su página en el tracker. No lo añadas al gestor.
2. Abre **Torrents → Volver a compartir** y elige ese archivo.
3. Revisa el resultado. Si no lo encuentra o prefieres otro, pulsa **Elegir yo el
   archivo** y búscalo en el NAS; los del tamaño correcto salen marcados. También
   puedes indicar una carpeta. Hasta aquí no se ha cambiado nada.
4. Elige **cómo vincularlo** y pulsa **Compartir**. El gestor verifica los archivos, lo que puede
   tardar varios minutos si son grandes, y empieza a compartir.

**Formas de vincularlo:**

| Forma | Espacio | Cuándo usarla |
|---|---|---|
| **Automático** (recomendado) | ×1 | Enlace duro y, si no es posible, acceso directo |
| **Enlace duro** | ×1 | Mismo disco y carpeta compartida. Puedes borrar la descarga sin perder la película |
| **Acceso directo** (*symlink*) | ×1 | Discos distintos. Si mueves la película, el torrent deja de compartir |
| **Copia** | ×2 | Para que el torrent y la biblioteca sean independientes. Se hace en segundo plano |

**Qué ocurre por dentro:**

1. Se buscan archivos del mismo tamaño en las bibliotecas y en Descargas.
2. Se compara su contenido con las huellas SHA-1 del `.torrent`, en unos 24
   puntos repartidos por cada archivo. Un archivo elegido a mano pasa el mismo
   control. La verificación completa la hace después el gestor.
3. Se vinculan en Descargas con el nombre y las carpetas del torrent. La
   biblioteca no cambia.
4. El torrent se añade al gestor con esa carpeta como destino.

**Protección del ratio.** Algunas versiones del gestor no reconocen los
archivos que ya existen y los descargan otra vez. La aplicación vigila el torrent
cada 2 segundos y, si ocurre, lo pausa y avisa. No reinicies el contenedor
mientras se verifica: la vigilancia no continúa tras un reinicio.

| Mensaje | Significado |
|---|---|
| «Es el mismo archivo» | El contenido coincide y se puede compartir |
| «Es otra versión o se ha modificado» | Coincide el tamaño, pero no el contenido. Ocurre al cambiar etiquetas o pistas |
| «No está en tus carpetas» | Ningún archivo tiene ese tamaño |
| «Falta una parte» | Faltan más de 100 MB, por ejemplo un episodio. No se añade para no descargarlo. Los extras pequeños (`.nfo`, muestras) sí los baja el gestor |
| «Ya está en el gestor» | Usa **Archivos → Sin vincular** o «Reanudar» en la lista |
| «No ha aceptado el .torrent» | Los enlaces ya están creados: añádelo a mano con el destino que se indica y vigila que no empiece a descargar |

El `.torrent` contiene tu clave del tracker: no se guarda ni se registra.

## Archivos y Biblioteca

**Archivos** sirve para organizar: vincular, limpiar, repetidas, versiones y nombres.
**Biblioteca**, para conocer y completar lo que tienes: series, sagas, idioma, calidad,
dañados y lo que nadie ve. Sale al encender Biblioteca en Ajustes.

Enseña lo que tengas encendido en los [interruptores generales](#interruptores-generales).
Limpiar Descargas y la papelera están siempre. Nada se borra sin confirmarlo y lo que se quita
pasa por la [papelera](#papelera).

<img src="docs/archivos.png" alt="Archivos" width="300"> <img src="docs/versiones.png" alt="Versiones" width="300">

### Sin vincular

**Falta el archivo**: torrents que no pueden compartir porque no encuentran el suyo.

- **Buscar en todos los discos** recorre todas las carpetas montadas, también
  Descargas, y compara el tamaño exacto. Si hay una carpeta compartida del NAS que
  el contenedor no ve, lo indica: añádela a `volumes` para buscar en ella.
- **Vincular** pone en Descargas los archivos de todos los elegidos, con acceso
  directo, enlace duro o copia. El contenido se comprueba con las huellas del
  `.torrent`; otra versión se rechaza.
- **Elegir archivo** permite buscarlo a mano. Debe ocupar lo mismo.
- **Quitar del gestor** saca de la lista los que ya no se pueden
  compartir. **No borra ningún archivo completo**, ni de la biblioteca ni de
  Descargas. Solo se pierde lo bajado de los que no terminaron.

Cada torrent indica si tienes el archivo y dónde, y si el torrent sigue en el
tracker:

| Archivo | Torrent | Al quitarlo |
|---|---|---|
| Lo tienes | Borrado del tracker | El archivo se queda donde está |
| No se encuentra | Borrado del tracker | No pierdes nada |
| No se encuentra | Sigue en el tracker | Para tenerlo, hay que volver a bajarlo |
| No terminó de bajar | Borrado del tracker | Se pierde lo bajado |

**Falta el torrent**: películas tuyas que no están en el gestor. Con el
[tracker](#trackers) conectado, busca su `.torrent` por tamaño exacto y lo añade para
compartir sin descargar nada.

«Tienes otra versión» significa que hay un archivo con el mismo título y año (o
episodio), pero no es el del torrent.

| Situación | Qué usar |
|---|---|
| El torrent sigue en el gestor, pero no encuentra su archivo | **Archivos → Sin vincular → Vincular** |
| Lo borraste del gestor y alguien pide resiembra | **Torrents → Volver a compartir**, con el `.torrent` |
| El archivo ya no está en el NAS | **Quitar del gestor**, o descargarlo de nuevo |

### Limpiar Descargas

Muestra lo que ningún torrent del gestor utiliza:

| Grupo | Marcado al entrar |
|---|---|
| Ya están en tu biblioteca (enlace duro o copia idéntica) | Sí |
| Accesos directos que nadie usa | Sí |
| Restos (`.nfo`, `.txt`, imágenes, subtítulos sueltos) | Sí |
| **Única copia**: no está en ningún otro sitio | No |

No se ofrece lo que usa un torrent en cualquier estado, lo añadido dentro del
[tiempo mínimo del tracker](#tiempo-mínimo-del-tracker) (24 horas si lo desactivas)
ni lo que ocupa exactamente lo que le falta a un torrent. Antes de borrar
se repite la comprobación y las copias se comparan enteras. Solo se ven los
torrents de la cuenta de DSM conectada: si otra persona usa la misma carpeta de
Descargas, revisa la lista.

**Carpetas vacías**: las que se quedan en Descargas al mover los capítulos de una
serie, a cualquier nivel. Solo salen las que no tienen nada dentro. File Station no
enseña los accesos directos, así que una carpeta puede parecer vacía y estar
compartiéndose: esa no aparece aquí y no debes borrarla a mano.

**Parecen vacías**: carpetas que solo tienen accesos directos. **Ocultar** las lleva a
una única carpeta, `.enlaces`, y deja en su sitio un acceso directo a cada una, que
File Station no enseña. El gestor las encuentra por el mismo camino, sin volver a
cargar ni verificar nada. Las siguientes se ocultan solas; se desactiva en
**Ajustes → Reglas y torrents → Reglas y papelera**. No borres `.enlaces`.

Arriba aparece el espacio libre de cada disco y lo que falta por bajar.

### Repetidas

Encuentra vídeos idénticos en todos los discos. Eliges cuál se queda y las demás
se comparan **enteras**, de principio a fin, antes de quitarlas. Los enlaces duros
no cuentan como repetidos. La que queda se puede llevar a otra carpeta. Los torrents que
usaban la copia quitada pasan a usar la que queda. Lo quitado va a la papelera. El trabajo
sigue aunque cierres la web.

### Versiones

Películas que tienes más de una vez con distinta calidad. Pulsa **Analizar mis
películas**: la primera vez tarda, porque lee cada archivo; después solo mira los
nuevos. Necesita la clave de TMDB.

Primero sale la mejor según idioma, resolución, HDR y tamaño. Con cada copia puedes
**quitarla**, **dejarla** o **llevarla a otra carpeta**. «Guardar las dos, separadas»
lleva la 4K a tu carpeta 4K y la otra a la normal. Si duran distinto, lo avisa: puede
ser otro montaje.

Solo se juntan archivos con el mismo título y año; si el nombre es distinto, deben
además durar lo mismo.

**Tu criterio** evita ir una a una. Eliges si te quedas con una sola o con la 4K y la mejor
de las demás, qué calidad prefieres, si a igual calidad gana la grande o la pequeña, si el
idioma va antes que la calidad y si se respetan las que usa un torrent. «Marcar con mi
criterio» lo deja todo marcado, sin aplicar nada: lo repasas y pulsas «Aplicar». No marca las
que duran distinto, tienen el nombre dudoso o no se sabe su calidad o su idioma.

Al quitar una versión:

| Cómo la usa el torrent | Qué pasa |
|---|---|
| No la usa ninguno | Va a la papelera |
| Enlace duro | Se quita de la biblioteca; la de Descargas sigue compartiendo |
| Acceso directo, mismo disco | El archivo pasa a Descargas y sigue compartiendo |
| Acceso directo, otro disco | No se toca |

### Antes de aplicar y después

Al mover o quitar, primero se comprueba cada archivo y se enseña qué pasaría con él: si es
un cambio inmediato o una copia entre discos, si lo usa un torrent, si cabe o por qué no se
puede. **Nada se toca hasta que confirmas.** En Repetidas, la comparación se hace al quitar.

Lo movido o renombrado se deshace en **Historial → Cambios en Archivos**; lo quitado se
recupera en la papelera.

### Repartir discos

Propone qué películas pasar de los discos con menos del 10 % libre a los que tienen
sitio. Al mover entre discos se copia, se compara entera, se cambian los enlaces de
Descargas y solo entonces se quita la de antes.

### Papelera

Lo que quitas en Archivos, y lo que en Limpiar es copia única, se puede recuperar
durante 7 días. Se queda en su mismo disco, en una carpeta oculta, y **ocupa espacio
hasta que se vacía**. Los días se cambian en **Ajustes → Reglas y torrents → Reglas y papelera**; con 0 se
borra en el momento.

### 4K y Mejorar calidad

**4K** muestra las que no están en su carpeta (o las que están y no lo son), según la
resolución real del archivo, para moverlas juntas. **Mejorar calidad** reúne las de
720p o menos y las que no tienen audio en tu idioma, y busca una mejor en el tracker.

### Dejar de compartir

Torrents que puedes quitar sin que se note: han cumplido el tiempo mínimo del tracker,
tienen ratio 1 o más y al menos 10 semillas. Se quitan del gestor con sus
accesos directos; la biblioteca no se toca.

Cada uno dice cuánto sitio ganarías de verdad. Un acceso directo o un enlace duro a la
biblioteca no ocupa nada, así que quitarlo no libera espacio.

### Lo que nadie ve

Películas que llevan más de un año en Plex y que, según su historial, nadie ha visto ni
empezado. Salen primero las más grandes. «La quiero» la quita de la lista.

### Series

- **Episodios repetidos**: eliges cuál se queda; el otro va a la papelera.
- **Episodios y temporadas que faltan**, entre los ya emitidos según TMDB. No cuenta los
  especiales ni la numeración absoluta del anime.

Con el tracker conectado, **Buscar** enseña lo que hay de esa temporada para elegir.

### Sagas, castellano y archivos dañados

- **Sagas incompletas**: las películas ya estrenadas que te faltan de cada saga.
- **Sin castellano**: las que no tienen audio en tu idioma, separando las que llevan
  subtítulos.
- **Archivos dañados**: vídeos que no se pueden leer, que duran menos del 70 % de lo que
  deberían o que no coinciden con su `.torrent`. Se comprueban varios puntos de cada
  archivo, no entero: un daño muy pequeño puede no detectarse.

### Nombres

Películas que quizá tienen el nombre de otra. Se comparan la duración real con la de
TMDB y el título actual con el de la descarga. Se admiten los márgenes habituales
(créditos, versiones a 25 fotogramas).

- **Corregir** propone la película correcta o te deja buscarla. Renombra el archivo
  y sus subtítulos, y los accesos directos de Descargas pasan a apuntar al nombre
  nuevo: el torrent no se interrumpe.
- **Está bien** la descarta, por ejemplo si es una versión extendida.
- **No lo sé** la aparta para más tarde.
- **Buscar en el tracker**: si tiene un archivo con esos bytes exactos, dice qué
  película es.

Nada se renombra solo. Cuando corriges un título, la app lo recuerda para los siguientes con
ese nombre; en «Lo que he aprendido de ti» se puede quitar.

### Nombres en bloque

Calcula cómo se llamaría cada película y episodio con tu formato. Eliges por grupos, se
renombran de uno en uno y se pueden deshacer todos juntos. Los torrents no se interrumpen. Lo
que no está identificado con seguridad, o chocaría con otro archivo, no se toca.

### Arréglalo todo

En Inicio. Rehace accesos directos rotos, reanuda torrents parados y quita carpetas sin nada
dentro. No borra ningún vídeo: lo que necesita una decisión te lo deja en una lista.

### Enlaces

Los accesos directos rotos y lo que falta en Descargas. «Reparar» los une otra vez con su
archivo de la biblioteca.

Con un [tracker](#trackers), **Buscar su torrent** encuentra el de cada uno por el nombre del
archivo. Sirve aunque la película haya cambiado de nombre o no se sepa dónde está: el
`.torrent` dice su tamaño y sus huellas, y con eso se localiza en los discos. Si el torrent ya
no está en el gestor, se añade.

### Borrar una descarga antigua

| Modo | Al borrar la descarga |
|---|---|
| Enlace duro, copia o mover | La biblioteca no cambia |
| Mover y dejar acceso directo | La biblioteca no cambia; solo desaparece el enlace |
| Acceso directo en la biblioteca | **Se pierde el archivo**: el real está en Descargas |

La aplicación no borra nada de la biblioteca cuando desaparece una descarga, y
«Deshacer» se niega si en Descargas no queda el archivo completo.

### Tiempo mínimo del tracker

Muchos trackers privados exigen compartir cada torrent un número de días. Indícalo en
**Ajustes → Conexiones → Gestor de torrents** (7 por defecto; 0 lo desactiva). Hasta cumplirlo, la
aplicación no te deja quitar el torrent ni ofrece limpiar lo reciente de Descargas.

El tiempo es el que cuenta el gestor. No afecta a los torrents que el tracker
ya ha borrado.

### Aviso de espacio

Cada 10 minutos se comprueba cada disco. Avisa en Inicio y por Telegram, una vez,
cuando queda menos del 5 % o cuando **lo que falta por bajar no cabe** en el disco de
destino. El porcentaje se cambia en **Ajustes → Avisos**. Solo avisa: no pausa nada.

### Descargas despejada

En **Ajustes → Reglas y torrents → Dónde quedan los enlaces** puedes elegir `Descargas/Compartiendo`. Lo ya
ordenado pasa a esa carpeta y en Descargas solo queda lo que baja. Está desactivado por
defecto.

El gestor no cambia de carpeta un torrent terminado, así que se quita y se añade
otra vez con su mismo `.torrent`, y lo verifica entero. Va de uno en uno, también con
los que ya tenías. Si uno no vuelve a compartir, se para y avisa.

### Trackers

Opcional. Se enciende en **Ajustes → Conexiones → Trackers**. Mientras está apagado, no se consulta
nada y todo lo relacionado desaparece de los menús. Al apagarlo se conservan los trackers y
sus tiempos mínimos, que siguen protegiendo tus torrents.

> **Lee antes las normas de cada tracker.** Incumplirlas puede costarte la cuenta. Mira si
> permiten usar la API y programas como este, cuánto hay que compartir, si puedes volver a
> compartir archivos que ya tenías y si exigen una sola IP.

Añade los que quieras, siempre que usen UNIT3D, con su
dirección y su clave de API. Las búsquedas
preguntan a todos a la vez; si uno no contesta, valen los demás.

- Las consultas salen desde la IP del NAS, una cada dos segundos por tracker. Cada clave solo
  se envía a su tracker. El enlace de descarga, que la lleva, ni se guarda ni se enseña.
- Cada uno puede tener su **tiempo mínimo de seeding**. Se reconoce de cuál es cada torrent
  por el dominio al que anuncia; si no se reconoce, vale el general.
- El mismo archivo no se comparte a la vez en dos trackers: si ya está en el gestor,
  no se añade otra vez.

### Sin semillas

En **Archivos → Sin vincular → Sin semillas**. Busca en tus trackers los torrents sin semillas,
o con una sola, y enseña los que tienes en tus discos para volver a compartirlos. Las
peticiones de resiembra de los usuarios no están en la API de UNIT3D, pero piden justo estos.

### Reglas

En **Ajustes → Reglas y torrents → Reglas y papelera**, de madrugada: analizar las películas nuevas y llevar
las 4K a su carpeta, si está en el mismo disco.

### Velocidad de subida

Opcional y solo con Download Station, en **Ajustes → Reglas y torrents → Velocidad de subida**: un
límite de día, otro de noche y otro mientras alguien ve Plex. La cuenta de DSM tiene que
ser administradora.

### Modo familia

Opcional, en **Ajustes → Reglas y torrents → Modo familia**. Una página con los títulos que han ido llegando, sin
contraseña ni botones. Quien tenga la dirección puede verla: no la publiques en internet.

### Aviso si se cae

Un segundo contenedor, opcional y muy pequeño, avisa por Telegram si el organizador
pasa 5 minutos sin responder. Está comentado en `docker-compose.yml`. Si se apaga el
NAS entero no puede avisar.

### Espacio en disco

- **Pausar lo que no cabe** (activado). Cada 10 minutos, si lo que baja no va a caber en su
  disco, pausa las últimas descargas añadidas y las reanuda cuando hay sitio. Solo toca las
  que pausó la app, y si reanudas una tú, no la vuelve a pausar. Nunca pausa un torrent que
  ya comparte. Se cambia en **Ajustes → Avisos**.
- **Cada película, al disco con más sitio** (desactivado). En las opciones de la tarea. Elige
  entre las carpetas de películas que ya usas, y las 4K, entre las de 4K. Si la película ya
  está en una, va a esa. Con enlaces duros solo valen las del disco de Descargas.

### Libros

Actívalo en **Ajustes → Tipos de archivo → Libros** y elige su carpeta en la tarea. Ordena `.epub`,
`.mobi`, `.azw3`, `.azw` y `.fb2`, y los `.pdf` cuyo nombre sigue la forma «Autor - Título»,
como `Libros/Mikel Santiago/La isla de las últimas voces.epub`.

El autor y el título se leen de los metadatos del propio epub. Si no están, se sacan del
nombre («Santiago, Mikel - Título [id] (r1.2)»). Los archivos `EPL_…` sin extensión se
reconocen por dentro y quedan con `.epub`. Si no se sabe el autor, se pregunta antes de mover.

Lo que el epub no dice (autor, año, editorial, tildes) se completa con Open Library y Google
Books, que no piden clave, y con ISBNdb si pones tu clave en **Ajustes → Nombres y fuentes**. Si el epub
trae ISBN, se busca por él. Nunca cambia un libro por otro: solo acepta un resultado con el
mismo título y autor. Goodreads, The StoryGraph, LibraryThing y WorldCat no dan acceso a
particulares.

El nombre se elige en **Ajustes → Nombres y fuentes → Cómo se llaman**, con `{autor}`, `{n}` (título), `{serie}`,
`{numero}`, `{y}`, `{editorial}` e `{isbn}`.

### Lo que ya existe

En **Ver qué haría**, si un archivo choca con otro de la biblioteca puedes guardar las dos
(la nueva se llama `Película (año) {edition-V. Cine}.mkv` y Plex las enseña como versiones),
sustituir la anterior (va a la papelera; si un torrent la usa, sigue compartiendo), eliminar
la nueva o no volver a verla. Lo dudoso se puede mover con su nombre o ignorar.

### Discos

Con el interruptor **Discos** de Ajustes encendido aparece su menú: el espacio de cada disco,
en cuántos días se llena y accesos a Limpiar Descargas, Papelera y Repartir.

### Audiolibros, cómics y manga

En **Ajustes → Tipos de archivo**; luego elige su carpeta en la tarea.

- **Audiolibros**: los `.m4b` siempre; los `.mp3` y demás solo si lo dice su género o su carpeta («Audiolibro»,
  «Audiobook»…). Ante la duda es música. Quedan como los quiere **Audiobookshelf**: `Autor/Serie/Título/Título - 01.mp3`.
- **Cómics y manga**: `.cbz`, `.cbr`, `.cb7` y `.cbt`. Se lee el `ComicInfo.xml` que llevan dentro o, si no, el nombre
  («Akira v03», «Watchmen 07 (1986)»). Quedan en `Serie/Serie v03.cbz`, para **Komga** y **Kavita**.

Con su dirección y su clave en **Conexiones → Libros, cómics y audiolibros**, se les avisa al ordenar.

### Protección contra H&R

En el gestor de torrents (y, si quieres, distinto en cada tracker) pones los **días mínimos** y, si tu tracker lo
admite, el **ratio** con el que ya queda libre. Hasta cumplirlo no se deja quitar el torrent, y se avisa si se para o
si desaparece del gestor. En Torrents se ve lo que le falta a cada uno.

### Cambiar de gestor de torrents

En **Ajustes → Conexiones → Cambiar de gestor de torrents**, a qBittorrent, Transmission, Deluge, rTorrent o BiglyBT.
De uno en uno: se comprueban los archivos con las huellas del `.torrent`, se pausa en el de antes, se añade en el nuevo y
solo se sigue cuando ya comparte. Si no lo reconoce, vuelve a compartir en el de antes. No se mueve ni se borra ningún
archivo, nunca comparte en los dos a la vez y se puede deshacer entero. El nuevo tiene que tener montadas las mismas
carpetas. Comprueba antes que tu tracker admite ese programa.

### Doble verificación y HTTPS

Los dos son opcionales y están en **Ajustes → Seguridad**.

- **Doble verificación**: un código de tu app (Google Authenticator, Authy…) además de la contraseña, con 8 códigos de
  repuesto. Si pierdes el móvil y los códigos, arranca una vez el contenedor con `SIN_DOS_PASOS=1`.
- **HTTPS**: en el mismo puerto, sin tocar el compose. Con un certificado de la app (el navegador avisa la primera vez) o
  con el tuyo. `SIN_HTTPS=1` lo apaga si algo va mal.

### Pausar todo, informe del mes y en el móvil

**Pausar todo**, en Inicio, detiene lo automático de 1 hora a 1 semana; los torrents siguen compartiendo. El **informe del
mes** está en Historial. En **Ajustes → Esta app → Ponerla en el móvil** se explica cómo instalarla con su icono.

### Reetiquetar a mano

En **Archivos → Organizar → Reetiquetar** eliges carpetas o archivos de tu biblioteca y qué son (o que lo detecte solo:
película, serie, anime, música o libro). Se identifican con las fuentes de cada tipo y se renombran con tu formato de
Nombres: **nombre y carpeta, solo el nombre o solo la carpeta**, en su sitio o en otra carpeta. Antes ves cómo
quedaría cada uno y corriges el que no sea. Los torrents siguen compartiendo y se puede deshacer todo junto.

### Avisos: qué, cómo y por qué bot

En **Ajustes → Avisos** eliges para cada tipo **al momento**, **por la mañana** (todo junto), **preguntarme**
(con botones) o **nunca**. Preguntan: lo nuevo (si ya tenías otra versión, ¿la quito?), las dudas (¿qué es?),
los torrents parados (¿lo reanudo?) y la versión nueva (¿actualizo?). Si tienes conectado el bot de descargas,
también eliges por qué bot llega cada cosa: todo va por el de novedades salvo lo que pongas en el de descargas,
aunque lo pidieras desde él. Para preguntar por el bot de novedades, ese bot tiene que ser solo
del organizador.

### Actualizar desde la web

En **Ajustes → Conexiones → Portainer** pones la dirección de Portainer y un token de acceso
(en Portainer: tu usuario → Access tokens). Cuando haya versión nueva, en Inicio sale **Actualizar ahora**: hace lo
mismo que «Update the stack» con «Re-pull image». Si pones el stack del bot de descargas, se actualiza a la vez.

### Kavita, Komga y Calibre-Web

En **Ajustes → Conexiones → Libros, cómics y audiolibros**. Al ordenar libros se pide a **Kavita** (con una *Auth Key*) y a
**Komga** (con una *API Key*) que revisen su biblioteca. Con **Calibre-Web Automated** se deja una
copia de cada libro en su carpeta de importación. En **Biblioteca → Libros** puedes mandar uno al
lector por correo (Kindle, Kobo, PocketBook…) con tu servidor de correo; en Amazon, añade el
remitente a la lista de autorizados. También dice qué números te faltan de cada serie y enseña la portada de cada libro: la que trae
el epub o, si no tiene, la de Open Library o Google Books.

### Buscar en todo

En Inicio. Un nombre en tu biblioteca, tus libros, tus torrents y el historial a la vez.

### Reglas de limpieza

En **Biblioteca → Reglas de limpieza**. Cada regla junta condiciones: nadie la ha visto en
Plex en tantos días, llegó hace más de tantos días, ocupa más de tantos GB, su calidad o que
tengas otra versión mejor. Coge las películas que cumplen todas. Puede proponértelas o, cada
noche a las 4, llevarlas a la papelera sola. Si un torrent usa el archivo, sigue compartiendo
en Descargas.

### Cross-seed

Opcional, con dos trackers o más, en **Archivos → Cross-seed**. Busca lo que ya compartes en
tus otros trackers. Si está idéntico, byte a byte, lo añade usando los mismos archivos: compartes
en los dos sin ocupar más. Antes de añadirlo comprueba sus huellas. Se puede hacer a mano o cada
noche, y añadir solo o preguntando. Lee las normas de cada tracker antes de activarlo.

### Lista de deseos

Solo con los trackers encendidos, en **Biblioteca**. Apuntas una película y se mira en tu
tracker cada 6 horas: te avisa o, si lo eliges, la baja. También puede avisarte de
temporadas completas cuando tienes 3 o más capítulos sueltos.

### Buscar torrents

Es opcional: la caja de búsqueda aparece en **Torrents** al configurar un
[tracker](#trackers) UNIT3D. Admite:

| Escribes | Qué busca |
|---|---|
| `Dune`, `Dune 2160p`, `The Bear S03E02` | Por título, calidad, temporada y episodio |
| Un enlace de IMDb o TMDB | Las versiones de ese título |
| Un enlace de tu tracker | Esa ficha o esa página de versiones |

Se puede filtrar por calidad, castellano y freeleech, y ordenar por semillas, fecha o
tamaño. Indica lo que ya tienes y lo que ya está en el gestor. Al descargar va a la
carpeta de Descargas con más sitio, siempre que quepa, y al terminar se ordena solo.

### Avisos

En **Ajustes → Avisos**, para cada tipo: al momento, por la mañana (todo en un mensaje) o
nunca. También puedes pedir silencio de noche. Con los botones de Telegram activados se cambia
desde el chat con `/avisos`, y con el bot de descargas conectado, con `/notificaciones`.

Si Telegram no responde o rechaza un aviso por ir muchos seguidos, no se pierde: espera, se
reintenta durante un día y, si se acumulan, llegan varios en un mensaje.

### Bot de descargas

Opcional. Une la app con [bot-descargas](https://github.com/loscorrales/bot-descargas), que
sigue en su contenedor: él recibe tus enlaces y baja; el organizador le contesta si ya lo
tienes, si cabe y cuándo está listo.

1. **Ajustes → Conexiones → Bot de descargas → Conectar**.
2. Escríbele al bot la línea que aparece: `/conectar http://IP-DEL-NAS:8765`.
3. Comprueba que el código es el mismo y pulsa **Permitir**.

La clave la crea el bot y aquí solo se guarda su huella. Con ella no se pueden leer ajustes ni
claves. Solo vale durante los diez minutos en que la puerta está abierta, y se quita con
**Desconectar**. Si el bot se apaga, los avisos salen por el camino de siempre.

### Elegir la película desde Telegram

En **Ajustes → Avisos**, desactivado por defecto. Cuando algo no se identifica bien, llega un
mensaje con las posibles películas como botones; al pulsar una, se ordena. Solo responde al
chat configurado.

Telegram no permite que dos programas escuchen al mismo bot. Crea uno solo para el
organizador; si detecta que otro lo usa, los botones se apagan y te avisa.

### Gestor de torrents

En **Ajustes → Conexiones → Gestor de torrents** se elige uno. La app le pregunta qué está a medias y qué
comparte, y con eso nunca corta un torrent.

| Gestor | Dirección | Copia de los `.torrent` y «Compartiendo» |
|---|---|---|
| **qBittorrent** 4.1 o posterior | `http://IP:8080` | Desde la 4.5 |
| **Transmission** | `http://IP:9091` | No |
| **Deluge** | `http://IP:8112`, la de su web | No |
| **rTorrent** | `/RPC2`, o con ruTorrent, `/plugins/httprpc/action.php` | No |
| **BiglyBT** | `http://IP:9091`, con su complemento Web Remote | No |
| **Synology Download Station** | `http://IP-DEL-NAS:5000` | Sí |

Transmission, Deluge y rTorrent no dejan recuperar el `.torrent` de una tarea, y por eso no
tienen esas dos funciones. Los conectores de la 2.20 se probaron con qBittorrent (4.6 y
5.3), Transmission, Deluge y rTorrent reales; la prueba está en `tests/clientes_reales.py`. BiglyBT usa el mismo protocolo que Transmission, pero
no se ha probado con el programa.

**Carpetas.** Es habitual que el gestor, en su contenedor, llame `/downloads` a lo que aquí es
`/volume2/Descargas`. Se averigua solo comparando sus torrents con lo que hay en el disco. Si no
puede, escríbelo en **Más opciones**: `/downloads = /volume2/Descargas`.

**Enlaces.** Los duros funcionan siempre. Un acceso directo solo sirve si el gestor también ve
la biblioteca; si no, la app no lo crea y avisa. Lo más cómodo es montar en los dos la misma
carpeta, la que contiene Descargas y la biblioteca:

```yaml
services:
  organizador-medios:
    volumes: ["/datos:/datos"]
  qbittorrent:
    volumes: ["/datos:/datos"]
```

#### Conexión con Download Station

Usa la cuenta de DSM con la que añades los torrents: cada usuario ve solo los
suyos. Admite verificación en dos pasos; el código se pide una única vez.

Escribe la dirección normal de DSM, por ejemplo `http://192.168.1.50:5000`. Si el
cortafuegos del NAS impide que el contenedor llegue por ella, se prueba la red
interna de Docker (`http://172.17.0.1:5000`) y se guarda la que responda.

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

La lista completa de variables está en **Ajustes → Nombres y fuentes → Cómo se llaman**. Se admiten las
habituales de FileBot, pero no expresiones Groovy.

## Seguridad

- El proceso no se ejecuta como root y solo accede a los volúmenes montados. Las
  rutas se resuelven antes de operar para impedir que un enlace salga de ellos.
- Contraseña con PBKDF2-SHA256 (600 000 iteraciones), límite de intentos y
  cookie de sesión `HttpOnly` y `SameSite=Strict`. La sesión se conserva al
  actualizar; en disco solo se guarda su huella.
- Las credenciales se guardan en `/config/ajustes.json` con permisos `0600`, sin
  cifrar. La web nunca las muestra.
- Pensado para la red local. Para acceder desde fuera, usa una VPN o un proxy
  inverso con HTTPS.
- La imagen se reconstruye cada semana con los parches del sistema base.

## Estabilidad

- Si el gestor de torrents no contesta, se apunta una vez y se vuelve a probar cada minuto y
  medio, sin tener parado lo demás.
- Si la parte que trabaja sola deja de responder 15 minutos, se apunta en qué estaba y se pone
  otra en su sitio. Si tampoco sirve, el contenedor se cierra y Docker lo arranca limpio (pon
  `restart: unless-stopped`).
- Al arrancar y cada hora se comprueba que los discos están montados, que las carpetas tienen
  permiso y que el gestor contesta. Lo que falle sale en Inicio.
- El registro se guarda en `/config/registro.jsonl` (como mucho unos 4 MB) y sobrevive a los
  reinicios.

## Solución de problemas

| Síntoma | Causa y solución |
|---|---|
| «Sin permisos» | `user` no coincide con el propietario de las carpetas |
| El enlace duro no es posible | Descargas y biblioteca están en carpetas compartidas, discos o montajes distintos |
| Torrent finalizado que no comparte | **Archivos → Sin vincular** y **Torrents → Parados**. Si no falta ningún archivo, revisa el límite de ratio o tiempo en el gestor |
| Al volver a compartir queda en pausa | El gestor estaba descargándolo de nuevo. Si lo reanudas, gastarás ratio |
| El gestor no conecta | Revisa dirección y puerto. Si son correctos, permite en el cortafuegos de DSM la subred de Docker `172.16.0.0/255.240.0.0` |
| No aparece ningún torrent | La cuenta de DSM no es la que los añadió |
| Plex no acepta el token | **Ajustes → Conexiones → Plex → Conectar** |

El registro está en **el menú Registro** y en `docker logs organizador-medios`.

## Desarrollo

```sh
pip install pytest && python -m pytest -q
CONFIG_DIR=./config RAICES=/ruta/de/pruebas python -m app
```

Cada cambio se prueba en GitHub Actions arrancando la imagen y creando enlaces
reales, en el mismo disco y entre discos distintos, antes de publicarla.
