# Spec Delta

## MODIFIED Requirements

### Requirement: Trabajo sobre archivos subidos
La API SHALL aceptar en una sola petición la subida de uno o varios archivos `.mp3`, `.flac` o `.wav` y crear con ellos un trabajo de análisis. Si el nombre de un archivo incluye una ruta relativa (subida de una carpeta), la API SHALL mostrarla en los resultados sin las partes `.` y `..`, y MUST guardar el archivo dentro de la carpeta de la subida usando solo su nombre.

#### Scenario: Subida válida
- **WHEN** un cliente sube tres archivos FLAC
- **THEN** se crea un trabajo con total 3 y se devuelve su identificador

#### Scenario: Extensión no soportada
- **WHEN** un cliente sube un archivo `.ogg`
- **THEN** la API lo rechaza con un error que indica los formatos admitidos

#### Scenario: Límite de tamaño excedido
- **WHEN** un archivo supera el tamaño máximo de subida configurado
- **THEN** la API rechaza la petición con error 413 y no conserva datos parciales

#### Scenario: Subida de una carpeta
- **WHEN** un cliente sube `Disco/CD1/01.flac` y `../../fuera/evil.flac`
- **THEN** los resultados muestran `Disco/CD1/01.flac` y `fuera/evil.flac`, y ambos archivos se guardaron dentro de la carpeta de la subida
