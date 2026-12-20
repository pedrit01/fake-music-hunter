## 🎵 Fake Music Hunter 2.2.0 - Carpetas de la biblioteca desde la web

Ahora puedes elegir desde la web las carpetas de música de tus discos y de tu carpeta de usuario, y analizarlas en su sitio, sin copiarlas ni subirlas. También se pueden subir carpetas enteras, y la interfaz se ha modernizado y es más accesible. La CLI no cambia.

### 🚀 Cómo usarla

**Docker (interfaz web)**, con la imagen publicada en GitHub Container Registry para amd64 y arm64. Monta en solo lectura las zonas que quieras poder explorar, bajo `/host` y con la misma ruta:

```bash
docker run -d --name fake-music-hunter -p 127.0.0.1:8000:8000 \
  -v /Volumes:/host/Volumes:ro -v "$HOME":"/host$HOME":ro \
  -v fmh-data:/data \
  ghcr.io/pedrit01/fake-music-hunter:2.2.0
```

Abre `http://localhost:8000` y, en la pestaña **Biblioteca**, pulsa **Añadir carpeta**. En Linux, cambia `/Volumes` por la carpeta de tus discos (`/media` o `/mnt`).

Con `docker compose`, o para construir la imagen tú mismo, clona el repositorio en esta versión. El compose ya monta tus discos y tu carpeta de usuario:

```bash
git clone --branch Version-2.2.0 https://github.com/pedrit01/fake-music-hunter.git
cd fake-music-hunter
docker compose up -d
```

**Si vienes de la 2.1.0:** tu montaje en `/music` sigue funcionando y aparece como carpeta fija (con compose, `MUSIC_DIR=/ruta docker compose up -d`). El historial se conserva.

> ⚠️ La aplicación no tiene autenticación y, con estos montajes, quien abra la web puede ver los nombres de las carpetas montadas (nunca modificarlas). Publica el puerto solo en `127.0.0.1`, como en los ejemplos.

**CLI desde el código fuente:** sigue las instrucciones del [README](https://github.com/pedrit01/fake-music-hunter#-desarrollo).

---

### 🚀 Nuevas Características

#### Carpetas de la biblioteca desde la web
- 📂 **Añadir carpeta**: un explorador de tus discos y tu carpeta de usuario, con las rutas reales del Mac (`/Volumes/Disco/Musica`), y un campo **"Pegar ruta"** para la ruta copiada del Finder (⌥⌘C)
- Las carpetas se analizan **en su sitio**, sin copiarlas ni subirlas, y siempre en solo lectura
- La lista de carpetas se guarda en SQLite y sobrevive a reinicios. **Quitar** una carpeta no borra archivos ni análisis, y el historial conserva su ruta
- Las carpetas de un disco desconectado aparecen como **"No disponible"** y vuelven solas al reconectarlo, sin reiniciar el contenedor
- Las carpetas ocultas (`.ssh`, `.config`…) y `Library`/`Applications` de la carpeta de usuario no se muestran ni se pueden añadir. Las ocultas se rechazan también al navegar por la biblioteca
- Si el contenedor no tiene nada montado, la web muestra las líneas exactas que hay que añadir al `docker-compose.yml`

#### Subida de carpetas
- 📁 **"Elegir carpeta"** y arrastrar una carpeta a la zona de subida recorren todas sus subcarpetas. Lo que no es audio (portadas, `.cue`, `.log`) y los ocultos de macOS (`.DS_Store`, `._*`) se ignoran y solo se cuentan
- Los resultados muestran la ruta relativa dentro de la carpeta (`Disco/CD1/01.flac`), y el historial describe la subida como `Subida de la carpeta "Disco" (12 archivos)`
- La lista de archivos muestra el total y su tamaño y evita duplicados. Una subida admite hasta 1000 archivos; para colecciones mayores, la web remite a la pestaña "Biblioteca"

#### Interfaz
- 🎨 **Modo claro y oscuro** con `light-dark()` y `color-scheme`, de modo que los controles nativos también cambian de tema
- ⏱️ Barras de progreso nativas (`<progress>`), con estado indeterminado mientras no se sabe cuánto falta y un único anuncio al terminar el análisis, en lugar de uno por archivo
- 📊 Tablas con cabecera fija, ordenación accesible (el lector de pantalla anuncia el nuevo orden) y adaptación al ancho con container queries
- ⌨️ Pestañas navegables con las flechas del teclado (`focusgroup`, con un polyfill que solo se carga en los navegadores que no lo soportan)
- ♿ **Accesibilidad en la biblioteca**: al navegar entre carpetas, el foco pasa a la carpeta actual en vez de perderse. Los errores de "Pegar ruta", "Añadir esta carpeta", "Analizar" y "Quitar" se anuncian sin perder el foco, y las migas de pan son una lista ordenada con separadores que el lector de pantalla no lee
- La interfaz ya no reintenta los errores 4xx de la API, así que se muestran al momento

#### API HTTP
- Nuevos endpoints: `GET /api/host` (explorar las zonas del host), `GET/POST /api/library/folders` y `DELETE /api/library/folders/{id}`
- `GET /api/library` y `POST /api/jobs` aceptan `folder_id` (por defecto `music`, así que los clientes actuales siguen funcionando). Los trabajos sobre carpetas añadidas guardan `host_path` en `params`
- `GET /api/health` añade `host_browsing_available`, y `library_available` pasa a ser verdadero si hay alguna carpeta disponible o zonas del host desde las que añadirlas
- Nueva variable `FMH_HOST_ROOT` (por defecto `/host`)

### ⚠️ Cambios en el despliegue

- `docker-compose.yml` monta por defecto `/Volumes` (o `FMH_DISKS_DIR`) y tu carpeta de usuario en solo lectura bajo `/host`. **`MUSIC_DIR` deja de ser obligatoria**: si la defines, se sigue montando en `/music` y aparece como carpeta fija
- La imagen ya no crea `/music`: sin montaje, la carpeta fija no aparece
- En Linux, indica dónde están los discos con `FMH_DISKS_DIR=/media docker compose up -d`

### 🐛 Correcciones de Bugs

- ✅ Contraste insuficiente de los botones en modo oscuro

### 🧪 Tests

- 95 tests (62 en la 2.1.0): rutas del host y confinamiento (`..`, rutas relativas, carpetas ocultas, enlaces simbólicos que salen de la zona), carpetas de la biblioteca, exploración del host y subida de carpetas
- Verificado con Playwright contra el `docker compose` real: añadir una carpeta de un disco externo, analizarla en su sitio sin copiar audio a `./data`, quitarla conservando el historial, y el foco y los anuncios de la pestaña "Biblioteca"

### 📚 Documentación

- README reescrito para Docker y la web: inicio rápido con la imagen de GHCR, diagrama de arquitectura y la nueva sección "Añadir tus carpetas desde la web", con su aviso de seguridad y la nota para Linux
- Guía de contribución actualizada a la arquitectura actual y al desarrollo solo con Docker
