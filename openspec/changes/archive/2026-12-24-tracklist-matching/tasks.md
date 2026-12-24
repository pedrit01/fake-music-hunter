# Tasks

Todo se ejecuta en Docker, con los comandos de `CLAUDE.md`:
- Tests: `docker run --rm -v "$PWD":/app fmh-dev pytest`.
- Build del frontend: `npm run build`, en `node:22-alpine` con el volumen `fmh-node-modules`.

Las listas de `examples/` no se suben al repositorio. Los tests generan sus propias listas con openpyxl en `tmp_path`.

## 1. Dependencias y estructura

- [x] 1.1 Añadir `openpyxl` a `requirements-web.txt`, reconstruir `fmh-dev` y crear el paquete `src/tracklists/` con un `__init__.py` que explique que no importa nada de `src/web`. Verificar que `docker run --rm fmh-dev python -c "import openpyxl, src.tracklists"` funciona y que `requirements.txt` (la CLI) no cambia.

## 2. Lectura de listas

- [x] 2.1 `reader.py`: leer XLSX (todas las hojas, solo valores) y CSV (UTF-8 con BOM, UTF-8, cp1252; separadores `;`, `,` y tabulador), y aplicar los límites de tamaño, filas y hojas. Verificar con tests en `tests/tracklists/test_reader.py`: libro de dos hojas, CSV con `;` en cp1252 con tildes, archivo dañado y archivo demasiado grande.
- [x] 2.2 Detección de cabecera en las 10 primeras filas, sinónimos de columnas normalizados, columnas extra conservadas y filas ignoradas contadas. Verificar con tests que reproducen los dos formatos de `examples/` (fila de título, `Artista | Tema | Versión / edición` y `… | Tema y versión | Disco | Fuente`) y una hoja sin cabecera.
- [x] 2.3 Asignación manual de columnas (artista, título, versión o ninguna) que sustituye a la detectada. Verificar con un test que cambia la columna de título y obtiene los títulos correctos.

## 3. Normalización y coincidencia

- [x] 3.1 `normalize.py`: normalización de texto, prefijos de pista y de cara, sufijos de copia, separadores de artistas, `rmx`→`remix`, y separación título/versión con versiones neutras y con nombre. Verificar con tests parametrizados sobre los nombres reales de la proposal: `101_the_stunned_guys_-_raise_cain_(…).flac`, `B2. Javi Boss - Here We Come (Remix Outblast! MOH).wav`, `RoughSketch - No more loop (Endymion Remix) (2).mp3`, `damage inc- Turn around - The Viper remix.wav` y `Distortion - Raveworld (Remastered).mp3`.
- [x] 3.2 `matching.py`: índice invertido por palabras del título, filtro de versión, puntuación (título, artista en el nombre, las carpetas o las etiquetas, y versión), límite de 20 candidatos y confianza segura o dudosa. Verificar con tests de todos los escenarios de "Coincidencia aproximada de nombres", "La versión distingue canciones" y "Confianza de la coincidencia" de `specs/tracklists/spec.md`.

## 4. Elección y estado

- [x] 4.1 `ranking.py`: clave de orden (clasificación, sin pérdida, bitrate si es MP3, corte, duración, ruta), estado óptima, baja calidad o no encontrada, y motivo en español, teniendo en cuenta la elección manual. Verificar con tests de los escenarios de "Elegir la mejor copia" y "Estado de calidad de cada canción", más el empate total resuelto por ruta.

## 5. Persistencia

- [x] 5.1 En `store.py`, tablas `file_index`, `analysis_cache`, `tracklists`, `tracks` y `track_candidates` (con `ON DELETE CASCADE` desde `jobs`), y migración de `jobs.phase` con `ALTER TABLE` condicionado. Verificar con tests: abrir una base creada por la versión anterior (sin `phase`) añade la columna, y borrar un trabajo borra sus listas, canciones y candidatos, pero no el índice ni la caché.
- [x] 5.2 Métodos del store para guardar y leer listas, canciones, candidatos y elecciones manuales, para el índice (alta, actualización por tamaño y fecha, borrado de los que ya no existen) y para la caché (consulta por ruta, tamaño y fecha). Verificar con tests de store, incluido que una entrada de caché con otro tamaño o fecha no se devuelve.

## 6. Ejecución del trabajo

- [x] 6.1 Refactorizar `JobManager` para ejecutar obras genéricas con un contexto (`analyze_many`, `publish`, `is_cancelled`) y convertir el análisis actual en una obra más. Verificar que todos los tests de `tests/web/` pasan sin modificarlos.
- [x] 6.2 Indexado de las carpetas elegidas en un hilo (solo lectura, sin enlaces ni ocultos, etiquetas solo de archivos nuevos o cambiados) con progreso en la fase "Indexando". Verificar con tests sobre un árbol en `tmp_path`: segunda indexación sin releer etiquetas (con `mutagen` simulado), archivo cambiado que se vuelve a leer y archivo borrado que sale del índice y de la caché.
- [x] 6.3 Obra de búsqueda de listas: emparejar, analizar los candidatos que no están en caché con el pool, elegir y guardar los estados y `counts`. Al cancelar, las canciones con candidatos sin analizar quedan pendientes. Verificar con tests usando el `analyze` falso de `tests/web/fakes.py`: segunda búsqueda sin análisis, archivo sustituido que se vuelve a analizar y cancelación a mitad.

## 7. API

- [x] 7.1 `POST /api/tracklists/preview` y `POST /api/tracklist-jobs` con validación de archivos, asignación y carpetas (400 para listas inválidas y para la carpeta fija `/music`; 404 para carpetas desconocidas o no disponibles), con esquemas en `schemas.py`. Verificar con tests en `tests/web/test_tracklists_api.py` de todos los escenarios de "Importar listas", "Corregir la asignación" y "Buscar en las carpetas elegidas".
- [x] 7.2 `GET /tracks` (filtros por lista, estado y revisión, paginado), `GET` de una canción con sus candidatos, `PUT .../choice` (copia, ninguna o automática) y `POST .../rerun`, que conserva las elecciones manuales. Verificar con tests de "Revisión manual de una canción" y de que el recuento de dudosas coincide con `counts`.
- [x] 7.3 Documentar los endpoints nuevos en la tabla de API del `README.md` y verificar en `/docs` que aparecen con descripciones en español.

## 8. Exportación

- [x] 8.1 `exporters.py`: NML de Traktor (volumen externo y disco de arranque detectado por el enlace de `/Volumes`, `DIR` con `/:`, `PRIMARYKEY` con la misma clave, escapado XML) y M3U8. Verificar con tests que parsean el NML generado y comparan su estructura con la de un `collection.nml` de Traktor 4.5.1 (versión, `LOCATION`, `PLAYLIST TYPE="LIST"`, claves), con rutas que tienen `&`, `’` y tildes.
- [x] 8.2 Listado de canciones por mejorar en CSV (`;` con BOM UTF-8) y XLSX (cabecera, filtro automático), con los campos de la spec. Verificar con tests que vuelven a leer ambos archivos y comprueban filas, orden y motivos.
- [x] 8.3 Endpoints de descarga: playlist por lista (`.nml`, `.m3u8`), `.zip` con todas, `report.csv` y `report.xlsx`, generados en el momento a partir del estado actual. Verificar con tests: tras una revisión manual la playlist cambia, y una lista sin óptimas da una playlist vacía con un aviso.

## 9. Interfaz

- [x] 9.1 Tipos y cliente de la API (`api/types.ts`, `api/client.ts`) para la vista previa, las búsquedas, las canciones, las elecciones y las descargas. Verificar con `npm run build`.
- [x] 9.2 Consultar en Docker las guías de modern-web-guidance para subida de archivos, tablas y grupos de radio, y crear la página `/listas`: subida o arrastre de varios archivos, vista previa con selects de columna, avisos por hoja, elección de carpetas disponibles (sin `/music`) y "Buscar". Verificar con `npm run build` y con Playwright: subir dos listas sintéticas, corregir una columna y lanzar la búsqueda.
- [x] 9.3 Página `/listas/:jobId` con fase, progreso, recuentos, cancelación y título de la pestaña con el porcentaje. Al terminar, resumen y tabla filtrable por lista, estado y dudosas. Verificar con Playwright contra la app con el analizador falso.
- [x] 9.4 Detalle desplegable de cada canción con sus candidatos y elección con radios ("Ninguna es esta canción" incluida), con el foco conservado y el cambio anunciado en una región `role="status"`. Verificar con Playwright con teclado: elegir otro candidato y comprobar el foco, el anuncio y el nuevo estado.
- [x] 9.5 Botones de descarga (NML y M3U8 por lista, `.zip`, listado CSV y XLSX), desactivados con su motivo cuando no hay contenido, y búsquedas de listas en el historial con su resumen. Verificar con Playwright que las descargas tienen contenido y que el historial abre la búsqueda.

## 10. Documentación

- [x] 10.1 `README.md`: sección "Listas de canciones y playlists de Traktor" (formatos de lista admitidos, criterio de mejor versión, qué es óptima, cómo importar el `.nml` en Traktor y limitaciones: `.m4a`/`.aiff`, `/music` y hosts que no son macOS). Actualizar `CLAUDE.md` (arquitectura: `src/tracklists`, tablas nuevas, obras de `JobManager`) y `CHANGELOG.md` ("Sin publicar"). Verificar que los pasos documentados coinciden con la interfaz.

## 11. Verificación integrada

- [x] 11.1 `pytest` completo y `npm run build` en Docker, sin fallos.
- [x] 11.2 Prueba con las tres listas de `examples/` contra `/Volumes/TRAKTOR_NVME/Musica` en el contenedor real: anotar para cada lista cuántas canciones son seguras, dudosas y no encontradas, revisar a mano una muestra de 20 seguras y 20 dudosas, ajustar los umbrales de `matching.py` si hace falta y medir la duración de la primera búsqueda y de la segunda (con caché).
  - Resultado (20 dic 2026, 36 444 archivos en `/Volumes/TRAKTOR_NVME/Musica`, 362 canciones en 3 listas):
    - Hardcore internacional (200): 181 óptimas, 3 baja calidad, 16 no encontradas, 9 dudosas.
    - Cantaditas · Central Nostalgic (50): 25 óptimas, 16 baja calidad, 9 no encontradas, 14 dudosas.
    - Central y Masía (112): 71 óptimas, 11 baja calidad, 30 no encontradas, 19 dudosas.
    - Muestra de 20 seguras: 20 correctas. Primera pasada de 20 dudosas: 7 eran la canción de otro artista con el mismo título, aceptada porque ninguna copia tenía el artista.
    - Ajustes en `matching.py`: no se acepta una copia que nombra a otro artista (en el nombre o en las etiquetas) y no comparte ninguna palabra con el de la lista; se queda como candidata para elegirla a mano. "DJ" no cuenta al comparar artistas, y las iniciales se juntan ("J.K." → "jk"). El recorte a 20 candidatos solo hace dudosa la canción si puede haber dejado fuera copias suyas.
    - Tras el ajuste: las 19 que pasan a no encontradas eran de otros artistas. Quedan 23 dudosas con copia, casi todas correctas, y las erróneas ("Hit My Heart" → "Kill My Heart") siguen marcadas para revisar.
    - Duración: primera búsqueda 78 s (≈50 s de indexado con lectura de etiquetas y 2 031 candidatos analizados con 8 procesos); repetida con caché, 2,4 s.
- [ ] 11.3 Importar en Traktor Pro 4 la playlist `.nml` de una de las listas y comprobar que aparece con su nombre, en orden, y que las pistas cargan en un deck (las del disco externo y las de la carpeta de usuario). La hace el usuario; anotar el resultado y, si falla, ajustar el exportador.
- [x] 11.4 Comprobar que la búsqueda no escribe nada en la biblioteca (montajes de solo lectura) y que `./data` no contiene audio ni los archivos de lista subidos.

## Workflow follow-up

- Archivar el cambio (`openspec archive tracklist-matching`) cuando esté revisado y probado.
