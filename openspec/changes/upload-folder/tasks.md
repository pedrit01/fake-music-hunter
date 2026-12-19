# Tasks

Todo se ejecuta en Docker, con los comandos de `CLAUDE.md`.

## 1. API

- [x] 1.1 `_safe_upload_name` conserva la ruta relativa, descartando partes vacías, `.` y `..`; el archivo en disco usa solo el nombre.
- [x] 1.2 Tests: rutas relativas en `file_path`, `file_name` sin carpetas y archivos siempre dentro de `uploads/<job_id>/`.

## 2. Interfaz

- [x] 2.1 `folderFiles.ts`: leer un `<input webkitdirectory>` y carpetas arrastradas (`webkitGetAsEntry`, `readEntries` por tandas).
- [x] 2.2 `UploadPanel`: botones "Elegir archivos" y "Elegir carpeta", ignorar no-audio y ocultos dentro de carpetas, evitar duplicados, resumen y límite de 1000 archivos.
- [x] 2.3 Enviar la ruta relativa como nombre del archivo en el formulario.
- [x] 2.4 Historial: describir las subidas de una carpeta.

## 3. Verificación

- [x] 3.1 `pytest` y `npm run build` en Docker.
- [x] 3.2 Probar en el navegador (Playwright): elegir una carpeta con subcarpetas, portada y .DS_Store. El arrastre de carpetas queda por probar a mano.
