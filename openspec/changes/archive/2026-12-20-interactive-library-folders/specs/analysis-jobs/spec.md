# Spec Delta

## MODIFIED Requirements

### Requirement: Navegación de la biblioteca
La API SHALL listar los subdirectorios y el número de archivos de audio soportados de cualquier carpeta situada dentro de una carpeta de la biblioteca, indicada por su identificador y una ruta relativa a ella. Sin identificador, SHALL usar la biblioteca montada en `/music`, si existe.

#### Scenario: Listado de una carpeta
- **WHEN** un cliente solicita el contenido de una ruta relativa válida dentro de una carpeta de la biblioteca
- **THEN** recibe sus subdirectorios y el recuento de archivos `.mp3`, `.flac` y `.wav`

#### Scenario: Biblioteca no configurada
- **WHEN** no hay ninguna carpeta en la biblioteca ni montaje en `/music`
- **THEN** la API responde que la navegación no está disponible, y la subida de archivos sigue funcionando

#### Scenario: Carpeta no disponible
- **WHEN** un cliente navega por una carpeta de la biblioteca cuyo disco está desconectado
- **THEN** la API responde con error 404 indicando que la carpeta no está disponible

### Requirement: Confinamiento de rutas
Toda ruta que reciba la API MUST resolverse dentro de la carpeta de la biblioteca indicada. Las rutas que la abandonen, por `..`, por ruta absoluta, por enlace simbólico o por contener una carpeta oculta, MUST rechazarse sin leer nada del sistema de archivos.

#### Scenario: Intento de path traversal
- **WHEN** un cliente envía la ruta `../../etc`
- **THEN** la API responde con error 400 y no crea ningún trabajo

#### Scenario: Identificador de carpeta desconocido
- **WHEN** un cliente navega o crea un trabajo con un identificador de carpeta que no existe
- **THEN** la API responde con error 404 y no crea ningún trabajo

### Requirement: Trabajo sobre carpeta de la biblioteca
La API SHALL crear un trabajo de análisis a partir de una carpeta de la biblioteca (o de una subcarpeta suya), con opciones de recursividad y filtro de formatos equivalentes a las de la CLI, y devolver de inmediato su identificador. Los archivos MUST analizarse en su sitio, sin copiarlos. El trabajo SHALL guardar la ruta del host de la carpeta analizada, para mostrarla aunque la carpeta se quite después.

#### Scenario: Creación de trabajo de carpeta
- **WHEN** un cliente crea un trabajo sobre la subcarpeta `Albums/2024` de una carpeta de la biblioteca, con recursividad y formato `flac`
- **THEN** recibe un identificador de trabajo en estado `queued` o `running` sin esperar a que el análisis termine

#### Scenario: Carpeta sin archivos de audio
- **WHEN** la carpeta indicada no contiene archivos soportados
- **THEN** el trabajo termina en estado `completed` con cero resultados

#### Scenario: Sin copias en el directorio de datos
- **WHEN** termina un trabajo sobre una carpeta de la biblioteca
- **THEN** no se ha escrito ningún archivo de audio en el directorio de datos

#### Scenario: Ruta del host en el historial
- **WHEN** se analiza `/Volumes/TRAKTOR_NVME/Musica/Techno` y después se quita su carpeta de la biblioteca
- **THEN** el historial sigue mostrando ese trabajo con la ruta `/Volumes/TRAKTOR_NVME/Musica/Techno`
