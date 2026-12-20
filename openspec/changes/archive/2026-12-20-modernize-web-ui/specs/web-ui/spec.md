# Spec Delta

## ADDED Requirements

### Requirement: Contraste y esquema de color
La interfaz SHALL seguir el esquema claro u oscuro del sistema también en los controles nativos, y el texto SHALL mantener un contraste mínimo de 4,5:1 en ambos esquemas.

#### Scenario: Botón principal en modo oscuro
- **WHEN** el sistema está en modo oscuro
- **THEN** el texto del botón principal contrasta al menos 4,5:1 con su fondo

### Requirement: Progreso accesible
Las barras de progreso SHALL ser elementos `<progress>` con nombre accesible. Mientras no se conozca el total, la barra SHALL mostrarse indeterminada. El fin de un análisis SHALL anunciarse una sola vez a los lectores de pantalla, sin anunciar cada archivo procesado.

#### Scenario: Trabajo preparando la lista
- **WHEN** un trabajo está en cola preparando la lista de archivos
- **THEN** la barra de progreso se muestra indeterminada

#### Scenario: Fin del análisis
- **WHEN** un trabajo pasa a completado
- **THEN** un lector de pantalla oye "Análisis completado" con el número de archivos

### Requirement: Pestañas operables con teclado
Las pestañas de origen de los archivos SHALL exponer los roles `tablist`, `tab` y `tabpanel`, cambiar con las flechas del teclado y conservar el estado de cada panel al cambiar de pestaña.

#### Scenario: Cambiar de pestaña con flechas
- **WHEN** el foco está en la pestaña "Biblioteca" y el usuario pulsa la flecha derecha
- **THEN** se selecciona "Subir archivos o carpetas" y se muestra su panel

#### Scenario: La selección se conserva
- **WHEN** el usuario elige una carpeta, cambia a "Biblioteca" y vuelve
- **THEN** la lista de archivos elegidos sigue ahí
