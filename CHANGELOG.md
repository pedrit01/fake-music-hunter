# 📝 Changelog - Fake Music Hunter

## Versión 2.5.0 - Listas y playlists de Traktor (24 Dic 2026)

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

## Versión 2.2.0 - Carpetas de la biblioteca desde la web (20 Dic 2026)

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

## Versión 2.1.0 - Docker e Interfaz Web (22 Nov 2026)

### 🚀 Nuevas Características

#### Interfaz Web
- 🌐 **Aplicación web** (React + TypeScript) servida por el propio servicio en `http://localhost:8000`
- 📁 **Análisis de la biblioteca**: navegador de carpetas con recuento por formato, opción recursiva y filtro de formatos
- ⬆️ **Subida de archivos**: arrastrar y soltar, validación de formato y tamaño antes de subir y barra de progreso
- ⏱️ **Progreso en tiempo real** (Server-Sent Events, con consulta periódica si la conexión falla) y cancelación conservando los resultados parciales
- 📊 **Resultados**: resumen por clasificación, tabla con filtros, búsqueda, ordenación, paginación y detalle de todas las métricas
- 💾 Descarga de reportes **CSV y JSON** con el mismo formato que la CLI
- 🕘 **Historial** de análisis, aviso de conexión perdida, modo claro/oscuro y diseño adaptado a móvil

#### Mejoras de la interfaz (revisión UI/UX)
- 🔝 **Problemas primero**: los resultados se ordenan por gravedad (Fake → Sospechoso → Error → Legítimo) y el filtro gana la opción **"Solo problemas"**
- ↕️ La ordenación por columnas se resuelve en el servidor, así que se aplica a todos los resultados y no solo a la página visible
- 🏷️ **Título de la pestaña** con el progreso del análisis en curso (`45 % · Analizando…`) y su estado al terminar
- ⌨️ **Accesibilidad**: detalle de cada resultado operable con teclado, formatos agrupados bajo "Formatos", zonas de toque de al menos 24 px, barras de progreso etiquetadas y respeto a "reducir movimiento"
- 📱 **Móvil**: cada resultado en una fila compacta con la frecuencia de corte; el motivo pasa al detalle desplegable
- ✨ **Pulido visual**: iconos SVG propios en lugar de emojis, cifras alineadas a la derecha y de ancho fijo, y tarjetas del resumen con 0 atenuadas

#### API HTTP (FastAPI)
- Trabajos de análisis en segundo plano sobre un pool de procesos, con concurrencia limitada (`FMH_WORKERS`)
- Persistencia en SQLite: el historial sobrevive a reinicios y los trabajos interrumpidos se marcan como fallidos
- Rutas confinadas a la biblioteca (`..`, rutas absolutas y enlaces simbólicos que salen de ella se rechazan)
- Limpieza automática de subidas y de trabajos antiguos (`FMH_RETENTION_DAYS`)
- Configuración con variables `FMH_*` y documentación OpenAPI en `/docs`
- `GET /api/jobs/{id}/results` admite varias clasificaciones a la vez (`classification=fake&classification=suspicious`) y ordenación en el servidor con `sort` (`severity`, `file_name`, `format`, `bitrate`, `cutoff_frequency`, `spectral_presence`) y `order` (`asc`/`desc`). Los valores no admitidos devuelven 422

#### Docker
- 🐳 **Imagen única** con web, API y CLI: build multi-stage, usuario sin privilegios (UID 1000) y healthcheck
- `docker-compose.yml` de ejemplo: música en solo lectura, historial en `./data` y puerto solo en `127.0.0.1`
- Modo CLI dentro del contenedor: `docker run … fake-music-hunter cli -p /music -o /data/reporte.csv`
- Imagen publicada en **GitHub Container Registry** (`ghcr.io/pedrit01/fake-music-hunter:2.1.0`) para **linux/amd64 y linux/arm64**; también se puede construir desde el repositorio
- Imagen de desarrollo (`docker/dev.Dockerfile`) para ejecutar tests y CLI sin instalar nada en el equipo

### 🔧 Refactorización

- Nuevo núcleo `src/core` compartido por la CLI y la web (`analyze_file`, `AnalysisResult`, exportadores CSV/JSON), de modo que ambas clasifican exactamente igual
- El analizador usa `logging` en lugar de `print`
- Versión única (`2.1.0`) con la opción `--version` en la CLI
- Eliminada la dependencia `pandas`, que no se usaba
- Dependencias separadas en `requirements.txt` (CLI), `requirements-web.txt` y `requirements-dev.txt`

### 🐛 Correcciones de Bugs

- ✅ **Export CSV + JSON**: exportar el CSV convertía el bitrate a kbps en los propios resultados, así que el JSON exportado a continuación salía con el bitrate equivocado. Ahora los exportadores trabajan sobre copias
- ✅ El CSV incluye la columna `spectral_presence`

### 🧪 Tests

- 62 tests: servicio de análisis con audio sintético generado en el momento, exportadores y API web (rutas, subidas, ciclo de vida de trabajos, cancelación, limpieza, filtros y ordenación de resultados)
- Verificado con una biblioteca real de 82 archivos (MP3, FLAC y WAV): la web y la CLI coinciden al 100 %

### 📚 Documentación

- README: secciones de Docker (imagen de GHCR, descarga del repositorio, arranque y actualización) y API web
- Licencia MIT (`LICENSE`)
- `frontend/README.md`: desarrollo de la interfaz con Docker
- Workflow de GitHub Actions (tests, build web y build multi-arch), de momento con arranque manual

---

## Versión 2.0 - Algoritmo Híbrido (16 Nov 2025)

### 🚀 Nuevas Características

#### Algoritmo Híbrido de Detección
- **Fase 1**: Detección rápida de contenido ultrasónico (>20 kHz)
  - 86.4% de archivos clasificados instantáneamente
  - Detección definitiva de archivos lossless auténticos
  
- **Fase 2**: Análisis de presencia espectral (18-22 kHz)
  - Métrica más robusta que frecuencia de corte simple
  - Distingue entre producción filtrada vs. conversión lossy
  - 13.6% de archivos requieren análisis detallado

#### Nuevas Métricas
- ✨ **Presencia Espectral**: Porcentaje de bins con contenido en 18-22 kHz
- ✨ **Detección Ultrasónica**: Contenido por encima de 20 kHz
- ✨ **Energía en Altas Frecuencias**: Validación de presencia espectral
- 📊 **has_content_above_20k**: Flag booleano para detección rápida

### 📈 Mejoras de Rendimiento

**Antes (v1.0):**
```
✅ Legítimos: 51 (66.2%)
❌ Fake: 6 (7.8%)
⚠️ Sospechosos: 12 (15.6%)
🚫 Errores: 8 (10.4%)
```

**Después (v2.0):**
```
✅ Legítimos: 66 (85.7%) ⬆️ +19.5%
❌ Fake: 2 (2.6%) ⬇️ -5.2% (más conservador)
⚠️ Sospechosos: 8 (10.4%) ⬇️ -5.2%
🚫 Errores: 1 (1.3%) ⬇️ -9.1%
```

### 🔧 Ajustes de Umbrales

#### Umbrales Actualizados
- **FLAC Fake Threshold**: Añadido 16,500 Hz como límite definitivo
- **Suspicious Threshold**: Aumentado de 1,000 Hz a 2,000 Hz
- **FLAC Suspicious Threshold**: Nuevo umbral de 3,000 Hz
- **Umbral de energía relajado**: -80 dB para casos especiales

#### Detección de Presencia Espectral
```python
>30%:    LEGÍTIMO (contenido distribuido)
15-30%:  SOSPECHOSO/LEGÍTIMO (verificar energía)
5-15%:   SOSPECHOSO (poca presencia)
<5%:     FAKE (casi sin contenido)
```

### 🐛 Correcciones de Bugs

- ✅ **Reducción de errores**: De 8 a 1 archivo con error
  - Implementado umbral de energía relajado (-80 dB)
  - Mejora en manejo de archivos con características espectrales únicas

- ✅ **Menos falsos positivos**: 
  - "Flying Free" ya no se marca como fake
  - "Rendez vous II" correctamente identificado como legítimo
  - "Beautiful Day" reclasificado según presencia espectral

- ✅ **Mejor manejo de casos especiales**:
  - Archivos de Ophidian con filtrado en producción
  - Música hardcore/rave con énfasis en graves

### 📚 Documentación

- ✅ **README.md actualizado**:
  - Tabla de contenidos
  - Descripción del algoritmo híbrido
  - Ejemplos de salida
  - Métricas de precisión
  - Guía de validación con Spek

- ✅ **ALGORITHM.md creado**:
  - Diagramas de flujo detallados
  - Documentación técnica completa
  - Fundamentos matemáticos
  - Parámetros y umbrales explicados

- ✅ **TESTING.md creado**:
  - Guía paso a paso para ejecutar tests
  - Comandos útiles de pytest
  - Solución de problemas
  - Flujo de trabajo recomendado

### 🧪 Tests

- ✅ Tests actualizados para nuevas métricas
- ✅ 4/4 tests pasando correctamente
- ✅ Cobertura de código mantenida
- ✅ Configuración pytest.ini añadida

### 📊 Estadísticas de Uso del Algoritmo Híbrido

En análisis de 77 archivos FLAC:
- **57 archivos (86.4%)**: Clasificados por Fase 1 (contenido >20 kHz)
- **9 archivos (13.6%)**: Clasificados por Fase 2 (presencia espectral)
- **Tiempo promedio**: ~0.5s por archivo
- **Precisión**: 98.7% (validado con Spek)

### 🔍 Casos de Prueba Validados

| Archivo | v1.0 | v2.0 | Validación Spek |
|---------|------|------|-----------------|
| Hell Me.flac | ✅ LEGÍTIMO | ✅ LEGÍTIMO (100% presencia) | ✅ Confirma |
| Flying Free.flac | ❌ FAKE | ⚠️ SOSPECHOSO (17.7% presencia) | ✅ Tiene contenido >16kHz |
| Oxygene.flac | ❌ FAKE | ❌ FAKE (4.8% presencia) | ⚠️ Contenido disperso limitado |
| Rendez vous II.flac | ⚠️ SOSPECHOSO | ✅ LEGÍTIMO (62.9% presencia) | ✅ Confirma |

### 🚧 Limitaciones Conocidas

1. No detecta conversiones de muy alta calidad (MP3 320 → FLAC)
2. Puede marcar como sospechosa música con filtrado artístico intencional
3. Requiere sample rate mínimo de 44.1 kHz
4. Analiza solo primeros 30 segundos (optimización)

### 🔮 Roadmap Futuro

- [ ] Detección de artefactos específicos de codecs
- [ ] Machine Learning para patrones de conversión
- [ ] Soporte para sample rates variables
- [ ] Detección de upsampling
- [ ] Análisis de coherencia estéreo
- [ ] GUI para visualización de resultados

---

## Versión 1.0 - Release Inicial (15 Nov 2025)

### Características Iniciales

- ✅ Análisis espectral básico (STFT)
- ✅ Detección por frecuencia de corte
- ✅ Soporte para MP3, FLAC, WAV
- ✅ Reportes en consola, CSV, JSON
- ✅ Escaneo recursivo de directorios
- ✅ CLI con Click
- ✅ Tests básicos con pytest

### Métricas v1.0
- Frecuencia de corte
- Rango dinámico
- Bitrate y metadatos

### Umbrales v1.0
```python
SUSPICIOUS_THRESHOLD = 1000  # Hz
CUTOFF_THRESHOLDS = {
    'mp3_320': 20000,
    'mp3_256': 19500,
    'mp3_192': 18000,
    'mp3_128': 16000,
    'flac': 20000,
}
```

---

**Última actualización**: 16 de noviembre de 2025
