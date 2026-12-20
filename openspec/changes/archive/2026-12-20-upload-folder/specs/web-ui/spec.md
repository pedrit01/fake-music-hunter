# Spec Delta

## MODIFIED Requirements

### Requirement: Subir archivos para analizar
La interfaz SHALL permitir seleccionar o arrastrar uno o varios archivos de audio, o una carpeta entera, mostrar el progreso de la subida y crear el trabajo cuando esta termine. Al elegir o arrastrar una carpeta, la interfaz SHALL incluir los archivos de audio de todas sus subcarpetas e ignorar los que no son audio y los ocultos, indicando cuántos se han ignorado.

#### Scenario: Arrastrar y soltar
- **WHEN** el usuario arrastra dos archivos MP3 a la zona de subida
- **THEN** ve el progreso de la subida y, al finalizar, la vista de progreso del análisis

#### Scenario: Archivo rechazado
- **WHEN** el usuario intenta subir un formato no soportado o un archivo demasiado grande
- **THEN** la interfaz muestra un mensaje de error claro y no lanza el trabajo con ese archivo

#### Scenario: Elegir una carpeta
- **WHEN** el usuario pulsa "Elegir carpeta" y elige una carpeta con dos discos en subcarpetas, una portada `.jpg` y un `.cue`
- **THEN** la lista contiene solo los archivos de audio de ambos discos, con su ruta relativa, e indica que se han ignorado 2 archivos

#### Scenario: Demasiados archivos
- **WHEN** la selección supera los 1000 archivos de audio
- **THEN** la interfaz no permite lanzar la subida y sugiere usar una carpeta más pequeña o la pestaña "Biblioteca"
