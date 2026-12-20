# Proposal

## Why

Hoy, para analizar una carpeta en su sitio (sin subirla ni duplicar almacenamiento), hay que montarla en el contenedor al arrancarlo (`MUSIC_DIR=... docker compose up`), y para cambiarla hay que recrear el contenedor. Un usuario con su música en un disco externo (`/Volumes/TRAKTOR_NVME/Musica`) quiere elegir carpetas desde la web con un botón y un explorador, y añadirlas o quitarlas cuando quiera.

Docker no permite montar carpetas nuevas en un contenedor que ya está en marcha, y dar acceso al socket de Docker para recrearlo equivaldría a dar control total del host a la aplicación web. La solución es separar dos niveles:

- Docker monta **una sola vez**, en solo lectura, las zonas del host donde puede haber música (discos externos y carpeta de usuario).
- Dentro de ese espacio, el usuario **añade y quita carpetas de la biblioteca desde la web**. Es un montaje lógico, guardado en la base de datos.

Verificado: un contenedor de OrbStack lee `/Volumes/TRAKTOR_NVME/Musica` con `/Volumes` montado en solo lectura, y cualquier escritura falla con `Read-only file system`.

## What Changes

- **Exploración del host:** nueva API para recorrer, solo carpetas y recuento de audio, las zonas del host montadas bajo `FMH_HOST_ROOT` (`/host` por defecto). Muestra las rutas tal como son en el Mac (`/Volumes/TRAKTOR_NVME/Musica`). Las carpetas ocultas no se muestran ni se aceptan.
- **Carpetas de la biblioteca:** se añaden y se quitan por API y se guardan en SQLite, así que sobreviven a reinicios. Quitar una carpeta no borra nada del disco ni el historial. Si el disco de una carpeta está desconectado, la carpeta se marca como "no disponible" en vez de desaparecer.
- **Navegación y trabajos sobre carpetas:** la navegación y los trabajos de biblioteca pasan a referirse a una carpeta concreta (`folder_id`) más una subruta dentro de ella. El análisis siempre se hace en el sitio.
- **Compatibilidad:** si existe el montaje `/music` actual, aparece como una carpeta fija que no se puede quitar, y las peticiones sin `folder_id` siguen funcionando sobre ella. La CLI no cambia.
- **Interfaz:** la pestaña "Biblioteca" muestra "Tus carpetas" (Explorar, Analizar, Quitar) y un botón "Añadir carpeta" que abre un explorador del host en un diálogo modal. El diálogo tiene un campo para pegar una ruta copiada del Finder (⌥⌘C) y saltar a ella. Si no hay nada montado, explica cómo hacerlo.
- **docker-compose.yml:** por defecto monta `/Volumes` y la carpeta de usuario en solo lectura bajo `/host`, con la misma ruta que en el Mac, de modo que `docker compose up -d` funciona sin variables. **BREAKING (solo el compose de ejemplo):** `MUSIC_DIR` deja de ser obligatoria. Si se define, se sigue montando en `/music` como hasta ahora.

## Capabilities

### New Capabilities
- `library-folders`: exploración en solo lectura de las zonas del host montadas y gestión persistente de las carpetas que forman la biblioteca (añadir, listar, quitar, disponibilidad).

### Modified Capabilities
- `analysis-jobs`: la navegación de la biblioteca, el confinamiento de rutas y los trabajos sobre carpeta pasan a referirse a una carpeta de la biblioteca, no a una única raíz `/music`.
- `web-ui`: "Lanzar análisis de la biblioteca" pasa a trabajar con la lista de carpetas y a añadir o quitar carpetas desde un explorador del host.
- `container-runtime`: nueva variable `FMH_HOST_ROOT`, y el compose de ejemplo monta por defecto las zonas del host en solo lectura.

## Impact

- **Backend:** `src/web/settings.py` (`host_root`), `src/web/paths.py` (traducción entre rutas del host y del contenedor, rechazo de carpetas ocultas), `src/web/store.py` (tabla `library_folders`), `src/web/routes/library.py` (exploración del host y CRUD de carpetas), `src/web/routes/jobs.py` (`folder_id`), `src/web/schemas.py`, `src/web/routes/system.py` (health).
- **Frontend:** `components/LibraryBrowser.tsx` (se divide en la lista de carpetas y el navegador de una carpeta), nuevo `components/FolderPickerDialog.tsx`, `api/client.ts`, `api/types.ts`, `format.ts` (`describeSource`).
- **Despliegue:** `docker-compose.yml`, `README.md` y la spec `container-runtime`.
- **Tests:** `tests/web/` (exploración del host, carpetas, confinamiento, compatibilidad con `/music`).
- **Seguridad:** la web puede listar nombres de carpetas de las zonas montadas del host. Sigue siendo una app local (puerto atado a `127.0.0.1`, sin login), todo es de solo lectura y se bloquean las carpetas ocultas. Hay que dejarlo claro en el README.
- Sin cambios en el algoritmo de análisis ni en la CLI.
