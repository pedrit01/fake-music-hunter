# library-folders Specification

## Purpose

Permitir que el usuario elija desde la web qué carpetas del host forman su biblioteca de música, explorando en solo lectura las zonas del host montadas en el contenedor y añadiendo o quitando carpetas cuando quiera, sin copiar ni subir archivos.

## Requirements

### Requirement: Exploración del host
La API SHALL listar las subcarpetas y el número de archivos `.mp3`, `.flac` y `.wav` de cualquier carpeta dentro de las zonas del host montadas, identificando cada carpeta por su ruta en el host. Sin ruta, SHALL devolver las zonas montadas como punto de partida.

#### Scenario: Zonas de partida
- **WHEN** un cliente pide la exploración del host sin indicar ruta y están montados `/Volumes` y `/Users/ana`
- **THEN** recibe esas dos rutas como carpetas iniciales

#### Scenario: Listado de una carpeta del host
- **WHEN** un cliente pide la carpeta `/Volumes/TRAKTOR_NVME/Musica`
- **THEN** recibe sus subcarpetas con su ruta del host, la ruta de la carpeta padre y el recuento de audio por formato

#### Scenario: Exploración no disponible
- **WHEN** no hay ninguna zona del host montada
- **THEN** la API responde que la exploración del host no está disponible, y la navegación de carpetas ya añadidas y la subida de archivos siguen funcionando

### Requirement: Confinamiento en las zonas montadas
Toda ruta del host que reciba la API MUST resolverse dentro de una zona montada. Las rutas relativas, las que usen `..`, las que salgan de las zonas por enlace simbólico y las que contengan una carpeta oculta MUST rechazarse con error 400.

#### Scenario: Ruta fuera de las zonas
- **WHEN** un cliente pide explorar `/etc`
- **THEN** la API responde con error 400

#### Scenario: Carpeta oculta
- **WHEN** un cliente pide explorar o añadir `/Users/ana/.ssh`
- **THEN** la API responde con error 400 y no lista su contenido

#### Scenario: Enlace simbólico hacia fuera
- **WHEN** una zona contiene un enlace simbólico que apunta fuera de las zonas montadas
- **THEN** no aparece en los listados y pedirlo directamente devuelve error 400

### Requirement: Añadir carpetas a la biblioteca
La API SHALL permitir añadir a la biblioteca cualquier carpeta existente dentro de las zonas montadas, indicada por su ruta en el host. Añadir la misma carpeta dos veces MUST rechazarse con error 409.

#### Scenario: Añadir una carpeta
- **WHEN** un cliente añade `/Volumes/TRAKTOR_NVME/Musica`
- **THEN** recibe la carpeta con un identificador, su ruta del host, un nombre visible y el estado disponible

#### Scenario: Carpeta duplicada
- **WHEN** un cliente añade una carpeta que ya está en la biblioteca
- **THEN** la API responde con error 409

#### Scenario: Carpeta inexistente
- **WHEN** un cliente añade una ruta que no existe o que es un archivo
- **THEN** la API responde con error 404 y no guarda nada

### Requirement: Lista persistente de carpetas
La API SHALL devolver las carpetas de la biblioteca con su disponibilidad actual. La lista MUST conservarse al reiniciar o recrear el contenedor con el mismo directorio de datos.

#### Scenario: Reinicio del servicio
- **WHEN** se añade una carpeta y se reinicia el contenedor
- **THEN** la carpeta sigue apareciendo en la lista

#### Scenario: Disco desconectado
- **WHEN** la carpeta de una entrada deja de existir, por ejemplo al desconectar el disco
- **THEN** la carpeta sigue en la lista marcada como no disponible, y no se puede navegar ni analizar hasta que vuelva

### Requirement: Quitar carpetas de la biblioteca
La API SHALL permitir quitar una carpeta de la biblioteca. Quitarla MUST NOT borrar ni modificar nada en el disco, ni los análisis ya hechos sobre ella.

#### Scenario: Quitar una carpeta
- **WHEN** un cliente quita una carpeta que tenía análisis en el historial
- **THEN** la carpeta deja de aparecer en la lista, sus archivos siguen intactos y sus análisis siguen visibles en el historial

### Requirement: Montaje fijo heredado
Si el contenedor tiene montada la biblioteca clásica (`/music`), la API SHALL mostrarla como una carpeta fija de la biblioteca, que no se puede quitar desde la API.

#### Scenario: Montaje /music presente
- **WHEN** el contenedor arranca con una carpeta montada en `/music`
- **THEN** la lista de carpetas incluye esa carpeta, y quitarla devuelve error 400
