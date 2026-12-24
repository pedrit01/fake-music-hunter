## 🎵 Fake Music Hunter 2.5.0 - Listas y playlists de Traktor

Sube tus listas de canciones (XLSX o CSV) y la aplicación encuentra la mejor copia de cada una en tus carpetas y genera la playlist de Traktor. También revisa las playlists que ya tienes en Traktor o en M3U: comprueba el archivo que usa cada canción y propone uno mejor si lo hay. La CLI no cambia.

### 🚀 Cómo usarla

**Docker (interfaz web)**, con la imagen publicada en GitHub Container Registry para amd64 y arm64. Monta en solo lectura las zonas donde está tu música, bajo `/host` y con la misma ruta:

```bash
docker run -d --name fake-music-hunter -p 127.0.0.1:8000:8000 \
  -v /Volumes:/host/Volumes:ro -v "$HOME":"/host$HOME":ro \
  -v fmh-data:/data \
  ghcr.io/pedrit01/fake-music-hunter:2.5.0
```

Abre `http://localhost:8000`, añade tus carpetas en la pestaña **Biblioteca** y entra en **Listas**. En Linux, cambia `/Volumes` por la carpeta de tus discos (`/media` o `/mnt`).

Con `docker compose`, o para construir la imagen tú mismo:

```bash
git clone --branch Version-2.5.0 https://github.com/pedrit01/fake-music-hunter.git
cd fake-music-hunter
docker compose up -d
```

**Si vienes de la 2.2.0:** descarga la imagen nueva, borra el contenedor (`docker rm -f fake-music-hunter`) y vuelve a crearlo con el mismo volumen. El historial y las carpetas se conservan.

> ⚠️ **Haz una copia de seguridad de tu colección de Traktor antes de importar una playlist revisada.** Las canciones que cambian de archivo llegan sin CUE ni rejilla, y todavía no se ha comprobado si Traktor conserva los de las que no cambian.

> ⚠️ La aplicación no tiene autenticación. Publica el puerto solo en `127.0.0.1`, como en los ejemplos.

---

### 🚀 Nuevas Características

#### Listas de canciones y playlists de Traktor
- 🎚️ Nueva sección **Listas**: sube una o varias listas `.xlsx` o `.csv` y busca cada canción en las carpetas de la biblioteca que elijas
- La cabecera se detecta aunque haya filas de título antes, y se reconocen `Artista`, `Tema`, `Versión` y `Tema y versión`. Una **vista previa** permite cambiar las columnas antes de buscar
- **Coincidencia aproximada** por nombre de archivo, carpetas y etiquetas, que distingue los remixes con nombre de las versiones neutras (`Original Mix`, `Remastered`…) y marca las dudosas **por revisar**
- Se analizan **solo los candidatos**, y los análisis se guardan mientras el archivo no cambie: repetir una búsqueda solo analiza lo nuevo
- **Mejor copia** por calidad real (clasificación, sin pérdida, bitrate, corte y duración) y estado de cada canción: óptima, baja calidad o no encontrada
- Revisión manual: elegir otra copia o "Ninguna es esta canción", que se conserva al repetir la búsqueda
- Descargas: **playlist de Traktor (`.nml`)** y `.m3u8` por lista o todas en un `.zip`, y el listado de **canciones por mejorar** en `.xlsx` y `.csv`
- Las búsquedas aparecen en el historial con su resumen por estado

#### Revisión de playlists ya hechas
- 🔎 La sección **Listas** admite playlists `.nml` de Traktor (también `collection.nml` entera, eligiendo cuáles revisar) y `.m3u`/`.m3u8`
- Se analiza el archivo que usa cada canción y, solo si no es óptimo, se busca otra copia. El archivo cambia únicamente si la otra copia es mejor, segura y dura lo mismo (±10 s); si no, queda **por revisar**
- La coincidencia lee también las etiquetas de los WAV (ID3 y RIFF INFO)
- La playlist revisada conserva todas las canciones con archivo, en su orden. La interfaz avisa de las que cambian de archivo, porque pierden los puntos CUE y la rejilla en Traktor

### 🔧 Interno
- `JobManager` ejecuta "obras" genéricas con un contexto (analizar, publicar progreso, cancelar); el análisis de carpetas es una obra más
- Migraciones de la base de datos al arrancar: se añaden las columnas que falten (`jobs.phase` y las de las playlists). El historial de la 2.2.0 se conserva
- Nueva dependencia web: `openpyxl`

### 🧪 Tests
- 277 tests (95 en la 2.2.0): lectura de listas y playlists, coincidencia, elección de la copia, exportación, migraciones y búsquedas completas
- Probado con una colección real de Traktor: 23 playlists y 3295 entradas revisadas en menos de 3 minutos, y en 7 segundos al repetir

### 📚 Documentación
- README con la sección de listas y playlists. Se corrige que cada versión incluía el ejecutable de Windows: el último publicado es el de la 2.0
- Guía de contribución con la organización de `src/tracklists`

### ⚠️ Limitaciones conocidas
- Sin comprobar todavía si Traktor conserva los CUE y la rejilla de las pistas que no cambian al importar una playlist revisada. Haz antes una copia de seguridad de la colección
- Las listas solo buscan en carpetas añadidas desde la web, no en `/music`, y los `.m4a` y `.aiff` no se analizan
