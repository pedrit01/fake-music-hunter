# Spec Delta

## MODIFIED Requirements

### Requirement: Lanzar análisis de la biblioteca
La interfaz SHALL mostrar las carpetas de la biblioteca y permitir navegar por cualquiera de ellas, elegir una subcarpeta y lanzar su análisis con las opciones de recursividad y formatos.

#### Scenario: Escaneo desde el navegador de carpetas
- **WHEN** el usuario abre una carpeta de la biblioteca, navega a una subcarpeta, marca "recursivo" y "FLAC" y pulsa analizar
- **THEN** se crea el trabajo y la interfaz muestra su vista de progreso

#### Scenario: Sin biblioteca montada
- **WHEN** el servicio no tiene carpetas en la biblioteca ni zonas del host montadas
- **THEN** la sección de biblioteca muestra un aviso que explica cómo montar los discos en el contenedor, y la subida de archivos sigue disponible

## ADDED Requirements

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
