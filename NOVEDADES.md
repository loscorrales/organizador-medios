# Novedades

## 2.31.1

- Arreglado: **se perdían avisos de Telegram** cuando salían muchos seguidos o fallaba la conexión. Ahora esperan y se
  reintentan, también tras reiniciar, y si se acumulan llegan varios en un solo mensaje
- **Ayuda al ratio** y **Dejar de compartir** dicen el sitio que ganarías de verdad con cada torrent: los accesos a tu
  biblioteca no ocupan
- Arreglado: «¿Cuánto sitio quieres hacer?» elegía torrents que no liberaban nada

## 2.31.0

- **Ajustes, nuevo**: por categorías, con el estado de cada una a la vista y un buscador
- **Cambiar de gestor de torrents** sin dejar de compartir: de uno en uno, comprobando cada uno, y se puede deshacer
- **Protección contra H&R**: por días y, si quieres, por ratio, también en cada tracker. Avisa si un torrent se para o se
  quita antes de cumplir
- **Ayuda al ratio**, en Torrents: cuáles te conviene mantener y cuáles ya no aportan
- **Audiolibros** (.m4b y carpetas de .mp3, para Audiobookshelf) y **cómics y manga** (.cbz, .cbr, para Komga y Kavita)
- **Doble verificación** y **HTTPS** en el mismo puerto, los dos opcionales
- **Pausar todo**, de una hora a una semana
- **Informe del mes**, en Historial: lo añadido, lo borrado, el espacio y el ratio
- **En el móvil** como una app, con accesos a Torrents, Archivos y Biblioteca
- **Series**: «Buscar todo» mira en tu tracker todas las temporadas incompletas de una vez
- Los libros, audiolibros y cómics se corrigen con sus propios datos, no buscando películas
- Arreglado: los botones de los avisos no respondían en el bot de descargas

## 2.30.0

- **Reetiquetar**, en Archivos → Organizar, al lado de Nombres en bloque: eliges carpetas o archivos, dices qué son
  (o que lo detecte solo: película, serie, anime, música o libro) y se identifican con las fuentes de cada tipo
- Eliges qué cambiar: **nombre y carpeta, solo el nombre o solo la carpeta**, y si se quedan **en su sitio o van a otra
  carpeta**. Ves cómo quedaría cada uno, corriges el que no sea y solo se toca lo que marques
- Lo que había en la carpeta de antes (carátulas, .nfo, subtítulos) va con ellos; los torrents siguen compartiendo y se
  puede deshacer todo junto

## 2.29.1

- **El bot de descargas no avisa de nada salvo lo que elijas**: lo nuevo llega por el bot de novedades aunque lo
  pidieras desde el de descargas, y ese ya no manda nada. Si lo quieres allí, en Ajustes → Avisos → Lo nuevo,
  «Bot descargas»

## 2.29.0

- **Cada aviso por el bot que elijas**: en Ajustes → Avisos, si el bot de descargas está conectado, eliges si cada tipo
  llega por el bot de novedades o por el de descargas. Así en el de novedades puede llegar solo lo nuevo
- **Preguntarme**, además de al momento, por la mañana o nunca: lo nuevo (¿quito la otra versión?), las dudas (¿qué es?),
  los torrents parados (¿lo reanudo?) y la versión nueva (¿actualizo?). Los botones funcionan en los dos bots
- **Actualizar desde aquí**: con Portainer conectado (Ajustes → Conexiones), un botón en Inicio baja la versión nueva
  y reinicia el contenedor; puede actualizar a la vez el bot de descargas. La página se recarga sola al volver
- **Aviso de versión nueva por Telegram**, una vez por versión y con su botón para actualizar

## 2.28.2

- **Lector de libros** tiene su sitio en Ajustes → Conexiones, también en la vista sencilla: correo del lector,
  Kavita, Komga y Calibre-Web. Desde Biblioteca → Libros se abre con «Configurar»
- **Probar el correo**: entra en tu servidor de correo sin mandar nada. Probar Kavita y Komga ya no exige guardar antes

## 2.28.1

- **Portadas de los libros** en Biblioteca → Libros y en «Buscar en todo»: la que trae el propio epub y, si no
  tiene, la de Open Library o Google Books (si dejas que los libros se completen con internet). Se busca una
  vez y se guarda; las de los libros nuevos se buscan al ordenarlos

## 2.28.0

- **Buscar en todo**, en Inicio: películas, series, libros, torrents e historial a la vez
- **Atajos en Inicio**: ordenar ahora, limpiar Descargas y arréglalo todo
- **Libros** en Biblioteca: lo último, lo que te falta de cada serie y **mandarlo al lector** por correo (Kindle, Kobo…)
- Al ordenar libros, **Kavita** y **Komga** los ven al momento, y **Calibre-Web Automated** los importa
- **Ratio por tracker** y lo subido cada semana, en Torrents (Avanzado)
- **Ya pueden irse**: los torrents que han cumplido su tiempo, solo en la web
- **Hacer sitio**: en Dejar de compartir dices cuántos GB y se eligen los más grandes; solo cuando lo pides
- **Sin castellano**: eliminar, ignorar un mes o admitir
- Aspecto: oscuro de 21:00 a 8:00, si quieres

## 2.27.1

- Un solo interruptor **Discos**: enciende sus avisos y su menú. **Registro**, igual

## 2.27.0

- **Libros**: Open Library y Google Books (sin clave) completan autor, año, editorial y tildes; ISBNdb, opcional con tu clave. Si el epub trae ISBN, se busca exacto
- **Formato de los libros** en Nombres: «Autor / Título», «Autor / Serie / 04 - Título», como Calibre o sin carpetas, o el tuyo con `{autor}`, `{n}`, `{serie}`, `{numero}`, `{y}`, `{editorial}` e `{isbn}`
- **Menú Discos**: espacio y cuándo se llena cada uno. Sale con el interruptor Discos
- **Menú Registro** (opcional), y la versión a la vista en el menú y en Ajustes

## 2.26.1

- En «Qué haría», lo que ya existe se puede decidir ahí mismo: **guardar las dos** (Plex las enseña como versiones), **sustituir la de la biblioteca**, **eliminar** o **no volver a mostrar**
- Lo dudoso, además de corregirlo, se puede mover **con su nombre** o **ignorar**
- Eliminar va a la papelera y nunca toca un archivo que esté compartiendo un torrent

## 2.26.0

- **Libros electrónicos**: epub, mobi, azw3 y fb2 (y los pdf con nombre de libro) se ordenan como «Autor/Título.epub», listos para Calibre-Web, Kavita o Komga. Se activa en Ajustes → Extras
- El autor y el título se leen de dentro del epub; si no, del nombre («Apellido, Nombre - Título [id] (r1.2)»). Los `EPL_…` sin extensión se reconocen por dentro
- Como el resto: se mueven dejando acceso directo y el torrent sigue compartiendo

## 2.25.1

- Una película con otro año que su ficha, o cuyo título es solo un número («2016 DOLBY ATMOS DEMO DISC»), ya no se ordena sola: se pregunta

## 2.25.0

- **Más estable**: si Download Station o tu gestor no contestan, la app no se queda esperando en cada consulta; lo vuelve a probar cada minuto y medio y sigue con lo demás
- **Nunca colgada en silencio**: si algo se queda atascado, lo apunta, se recupera sola y, como último recurso, Docker la reinicia
- **Comprobación al arrancar y cada hora**: discos sin montar, carpetas sin permiso o el gestor caído salen en Inicio, dicho claro
- **El registro se guarda en disco**: se puede ver lo que pasó aunque se haya reiniciado. Los avisos repetidos se juntan en una línea
- **Más rápida**: recorre los discos sin volver a mirar las carpetas que no han cambiado, y varias pantallas comparten una sola consulta al gestor
- **Reglas de limpieza a tu gusto** (Biblioteca): sin ver en Plex, antigüedad, tamaño, calidad o si tienes otra mejor. Te lo propone o lo hace cada noche
- **Cross-seed** (opcional, con dos trackers o más): lo que compartes, también en tus otros trackers sin ocupar más
- **«Los borré yo»**: los capítulos que ya no están en ningún sitio dejan de salir como problema
- Las `.iso` repetidas salen en Repetidas

## 2.24.0

- **Eliges qué te avisa**: cada tipo, al momento, por la mañana en un solo mensaje o nunca. Y silencio de noche. Lo que se arregla solo ya no avisa
- **Conexión con tu bot de descargas**, cada uno en su contenedor: te dice si ya lo tienes, si cabe y cuándo se puede ver, y quita la versión vieja con un botón
- **Arréglalo todo**, en Inicio: hace lo seguro y te dice lo que tienes que decidir tú
- **Nombres en bloque**: toda la biblioteca con tu formato, viendo antes cómo queda y con deshacer
- Aprende de tus correcciones: lo que corriges una vez no lo vuelve a preguntar
- Historial sencillo por días: qué entra, qué cambia y qué sale
- El menú Archivos se puede ocultar, como los demás
- Si el tracker borra un torrent, te dice si hay otro igual
- Avisa si la subida lleva horas parada y hay gente pidiendo

## 2.23.0

- El modo lite apaga de verdad lo que no usa, no solo lo esconde
- **¿Lo tengo?**: busca en tu casa y te dice qué versiones hay, en qué disco y si se comparten
- Opcional: velocidad de subida según la hora y mientras alguien ve Plex
- Opcional: quedarse solo con la mejor versión, cada noche y sin cortar torrents
- Opcional: modo familia, una página solo para mirar lo nuevo
- Con trackers: lista de deseos y aviso de temporadas completas
- Torrents: ordena por los que más te suben el ratio y señala cuándo eres la única semilla
- Discos: calcula en cuántos días se llenan. El resumen semanal cuenta lo subido
- Aspecto claro u oscuro a elegir
- Un segundo contenedor opcional avisa si el organizador se cae

## 2.22.0

- Mucho más rápida: Torrents, Archivos y Limpiar Descargas enseñan al momento lo último que saben y se actualizan por detrás
- Sencillo o Avanzado, a elegir en cada pantalla, y todo más compacto. El Registro pasa a Ajustes
- Dos menús: **Archivos** para organizar (nombres, repetidas, versiones, limpieza) y **Biblioteca** para series, sagas, idioma y calidad
- Si un torrent se para al terminar, se ve en un minuto y no en diez
- Rehacer un acceso directo es inmediato si el archivo lo movió la app y no se ha tocado
- Ordena también los `.iso`, en su propia carpeta (Ajustes → Avanzado → Extras)
- No confunde tráilers, entrevistas y muestras con películas
- Avisa si Download Station está puesto para dejar de compartir, o con la subida casi cerrada
- Guarda copia también de los `.torrent` grandes

## 2.21.1

- Al vincular varios torrents a la vez, espera a que acabe la tarea programada en lugar de saltárselos

## 2.21.0

- Adiós a las carpetas que parecen vacías en Descargas: en **Limpiar Descargas**, «Ocultar» las quita de la vista y sus torrents siguen compartiéndose. Las próximas se ocultan solas
- Si borras de Descargas algo que un torrent necesita, la app rehace sus accesos directos, sin que vuelva a verse la carpeta

## 2.20.1

- Si Download Station da por finalizado un torrent que tiene su acceso directo bien, la app lo reanuda. Si vuelve a pararse, lo enlaza otra vez con su `.torrent`
- Dos minutos después de mover algo, a mano o programado, comprueba que sus torrents siguen compartiéndose
- Archivos → Limpiar Descargas: borra las carpetas que se han quedado vacías, también dentro de las series
- Al volver a enlazar se conserva el tiempo que llevaba compartido

## 2.20.0

- Ya no hace falta un Synology: elige tu gestor de torrents entre qBittorrent, Transmission, Deluge, rTorrent/ruTorrent, BiglyBT y Download Station
- Averigua solo cómo se llaman las carpetas dentro del contenedor del gestor

## 2.19.0

- Modo lite: solo ordenar y renombrar, sin nada más en los menús

## 2.18.0

- Cinco interruptores generales en Ajustes: ordenar, torrents, biblioteca, discos y trackers. Lo apagado no trabaja ni sale en los menús
- Los trackers vienen apagados y, al encenderlos, se avisa de leer sus normas
- El modo avanzado de Archivos es ahora el interruptor «Biblioteca»

## 2.17.0

- Varios trackers UNIT3D a la vez, cada uno con su tiempo mínimo de seeding
- Enlaces: busca en tus trackers el torrent de cada enlace roto y lo vuelve a unir con su archivo
- Sin vincular → Sin semillas: torrents que nadie comparte y tú tienes
- Enlaces, más sencillo: una lista y un botón

## 2.16.0

- Versiones: pon tu criterio una vez y deja marcado qué copia se queda en cada película

## 2.15.1

- Buscar torrents es opcional: solo aparece, en Torrents, si configuras un tracker UNIT3D

## 2.15.0

- Busca torrents en tu tracker desde la web y descárgalos con un botón
- Copia de todos tus .torrent, para recuperarlos si Download Station pierde la lista
- Aviso en Inicio cuando hay versión nueva
- Icono propio al añadirlo a la pantalla de inicio del móvil

## 2.14.0

- Archivos: modo básico por defecto y modo avanzado

## 2.13.0

- Antes de mover o quitar se enseña qué pasaría con cada archivo
- Deshacer lo movido o renombrado en Archivos
- Las repetidas pasan por la papelera
- Pausa las descargas que no caben y las reanuda cuando hay sitio
- Opción: cada película al disco con más sitio
- Opción: elegir la película desde Telegram
