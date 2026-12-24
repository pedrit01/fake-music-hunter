# Proposal

## Why

La búsqueda de listas (cambio `tracklist-matching`) parte de un XLSX o CSV con artistas y títulos. Pero el usuario ya tiene sus listas hechas en Traktor: su colección de Traktor 4.6.0 tiene 25 playlists con 3295 entradas, además de playlists `.nml` y `.m3u8` sueltas. Quiere saber qué canciones de esas listas son fake o de baja calidad y si en su biblioteca hay una copia mejor, sin tener que pasarlas antes a Excel.

A diferencia de un XLSX, una playlist ya dice qué archivo usa cada canción. Eso permite revisar ese archivo en concreto y proponer cambiarlo solo cuando merece la pena.

## What Changes

- **Subir playlists:** la sección "Listas" admite también `.nml` (una playlist exportada, un historial o la colección entera de Traktor), `.m3u` y `.m3u8`. No hay columnas que asignar.
- **Elegir playlists de la colección:** un `.nml` con varias playlists las muestra todas en la vista previa, y el usuario marca cuáles revisar.
- **Revisar el archivo de la lista:** se analiza primero el archivo al que apunta cada entrada. Si es óptimo, se conserva y no se busca nada más. Si no lo es, o no está, se buscan otras copias en las carpetas elegidas.
- **Resultado por canción:** se conserva, hay una copia mejor, no hay una copia mejor, o falta el archivo.
- **Playlist revisada:** se descarga con todas las canciones en su orden original y las copias mejores ya puestas. No pierde las que siguen en baja calidad.
- Las listas XLSX/CSV funcionan igual que hasta ahora.

## Capabilities

### New Capabilities
- `playlist-import`: lectura de playlists NML y M3U/M3U8, localización de sus archivos y revisión de la copia que usa cada entrada.

### Modified Capabilities
- `playlist-export`: las playlists importadas se exportan completas, no solo con las canciones óptimas.
- `web-ui`: subida de playlists, elección de playlists de una colección y resultado de la revisión.

## Impact

- **Backend:** nuevo `src/tracklists/playlists.py` (lectura), cambios en `ranking.py`, `routes/tracklists.py`, `tracklist_jobs.py` y `tracklist_store.py`, con dos columnas nuevas y su migración.
- **Frontend:** `TracklistsPage`, la vista previa, `TrackTable`, `TracklistJobPage` y los tipos de la API.
- **Dependencias:** ninguna nueva.
- **Orden:** se implementa en `feat/tracklists` y depende de `tracklist-matching`, que hay que archivar antes que este.
- **Limitaciones:** no se modifica `collection.nml` ni ningún archivo. Una copia nueva es otra pista para Traktor: **no hereda los puntos CUE, los loops ni la rejilla** de la anterior. Copiarlos queda fuera de este cambio.
