# Spec Delta

## MODIFIED Requirements

### Requirement: Configuración por variables de entorno
El contenedor SHALL configurarse mediante variables de entorno con valores por defecto documentados: raíz de la biblioteca, raíz de las zonas del host montadas, directorio de datos, puerto, número de análisis concurrentes, tamaño máximo de subida y días de retención de trabajos.

#### Scenario: Cambio de concurrencia
- **WHEN** se arranca con la variable de concurrencia igual a 4
- **THEN** el servicio analiza como máximo 4 archivos simultáneamente

#### Scenario: Raíz del host personalizada
- **WHEN** se arranca con la raíz de las zonas del host apuntando a otra carpeta del contenedor
- **THEN** la exploración del host parte de esa carpeta

### Requirement: Composición de ejemplo
El proyecto SHALL incluir un archivo docker compose de ejemplo con las zonas del host montadas en solo lectura y con la misma ruta que en el host (por defecto los discos externos y la carpeta de usuario), un volumen de datos, el puerto publicado y las variables de entorno principales. La biblioteca clásica en `/music` SHALL seguir siendo opcional.

#### Scenario: Arranque con compose
- **WHEN** el usuario ejecuta `docker compose up -d` sin definir ninguna variable
- **THEN** la aplicación queda accesible en el puerto publicado y desde la web puede explorar sus discos externos y su carpeta de usuario y añadir carpetas a la biblioteca

#### Scenario: Biblioteca clásica
- **WHEN** el usuario define `MUSIC_DIR` y ejecuta `docker compose up -d`
- **THEN** esa carpeta aparece como carpeta fija de la biblioteca

## ADDED Requirements

### Requirement: Zonas del host en solo lectura
Las zonas del host montadas para explorar MUST montarse en solo lectura, y la aplicación MUST NOT escribir nunca en ellas.

#### Scenario: Escritura imposible
- **WHEN** se analiza una carpeta añadida desde una zona del host
- **THEN** el análisis funciona y no se escribe ningún archivo en esa zona
