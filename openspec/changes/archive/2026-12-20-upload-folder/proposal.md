# Proposal

## Why

Para analizar música desde la web hoy hay dos caminos: montar la carpeta en el contenedor (pestaña "Biblioteca") o subir archivos sueltos. Si la música está en el ordenador del usuario y no se ha montado, analizar un disco o una colección entera obliga a seleccionar los archivos uno a uno y carpeta por carpeta.

## What Changes

- La pestaña de subida pasa a llamarse "Subir archivos o carpetas" y gana un botón "Elegir carpeta" que abre el explorador nativo del navegador. Se recogen los archivos de la carpeta y de todas sus subcarpetas.
- Arrastrar una carpeta a la zona de subida también la recorre entera.
- Dentro de una carpeta, lo que no es audio (portadas, `.cue`, `.log`) y los ocultos (`.DS_Store`, `._*` de macOS) se ignoran y solo se cuentan. Los archivos sueltos se siguen validando como antes.
- La lista muestra el total de archivos y su tamaño, evita duplicados si se elige la misma carpeta dos veces y solo pinta las 100 primeras filas.
- Se limita a 1000 archivos por subida, el máximo que acepta Starlette en un formulario, con un aviso que remite a la pestaña "Biblioteca" para colecciones grandes.
- La API conserva la ruta relativa que manda el navegador ("Disco/CD1/01.flac") para mostrarla en los resultados. En disco se sigue guardando solo el nombre, en plano dentro de la carpeta de la subida.
- El historial describe la subida de una carpeta como `Subida de la carpeta "Disco" (12 archivos)`.

## Impact

- `src/web/routes/jobs.py`: `_safe_upload_name` devuelve una ruta relativa limpia en lugar de solo el nombre.
- `frontend/src/folderFiles.ts` (nuevo), `components/UploadPanel.tsx`, `api/client.ts`, `format.ts`, `pages/NewAnalysisPage.tsx`.
- No cambia ningún modelo de la API ni la CLI.
