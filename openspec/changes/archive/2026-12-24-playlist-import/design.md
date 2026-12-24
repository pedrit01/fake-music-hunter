# Design

## Context

Datos medidos el 24 dic 2026 en `Traktor 4.6.0/collection.nml` del usuario:
- 9,6 MB. El límite actual por lista es de 2 MB.
- 25 playlists (`TYPE="PLAYLIST"`), 2 vacías; la mayor tiene 431 entradas. También hay `SMARTLIST`, sin entradas propias. Todas las claves son `TYPE="TRACK"`.
- De las 3295 entradas, 3162 están en `TRAKTOR_NVME`, 59 en `Macintosh HD` y 74 en discos de Windows (`C/:`, `E/:`), que no existen en el Mac.
- Extensiones: 2219 FLAC, 755 MP3, 307 WAV, 12 M4A y 2 AIF. Los 14 últimos no los analiza la aplicación.
- 11 577 puntos CUE: el usuario prepara sus pistas, así que cambiar un archivo tiene un coste para él.
- La entrada de la playlist solo tiene la clave (`TRAKTOR_NVME/:Musica/:…/:archivo.wav`). Artista y título están en la `ENTRY` de `COLLECTION` con la misma ubicación.
- Los historiales de Traktor son NML con una playlist llamada `HISTORY`.

Los M3U son de dos clases: con `#EXTM3U`, `#EXTINF:segundos,Artista - Título` y ruta absoluta, y los de los lanzamientos, con solo nombres de archivo relativos y saltos `\r\n`.

## Goals / Non-Goals

**Goals:**
- Reutilizar el trabajo, la coincidencia, la caché, la revisión manual y las descargas de `tracklist-matching`.
- Proponer cambios de archivo solo cuando mejoran la calidad.
- No analizar más de lo necesario.

**Non-Goals:**
- Escribir en `collection.nml`, o copiar CUE, loops, rejillas o valoraciones a la copia nueva.
- Evaluar las `SMARTLIST` (son reglas de búsqueda de Traktor).
- Analizar M4A y AIFF.
- Otros programas (Rekordbox, Serato).

## Decisions

### 1. Lectura en `src/tracklists/playlists.py`
Devuelve la misma `Tracklist` que `reader.py`, con dos datos más: `kind` (`table` o `playlist`) en la lista y `source_path` (la ubicación que da la playlist: ruta del Mac, de Windows o nombre relativo) en `TrackRow`. `sheet_name` lleva la ruta de la playlist dentro del NML ("Carpeta/Nostalgic"), así que la clave actual `(file_name, sheet_name)` sigue identificando cada lista. Si dos coinciden, la segunda lleva " (2)".
- **NML:** `ElementTree.iterparse`, liberando cada `ENTRY`. Se rechaza un archivo con `<!DOCTYPE`, porque Traktor no lo usa y así se evitan las entidades XML. La lectura va en `asyncio.to_thread` para no parar el servidor.
- **M3U:** UTF-8 (con o sin BOM) y, si falla, cp1252. Artista y título salen de `#EXTINF`; si no hay, de las etiquetas del archivo encontrado y, si tampoco, de su nombre.
- **Versión:** se separa del título con `split_title_version`, como en un CSV.
- **Límites:** 64 MB para `.nml`; 2 MB para el resto y 5000 entradas por lista, como ahora.

### 2. De la entrada al archivo
1. **Ruta:** volumen externo → `/Volumes/<volumen>/…`; disco de arranque (`boot_volume_name`) → `/…`; letra de unidad de Windows → sin ruta. Es la inversa de `traktor_location`, y va junto a ella.
2. **Acceso:** siempre a través de `paths.host_to_container`, que solo deja leer dentro de las zonas montadas. La ruta viene de un archivo subido, así que no se confía en ella. El archivo puede estar fuera de las carpetas elegidas para buscar.
3. **Sin archivo en esa ruta** (movido, Windows o M3U relativo): se busca en el índice por nombre exacto. Si hay uno solo, se usa como archivo de la lista. Si hay varios o ninguno, la entrada cuenta como "falta el archivo" y se busca por artista y título.

### 3. Revisión en dos pasadas
1. Analizar los archivos de la lista que no estén en la caché.
2. Solo para las entradas cuyo archivo no es óptimo, falta o no se puede analizar, buscar coincidencias y analizar los candidatos.

Las 3295 entradas tendrían miles de candidatos si se buscaran todas. La fase nueva es `reviewing` ("Revisando los archivos de la lista"). El total del progreso crece al empezar la segunda pasada, y la interfaz muestra la fase para que se entienda.

### 4. Cuándo se propone un cambio
El archivo de la lista es siempre un candidato aceptado: el usuario ya decidió que es esa canción. Se propone otra copia solo si:
- la del usuario no es óptima y la otra sí, o
- la del usuario es fake y la otra es legítima o sospechosa, o
- la del usuario no se puede analizar y la otra es legítima, o
- las dos son MP3 legítimos y la otra tiene más bitrate.

Además, la coincidencia tiene que ser segura y las dos copias durar lo mismo (±10 s, `SAME_VERSION_SECONDS`). La prueba con la colección real lo hizo necesario: de unos 110 cambios propuestos, cerca de la mitad eran versiones recortadas de recopilatorio, radio edits u otros remixes que solo se distinguían por el nombre del archivo o la duración. Las copias de la misma versión diferían menos de 10 s.

El orden de `ranking.sort_key` no basta: desempata por frecuencia de corte y duración, y cambiaría un WAV legítimo por otro equivalente. El usuario perdería sus CUE sin ganar nada.

Una coincidencia dudosa no cambia el archivo por sí sola: la canción queda para revisar y la playlist conserva el original hasta que el usuario elija.

El resultado (`keep`, `replace`, `review`, `no_better`, `missing`) se calcula a partir del archivo original, la copia elegida y el estado. No se guarda, para que no se desincronice tras una revisión manual.

### 5. Persistencia
- `tracklists.kind TEXT NOT NULL DEFAULT 'table'`, `tracks.source_path TEXT` y `tracks.located_path TEXT` (el archivo encontrado), añadidas en `_migrate()`. Las búsquedas anteriores quedan como `table`.
- `mapping` guarda `{}` en las playlists, porque la columna no admite nulos.
- "Repetir la búsqueda" conserva `kind` y `source_path`.

### 6. Exportación completa
Una playlist importada se exporta con todas sus entradas en orden: la copia elegida o, si no hay, el archivo original si existe. Solo quedan fuera las entradas sin ningún archivo y las que lo han perdido y solo tienen una coincidencia dudosa. La interfaz dice cuántas. Las listas XLSX/CSV siguen exportando solo las óptimas.

El nombre lleva el sufijo " (revisada)" para no confundirla con la original en Traktor.

## Risks / Trade-offs

- **CUE y rejilla:** se pierden al cambiar de archivo. La interfaz lo avisa junto a la descarga y antes de importar.
- **Importar pistas que ya están en la colección:** el NML exportado no lleva CUE ni BPM. No está comprobado que Traktor conserve los suyos al importarlo. Hay que probarlo con una copia de seguridad de la colección antes de dar la función por terminada (tarea 7.3).
- **Copia del mismo nombre que no es la misma canción:** solo se acepta un nombre exacto y único; nombres genéricos como `A.wav` suelen repetirse, y entonces no se elige ninguno.
- **Subir 9,6 MB dos veces** (vista previa y búsqueda): en local no se nota, y se mantiene la regla de no guardar lo que se sube.
