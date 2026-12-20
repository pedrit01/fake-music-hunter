# Design

## Context

- **Trabajos:** `JobManager` (`src/web/jobs.py`) recibe una función que lista archivos, los manda poco a poco a un `ProcessPoolExecutor` compartido, guarda cada resultado en `results` y publica eventos `progress`/`done` por SSE. La cancelación deja de mandar archivos nuevos. La tabla `jobs` (`store.py`) tiene `source`, `params` y `counts` en JSON, `total` y `processed`. Historial, retención (`cleanup.run_cleanup`) y marcado de trabajos interrumpidos funcionan sobre esa tabla.
- **Biblioteca:** las carpetas añadidas se guardan por su ruta del host (`library_folders`). `paths.host_to_container` y `to_host_path` traducen entre la ruta del Mac y la del contenedor (`/host` + ruta). La carpeta fija `/music` no tiene ruta del host conocida.
- **Análisis:** `core.service.analyze_file(path)` nunca lanza excepciones y devuelve un `AnalysisResult` con clasificación, formato, bitrate, frecuencia de corte y duración. Tarda segundos por archivo.
- **Medido en el contenedor actual** (`/host/Volumes/TRAKTOR_NVME/Musica`): recorrer y hacer `stat` de 36 444 archivos `.mp3`/`.flac`/`.wav` lleva 1,2 s. Leer las etiquetas con mutagen cuesta 1,5 ms por archivo (≈1 min en total), y el 73 % de una muestra de 400 tiene artista o título.
- **Traktor Pro 4.5.1** (`collection.nml` del usuario): `NML VERSION="20"`. Las pistas se ubican con `<LOCATION VOLUME="TRAKTOR_NVME" VOLUMEID="TRAKTOR_NVME" DIR="/:Musica/:Angerfist/:" FILE="….flac">`. Los archivos del disco de arranque usan `VOLUME="Macintosh HD"` y `DIR="/:Users/:pedro/:…/:"`. Las playlists se guardan bajo `PLAYLISTS/NODE[@NAME="$ROOT"]/SUBNODES/NODE[@TYPE="PLAYLIST"]/PLAYLIST[@TYPE="LIST"]/ENTRY/PRIMARYKEY[@TYPE="TRACK"]`, con `KEY="TRAKTOR_NVME/:Musica/:…/:archivo.flac"`.
- **Listas de ejemplo** (`examples/`, fuera del repositorio): una hoja por libro, una fila de título antes de la cabecera, y dos formatos de columnas (`Artista | Tema | Versión / edición` y `Artista | Tema y versión` con columnas extra).

## Goals / Non-Goals

**Goals:**
- Un núcleo de listas, coincidencia, elección y exportación en `src/tracklists/`, sin dependencias de FastAPI, que se pueda probar con datos sintéticos.
- Reutilizar la tabla `jobs`, el pool de procesos, el SSE, el historial y la retención, en lugar de crear un segundo sistema de trabajos.
- Repetir una búsqueda sin repetir análisis ni la lectura de etiquetas de archivos que no han cambiado.

**Non-Goals:**
- Enlaces de búsqueda en tiendas (se hará en otro cambio).
- Formatos `.m4a`/`.aiff`, y escribir en el `collection.nml` de Traktor o modificar archivos de la biblioteca.
- La función en la CLI.
- Coincidencia por huella acústica o con servicios externos.
- Editar las listas dentro de la aplicación.

## Decisions

### 1. Núcleo en `src/tracklists/`, separado de la web
Módulos pequeños con funciones puras:
- `reader.py`: XLSX/CSV → listas de filas, con detección de cabecera y columnas.
- `normalize.py`: texto normalizado, separación título/versión y versiones neutras.
- `matching.py`: candidatos, puntuación y confianza.
- `ranking.py`: mejor copia y estado de calidad.
- `exporters.py`: NML, M3U8 y listado CSV/XLSX.

La web solo orquesta: rutas, store y trabajo. Así las reglas, que son lo más delicado, se prueban sin servidor.
- *Alternativa:* meterlo en `src/web/`. Mezcla reglas de negocio con HTTP y obliga a levantar la app para probarlas.

### 2. Lectura de listas
- **XLSX:** `openpyxl` en `read_only=True, data_only=True` (valores, no fórmulas). Es la única dependencia nueva y va en `requirements-web.txt`, así que la CLI y el `.exe` no la arrastran. Sirve también para escribir el listado.
- **CSV:** se prueba UTF-8 con BOM, UTF-8 y cp1252, en ese orden, y el separador se detecta con `csv.Sniffer` entre `;`, `,` y tabulador.
- **Cabecera:** la primera de las 10 primeras filas que tenga una celda reconocida como título. Los nombres se comparan normalizados (minúsculas, sin tildes ni signos) contra listas de sinónimos. `Tema y versión` se reconoce como "título con versión".
- **Límites** (constantes del módulo, no configurables): 2 MB por archivo, 10 archivos por petición y 5000 filas por lista.
- **Sin estado entre vista previa y búsqueda:** `POST /api/tracklists/preview` lee los archivos y devuelve la vista previa sin guardar nada. Al confirmar, el cliente vuelve a mandar los mismos archivos con la asignación elegida. Releer unos KB es trivial, y así no hay archivos temporales ni subidas huérfanas que limpiar. Lo que sí se guarda son las filas ya interpretadas.
- *Alternativa:* guardar el archivo subido entre la vista previa y la búsqueda. Obliga a limpiarlo y contradice que el archivo no se conserve.

### 3. Índice de archivos persistente
Tabla `file_index (host_path PK, size, mtime_ns, name_norm, tag_artist, tag_title, indexed_at)`. Al buscar, se recorre cada carpeta elegida, siempre en solo lectura, con `os.scandir`, sin seguir enlaces y omitiendo ocultos.
- Solo se leen las etiquetas (`mutagen`, `easy=True`) de los archivos nuevos o con otro tamaño o fecha.
- Las filas de esa carpeta que ya no existen se borran, junto con su entrada de caché.
- Se guarda la ruta del host, igual que en `library_folders`.
- El recorrido corre en un hilo (`asyncio.to_thread`) y publica el progreso de la fase "Indexando".
- *Alternativa:* no persistir el índice. Con 1,2 s de recorrido sería viable, pero leer las etiquetas costaría otro minuto en cada búsqueda.

### 4. Caché de análisis
Tabla `analysis_cache (host_path PK, size, mtime_ns, result JSON, analyzed_at)`. Un candidato se analiza solo si no tiene entrada con el mismo tamaño y la misma fecha. Los análisis se hacen con el mismo `analyze_file` y el mismo pool que los trabajos normales.
- El índice y la caché no pertenecen a ningún trabajo, así que la retención de trabajos no los borra. Se limpian al reindexar la carpeta (decisión 3).
- *Alternativa:* buscar el análisis en la tabla `results` de trabajos anteriores. Esos resultados guardan rutas relativas a la carpeta, no tamaño ni fecha, y desaparecen con la retención.

### 5. Coincidencia
1. **Normalización:**
   - NFKD sin tildes y en minúsculas. `’`, `'`, `´` y `` ` `` se eliminan, y `_`, `-`, `.` y `/` se convierten en espacios.
   - Se quitan los prefijos de pista: `^\d{1,3}`, `^[a-d]\d{1,2}` (caras de vinilo) y `^cd\d+`. También los sufijos de copia como `(2)` y la extensión.
   - `rmx`/`remixed` → `remix`. `feat`/`ft`/`featuring`/`&`/`and`/`vs`/`x`/`presents` actúan como separadores de artistas.
2. **Versión:** de la fila (columna o paréntesis final) y del archivo (grupos entre paréntesis o corchetes, y un último segmento ` - … remix|mix|edit|rmx`). Una versión es **neutra** si todas sus palabras están en `{original, mix, extended, radio, edit, remaster, remastered, version, vinyl, clean, explicit}` o son años. Si no, es **con nombre** y su clave son sus palabras significativas.
3. **Recuperación:** un índice invertido en memoria con las palabras del título, construido para cada búsqueda a partir de `file_index` (36 000 filas caben de sobra). Son candidatos los archivos cuyo nombre o etiqueta de título contiene todas las palabras significativas del título de la fila.
4. **Filtro de versión:** se aplica la regla de la spec. Si la fila pide una versión con nombre, el archivo debe tenerla; si la fila no la pide, el archivo no puede tener ninguna con nombre.
5. **Puntuación (0–100):**
   - Similitud del título: `difflib.SequenceMatcher` sobre el texto normalizado, sin artista ni versión.
   - Presencia del artista: alguno de sus nombres en el nombre del archivo, en las dos carpetas superiores o en la etiqueta de artista.
   - Coincidencia exacta de la versión.
   - Los pesos y umbrales van en constantes de `matching.py`.
6. **Confianza:** es *segura* si el título se parece por encima del umbral, el artista aparece y la versión coincide. Es *dudosa* en cualquier otro caso, o si entre los candidatos hay títulos normalizados distintos con puntuación cercana. Se guardan como máximo 20 candidatos por canción, para que un título genérico como "Intro" no dispare los análisis; si se recortan, la canción queda dudosa.
7. **Otro artista** (ajuste tras la prueba con la biblioteca real): una copia cuyo nombre o etiquetas nombran a otro artista, sin compartir ninguna palabra significativa con el de la lista, no se acepta aunque el título coincida; queda como candidata para elegirla a mano, y si no hay otra la canción queda no encontrada y por revisar. "DJ" no cuenta al comparar artistas y las iniciales se juntan ("J.K." → "jk"). El recorte a 20 candidatos solo hace dudosa la canción si el último candidato que queda aún se acepta. `x` no se usa como separador de artistas, porque aparece en nombres reales.
- *Alternativa:* `rapidfuzz`, más rápida y con mejores medidas. Con unos pocos candidatos por canción, `difflib` basta y no añade otra dependencia. Si la prueba con las listas reales sale mal, se reconsidera.

### 6. Elección y estado
`ranking.py` ordena con una clave de tupla que sigue la spec:
```
(rango_clasificación, sin_pérdida, bitrate si es MP3, frecuencia_de_corte, duración, ruta)
```
El estado y el motivo ("Solo copias fake", "La mejor copia es sospechosa", "MP3 de 192 kbps", "No se ha podido analizar", "No encontrada") se calculan a partir de la copia elegida, que es la manual si existe y sigue siendo candidata, o la automática si no.

### 7. Persistencia
- Se reutiliza la tabla `jobs` con `source = "tracklist"`. `params` guarda las carpetas (`folder_id` y `host_path`) y el nombre de cada lista, y `counts` guarda `{optimal, low_quality, not_found, pending, review}`. Así el historial, la retención, `mark_interrupted_jobs`, el estado, el SSE y la cancelación (`/api/jobs/{id}`, `/events`, `/cancel`) sirven sin cambios.
- Tablas nuevas, con `ON DELETE CASCADE` desde `jobs`:
  - `tracklists (job_id, list_idx, name, file_name, sheet_name, mapping, ignored_rows)`.
  - `tracks (job_id, list_idx, position, artist, title, version, extra, state, reason, confidence, chosen_path, manual_choice)`.
  - `track_candidates (job_id, list_idx, position, host_path, score)`.
- Los datos de análisis de cada candidato se leen de `analysis_cache` al responder.
- **Fase:** columna nueva `jobs.phase` (nula en los análisis normales). Como `CREATE TABLE IF NOT EXISTS` no añade columnas a una base existente, `JobStore` ejecuta `ALTER TABLE jobs ADD COLUMN phase TEXT` si `PRAGMA table_info` no la tiene. Es la primera migración, y se deja como un paso explícito en `__init__`.
- `total` y `processed` cuentan los candidatos a analizar (los que no están en caché), que es lo que tarda.

### 8. Ejecución del trabajo
`JobManager` pasa a ejecutar una "obra" genérica: `start(job_id, work)`, donde `work` es una corrutina que recibe un contexto. El contexto ofrece `analyze_many(paths, on_result)`, con la ventana y la cancelación actuales, `publish()` y `is_cancelled()`.
- El análisis de carpeta o subida actual se convierte en una obra más, con el mismo comportamiento y los mismos tests.
- La búsqueda de listas es otra obra con cuatro pasos: indexar, emparejar, analizar los candidatos no cacheados y elegir. Al cancelar, las canciones con candidatos sin analizar quedan `pending`.
- *Alternativa:* un segundo gestor de trabajos para las listas. Duplicaría el SSE, la cancelación y el apagado.

### 9. API
- `POST /api/tracklists/preview` (multipart `files`) → listas con mapeo detectado, columnas, primeras 5 filas, canciones e ignoradas, y avisos por hoja.
- `POST /api/tracklist-jobs` (multipart `files`, `mapping` JSON y `folder_ids`) → 201 con el trabajo. Errores: 400 para listas inválidas o la carpeta fija, y 404 para carpetas desconocidas o no disponibles. Es `async def` (ver CLAUDE.md).
- `GET /api/tracklist-jobs/{id}/tracks?list=&state=&review=&offset=&limit=` → canciones con la copia elegida.
- `GET /api/tracklist-jobs/{id}/tracks/{list}/{position}` → la canción con sus candidatos y métricas, ordenados.
- `PUT /api/tracklist-jobs/{id}/tracks/{list}/{position}/choice` con `{host_path}`, `{none: true}` o `{auto: true}`.
- `POST /api/tracklist-jobs/{id}/rerun` → un trabajo nuevo con las mismas listas, carpetas y elecciones manuales. Es la forma de "repetir la búsqueda" de la spec.
- `GET /api/tracklist-jobs/{id}/playlists/{list}.nml` y `.m3u8`, y `GET /api/tracklist-jobs/{id}/playlists.zip?format=nml|m3u8`.
- `GET /api/tracklist-jobs/{id}/report.csv` y `report.xlsx`.
- `state`, `format` y los filtros se validan con `Literal` (422 si no valen), igual que en los resultados.

### 10. Exportación
- **NML:** con `xml.etree.ElementTree`, que escapa `&`, comillas y `<`. La estructura es la observada en Traktor 4.5.1:
  - `NML VERSION="20"`, `HEAD`, y `COLLECTION ENTRIES` con un `ENTRY TITLE ARTIST` y su `LOCATION`.
  - `PLAYLISTS → $ROOT → PLAYLIST TYPE="LIST" UUID`, con un `PRIMARYKEY TYPE="TRACK"` por pista en el orden de la lista.
  - Solo se escriben los datos de ubicación y nombre, no los de análisis de Traktor. Traktor completa el resto al importar, y las pistas que ya tiene en su colección se reconocen por la misma clave.
- **Volumen:** ruta del Mac `/Volumes/<X>/resto` → volumen `X` con `DIR` sobre `resto`. Cualquier otra ruta → el disco de arranque, cuyo nombre es el del enlace de `FMH_HOST_ROOT/Volumes` que apunta a `/` (se lee con `os.readlink`, sin seguirlo). Si no se encuentra, se usa "Macintosh HD". `DIR` se forma con `/:` delante de cada carpeta y `/:` al final.
- **M3U8:** `#EXTM3U` y, por pista, `#EXTINF:<segundos>,<Artista> - <Título>` y la ruta absoluta del Mac.
- **Listado:**
  - En XLSX (openpyxl) lleva una fila de cabecera en negrita, filtro automático y anchos ajustados.
  - En CSV lleva `;` y BOM UTF-8, porque es lo que Excel en español abre bien con doble clic. Es distinto de `reports.py` a propósito: ese CSV lo consumen herramientas y la CLI.
- **ZIP:** se genera en memoria con `zipfile`. El nombre de cada archivo es el de su lista, limpiado para que sea un nombre de archivo válido.

### 11. Interfaz
- Nueva entrada de navegación "Listas", con dos páginas:
  - `/listas` es la subida, la vista previa con selects de columna y la elección de carpetas entre "Tus carpetas" disponibles.
  - `/listas/:jobId` es el progreso y el resultado.
- El historial distingue las búsquedas por `source` y enlaza a `/listas/:jobId`.
- La tabla de canciones reutiliza los patrones actuales: cabecera fija, filtros y paginación en servidor, y detalle desplegable con el teclado (`aria-expanded`). Los candidatos se cargan al desplegar.
- La elección se hace con un grupo de radios dentro del detalle, para que el foco no se pierda, y el cambio se anuncia en una región `role="status"` siempre presente, siguiendo lo aplicado en la revisión de la biblioteca.
- Antes de maquetar la tabla y el selector de archivos se consultan las guías de modern-web-guidance (en Docker) de tabla, subida de archivos y grupo de radios.

## Risks / Trade-offs

- **[Coincidencias erróneas o perdidas]** con nombres muy irregulares. → Confianza "dudosa" y revisión manual. Prueba con las tres listas de ejemplo contra `TRAKTOR_NVME` para ajustar los umbrales, apuntando cuántas aciertan, cuántas fallan y cuántas son dudosas.
- **[Un remix tomado por el original o al revés]** cuando la versión no aparece en el nombre del archivo. → La regla es estricta con las versiones con nombre, y los casos sin información quedan como dudosos.
- **[Traktor rechaza o interpreta mal el NML]**, porque el formato no tiene documentación pública. → Se reproduce la estructura de un `collection.nml` real de la 4.5.1, se prueba la estructura con tests y hay una tarea de importación manual en Traktor. El `.m3u8` queda como alternativa.
- **[Primera indexación de ~1 min y primera búsqueda larga]** si hay muchos candidatos sin analizar. → Se muestran la fase y el progreso, se puede cancelar sin perder lo analizado, y las búsquedas siguientes reutilizan la caché.
- **[Disco de arranque con otro nombre]** → Se detecta desde el enlace de `/Volumes`, con "Macintosh HD" como último recurso.
- **[Host Linux]** → El NML no sirve, pero el `.m3u8` y el listado sí. Se documenta.
- **[XLSX malicioso]** (bomba de descompresión o XML enorme). → Límite de 2 MB y de filas, modo de solo lectura, y se descartan los libros con más de 20 hojas.

## Migration Plan

- Las tablas nuevas se crean con `CREATE TABLE IF NOT EXISTS`, y `jobs.phase` con un `ALTER TABLE` condicionado. Las bases existentes siguen funcionando.
- `openpyxl` entra en `requirements-web.txt`, así que hay que reconstruir la imagen de desarrollo y la de producción.
- **Vuelta atrás:** una imagen anterior ignora las tablas nuevas. La columna `phase` llega a `_job_from_row` como una clave más, y los esquemas de Pydantic la ignoran. Las búsquedas guardadas no se verían en el historial antiguo hasta volver a esta versión.

## Open Questions

- **Umbrales de puntuación:** se fijan con la prueba de las listas reales (tarea de verificación) sin cambiar el enfoque.
- **Playlists con el mismo nombre:** está por comprobar si Traktor fusiona o duplica una playlist al importar dos veces la misma. Afecta solo a la documentación de uso.
