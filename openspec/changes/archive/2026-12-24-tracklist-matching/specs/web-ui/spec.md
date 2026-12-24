# Spec Delta

## ADDED Requirements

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
