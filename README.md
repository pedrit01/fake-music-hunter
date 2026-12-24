# 🎵 Fake Music Hunter

[![Versión](https://img.shields.io/github/v/release/pedrit01/fake-music-hunter?label=versi%C3%B3n)](https://github.com/pedrit01/fake-music-hunter/releases)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ED?logo=docker&logoColor=white)](https://github.com/pedrit01/fake-music-hunter/pkgs/container/fake-music-hunter)
[![Python 3.13+](https://img.shields.io/badge/python-3.13+-blue.svg)](https://www.python.org/downloads/)
[![Tests](https://img.shields.io/badge/tests-277%20passing-brightgreen.svg)](tests/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Detecta archivos de audio falsos o "upscaleados" mediante análisis espectral: FLAC y WAV que en realidad vienen de un MP3, o MP3 etiquetados a 320 kbps que se codificaron a menos calidad.

Se usa desde el **navegador** (interfaz web en Docker), desde la **línea de comandos** o a través de una **API HTTP**. Las tres comparten el mismo motor de análisis, así que clasifican exactamente igual.

**📖 Documentación**: [Algoritmo](ALGORITHM.md) · [Validación con Spek](TESTING.md) · [Changelog](CHANGELOG.md) · [Contribuir](CONTRIBUTING.md) · [Publicar una versión](BUILD_RELEASE.md)

## 📑 Contenido

- [Qué detecta](#-qué-detecta)
- [Inicio rápido](#-inicio-rápido)
- [Interfaz web](#-interfaz-web)
- [Listas de canciones y playlists de Traktor](#-listas-de-canciones-y-playlists-de-traktor)
- [Docker](#-docker)
- [Línea de comandos (CLI)](#-línea-de-comandos-cli)
- [API HTTP](#-api-http)
- [Arquitectura](#-arquitectura)
- [Cómo funciona el análisis](#-cómo-funciona-el-análisis)
- [Desarrollo](#-desarrollo)
- [Licencia](#-licencia)

## 🔍 Qué detecta

| Clasificación | Significado |
|---------------|-------------|
| ✅ **Legítimo** | El espectro corresponde al formato y bitrate declarados |
| ❌ **Fake** | Conversión desde un formato de menor calidad (por ejemplo, un FLAC hecho a partir de un MP3 de 128 kbps) |
| ⚠️ **Sospechoso** | Indicios de conversión que conviene revisar a mano, por ejemplo con [Spek](https://www.spek.cc/) |
| 🚫 **Error** | El archivo no se pudo leer o analizar |

- **FLAC y WAV**: busca contenido real por encima de 20 kHz y mide la presencia espectral entre 18 y 22 kHz. Un archivo convertido desde MP3 pierde esa banda.
- **MP3**: compara la frecuencia de corte con la que corresponde al bitrate declarado (128, 192, 256 o 320 kbps).
- **No modifica nada**: solo lee los archivos. En Docker, la música se monta en solo lectura.

## 🚀 Inicio rápido

Solo necesitas [Docker](https://docs.docker.com/get-docker/). La imagen está publicada en GitHub Container Registry para `linux/amd64` y `linux/arm64` (PC, servidores, Mac con Apple Silicon, Raspberry Pi 4/5):

```bash
docker run -d --name fake-music-hunter -p 127.0.0.1:8000:8000 \
  -v "/ruta/a/tu/musica":/music:ro \
  -v fmh-data:/data \
  ghcr.io/pedrit01/fake-music-hunter:2.5.0
```

Abre **http://localhost:8000**, elige una carpeta de tu biblioteca y pulsa "Analizar".

Para elegir las carpetas desde la web, y para usar las [listas y playlists](#-listas-de-canciones-y-playlists-de-traktor), monta tus discos bajo `/host` en lugar de `/music`: ver [Añadir tus carpetas desde la web](#añadir-tus-carpetas-desde-la-web).

Otras formas de usarlo:

| Forma | Para quién | Dónde |
|-------|-----------|-------|
| **Interfaz web en Docker** | Uso normal, cualquier sistema | [Docker](#-docker) |
| **CLI dentro de Docker** | Scripts y reportes CSV/JSON sin instalar Python | [Modo CLI](#modo-cli-en-docker) |
| **Ejecutable de Windows** | CLI en Windows sin Python ni Docker | [Ejecutable de Windows](#ejecutable-de-windows) |
| **Código fuente** | Desarrollo | [Desarrollo](#-desarrollo) |

## 🌐 Interfaz web

- **Tus carpetas**: añade carpetas de tus discos o de tu carpeta de usuario con un explorador (o pegando la ruta copiada del Finder) y quítalas cuando quieras. Se analizan en su sitio, sin copiarlas ni subirlas, y la lista se conserva entre reinicios. Ver [Añadir tus carpetas desde la web](#añadir-tus-carpetas-desde-la-web).
- **Analizar la biblioteca**: navega por cualquiera de tus carpetas, mira cuántos archivos hay de cada formato y lanza el análisis de una subcarpeta, con o sin subcarpetas y eligiendo los formatos.
- **Subir archivos sueltos**: arrastra y suelta MP3, FLAC o WAV. Se validan el formato y el tamaño antes de subirlos y se borran al terminar el análisis.
- **Progreso en vivo**: el contador y la barra avanzan solos, y el título de la pestaña muestra el porcentaje (`45 % · Analizando…`), así que puedes seguirlo desde otra pestaña. Se puede cancelar y lo ya analizado se conserva.
- **Problemas primero**: los resultados salen ordenados por gravedad (Fake → Sospechoso → Error → Legítimo). Puedes filtrar por "Solo problemas", clasificación o formato, buscar por nombre y ordenar por cualquier columna. La ordenación se aplica a todos los resultados, no solo a la página visible.
- **Detalle de cada archivo**: motivo de la clasificación y todas las métricas (bitrate, frecuencia de corte, presencia espectral, energía en altas frecuencias, rango dinámico…).
- **Reportes CSV y JSON**, con el mismo formato que la CLI.
- **Listas**: sube tus listas de canciones (XLSX o CSV), encuentra la mejor copia de cada una en tus carpetas y descarga la playlist de Traktor y el listado de lo que falta. También revisa las playlists que ya tienes en Traktor o en M3U. Ver [Listas de canciones y playlists de Traktor](#-listas-de-canciones-y-playlists-de-traktor).
- **Historial** de análisis y búsquedas de listas, que se conserva entre reinicios.
- **Accesible y adaptada**: modo claro y oscuro, móvil, uso con teclado, lector de pantalla y "reducir movimiento".

## 🎚️ Listas de canciones y playlists de Traktor

En la sección **Listas** subes una o varias listas de canciones, y la aplicación busca cada canción en tus carpetas, se queda con la mejor copia y genera una playlist de Traktor con las que tienen calidad óptima.

1. **Sube las listas**: archivos `.xlsx` (una lista por hoja) o `.csv` (con `;` o `,`, también el CSV de Excel en español). La cabecera puede estar en cualquiera de las primeras filas, aunque antes haya una fila de título. Se reconocen las columnas `Artista`/`Artist`, `Tema`/`Título`/`Title`/`Track` y `Versión`/`Mix`/`Remix`, o una sola columna `Tema y versión` con la versión entre paréntesis: `Heroes (DJ Juanma Remix)`. Las demás columnas se conservan como información de la canción.
2. **Revisa la vista previa**: de cada lista ves las canciones, las filas ignoradas y las columnas asignadas. Si alguna está mal, o la hoja no tiene una cabecera reconocible, elige la fila de cabecera y las columnas en los desplegables.
3. **Elige dónde buscar**: una o varias de las carpetas que has añadido desde el host. La carpeta fija `/music` no sirve, porque la playlist necesita la ruta de cada archivo en el Mac.
4. **Busca**: se recorren las carpetas (solo `.mp3`, `.flac` y `.wav`), se emparejan los nombres de archivo, sus carpetas y sus etiquetas con cada canción, y se analizan solo los candidatos. Los análisis se guardan: si repites la búsqueda, solo se analizan los archivos nuevos o cambiados.

**Coincidencia.** No importan las mayúsculas, las tildes, la puntuación, `_` en lugar de espacios, los números de pista o de cara (`101_`, `B2.`), los sufijos `(2)` ni `feat.`/`ft.`/`&`/`vs`. Un remix con nombre es otra canción: si la lista pide `My Way (DJ Juanma Remix)`, solo vale esa versión, y si no pide versión, los remixes con nombre no cuentan, salvo los de los propios artistas de la lista. Si solo tienes otras versiones, se ofrecen como candidatas para que elijas tú. Las indicaciones neutras (`Original Mix`, `Extended Mix`, `Remastered`, `Radio Edit`, el año) no impiden la coincidencia. Si no está claro (sin artista en el archivo, títulos muy parecidos, demasiados candidatos), la canción queda **por revisar**.

**Mejor copia.** De todas las copias se elige por este orden: clasificación (legítimo, sospechoso, fake, error), WAV o FLAC antes que MP3, más bitrate en MP3, más frecuencia de corte y, por último, más duración.

**Estados.** Una canción es **óptima** si su copia es legítima y es WAV, FLAC o un MP3 de 320 kbps. Es de **baja calidad** si la copia es sospechosa, fake, un MP3 de menos bitrate o no se pudo analizar, y **no encontrada** si no hay ninguna copia. En la tabla puedes desplegar cada canción, ver todos sus candidatos con sus métricas y elegir otra copia o indicar que ninguna es la canción. La elección se conserva si repites la búsqueda.

**Descargas.**
- Playlist de Traktor (`.nml`) y `.m3u8` de cada lista, con las canciones óptimas en el orden de la lista, o todas juntas en un `.zip`. Las playlists revisadas se descargan completas (ver más abajo).
- Listado de **canciones por mejorar** (baja calidad y no encontradas) en `.xlsx` o `.csv`, con el motivo y la copia actual, para buscar mejores versiones.
- Las playlists se generan al descargarlas, así que incluyen las elecciones que hayas hecho.

**Revisar playlists que ya tienes.** En la misma sección puedes subir playlists de Traktor (`.nml`) o `.m3u`/`.m3u8`. También vale tu `collection.nml` entera, hasta 64 MB: marca qué playlists quieres revisar. La aplicación solo lee el archivo que subes y nunca escribe en tu colección.

Primero se analiza el archivo que usa cada canción, y solo si no es óptimo se buscan otras copias. Cada canción acaba con uno de estos resultados:

| Resultado | Qué significa | Qué lleva la playlist revisada |
|---|---|---|
| Se conserva | Tu archivo ya es óptimo | Tu archivo |
| Hay una copia mejor | Otra copia segura, de mejor calidad y de la misma duración (±10 s) | La copia mejor |
| Posible copia mejor, por revisar | La otra copia dura distinto o la coincidencia es dudosa: puede ser un radio edit u otro remix | Tu archivo, hasta que elijas |
| No hay una copia mejor | Tu archivo no es óptimo, pero no hay nada mejor | Tu archivo |
| Falta el archivo | No está en su ruta ni hay otro único con el mismo nombre | Otra copia si la coincidencia es segura; si no, nada |

La playlist se descarga con el nombre original y "(revisada)". Las canciones que cambian de archivo son pistas nuevas para Traktor, así que llegan **sin tus puntos CUE ni tu rejilla**. Las que no cambian se importan con su misma ruta, pero todavía no se ha comprobado si Traktor conserva sus CUE: haz una copia de seguridad de la colección antes de importar.

**Importar en Traktor Pro 4.** En el navegador de Traktor, clic derecho en "Playlists" → "Import Playlist" y elige el `.nml`. Las pistas de un disco externo usan el nombre del disco como volumen (`/Volumes/TRAKTOR_NVME/...` → `TRAKTOR_NVME`), y las de tu carpeta de usuario, el del disco de arranque ("Macintosh HD", que se lee del montaje `/Volumes`).

**Limitaciones.**
- Los archivos `.m4a` y `.aiff` no se buscan, porque el análisis no los admite. Una canción que solo tengas en esos formatos sale como no encontrada.
- Las rutas de la playlist son las del Mac, así que las playlists solo sirven en el Mac cuyas carpetas se han montado. Con un host que no sea macOS no se han probado.

## 🐳 Docker

La imagen incluye la interfaz web, la API y la CLI. No hace falta instalar Python, ffmpeg ni Node.

> ⚠️ **La aplicación no tiene autenticación.** Los ejemplos publican el puerto solo en `127.0.0.1` (tu equipo). No lo expongas a tu red o a Internet sin un proxy inverso con autenticación.

### Imagen publicada

```bash
docker pull ghcr.io/pedrit01/fake-music-hunter:2.5.0

docker run -d --name fake-music-hunter -p 127.0.0.1:8000:8000 \
  -v "/ruta/a/tu/musica":/music:ro \
  -v fmh-data:/data \
  ghcr.io/pedrit01/fake-music-hunter:2.5.0
```

Hay una etiqueta por versión (`2.5.0`) y `latest`. Para actualizar, descarga la etiqueta nueva, borra el contenedor (`docker rm -f fake-music-hunter`) y vuelve a crearlo: el historial sigue en el volumen `fmh-data`.

### Con Docker Compose

`docker-compose.yml` es un despliegue de ejemplo que construye la imagen desde el código. Clona el repositorio, opcionalmente en una versión concreta (las etiquetas están en [Releases](https://github.com/pedrit01/fake-music-hunter/releases)):

```bash
git clone https://github.com/pedrit01/fake-music-hunter.git
cd fake-music-hunter
git checkout Version-2.5.0   # opcional: fija la versión

docker compose up -d
```

La primera vez construye la imagen, lo que tarda unos minutos. Después abre http://localhost:8000 y añade tus carpetas desde la pestaña "Biblioteca" (ver la sección siguiente). El historial y la lista de carpetas se guardan en `./data`. Para pararlo, `docker compose down`. Para actualizar:

```bash
git pull
docker compose up -d --build
```

Si prefieres la forma clásica, con una única carpeta fija, define `MUSIC_DIR`: se monta en `/music` y aparece en la web como una carpeta que no se puede quitar. `MUSIC_DIR` ya no es obligatoria.

```bash
MUSIC_DIR="/ruta/a/tu/musica" docker compose up -d
```

Sin Git, descarga el ZIP del código fuente desde la página de la release.

### Añadir tus carpetas desde la web

Docker no permite montar carpetas nuevas en un contenedor que ya está en marcha. Por eso el `docker-compose.yml` monta **una sola vez**, en solo lectura, las zonas donde puede haber música: tus discos externos (`/Volumes`) y tu carpeta de usuario (`$HOME`). Se montan bajo `/host` con la misma ruta que en tu equipo, así que la web muestra las rutas reales, como `/Volumes/Disco/Musica`.

Dentro de esas zonas eliges desde la web qué carpetas forman tu biblioteca:

1. En la pestaña **Biblioteca**, pulsa **Añadir carpeta**.
2. Navega hasta la carpeta, o pega su ruta en **Pegar ruta** (en el Finder, selecciónala y pulsa ⌥⌘C) y pulsa **Ir**.
3. Pulsa **Añadir esta carpeta**. Aparece en **Tus carpetas**, donde puedes explorarla, analizarla entera o analizar una subcarpeta.

**Quitar** una carpeta solo la saca de la lista: no borra ningún archivo ni los análisis ya hechos, y el historial sigue mostrando su ruta. Si desconectas el disco de una carpeta, aparece como "No disponible" hasta que lo vuelvas a conectar, sin reiniciar nada.

Las carpetas ocultas (`.ssh`, `.config`…) y las carpetas `Library` y `Applications` de tu carpeta de usuario no se muestran ni se pueden añadir.

> ⚠️ **Seguridad.** Con estos montajes, cualquiera que pueda abrir la web puede ver los nombres de las carpetas de tus discos y de tu carpeta de usuario (nunca modificarlas: todo es de solo lectura). Por eso el compose publica el puerto solo en `127.0.0.1`. No lo expongas a tu red sin un proxy inverso con autenticación. Si no quieres que se pueda explorar alguna zona, borra su línea en `volumes:`.

**En Linux**, los discos externos suelen estar en `/media` o `/mnt`, y `/Volumes` no existe (Docker crearía una carpeta vacía). Indica dónde están con `FMH_DISKS_DIR`:

```bash
FMH_DISKS_DIR=/media docker compose up -d
```

Con `docker run`, monta tú mismo las zonas con la misma ruta bajo `/host`:

```bash
docker run -d --name fake-music-hunter -p 127.0.0.1:8000:8000 \
  -v /Volumes:/host/Volumes:ro -v "$HOME":"/host$HOME":ro \
  -v fmh-data:/data \
  ghcr.io/pedrit01/fake-music-hunter:2.5.0
```

### Construir la imagen

Desde la carpeta del repositorio:

```bash
docker build -t fake-music-hunter .
docker buildx build --platform linux/amd64,linux/arm64 -t fake-music-hunter .   # las dos arquitecturas
```

### Modo CLI en Docker

El mismo contenedor ejecuta la CLI con `cli` seguido de sus [opciones](#opciones). Monta una carpeta escribible en `/data` para guardar los reportes:

```bash
docker run --rm -v "/ruta/a/tu/musica":/music:ro -v "$PWD/output":/data \
  ghcr.io/pedrit01/fake-music-hunter:2.5.0 cli -p /music -o /data/reporte.csv -j /data/reporte.json
```

### Volúmenes

| Ruta en el contenedor | Uso |
|-----------------------|-----|
| `/host/...` | Zonas del host que se pueden explorar desde la web para añadir carpetas, montadas con su misma ruta (`/Volumes` en `/host/Volumes`). Siempre en solo lectura (`:ro`) |
| `/music` | Opcional: biblioteca clásica, que aparece como carpeta fija. Móntala siempre en solo lectura (`:ro`); la aplicación nunca escribe en ella |
| `/data` | Base de datos con el historial, la lista de carpetas, las búsquedas de listas y los análisis guardados, subidas temporales y, en modo CLI, los reportes. Si la borras, los análisis se pueden repetir, pero pierdes las carpetas añadidas y las copias elegidas a mano |

### Configuración

Se pasa con `-e VARIABLE=valor` en `docker run` o en la sección `environment` de `docker-compose.yml`.

| Variable | Por defecto | Descripción |
|----------|-------------|-------------|
| `FMH_LIBRARY_ROOT` | `/music` | Carpeta de música fija que se puede navegar y analizar (solo lectura). Solo aparece si existe |
| `FMH_HOST_ROOT` | `/host` | Carpeta del contenedor bajo la que están montadas las zonas del host que se pueden explorar |
| `FMH_DATA_DIR` | `/data` | Carpeta escribible: base de datos de trabajos y subidas temporales |
| `FMH_PORT` | `8000` | Puerto del servicio dentro del contenedor |
| `FMH_WORKERS` | `min(2, CPUs)` | Archivos que se analizan a la vez |
| `FMH_MAX_UPLOAD_MB` | `500` | Tamaño máximo de cada archivo subido |
| `FMH_RETENTION_DAYS` | `30` | Días que se conservan los análisis terminados |

### Permisos (UID/GID)

El contenedor no se ejecuta como root, sino con el usuario `app` (UID 1000). Necesita **leer** `/music` y **escribir** en `/data`:

- Con Docker Desktop u OrbStack en macOS, los permisos se traducen solos.
- Con un volumen con nombre (como `fmh-data`), Docker lo crea con los permisos correctos.
- En Linux, con una carpeta del host como `./data`, si tu usuario no es el 1000 ejecuta el contenedor con tu UID/GID: `--user "$(id -u):$(id -g)"` en `docker run`, o descomenta `user:` en `docker-compose.yml`. Crea antes la carpeta (`mkdir data`) para que sea tuya y no de root.

### Memoria

Cada archivo que se analiza a la vez ocupa un proceso de unos 200-300 MB de RAM. Sube `FMH_WORKERS` si tienes RAM y núcleos de sobra (por ejemplo, `4` con 2 GB libres) o bájalo a `1` en máquinas pequeñas como una Raspberry Pi.

## 💻 Línea de comandos (CLI)

La CLI analiza una carpeta, muestra el resultado en la consola y, si se pide, guarda reportes CSV y JSON. Se puede ejecutar de tres formas:

```bash
# Con Docker (ver "Modo CLI en Docker")
docker run --rm -v "/ruta/a/tu/musica":/music:ro ghcr.io/pedrit01/fake-music-hunter:2.5.0 cli -p /music

# Con el ejecutable de Windows (ver "Ejecutable de Windows")
.\fake-music-hunter.exe -p "C:\Music"

# Desde el código fuente (ver Desarrollo)
python -m src.main -p "/ruta/a/tu/musica"
```

### Opciones

| Opción | Descripción | Ejemplo |
|--------|-------------|---------|
| `-p, --path` | Carpeta a analizar (obligatoria) | `-p "C:\Music"` |
| `--recursive / --no-recursive` | Incluir subcarpetas (por defecto, sí) | `--no-recursive` |
| `-f, --formats` | Formatos a analizar; se puede repetir. Por defecto, todos | `-f flac -f mp3` |
| `-o, --output` | Guardar el reporte CSV | `-o reporte.csv` |
| `-j, --json` | Guardar el reporte JSON | `-j reporte.json` |
| `-v, --verbose` | Mostrar el detalle de todos los archivos, no solo los problemas | `-v` |
| `--version` | Mostrar la versión | |
| `--help` | Mostrar la ayuda | |

### Ejemplo de salida

```
Fake Music Hunter v2.5.0
══════════════════════════════════════════════════

📁 Escaneando: C:\Music\Albums
   Archivos encontrados: 77

[X] FAKE: Oxygene (Hard Rave Version).flac
   • Bitrate: 998 kbps
   • Frecuencia de corte: 16000.0 Hz
   • Presencia espectral (18-22kHz): 0.0%
   • Sin contenido espectral en altas frecuencias - conversión desde MP3 de baja calidad

[!] SUSPICIOUS: Flying Free.flac
   • Presencia espectral 17.7% moderada - posible conversión de alta calidad

══════════════════════════════════════════════════

RESUMEN:
   Total analizado: 77
   [OK] Legitimos: 66 (85.7%)
   [X] Fake: 2 (2.6%)
   [!] Sospechosos: 8 (10.4%)
   [ERR] Errores: 1 (1.3%)
```

Los marcadores `[OK]`, `[X]`, `[!]` y `[ERR]` son ASCII a propósito, para que se vean bien en la consola de Windows.

## 🔌 API HTTP

El servicio web expone una API REST (FastAPI) para lanzar análisis desde otras herramientas. Los análisis se ejecutan en segundo plano y el progreso se puede seguir en tiempo real. La documentación interactiva (OpenAPI) está en `http://localhost:8000/docs`.

| Método | Ruta | Descripción |
|--------|------|-------------|
| GET | `/api/health` | Estado del servicio, versión, si hay biblioteca (`library_available`) y si se pueden explorar las zonas del host (`host_browsing_available`) |
| GET | `/api/host?path=<ruta del host>` | Explora las zonas del host montadas, con rutas del Mac (`/Volumes/Disco/Musica`). Sin `path`, devuelve las zonas de partida |
| GET | `/api/library/folders` | Carpetas de la biblioteca con su disponibilidad; `/music`, si está montada, aparece como carpeta fija (`id: "music"`) |
| POST | `/api/library/folders` | Añade una carpeta del host: `{"host_path": "/Volumes/Disco/Musica"}`. 400 fuera de las zonas u oculta, 404 si no existe, 409 si ya está |
| DELETE | `/api/library/folders/{id}` | Quita una carpeta de la biblioteca. No borra archivos ni análisis |
| GET | `/api/library?folder_id=<id>&path=<carpeta>` | Subcarpetas y número de archivos de audio de una carpeta de la biblioteca (`folder_id` por defecto: `music`) |
| POST | `/api/jobs` | Analiza una carpeta en su sitio: `{"folder_id": "<id>", "path": "Albums/2024", "recursive": true, "formats": ["flac"]}` |
| POST | `/api/jobs/upload` | Analiza archivos subidos (`multipart/form-data`, campo `files`) |
| GET | `/api/jobs` | Historial de análisis (`offset`, `limit`) |
| GET | `/api/jobs/{id}` | Estado y progreso: `queued`, `running`, `completed`, `failed` o `cancelled` |
| GET | `/api/jobs/{id}/results` | Resultados paginados (`offset`, `limit`), filtrables por `classification` (uno o varios valores), `format` y `q` (nombre), y ordenables con `sort` y `order` |
| GET | `/api/jobs/{id}/events` | Progreso en tiempo real (Server-Sent Events: `progress` y `done`) |
| GET | `/api/jobs/{id}/report.csv` · `report.json` | Descarga del reporte (mismo formato que la CLI) |
| POST | `/api/jobs/{id}/cancel` | Cancela un análisis en curso; los resultados ya obtenidos se conservan |
| POST | `/api/tracklists/preview` | Vista previa de listas `.xlsx`/`.csv` y playlists `.nml`/`.m3u`/`.m3u8` (`multipart/form-data`, campo `files`; `mappings` opcional en JSON para cambiar las columnas). No guarda nada |
| POST | `/api/tracklist-jobs` | Busca las listas en carpetas añadidas (`files`, `folder_ids`, `mappings` y, para elegir playlists, `playlists`). 400 con la carpeta fija `/music` o listas no válidas, 404 con carpetas desconocidas o no disponibles |
| POST | `/api/tracklist-jobs/{id}/rerun` | Repite una búsqueda con las mismas listas y carpetas, conservando las elecciones manuales |
| GET | `/api/tracklist-jobs/{id}/lists` | Listas de una búsqueda con su recuento por estado y, en las playlists, por resultado |
| GET | `/api/tracklist-jobs/{id}/tracks` | Canciones con la copia elegida, filtrables por `list`, `state` (uno o varios), `review` y `outcome` (`keep`, `replace`, `review`, `no_better`, `missing`), paginadas |
| GET | `/api/tracklist-jobs/{id}/tracks/{lista}/{posición}` | Una canción con sus candidatos y su análisis |
| PUT | `/api/tracklist-jobs/{id}/tracks/{lista}/{posición}/choice` | Elige la copia: `{"host_path": "..."}`, `{"none": true}` (ninguna) o `{"auto": true}` |
| GET | `/api/tracklist-jobs/{id}/playlists/{lista}.nml` · `.m3u8` | Playlist de Traktor o M3U8: las canciones óptimas de una lista, o todas las que tienen archivo si es una playlist revisada |
| GET | `/api/tracklist-jobs/{id}/playlists.zip?format=nml` | Todas las playlists en un `.zip` (`format`: `nml` o `m3u8`) |
| GET | `/api/tracklist-jobs/{id}/report.csv` · `report.xlsx` | Listado de canciones en baja calidad o no encontradas |

**Filtrar y ordenar resultados.** `classification` se puede repetir para pedir varias clasificaciones a la vez. `sort` ordena todos los resultados en el servidor, antes de paginar:

- Valores de `sort`: `severity` (fake → suspicious → error → legitimate), `file_name`, `format`, `bitrate`, `cutoff_frequency` o `spectral_presence`.
- `order` puede ser `asc` (por defecto) o `desc`. Los valores ausentes quedan siempre al final.
- Sin `sort`, los resultados salen en el orden en que se analizaron.
- Un valor no admitido devuelve un error 422 que indica los valores válidos.

```bash
# Solo los problemas, los más graves primero
curl "http://localhost:8000/api/jobs/<id>/results?classification=fake&classification=suspicious&classification=error&sort=severity"

# Frecuencias de corte más bajas primero
curl "http://localhost:8000/api/jobs/<id>/results?sort=cutoff_frequency&order=asc&limit=20"
```

Las rutas de la biblioteca son siempre relativas a su raíz; cualquier ruta que intente salir de ella (`..`, rutas absolutas o enlaces simbólicos) se rechaza.

## 🏗️ Arquitectura

```mermaid
flowchart LR
    subgraph Contenedor Docker
        SPA["Interfaz web<br/>React + TypeScript"] -->|HTTP / SSE| API["API FastAPI<br/>src/web"]
        API --> JOBS["Gestor de trabajos<br/>pool de procesos"]
        API --> TL["Listas<br/>src/tracklists"]
        API <--> DB[("SQLite<br/>/data")]
        JOBS --> CORE
        CLI["CLI<br/>src/main.py"] --> CORE["Núcleo de análisis<br/>src/core"]
        CORE --> AN["analyzer + detector"]
    end
    MUSIC[("Biblioteca<br/>/music (solo lectura)")] --> AN
```

- **Núcleo compartido (`src/core`)**: `analyze_file` analiza un archivo y devuelve un `AnalysisResult`; nunca lanza excepciones, los fallos se convierten en resultados `error`. La CLI y la web lo usan igual, por eso coinciden siempre. Los exportadores CSV/JSON también son comunes.
- **Análisis (`analyzer.py`, `detector.py`)**: carga los primeros 30 segundos con librosa, calcula el espectro (STFT) y aplica las reglas de cada formato.
- **API (`src/web`)**: cada análisis es una tarea en segundo plano que reparte los archivos entre un pool de procesos, con como mucho `FMH_WORKERS` a la vez. Guarda cada resultado en SQLite según llega y publica el progreso por Server-Sent Events. Al arrancar, los análisis que quedaron a medias se marcan como fallidos, y una limpieza periódica borra subidas huérfanas y análisis antiguos.
- **Listas (`src/tracklists`)**: lectura de XLSX/CSV y de playlists NML/M3U, normalización de nombres, coincidencia, elección de la mejor copia y exportación (NML, M3U8, CSV, XLSX). No depende de la parte web; la búsqueda la ejecuta el mismo gestor de trabajos que los análisis, con un índice de archivos y una caché de análisis en SQLite.
- **Interfaz (`frontend/`)**: aplicación de una sola página que sirve la propia API; no hay otro servidor. Sigue el progreso por SSE y, si la conexión falla, consulta cada 2 segundos.
- **CLI (`src/main.py`)**: no importa nada de la parte web, así que el ejecutable de Windows no incluye FastAPI.

## 🔬 Cómo funciona el análisis

### FLAC y WAV: algoritmo híbrido

```
¿Hay contenido por encima de 20 kHz?
  ├─ SÍ → ✅ LEGÍTIMO (un MP3 nunca conserva esa banda)
  └─ NO → presencia espectral en 18-22 kHz (% de la banda con energía)
            > 30 %  → ✅ LEGÍTIMO
           15-30 %  → ✅ LEGÍTIMO si la energía es suficiente; si no, ⚠️ SOSPECHOSO
            5-15 %  → ⚠️ SOSPECHOSO
             < 5 %  → ❌ FAKE si el corte está por debajo de 16,5 kHz; si no, ⚠️ SOSPECHOSO
```

### MP3

Cada bitrate tiene un corte esperado (320 kbps → ~20 kHz, 256 → 19,5 kHz, 192 → 18 kHz, 128 → 16 kHz). Si la frecuencia de corte real está claramente por debajo de la que corresponde al bitrate declarado, el archivo se codificó a menos calidad y después se volvió a codificar.

### Métricas

| Métrica | Qué mide |
|---------|----------|
| Contenido por encima de 20 kHz | Detección rápida y definitiva de lossless auténtico |
| Presencia espectral (18-22 kHz) | Porcentaje de la banda alta con energía real; más fiable que el corte por sí solo |
| Frecuencia de corte | Dónde cae la energía del espectro |
| Energía en altas frecuencias | Confirma la presencia espectral |
| Rango dinámico | Diferencia entre partes suaves y fuertes (dB) |

En pruebas con 77 FLAC reales, el algoritmo híbrido de la v2.0 redujo los falsos positivos y los errores respecto a la v1.0: ver [CHANGELOG](CHANGELOG.md). Para la explicación completa, con diagramas y pseudocódigo, ver [ALGORITHM.md](ALGORITHM.md). Para comprobar un resultado a mano con un espectrograma, ver [TESTING.md](TESTING.md).

## 🛠️ Desarrollo

Todo se puede desarrollar y probar con Docker, sin instalar Python ni Node en tu equipo.

```bash
git clone https://github.com/pedrit01/fake-music-hunter.git
cd fake-music-hunter

# Imagen de desarrollo con las dependencias (el código se monta en /app)
docker build -f docker/dev.Dockerfile -t fmh-dev .

# Tests
docker run --rm -v "$PWD":/app fmh-dev pytest
docker run --rm -v "$PWD":/app fmh-dev pytest --cov=src --cov-report=term-missing

# CLI desde el código
docker run --rm -v "$PWD":/app -v "/ruta/a/tu/musica":/music:ro fmh-dev python -m src.main -p /music -v

# API desde el código (http://localhost:8000/docs)
docker run --rm -p 127.0.0.1:8000:8000 -v "$PWD":/app -v "/ruta/a/tu/musica":/music:ro \
  -e FMH_DATA_DIR=/tmp/fmh-data fmh-dev uvicorn src.web.app:create_app --factory --host 0.0.0.0 --port 8000

# Compilar la interfaz (node_modules vive en un volumen de Docker)
docker run --rm -v "$PWD/frontend":/app -v fmh-node-modules:/app/node_modules -w /app node:22-alpine npm install
docker run --rm -v "$PWD/frontend":/app -v fmh-node-modules:/app/node_modules -w /app node:22-alpine npm run build
```

Para desarrollar la interfaz con recarga en caliente, ver [frontend/README.md](frontend/README.md).

Sin Docker, con Python 3.13 y un entorno virtual: `pip install -r requirements-dev.txt` y después `pytest` o `python -m src.main -p <carpeta>`. Las dependencias van por capas: `requirements.txt` (CLI) ← `requirements-web.txt` (API) ← `requirements-dev.txt` (tests).

### Estructura del proyecto

```
fake-music-hunter/
├── src/
│   ├── main.py          # CLI
│   ├── core/            # Núcleo compartido: análisis de un archivo, resultado y reportes CSV/JSON
│   ├── web/             # API FastAPI: trabajos, SQLite, rutas seguras, subidas, limpieza
│   ├── tracklists/      # Listas y playlists: lectura, coincidencia, mejor copia y exportación
│   ├── analyzer.py      # Análisis espectral (STFT, presencia espectral, corte)
│   ├── detector.py      # Reglas de clasificación por formato
│   ├── scanner.py       # Búsqueda de archivos de audio
│   ├── reporter.py      # Salida por consola
│   └── config.py        # Umbrales y constantes
├── frontend/            # Interfaz web (React + TypeScript + Vite)
├── tests/               # pytest; tests/web cubre la API
├── docker/              # Entrypoint e imagen de desarrollo
├── openspec/            # Especificaciones y cambios planificados (OpenSpec)
├── Dockerfile           # Imagen de producción (web + API + CLI)
└── docker-compose.yml   # Despliegue de ejemplo
```

### Ejecutable de Windows

El último `.exe` publicado es el de la [versión 2.0](https://github.com/pedrit01/fake-music-hunter/releases/tag/Version-2.0). Para tener la CLI actual, compílalo tú, en Windows y con el Python del entorno virtual:

```powershell
python -m PyInstaller --onefile --name fake-music-hunter src\main.py --noconfirm
```

[BUILD_RELEASE.md](BUILD_RELEASE.md) tiene la guía completa y los pasos para publicar una versión (etiqueta, imagen en GHCR y release).

### Contribuir

Las contribuciones son bienvenidas: abre un issue o un pull request. Ver [CONTRIBUTING.md](CONTRIBUTING.md). Si un archivo se clasifica mal, incluye en el issue la salida del programa y, si puedes, su espectrograma en Spek.

## 📄 Licencia

[MIT](LICENSE) © pedrit01

Gracias a [librosa](https://librosa.org/) por el análisis de audio y a [Spek](https://www.spek.cc/) por la validación visual.
