# Spec Delta

## ADDED Requirements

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
