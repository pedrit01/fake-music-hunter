# web-ui Specification

## Purpose

Interfaz web de una sola página, en español, desde la que lanzar análisis sobre la biblioteca o sobre archivos subidos, seguir su progreso y explorar, filtrar y descargar los resultados sin usar la línea de comandos.

## Requirements

### Requirement: Servida por la propia aplicación
La interfaz web SHALL servirse desde el mismo servicio y puerto que la API, sin requerir un servidor adicional.

#### Scenario: Acceso a la raíz
- **WHEN** un usuario abre `http://<host>:<puerto>/` en el navegador
- **THEN** se carga la interfaz web, y las rutas internas de la SPA siguen funcionando al recargar la página

### Requirement: Lanzar análisis de la biblioteca
La interfaz SHALL mostrar las carpetas de la biblioteca y permitir navegar por cualquiera de ellas, elegir una subcarpeta y lanzar su análisis con las opciones de recursividad y formatos.

#### Scenario: Escaneo desde el navegador de carpetas
- **WHEN** el usuario abre una carpeta de la biblioteca, navega a una subcarpeta, marca "recursivo" y "FLAC" y pulsa analizar
- **THEN** se crea el trabajo y la interfaz muestra su vista de progreso

#### Scenario: Sin biblioteca montada
- **WHEN** el servicio no tiene carpetas en la biblioteca ni zonas del host montadas
- **THEN** la sección de biblioteca muestra un aviso que explica cómo montar los discos en el contenedor, y la subida de archivos sigue disponible

### Requirement: Subir archivos para analizar
La interfaz SHALL permitir seleccionar o arrastrar uno o varios archivos de audio, o una carpeta entera, mostrar el progreso de la subida y crear el trabajo cuando esta termine. Al elegir o arrastrar una carpeta, la interfaz SHALL incluir los archivos de audio de todas sus subcarpetas e ignorar los que no son audio y los ocultos, indicando cuántos se han ignorado.

#### Scenario: Arrastrar y soltar
- **WHEN** el usuario arrastra dos archivos MP3 a la zona de subida
- **THEN** ve el progreso de la subida y, al finalizar, la vista de progreso del análisis

#### Scenario: Archivo rechazado
- **WHEN** el usuario intenta subir un formato no soportado o un archivo demasiado grande
- **THEN** la interfaz muestra un mensaje de error claro y no lanza el trabajo con ese archivo

#### Scenario: Elegir una carpeta
- **WHEN** el usuario pulsa "Elegir carpeta" y elige una carpeta con dos discos en subcarpetas, una portada `.jpg` y un `.cue`
- **THEN** la lista contiene solo los archivos de audio de ambos discos, con su ruta relativa, e indica que se han ignorado 2 archivos

#### Scenario: Demasiados archivos
- **WHEN** la selección supera los 1000 archivos de audio
- **THEN** la interfaz no permite lanzar la subida y sugiere usar una carpeta más pequeña o la pestaña "Biblioteca"

### Requirement: Progreso en vivo
Mientras un trabajo se ejecuta, la interfaz SHALL mostrar el progreso (procesados/total), el recuento parcial por clasificación y los resultados a medida que llegan, sin que el usuario tenga que recargar.

#### Scenario: Actualización automática
- **WHEN** el trabajo avanza de 5 a 6 archivos procesados
- **THEN** el contador y la tabla se actualizan solos en pocos segundos

#### Scenario: Cancelar desde la interfaz
- **WHEN** el usuario pulsa "Cancelar" en un trabajo en curso
- **THEN** el trabajo se muestra como cancelado y conserva los resultados parciales

### Requirement: Exploración de resultados
La interfaz SHALL mostrar los resultados en una tabla ordenable y filtrable por clasificación, formato y nombre. Cada clasificación SHALL distinguirse por color y por una etiqueta de texto, no solo por color.

#### Scenario: Filtrar fakes
- **WHEN** el usuario selecciona el filtro "Fake"
- **THEN** la tabla solo muestra archivos clasificados como fake y el recuento coincide con el del resumen

#### Scenario: Detalle de un archivo
- **WHEN** el usuario abre el detalle de un resultado
- **THEN** ve la razón y todas las métricas: bitrate, frecuencia de corte, presencia espectral, energía en altas frecuencias, contenido >20 kHz y rango dinámico

### Requirement: Resumen y descarga
La interfaz SHALL mostrar un resumen con totales y porcentajes por clasificación y ofrecer la descarga del reporte en CSV y JSON.

#### Scenario: Descargar reporte
- **WHEN** el usuario pulsa "Descargar CSV" en un trabajo terminado
- **THEN** el navegador descarga el reporte CSV de ese trabajo

### Requirement: Historial de trabajos
La interfaz SHALL listar los trabajos recientes con su estado, origen (carpeta o subida), fecha y resumen, y permitir abrir cualquiera de ellos.

#### Scenario: Volver a un trabajo anterior
- **WHEN** el usuario abre un trabajo terminado desde el historial
- **THEN** ve su resumen y sus resultados

### Requirement: Usabilidad básica
La interfaz MUST usarse con normalidad en escritorio y en móvil (desde 360 px de ancho), estar en español y mostrar mensajes comprensibles cuando la API no responde o devuelve un error.

#### Scenario: API caída
- **WHEN** la API deja de responder mientras el usuario ve un trabajo
- **THEN** la interfaz muestra un aviso de conexión y reintenta sin perder los datos ya mostrados

### Requirement: Problemas primero
La tabla de resultados SHALL ordenarse por defecto por gravedad (Fake, Sospechoso, Error, Legítimo) y, dentro de cada clasificación, por nombre de archivo. Este orden SHALL aplicarse al conjunto completo de resultados del trabajo, no solo a la página visible.

#### Scenario: Fakes al principio en un trabajo grande
- **WHEN** el usuario abre un trabajo terminado con más resultados de los que caben en una página y algunos fakes llegaron al final del análisis
- **THEN** la primera página empieza por los resultados Fake, seguidos de los Sospechoso

### Requirement: Filtro de problemas
La interfaz SHALL ofrecer un control "Solo problemas" que muestre a la vez los resultados Fake, Sospechoso y Error. El recuento mostrado SHALL coincidir con la suma de esas clasificaciones en el resumen.

#### Scenario: Activar solo problemas
- **WHEN** el usuario activa "Solo problemas" en un trabajo con 3 Fake, 2 Sospechoso y 0 Error
- **THEN** la tabla muestra exactamente esos 5 resultados y el contador indica 5 archivos

#### Scenario: Combinar con otros filtros
- **WHEN** el usuario tiene activado "Solo problemas" y filtra además por formato MP3
- **THEN** la tabla solo muestra los problemas en formato MP3

### Requirement: Ordenación sobre todos los resultados
Al ordenar la tabla por una columna, la interfaz SHALL aplicar el orden al conjunto completo de resultados filtrados, de modo que la paginación respete ese orden. Los valores ausentes SHALL quedar al final en ambos sentidos.

#### Scenario: Ordenar por frecuencia de corte
- **WHEN** el usuario ordena por "Corte" de forma ascendente en un trabajo con varias páginas
- **THEN** la primera página contiene los cortes más bajos de todo el trabajo y la siguiente continúa a partir de ellos

### Requirement: Resultados operables con teclado
Cada resultado de la tabla SHALL poder desplegar y plegar su detalle con el teclado, y SHALL indicar a las tecnologías de apoyo si su detalle está abierto.

#### Scenario: Abrir el detalle con el teclado
- **WHEN** el usuario llega con Tab al nombre de un archivo y pulsa Enter o Espacio
- **THEN** se despliega el detalle de ese resultado con el foco visible, y una segunda pulsación lo pliega

### Requirement: Progreso en el título de la pestaña
El título del documento SHALL reflejar la página actual. En la vista de un trabajo en curso SHALL incluir el porcentaje de progreso, y al terminar SHALL indicar su estado final.

#### Scenario: Seguir un análisis desde otra pestaña
- **WHEN** un trabajo va por el 45 % y el usuario está en otra pestaña del navegador
- **THEN** el título de la pestaña de Fake Music Hunter muestra "45 %"

#### Scenario: Análisis terminado
- **WHEN** el trabajo termina
- **THEN** el título de la pestaña indica que está completado, cancelado o fallido

### Requirement: Resultados compactos en móvil
En pantallas de menos de 640 px, cada resultado SHALL mostrarse en una sola fila compacta con nombre, clasificación y un dato clave. El motivo de la clasificación SHALL quedar disponible en el detalle desplegable.

#### Scenario: Lista de resultados a 360 px
- **WHEN** el usuario ve un trabajo de 50 resultados en una pantalla de 360 px
- **THEN** cada resultado ocupa una fila sin el motivo debajo, sin scroll horizontal, y al abrir su detalle ve el motivo y todas las métricas

### Requirement: Zonas de toque suficientes
Todos los controles interactivos SHALL tener una zona de toque de al menos 24 × 24 px, incluidos checkboxes, enlaces de las migas de pan y el botón para quitar un archivo de la subida.

#### Scenario: Marcar un formato en móvil
- **WHEN** el usuario toca la etiqueta "FLAC" en una pantalla táctil
- **THEN** el checkbox cambia de estado, porque la zona de toque incluye la etiqueta y mide al menos 24 × 24 px

### Requirement: Controles agrupados y etiquetados
Los checkboxes de formatos SHALL presentarse como un grupo con una leyenda visible ("Formatos"). Cada barra de progreso SHALL tener una etiqueta accesible que describa qué progreso representa.

#### Scenario: Lector de pantalla en los formatos
- **WHEN** un lector de pantalla llega al checkbox "WAV"
- **THEN** anuncia que pertenece al grupo "Formatos"

### Requirement: Movimiento reducido
Cuando el sistema del usuario pida reducir el movimiento, la interfaz SHALL mostrar los cambios de estado sin animaciones ni transiciones.

#### Scenario: Preferencia de movimiento reducido
- **WHEN** el sistema operativo tiene activada la opción de reducir movimiento
- **THEN** la barra de progreso avanza sin animación

### Requirement: Iconos consistentes
Los iconos de la interfaz SHALL verse igual en todos los sistemas operativos y navegadores, sin depender de emojis. Los iconos decorativos SHALL ocultarse a las tecnologías de apoyo.

#### Scenario: Navegador de carpetas
- **WHEN** el usuario ve la lista de subcarpetas en Windows, macOS o Linux
- **THEN** cada carpeta muestra el mismo icono, y el lector de pantalla solo anuncia su nombre

### Requirement: Lectura de cifras y resumen
Las columnas numéricas de las tablas SHALL alinearse a la derecha con cifras de ancho fijo. Las tarjetas del resumen con recuento 0 SHALL mostrarse atenuadas, pero seguir siendo legibles y operables.

#### Scenario: Comparar bitrates
- **WHEN** el usuario recorre la columna "Bitrate"
- **THEN** las unidades, decenas y centenas de cada fila quedan alineadas verticalmente

#### Scenario: Clasificación sin resultados
- **WHEN** un trabajo no tiene ningún resultado con clasificación Error
- **THEN** la tarjeta "Error 0" aparece atenuada respecto a las que tienen resultados

### Requirement: Contraste y esquema de color
La interfaz SHALL seguir el esquema claro u oscuro del sistema también en los controles nativos, y el texto SHALL mantener un contraste mínimo de 4,5:1 en ambos esquemas.

#### Scenario: Botón principal en modo oscuro
- **WHEN** el sistema está en modo oscuro
- **THEN** el texto del botón principal contrasta al menos 4,5:1 con su fondo

### Requirement: Progreso accesible
Las barras de progreso SHALL ser elementos `<progress>` con nombre accesible. Mientras no se conozca el total, la barra SHALL mostrarse indeterminada. El fin de un análisis SHALL anunciarse una sola vez a los lectores de pantalla, sin anunciar cada archivo procesado.

#### Scenario: Trabajo preparando la lista
- **WHEN** un trabajo está en cola preparando la lista de archivos
- **THEN** la barra de progreso se muestra indeterminada

#### Scenario: Fin del análisis
- **WHEN** un trabajo pasa a completado
- **THEN** un lector de pantalla oye "Análisis completado" con el número de archivos

### Requirement: Pestañas operables con teclado
Las pestañas de origen de los archivos SHALL exponer los roles `tablist`, `tab` y `tabpanel`, cambiar con las flechas del teclado y conservar el estado de cada panel al cambiar de pestaña.

#### Scenario: Cambiar de pestaña con flechas
- **WHEN** el foco está en la pestaña "Biblioteca" y el usuario pulsa la flecha derecha
- **THEN** se selecciona "Subir archivos o carpetas" y se muestra su panel

#### Scenario: La selección se conserva
- **WHEN** el usuario elige una carpeta, cambia a "Biblioteca" y vuelve
- **THEN** la lista de archivos elegidos sigue ahí

### Requirement: Añadir carpetas desde un explorador
La interfaz SHALL ofrecer un botón "Añadir carpeta" que abre, en un diálogo modal, un explorador de las zonas del host con las rutas del Mac. Desde él se puede añadir a la biblioteca la carpeta que se está viendo.

#### Scenario: Añadir desde el explorador
- **WHEN** el usuario pulsa "Añadir carpeta", navega hasta `/Volumes/TRAKTOR_NVME/Musica` y pulsa "Añadir esta carpeta"
- **THEN** el diálogo se cierra, la carpeta aparece en "Tus carpetas" y queda abierta para analizarla

#### Scenario: Cerrar sin añadir
- **WHEN** el usuario abre el explorador y pulsa Escape o "Cancelar"
- **THEN** el diálogo se cierra sin añadir nada y el foco vuelve al botón "Añadir carpeta"

### Requirement: Saltar a una ruta pegada
El explorador del host SHALL tener un campo donde pegar una ruta del Mac (por ejemplo, copiada con ⌥⌘C en el Finder) para ir directamente a esa carpeta. Si la ruta no está dentro de las zonas montadas o no existe, SHALL mostrar un mensaje claro junto al campo.

#### Scenario: Pegar una ruta válida
- **WHEN** el usuario pega `/Volumes/TRAKTOR_NVME/Musica/Techno` y pulsa "Ir"
- **THEN** el explorador muestra esa carpeta

#### Scenario: Ruta no montada
- **WHEN** el usuario pega una ruta fuera de las zonas montadas
- **THEN** ve un mensaje que indica que esa ruta no es accesible desde el contenedor y cómo montarla

### Requirement: Quitar carpetas desde la interfaz
Cada carpeta de "Tus carpetas" que no sea fija SHALL tener una acción para quitarla de la biblioteca. La interfaz SHALL dejar claro que quitarla no borra archivos.

#### Scenario: Quitar una carpeta
- **WHEN** el usuario pulsa "Quitar" en una carpeta
- **THEN** la carpeta desaparece de la lista y se muestra un aviso de que sus archivos no se han tocado

### Requirement: Carpetas no disponibles
La interfaz SHALL mostrar las carpetas cuyo disco no está conectado con el estado "No disponible", sin opción de explorarlas ni analizarlas, pero sí de quitarlas.

#### Scenario: Disco desconectado
- **WHEN** el disco de una carpeta de la biblioteca está desconectado
- **THEN** la carpeta aparece como "No disponible", con los botones de explorar y analizar desactivados

### Requirement: Sección "Listas"
La interfaz SHALL tener una sección "Listas", accesible desde la navegación principal, desde la que subir o arrastrar uno o varios archivos `.xlsx` o `.csv`, elegir en qué carpetas disponibles de la biblioteca buscar y lanzar la búsqueda.

#### Scenario: Lanzar una búsqueda
- **WHEN** el usuario arrastra dos `.xlsx` a la sección "Listas", elige la carpeta `/Volumes/TRAKTOR_NVME/Musica` y pulsa "Buscar"
- **THEN** se crea la búsqueda y la interfaz muestra su progreso

#### Scenario: Sin carpetas en la biblioteca
- **WHEN** la biblioteca no tiene ninguna carpeta disponible
- **THEN** la sección explica que primero hay que añadir una carpeta y enlaza con la pestaña "Biblioteca"

### Requirement: Vista previa y columnas de las listas
Antes de buscar, la interfaz SHALL mostrar de cada lista su nombre, el número de canciones, las filas ignoradas, las primeras filas y la columna asignada a artista, título y versión, con controles para cambiar cada asignación. Las hojas sin cabecera reconocible SHALL mostrarse con un aviso y la opción de asignar sus columnas a mano.

#### Scenario: Corregir una columna
- **WHEN** el usuario cambia en la vista previa la columna de título de una lista
- **THEN** las filas de ejemplo se actualizan con los nuevos títulos antes de buscar

### Requirement: Progreso de la búsqueda
Mientras la búsqueda se ejecuta, la interfaz SHALL mostrar la fase actual, una barra de progreso con los archivos analizados sobre el total de candidatos y el recuento parcial por estado, y SHALL permitir cancelarla. El título de la pestaña SHALL incluir el porcentaje de progreso.

#### Scenario: Seguir la búsqueda
- **WHEN** la búsqueda está analizando candidatos
- **THEN** la interfaz muestra "Analizando", el progreso y los recuentos de óptimas, baja calidad y no encontradas, que se actualizan solos

### Requirement: Resultado de la búsqueda
La interfaz SHALL mostrar un resumen con el número de canciones óptimas, en baja calidad, no encontradas y pendientes de revisión, y una tabla con una fila por canción en el orden de sus listas: artista, título, versión, estado, motivo y copia elegida. La tabla SHALL poder filtrarse por lista y por estado, y mostrar solo las dudosas.

#### Scenario: Ver solo lo que hay que revisar
- **WHEN** el usuario activa el filtro de canciones dudosas
- **THEN** la tabla muestra solo las canciones marcadas para revisión, y el recuento coincide con el del resumen

### Requirement: Revisar una canción desde la tabla
Cada canción de la tabla SHALL poder desplegar sus candidatos, con ruta en el Mac, formato, clasificación, bitrate, frecuencia de corte y duración, ordenados del mejor al peor. Desde ahí el usuario SHALL poder elegir otra copia o indicar que ninguna es la canción, con el teclado y con el ratón, y ver el estado actualizado sin recargar la página.

#### Scenario: Elegir otra copia con el teclado
- **WHEN** el usuario despliega una canción con el teclado y elige el segundo candidato
- **THEN** la fila muestra la nueva copia y su estado, y el lector de pantalla anuncia el cambio sin perder el foco

### Requirement: Descargas de la búsqueda
La vista de una búsqueda terminada SHALL ofrecer la descarga de la playlist de Traktor (`.nml`) y de la `.m3u8` de cada lista, de todas juntas si hay varias listas, y del listado de canciones por mejorar en CSV y XLSX. Una descarga sin contenido SHALL mostrarse desactivada y explicar el motivo.

#### Scenario: Ninguna canción óptima
- **WHEN** ninguna canción de una lista es óptima
- **THEN** la descarga de su playlist aparece desactivada con el texto "No hay canciones en calidad óptima", y el listado sigue disponible

### Requirement: Búsquedas en el historial
El historial SHALL incluir las búsquedas de listas, distinguidas de los análisis, con el nombre de sus listas, la fecha, su estado y el resumen por estado de calidad, y SHALL permitir abrir cada una para revisarla y descargar sus playlists y su listado.

#### Scenario: Volver a una búsqueda anterior
- **WHEN** el usuario abre desde el historial una búsqueda de la semana anterior
- **THEN** ve su resultado con las revisiones manuales que hizo y puede volver a descargar la playlist

### Requirement: Subir playlists hechas
La sección "Listas" SHALL admitir `.nml`, `.m3u` y `.m3u8` junto a `.xlsx` y `.csv`. Para las playlists no SHALL mostrar la asignación de columnas. Si un `.nml` tiene varias playlists, SHALL mostrarlas con su número de canciones y permitir marcar cuáles revisar, sin ninguna marcada al principio.

#### Scenario: Elegir de la colección
- **WHEN** el usuario sube su colección y marca "Nostalgic"
- **THEN** el botón de buscar indica una lista y 52 canciones

#### Scenario: Ninguna elegida
- **WHEN** el usuario sube su colección y no marca ninguna playlist
- **THEN** no se puede buscar, y la interfaz explica que hay que elegir al menos una

### Requirement: Resultado de la revisión
En las listas que vienen de una playlist, la tabla SHALL mostrar el resultado de cada canción y, si hay una copia mejor, el archivo original y el propuesto. SHALL poder filtrarse por resultado. El archivo original SHALL distinguirse entre los candidatos, y el usuario SHALL poder volver a él.

#### Scenario: Conservar el original
- **WHEN** el usuario despliega una canción con una copia mejor y elige el archivo original
- **THEN** la playlist descargada lleva el original

### Requirement: Aviso antes de importar
Junto a la descarga de una playlist revisada, la interfaz SHALL indicar cuántas canciones cambian de archivo, cuántas quedan fuera y que las que cambian no conservan los puntos CUE ni la rejilla en Traktor.

#### Scenario: Playlist con cambios
- **WHEN** la revisión cambia el archivo de 7 canciones
- **THEN** la interfaz avisa de que esas 7 llegarán a Traktor sin sus puntos CUE
