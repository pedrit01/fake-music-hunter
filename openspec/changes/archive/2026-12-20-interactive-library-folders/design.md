# Design

## Context

- Hoy la biblioteca es una única raíz, `Settings.library_root` (`/music`). `paths.safe_resolve` confina las rutas relativas a esa raíz, `routes/library.py` la navega y `POST /api/jobs` recibe `{path, recursive, formats}` relativos a ella.
- `JobStore` (SQLite en `$FMH_DATA_DIR/fmh.sqlite3`) solo tiene las tablas `jobs` y `results`, creadas con `CREATE TABLE IF NOT EXISTS` al arrancar.
- Comprobado con OrbStack: `-v /Volumes:/host/Volumes:ro` y `-v $HOME:/host$HOME:ro` se leen como UID 1000 (el usuario de la imagen) y escribir da `Read-only file system`. `/Volumes` contiene un enlace simbólico ("Macintosh HD" → `/`).
- Docker no permite añadir montajes a un contenedor en marcha (ver proposal.md, Why).

## Goals / Non-Goals

**Goals:**
- Un modelo de datos y una API donde "carpeta de la biblioteca" sea una entidad con identificador, ruta del host y disponibilidad.
- Ver siempre las rutas del Mac, sin que el usuario tenga que traducir rutas del contenedor.
- Compatibilidad total con quien usa hoy `-v ...:/music:ro` y con los clientes de la API actual.

**Non-Goals:**
- Montar carpetas del host en caliente (imposible sin el socket de Docker).
- Subida archivo a archivo y detección automática de la carpeta elegida con el selector del Finder.
- Varios usuarios o permisos por carpeta: sigue siendo una app local sin login.
- Cambios en la CLI.

## Decisions

### 1. Las zonas del host se montan con su misma ruta bajo `FMH_HOST_ROOT`
El compose monta `/Volumes` en `/host/Volumes` y `$HOME` en `/host$HOME`. La ruta del host es la del contenedor sin el prefijo `/host`, así que la traducción es solo quitar o poner ese prefijo, sin tablas de equivalencias ni variables extra.
- *Alternativa:* montar con nombres cortos (`/host/discos`) y pasar un mapa `nombre=ruta` por variable de entorno. Más configuración, duplicada en el compose, y más fácil de desincronizar.
- Las "zonas de partida" que devuelve la exploración sin ruta se calculan recorriendo `FMH_HOST_ROOT` hasta encontrar carpetas con contenido. Por ejemplo, `/host/Users/pedro` se presenta como `/Users/pedro` y no como `/Users`, que solo contiene la carpeta montada. Así no hay que declararlas en otro sitio.

### 2. Montar `/Volumes` y la carpeta de usuario por defecto
Cubre los discos externos (donde suele estar una colección grande, como `/Volumes/TRAKTOR_NVME/Musica`) y las descargas de la carpeta de usuario. Se rechazan siempre las rutas con componentes ocultos (`.ssh`, `.config`…). En el primer nivel de la carpeta de usuario se ocultan y se rechazan también `Library` y `Applications`: no empiezan por punto, pero no contienen música y sí datos privados.
- *Alternativa:* solo `/Volumes`. Más restrictivo, pero obliga a editar el compose para analizar las descargas. El compose deja las dos líneas, y quitar una basta para restringirlo.

### 3. Tabla `library_folders` en el mismo SQLite
`id TEXT PRIMARY KEY, host_path TEXT UNIQUE, name TEXT, added_at TEXT`. Se crea con `CREATE TABLE IF NOT EXISTS`, como las demás, así que no hace falta un sistema de migraciones. `name` es el último componente de la ruta (`Musica`), y el usuario no lo edita en esta versión.
- Se guarda la ruta del host, no la del contenedor: si cambia `FMH_HOST_ROOT`, las carpetas siguen siendo válidas.
- La disponibilidad no se guarda: se calcula al listar (`is_dir()` de la ruta traducida). Un disco desconectado no necesita ningún evento.

### 4. `/music` como carpeta fija virtual con id `music`
No se guarda en la tabla. Se añade al listar si `library_root.is_dir()`, con `fixed: true`. `GET /api/library` y `POST /api/jobs` sin `folder_id` usan `music`, así que los clientes actuales y los tests siguen funcionando sin cambios.

### 5. API
- `GET /api/host?path=/Volumes/TRAKTOR_NVME` → `{path, parent, directories[{name, path}], audio_files}` con rutas del host. Sin `path`, devuelve las zonas de partida (`parent: null`). Responde 503 si no hay zonas montadas.
- `GET /api/library/folders` → `[{id, name, host_path, available, fixed}]`.
- `POST /api/library/folders {host_path}` → 201 con la carpeta; 400 fuera de zona u oculta; 404 si no existe; 409 si está repetida.
- `DELETE /api/library/folders/{id}` → 204; 400 si es fija; 404 si no existe.
- `GET /api/library?folder_id=&path=` y `POST /api/jobs {folder_id, path, recursive, formats}`: `path` sigue siendo relativo a la carpeta, que es lo que `safe_resolve` ya sabe confinar. `params` del trabajo guarda además `host_path` (la ruta del host analizada), que es lo que muestran el historial y el título del trabajo.
- `health` añade `host_browsing_available` y mantiene `library_available`, que pasa a ser "hay alguna carpeta disponible o hay zonas para añadir".
- Las rutas de resultados (`file_path`) siguen siendo relativas a la carpeta analizada, igual que ahora con `/music`.
- *Alternativa:* que los trabajos reciban directamente una ruta absoluta del host. Se descarta porque permitiría analizar cualquier cosa de las zonas sin "añadirla", lo que rompe el modelo de montar y desmontar que pide el usuario.

### 6. Confinamiento
Una nueva función de `paths` traduce la ruta del host a ruta del contenedor y reutiliza `safe_resolve(host_root, relativa)`. `resolve()` sigue los enlaces simbólicos, así que "Macintosh HD" → `/` queda fuera de la raíz y se rechaza. El listado ya descarta las entradas que salen de la raíz (`is_inside`), y se añade el rechazo explícito de componentes ocultos tanto en `safe_resolve` como en la traducción de rutas del host.

### 7. Interfaz
- `LibraryBrowser` se divide en `LibraryFolders` (la lista "Tus carpetas", con Explorar, Analizar y Quitar, y el botón "Añadir carpeta") y `FolderBrowser` (el navegador actual, que recibe un `folderId`).
- `FolderPickerDialog` usa un `<dialog>` nativo con `showModal()`, con lo que el foco queda atrapado, Escape cierra y el foco vuelve al botón que lo abrió. Reutiliza las migas de pan y la lista de carpetas del navegador actual con rutas del host. Durante la implementación se consulta la guía `dialog` de modern-web-guidance.
- El campo "Pegar ruta" admite rutas con espacios y la barra final que añade el Finder, y se normaliza antes de llamar a `GET /api/host`. Los errores 400 y 404 se muestran junto al campo con el texto de la API.
- Quitar una carpeta no pide confirmación (no es destructivo) y muestra un aviso: "Se ha quitado X de la biblioteca. No se ha borrado ningún archivo."

## Risks / Trade-offs

- [La web puede listar nombres de carpetas de `/Volumes` y de la carpeta de usuario] → Puerto atado a `127.0.0.1` en el compose, solo lectura, carpetas ocultas y de sistema bloqueadas, y un aviso en el README de no exponer el puerto sin un proxy con autenticación.
- [Un disco conectado después de arrancar el contenedor podría no aparecer, según cómo comparta OrbStack `/Volumes`] → Verificarlo en la implementación (tarea 6.3). Si no aparece, documentar que hay que reiniciar el contenedor (`docker compose restart`) y que la web lo indique en el aviso de "Carpeta no disponible".
- [Explorar carpetas muy grandes es lento: `describe_folder` cuenta archivos de un nivel] → Sin cambios: solo se lee un nivel por petición, igual que ahora.
- [`$HOME` no existe en otros sistemas o se llama distinto] → El compose usa `${HOME}`, que existe en macOS y Linux. En Linux, `/Volumes` no existe y Docker crearía una carpeta vacía. El compose permite cambiar la zona de discos con `FMH_DISKS_DIR` (por defecto `/Volumes`; en Linux, `/media` o `/mnt`).
- [Cambio en el compose de ejemplo: `MUSIC_DIR` deja de ser obligatoria] → Si se define, sigue montándose en `/music` y aparece como carpeta fija. Se documenta en CHANGELOG y README.

## Migration Plan

1. Al arrancar la versión nueva, la tabla `library_folders` se crea vacía. Quien tenga `/music` montado ve esa carpeta como fija y todo sigue igual.
2. Quien use el compose de ejemplo hace `docker compose up -d --build`, y quedan disponibles las zonas del host.
3. Vuelta atrás: la versión anterior ignora la tabla nueva. Los trabajos creados con `folder_id` se siguen viendo, porque `params` es JSON libre y la versión anterior muestra `path`.

## Open Questions

- Si OrbStack refleja en caliente los discos conectados después de arrancar el contenedor. No cambia el diseño, solo el texto de ayuda (ver Risks).
