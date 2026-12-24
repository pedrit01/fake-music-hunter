# Proposal

## Why

El usuario prepara sesiones a partir de listas de canciones en Excel (por ejemplo, "Hardcore internacional / 200 temas"). Su colección en `/Volumes/TRAKTOR_NVME/Musica` tiene unos 36 500 archivos, y muchas canciones están repetidas en varias copias de distinta calidad: un WAV legítimo, un FLAC que en realidad viene de un MP3, un MP3 de 192 kbps… Hoy tiene que buscar cada canción a mano, comparar las copias analizándolas una a una y montar la playlist en Traktor arrastrando archivos.

Fake Music Hunter ya sabe medir la calidad real de cada archivo y ya ve la biblioteca desde la web. Le falta saber qué canciones busca el usuario, encontrar todas sus copias, quedarse con la mejor y llevar el resultado a Traktor, separando lo que todavía hay que conseguir en mejor calidad.

## What Changes

- **Importar listas:** en la web se suben uno o varios archivos `.xlsx` o `.csv`. Cada hoja o archivo con una cabecera reconocible es una lista. La cabecera puede no estar en la primera fila (los ejemplos tienen antes una fila de título). Se reconocen columnas de artista, título y versión con nombres habituales (`Artista`, `Tema`, `Versión / edición`, `Tema y versión`…), y el usuario puede corregir la asignación antes de buscar. El resto de columnas (año, sello, disco…) se conservan como información.
- **Buscar copias en la biblioteca:** el usuario elige en qué carpetas de la biblioteca buscar, y se busca de forma recursiva. Para no analizar 36 500 archivos, primero se indexan los nombres y las etiquetas, que es rápido, y solo se analizan las copias candidatas de cada canción. Los análisis se guardan, así que una segunda búsqueda sobre los mismos archivos no los repite. La coincidencia es aproximada (mayúsculas, tildes, números de pista, `_`, `feat.`/`&`, `Rmx`/`Remix`…) y tiene en cuenta la versión: un remix es otra canción.
- **Elegir la mejor versión:** de cada canción se elige automáticamente la mejor copia, con este orden de criterios: 1) clasificación (legítimo > sospechoso > fake); 2) sin pérdida (WAV/FLAC) antes que MP3; 3) bitrate y frecuencia de corte; 4) la de mayor duración. Las coincidencias dudosas quedan marcadas para que el usuario las revise, y puede elegir otra copia o indicar que la canción no está.
- **Estado de calidad:** cada canción queda como **óptima** (la mejor copia es legítima y además es WAV/FLAC o un MP3 de 320 kbps), **baja calidad** (la mejor copia es fake, sospechosa o un MP3 de menos de 320 kbps) o **no encontrada**.
- **Playlist de Traktor:** con las canciones óptimas, en el orden de la lista, se descarga una playlist `.nml` que se importa en Traktor Pro 4 con las rutas reales del Mac. También se ofrece en `.m3u8`, como alternativa universal.
- **Listado para conseguir mejores copias:** las canciones de baja calidad y las no encontradas se muestran en una tabla filtrable en la web, que se guarda con el trabajo en el historial, y se descargan en CSV y XLSX. Cada fila indica el motivo y la mejor copia que hay ahora.
- Los enlaces de búsqueda en tiendas quedan fuera de este cambio.

## Capabilities

### New Capabilities
- `tracklists`: importación de listas de canciones desde XLSX/CSV, búsqueda de sus copias en las carpetas de la biblioteca, elección de la mejor versión, estado de calidad por canción, revisión manual y listado descargable de canciones por mejorar.
- `playlist-export`: generación de playlists a partir de las canciones elegidas: `.nml` importable en Traktor Pro 4 y `.m3u8`.

### Modified Capabilities
- `web-ui`: nueva sección "Listas" para subir listas, revisar coincidencias, descargar la playlist y el listado de canciones por mejorar, y ver estos trabajos en el historial.

## Impact

- **Backend:** nuevo paquete `src/tracklists/` con la lectura de listas, la normalización y coincidencia de nombres, la elección de la mejor versión y la escritura de NML/M3U8/XLSX, sin dependencias de la web para poder probarlo aislado. En `src/web/`: rutas nuevas, tablas nuevas en `store.py` (listas, canciones, índice de archivos y caché de análisis) y un nuevo tipo de trabajo en `jobs.py` que reutiliza el pool de procesos y la cancelación actuales.
- **Dependencias:** `openpyxl` en `requirements-web.txt` (leer y escribir XLSX). La CLI y el ejecutable de Windows no cambian.
- **Frontend:** nueva página y pestaña "Listas", tipos y cliente de la API, y entrada en el historial.
- **Datos:** la caché de análisis y el índice viven en el SQLite de `$FMH_DATA_DIR` y se invalidan cuando cambian el tamaño o la fecha de modificación de un archivo. Las listas subidas son pequeñas y se procesan en memoria; no se guarda el archivo original.
- **Tests:** listas sintéticas generadas en `tmp_path` (los ejemplos reales de `examples/` no se suben al repositorio), coincidencias con nombres reales de la biblioteca, criterios de elección y validación del NML generado contra la estructura que usa Traktor 4.5.
- **Limitaciones conocidas:** solo se buscan los formatos que ya se analizan (`.mp3`, `.flac`, `.wav`); los `.m4a` y `.aiff` de la biblioteca (unos 125) quedan fuera. La playlist NML solo tiene sentido con un host macOS.
