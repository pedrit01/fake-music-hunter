# Spec Delta

## Purpose

Llevar a un reproductor o software de DJ las canciones elegidas en una búsqueda de listas, como playlists que apuntan a los archivos reales del Mac, empezando por Traktor Pro 4.

## ADDED Requirements

### Requirement: Playlist de Traktor
La API SHALL generar, por cada lista de una búsqueda, un archivo `.nml` que Traktor Pro 4 pueda importar como playlist. SHALL contener las canciones óptimas de la lista, en el orden de la lista, cada una con la copia elegida y con el nombre de la lista como nombre de la playlist.

#### Scenario: Importar en Traktor
- **WHEN** el usuario descarga la playlist de "Hardcore internacional" y la importa en Traktor Pro 4 con "Import Playlist"
- **THEN** Traktor crea la playlist "Hardcore internacional" con las canciones óptimas, en el orden de la lista, y todas se pueden cargar en un deck

#### Scenario: Canciones que no entran
- **WHEN** una lista tiene 200 canciones, de las que 150 son óptimas
- **THEN** la playlist tiene esas 150 canciones, y las 50 restantes están en el listado de canciones por mejorar

### Requirement: Rutas de Traktor
Cada pista de la playlist NML SHALL referirse al archivo por su volumen y su ruta en el Mac, con el formato de Traktor. Los archivos de un disco externo SHALL usar como volumen el nombre del disco, y los de la carpeta de usuario el del disco de arranque.

#### Scenario: Archivo en un disco externo
- **WHEN** la copia elegida es `/Volumes/TRAKTOR_NVME/Musica/Angerfist/Dominator.flac`
- **THEN** la pista apunta al volumen `TRAKTOR_NVME`, a la carpeta `/:Musica/:Angerfist/:` y al archivo `Dominator.flac`

#### Scenario: Archivo en la carpeta de usuario
- **WHEN** la copia elegida es `/Users/pedro/Soulseek Downloads/MUSICA/Bliss - Big Game.wav` y el disco de arranque se llama "Macintosh HD"
- **THEN** la pista apunta al volumen `Macintosh HD` y a la carpeta `/:Users/:pedro/:Soulseek Downloads/:MUSICA/:`

#### Scenario: Caracteres especiales
- **WHEN** la ruta o el título contienen `&`, comillas, tildes o `’`
- **THEN** el archivo generado es XML válido y Traktor muestra los nombres correctamente

### Requirement: Playlist M3U8
La API SHALL generar también, por cada lista, una playlist `.m3u8` en UTF-8 con las mismas canciones y el mismo orden que la playlist NML, con la ruta absoluta en el Mac de cada archivo y su duración, artista y título.

#### Scenario: Abrir en otro programa
- **WHEN** el usuario abre el `.m3u8` en un reproductor del Mac con el disco conectado
- **THEN** el reproductor encuentra todos los archivos en el orden de la lista

### Requirement: Varias listas a la vez
Si la búsqueda tiene varias listas, la API SHALL permitir descargar la playlist de cada una por separado y todas juntas en un único archivo comprimido, con un archivo por lista y el nombre de cada lista en el nombre de su archivo.

#### Scenario: Descargar todas
- **WHEN** una búsqueda tiene tres listas y el usuario descarga todas las playlists NML
- **THEN** recibe un `.zip` con tres `.nml`, uno por lista

### Requirement: Playlist actualizada con las revisiones
Las playlists SHALL generarse en el momento de la descarga a partir del estado actual de la búsqueda, de modo que reflejen las revisiones manuales hechas hasta entonces.

#### Scenario: Revisión antes de descargar
- **WHEN** el usuario indica que el candidato de una canción dudosa no es correcto y después descarga la playlist
- **THEN** esa canción no aparece en la playlist
