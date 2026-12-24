# Tasks

## 1. Lectura

- [x] 1.1 `src/tracklists/playlists.py`: lectura de NML (colección, playlist suelta e historial) con `kind` y `source_path`, nombres repetidos, `DOCTYPE` rechazado y límite de 64 MB. Verificar con tests con NML sintéticos, incluido uno generado por `to_nml`.
- [x] 1.2 Lectura de M3U/M3U8 con y sin `#EXTINF`, BOM, cp1252 y `\r\n`. Verificar con tests, incluido uno generado por `to_m3u8`.
- [x] 1.3 Inversa de `traktor_location` (disco externo, disco de arranque y unidades de Windows). Verificar con tests de ida y vuelta con `&`, tildes y `’`.

## 2. Persistencia

- [x] 2.1 Columnas `tracklists.kind` y `tracks.source_path`, con migración. Verificar con tests sobre una base anterior y que "Repetir" las conserva.

## 3. Revisión

- [x] 3.1 Localizar el archivo: ruta validada con `host_to_container` y, si falta, nombre exacto y único en el índice. Verificar con tests de los escenarios de "Localizar el archivo de cada entrada".
- [x] 3.2 Regla de cambio en `ranking.py` y cálculo del resultado. Verificar con tests de los escenarios de "Revisar el archivo de la lista".
- [x] 3.3 Dos pasadas en `tracklist_jobs.py`, fase `reviewing` y progreso. Verificar con tests: no se analizan candidatos de una canción óptima, y al cancelar lo no analizado queda pendiente.

## 4. API

- [x] 4.1 Vista previa y búsqueda con playlists y con la selección de listas; lectura en un hilo. Verificar con tests: selección, selección vacía (400), archivo dañado (400) y listas XLSX sin cambios.
- [x] 4.2 Resultado y archivo original en las canciones, y filtro por resultado. Verificar con tests, también tras una elección manual.

## 5. Exportación

- [x] 5.1 Playlist completa para las importadas, en NML, M3U8 y `.zip`, y archivo original en el listado por mejorar. Verificar con tests de "Playlist revisada" y de que las de XLSX siguen igual.

## 6. Interfaz

- [x] 6.1 Subida y elección de playlists de la colección. Verificar con `npm run build` y Playwright.
- [x] 6.2 Resultado, filtro, archivo original en la tabla y en los candidatos, y aviso de los CUE. Verificar con Playwright, también con teclado.

## 7. Verificación y documentación

- [x] 7.1 `pytest` y `npm run build` completos en Docker.
- [x] 7.2 Prueba real con la playlist "Nostalgic" (52) y después con "Full_Retro" (431): anotar resultados y tiempos, y revisar a mano 20 cambios propuestos.
  - Hecho el 24 dic 2026 con las 23 playlists (3295 entradas): 144 s la primera vez (3893 archivos analizados) y 7 s al repetir. "Nostalgic": 37 se conservan y 15 sin copia mejor. "Full_Retro": 360 se conservan, 14 cambian, 14 por revisar y 43 sin copia mejor. Los cambios se han revisado por nombre y duración, sin escucharlos.
- [ ] 7.3 Importar en Traktor una playlist revisada, **con copia de seguridad de la colección**: comprobar que las pistas que se conservan mantienen CUE y rejilla. La hace el usuario. Si se pierden, cambiar la exportación antes de publicar.
- [x] 7.4 `README.md`, `CLAUDE.md` y `CHANGELOG.md`.

## Workflow follow-up

- Archivar `tracklist-matching` antes que este cambio.
