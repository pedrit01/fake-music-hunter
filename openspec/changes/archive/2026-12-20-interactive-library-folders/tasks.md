# Tasks

Todo se ejecuta en Docker, con los comandos de `CLAUDE.md`:
- Tests: `docker run --rm -v "$PWD":/app fmh-dev pytest`.
- Build del frontend: `npm run build`, en `node:22-alpine` con el volumen `fmh-node-modules`.

## 1. Rutas del host y confinamiento

- [x] 1.1 Añadir `host_root: Path = Path("/host")` a `Settings` (`FMH_HOST_ROOT`) y la propiedad `host_browsing_available`, que es verdadera si la raíz existe y tiene alguna zona. Verificar con un test de settings.
- [x] 1.2 En `src/web/paths.py`: traducir ruta del host ↔ ruta del contenedor, rechazar componentes ocultos en `safe_resolve` y bloquear `Library`/`Applications` en el primer nivel de la carpeta de usuario. Calcular las zonas de partida bajando por las carpetas con un único hijo. Verificar con tests en `tests/web/test_settings_store_paths.py`: ruta fuera de zona, `..`, ruta relativa, carpeta oculta, enlace simbólico hacia `/` (como "Macintosh HD") y zonas de partida.

## 2. Persistencia de carpetas

- [x] 2.1 Tabla `library_folders` en `JobStore` y métodos `add_folder`, `list_folders`, `get_folder` y `remove_folder`, con el error de duplicado como excepción propia. Verificar con tests: alta, duplicado, baja, y que la tabla persiste al reabrir el store sobre el mismo archivo.

## 3. API de exploración y carpetas

- [x] 3.1 `GET /api/host` con esquemas nuevos en `schemas.py` (rutas del host). Verificar con tests en `tests/web/test_api.py` usando una zona falsa en `tmp_path`: zonas de partida, listado, 400 para fuera de zona u oculta, 404 para inexistente y 503 sin zonas.
- [x] 3.2 `GET/POST/DELETE /api/library/folders`, con `/music` como carpeta fija virtual (`id="music"`, `fixed=true`) y disponibilidad calculada al listar. Verificar con tests: 201, 409, 404, 400 al quitar la fija, carpeta no disponible tras borrar su directorio, y que quitar una carpeta no toca sus archivos ni el historial.
- [x] 3.3 `GET /api/library` y `POST /api/jobs` aceptan `folder_id` (por defecto `music`). El trabajo guarda `host_path` en `params` y rechaza carpetas desconocidas (404) o no disponibles (404). Verificar que los tests actuales de `/music` pasan sin tocarlos, más tests nuevos: trabajo sobre una carpeta añadida, sin escribir audio en `data_dir`, y `host_path` visible tras quitar la carpeta.
- [x] 3.4 `GET /api/health` devuelve `host_browsing_available` y el nuevo significado de `library_available`. Verificar con un test de health.
- [x] 3.5 Documentar los endpoints nuevos en la tabla de API del `README.md` y verificar que `/docs` (OpenAPI) los muestra con descripciones en español.

## 4. Interfaz

- [x] 4.1 Actualizar `api/types.ts` y `api/client.ts` (tipos de carpeta, exploración del host, `folder_id`) y `describeSource` en `format.ts` para mostrar `host_path`. Verificar con `npm run build`.
- [x] 4.2 Separar `LibraryBrowser` en `LibraryFolders` ("Tus carpetas": Explorar, Analizar, Quitar, estado "No disponible", aviso al quitar) y `FolderBrowser` (navegación dentro de una carpeta con recursividad y formatos). Verificar con `npm run build` y a mano que analizar una subcarpeta crea el trabajo.
- [x] 4.3 Consultar la guía `dialog` de modern-web-guidance (en Docker) y crear `FolderPickerDialog` con `<dialog>` y `showModal()`: zonas de partida, migas de pan, "Añadir esta carpeta", "Cancelar" y Escape devolviendo el foco. Verificar con Playwright: añadir `/Volumes/...`, cerrar con Escape y el foco en "Añadir carpeta".
- [x] 4.4 Campo "Pegar ruta" en el diálogo, que normaliza espacios y la barra final y muestra los errores 400/404 junto al campo con `aria-describedby`. Verificar con Playwright: ruta válida, ruta fuera de zona y ruta inexistente.
- [x] 4.5 Aviso sin biblioteca ni zonas, con las líneas del compose que hay que añadir. Verificar arrancando la API sin montajes y comprobando el aviso.

## 5. Despliegue y documentación

- [x] 5.1 `docker-compose.yml`: montar `${FMH_DISKS_DIR:-/Volumes}` y `${HOME}` en solo lectura bajo `/host` con su misma ruta, hacer `MUSIC_DIR` opcional y mantener el puerto en `127.0.0.1`. Verificar con `docker compose config` y `docker compose up -d`, viendo el disco externo en la web.
- [x] 5.2 `README.md`: nueva sección "Añadir tus carpetas desde la web", aviso de seguridad, `FMH_HOST_ROOT` en la tabla de variables y nota para Linux (`FMH_DISKS_DIR=/media`). Actualizar `CLAUDE.md` (arquitectura: carpetas de la biblioteca, `FMH_HOST_ROOT`) y `CHANGELOG.md`. Verificar que los comandos documentados funcionan tal cual.

## 6. Verificación integrada

- [x] 6.1 `pytest` completo y `npm run build` en Docker, sin fallos.
- [x] 6.2 Prueba de extremo a extremo con Playwright contra el compose real: añadir `/Volumes/TRAKTOR_NVME/Musica`, analizar una subcarpeta en su sitio, comprobar que `./data` no contiene audio, quitar la carpeta y ver que el historial conserva la ruta.
- [x] 6.3 Comprobar si un disco conectado después de arrancar el contenedor aparece sin reiniciar, y ajustar el texto de ayuda de "No disponible" según el resultado.

## Workflow follow-up

- Archivar el cambio (`openspec archive`) cuando esté revisado y probado.
