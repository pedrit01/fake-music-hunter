# playlist-import Specification

## Purpose

Revisar playlists que el usuario ya tiene hechas en Traktor o en M3U: comprobar la calidad del archivo que usa cada canción y proponer una copia mejor cuando exista en su biblioteca.

## Requirements

### Requirement: Importar playlists NML
La API SHALL aceptar archivos `.nml` de Traktor y leer cada playlist como una lista, con su nombre, el orden de sus entradas y el artista y el título de cada pista. SHALL ignorar las playlists vacías y las inteligentes. MUST rechazar con un mensaje claro un archivo dañado, con `DOCTYPE` o de más de 64 MB.

#### Scenario: Colección entera
- **WHEN** el usuario sube su `collection.nml` con 25 playlists, 2 de ellas vacías
- **THEN** la vista previa muestra las 23 que tienen canciones, con su número de entradas

#### Scenario: Buscar solo en algunas
- **WHEN** el usuario elige "Nostalgic" y "Makina" de su colección
- **THEN** la búsqueda contiene solo esas dos listas

### Requirement: Importar playlists M3U
La API SHALL aceptar archivos `.m3u` y `.m3u8`, con o sin `#EXTINF`, en UTF-8 o cp1252 y con cualquier salto de línea. Sin `#EXTINF`, el artista y el título SHALL salir de las etiquetas del archivo o, si no las tiene, de su nombre.

#### Scenario: M3U de un lanzamiento
- **WHEN** el usuario sube un `.m3u` que solo tiene líneas como `01_vortex_-_its_ecstasy.flac`
- **THEN** cada línea es una canción de la lista, en su orden

### Requirement: Localizar el archivo de cada entrada
La búsqueda SHALL traducir la ubicación de cada entrada a su ruta en el Mac. Si no hay archivo en esa ruta, SHALL usar el archivo de las carpetas elegidas que tenga exactamente el mismo nombre, solo si es único. MUST NOT leer archivos fuera de las zonas montadas del host.

#### Scenario: Ruta de Windows
- **WHEN** una entrada apunta a `C/:` y en las carpetas elegidas hay un único archivo con ese nombre
- **THEN** ese archivo se revisa como el de la lista

#### Scenario: Varios archivos con el mismo nombre
- **WHEN** falta el archivo de una entrada llamada `A.wav` y en las carpetas hay varios `A.wav`
- **THEN** no se elige ninguno por su nombre, y la canción se busca por artista y título

#### Scenario: Ruta fuera de las zonas
- **WHEN** una playlist apunta a un archivo que no está en ninguna zona montada
- **THEN** la aplicación no lo lee y la entrada cuenta como archivo que falta

### Requirement: Revisar el archivo de la lista
La búsqueda SHALL analizar el archivo de cada entrada antes de buscar otras copias, y SHALL buscarlas solo si ese archivo no es óptimo, falta o no se puede analizar. Cada canción SHALL tener uno de estos resultados: se conserva, hay una copia mejor, hay una posible copia mejor por revisar, no hay una copia mejor o falta el archivo. SHALL cambiar el archivo sin intervención del usuario solo si la coincidencia es segura y las dos copias duran lo mismo, con 10 segundos de margen.

#### Scenario: Archivo óptimo
- **WHEN** el archivo de la lista es un WAV legítimo y hay otra copia legítima en FLAC
- **THEN** la canción se conserva con su WAV y no se buscan otras copias

#### Scenario: Hay una copia mejor
- **WHEN** el archivo de la lista es un FLAC fake y hay un WAV legítimo de la misma canción
- **THEN** el resultado es "hay una copia mejor" y el WAV es la copia elegida

#### Scenario: No hay nada mejor
- **WHEN** el archivo de la lista es un MP3 de 192 kbps y no hay otra copia
- **THEN** el resultado es "no hay una copia mejor" y la canción está en el listado por mejorar

#### Scenario: Coincidencia dudosa
- **WHEN** la única copia mejor tiene una coincidencia dudosa
- **THEN** se mantiene el archivo de la lista y la canción queda marcada para revisión

#### Scenario: Otra duración
- **WHEN** el archivo de la lista es una "Extended Version" sospechosa de 5:07 y la única copia legítima es el "Radio Mix" de 3:21
- **THEN** se mantiene el archivo de la lista, y el "Radio Mix" se ofrece como candidato para elegirlo a mano

#### Scenario: Formato no admitido
- **WHEN** el archivo de la lista es un `.m4a`
- **THEN** se indica que no se puede analizar y se buscan otras copias
