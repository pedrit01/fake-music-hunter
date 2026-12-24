# tracklists Specification

## Purpose

Permitir que el usuario lleve sus listas de canciones (XLSX o CSV) a la biblioteca: encontrar todas las copias de cada canción en las carpetas elegidas, quedarse con la de mejor calidad real y separar las canciones que todavía hay que conseguir en mejor calidad.

## Requirements

### Requirement: Importar listas desde XLSX y CSV
La API SHALL aceptar en una sola petición uno o varios archivos `.xlsx` o `.csv` y convertir en una lista cada hoja o archivo que tenga una cabecera reconocible. Cada lista SHALL conservar el nombre del archivo, el de la hoja y el orden de sus filas. Los archivos de otro tipo, los que no se puedan leer y los que superen el tamaño o el número de filas máximos MUST rechazarse con un mensaje que indique el archivo y el motivo.

#### Scenario: Varios archivos a la vez
- **WHEN** el usuario sube `Hardcore-Internacional.xlsx` (una hoja de 200 temas) y `Cantaditas.csv` (50 temas)
- **THEN** se crean dos listas, de 200 y 50 canciones, en el mismo orden que en los archivos

#### Scenario: Libro con varias hojas
- **WHEN** un `.xlsx` tiene una hoja con cabecera de canciones y otra hoja de notas sin cabecera reconocible
- **THEN** se crea una lista con la primera hoja y se informa de que la segunda se ha ignorado

#### Scenario: Archivo no válido
- **WHEN** el usuario sube un `.pdf` o un `.xlsx` dañado
- **THEN** la API responde 400 con el nombre del archivo y el motivo, y no crea ninguna lista con él

#### Scenario: CSV de Excel en español
- **WHEN** el CSV usa `;` como separador y la codificación de Excel en Windows (tildes incluidas)
- **THEN** las columnas y las tildes se leen correctamente

### Requirement: Detectar la cabecera y las columnas
La API SHALL buscar la fila de cabecera entre las primeras filas de cada hoja, aunque antes haya filas de título, y asignar las columnas de artista, título y versión por su nombre, sin distinguir mayúsculas, tildes ni espacios (`Artista`/`Artist`, `Tema`/`Título`/`Title`/`Track`, `Versión`/`Versión / edición`/`Mix`/`Remix`, `Tema y versión`). Las demás columnas SHALL conservarse como información de la canción.

#### Scenario: Fila de título antes de la cabecera
- **WHEN** la primera fila es "Hardcore internacional / 200 temas" y la segunda es `N.º | Artista | Tema | Versión / edición`
- **THEN** la cabecera es la segunda fila, la lista empieza en la tercera y se asignan las columnas de artista, título y versión

#### Scenario: Columnas extra
- **WHEN** la cabecera es `N.º | Selección | Año de la edición | Artista | Tema y versión | Disco de referencia | Fuente`
- **THEN** se asignan artista y "Tema y versión", y Selección, Año, Disco y Fuente se guardan como información de cada canción

#### Scenario: Sin columna de título
- **WHEN** ninguna fila de las primeras tiene una columna reconocible como título
- **THEN** la hoja no se convierte en lista y la respuesta lo indica, para que el usuario asigne las columnas a mano

### Requirement: Corregir la asignación de columnas
Antes de buscar, la API SHALL devolver una vista previa de cada lista con la asignación detectada y las primeras filas, y SHALL permitir cambiar qué columna es el artista, el título y la versión, o indicar que no hay columna de versión. La búsqueda MUST usar la asignación confirmada.

#### Scenario: Cambiar la columna de título
- **WHEN** la vista previa asigna como título una columna equivocada y el usuario elige otra
- **THEN** la lista se vuelve a leer con la nueva asignación y la vista previa muestra los títulos correctos

### Requirement: Versión dentro del título
Cuando la lista no tiene columna de versión, la versión SHALL extraerse del final del título si va entre paréntesis o corchetes. Si hay columna de versión con valor, SHALL usarse esa y el título se toma tal cual.

#### Scenario: "Tema y versión"
- **WHEN** la fila tiene artista "Bossma 7" y "Tema y versión" "Heroes (DJ Juanma Remix)"
- **THEN** la canción tiene título "Heroes" y versión "DJ Juanma Remix"

#### Scenario: Columna de versión
- **WHEN** la fila tiene tema "Mastah of Shock" y versión "Angerfist Remix"
- **THEN** la canción tiene título "Mastah of Shock" y versión "Angerfist Remix"

### Requirement: Filas que no son canciones
Las filas sin título SHALL ignorarse, y la lista SHALL indicar cuántas se han ignorado. Las filas sin artista SHALL conservarse y buscarse solo por título.

#### Scenario: Filas vacías y de subtotal
- **WHEN** una lista tiene 200 canciones, 3 filas vacías y una fila de subtotal sin título
- **THEN** la lista tiene 200 canciones e indica 4 filas ignoradas

### Requirement: Buscar en las carpetas elegidas
El usuario SHALL elegir una o varias carpetas de la biblioteca disponibles, y la búsqueda SHALL recorrerlas de forma recursiva, considerando solo archivos `.mp3`, `.flac` y `.wav` y omitiendo los ocultos. Las carpetas no disponibles o desconocidas y la carpeta fija `/music`, cuya ruta en el Mac no se conoce, MUST rechazarse. Buscar MUST NOT crear, modificar ni mover ningún archivo de la biblioteca.

#### Scenario: Varias carpetas
- **WHEN** el usuario busca una lista en `/Volumes/TRAKTOR_NVME/Musica` y en una carpeta de descargas
- **THEN** los candidatos de cada canción pueden venir de cualquiera de las dos carpetas y de cualquier nivel de subcarpetas

#### Scenario: Carpeta desconectada
- **WHEN** una de las carpetas elegidas está en un disco desconectado
- **THEN** la API responde 404 indicando qué carpeta no está disponible, y no crea la búsqueda

#### Scenario: Carpeta fija
- **WHEN** el usuario intenta buscar en la carpeta fija `/music`
- **THEN** la API responde 400 explicando que hay que añadir la carpeta desde el explorador del host para poder usarla en una playlist

#### Scenario: Formatos fuera del análisis
- **WHEN** una canción solo existe en la biblioteca como `.m4a`
- **THEN** la canción queda como no encontrada

### Requirement: Coincidencia aproximada de nombres
La coincidencia SHALL comparar el artista y el título de la lista con el nombre del archivo, el de sus carpetas y, si las hay, las etiquetas del archivo. SHALL ignorar mayúsculas, tildes, puntuación, apóstrofos tipográficos, `_` frente a espacio, números de pista y de cara al principio, sufijos de copia como `(2)` y la extensión, y SHALL tratar como equivalentes `feat.`/`ft.`/`&`/`and`/`vs`, `Rmx`/`Remix` y la g que se come el apóstrofo (`Livin’`/`Living`). Las etiquetas de los WAV SHALL leerse tanto de ID3 como del bloque RIFF `LIST/INFO`.

#### Scenario: WAV nombrado solo por su cara
- **WHEN** la lista pide "Javi Boss – Oh Shit" y existe `A.wav` con artista "Javi Boss" y título "Oh Shit" en su bloque RIFF INFO
- **THEN** el archivo es candidato de esa canción

#### Scenario: Nombre con guiones bajos y número de pista
- **WHEN** la lista pide "The Stunned Guys – Raise Cain" y existe `101_the_stunned_guys_-_raise_cain_(masters_of_hardcore_anthem_2007).flac`
- **THEN** el archivo es candidato de esa canción

#### Scenario: Artista en la carpeta
- **WHEN** la lista pide "Distortion – Raveworld" y existe `Distortion/DJ Distortion - Raveworld.mp3`
- **THEN** el archivo es candidato de esa canción

#### Scenario: Orden invertido
- **WHEN** existe `05. I Wanna Feel That Song (Perfect Mix) - EDU.flac` y la lista pide "EDU – I Wanna Feel That Song (Perfect Mix)"
- **THEN** el archivo es candidato de esa canción

#### Scenario: Canción distinta del mismo artista
- **WHEN** la lista pide "RoughSketch – Mask" y existen `RoughSketch - Mask.mp3` y `RoughSketch - Muscari.mp3`
- **THEN** solo `RoughSketch - Mask.mp3` es candidato

### Requirement: La versión distingue canciones
Un remix, mix o versión con nombre propio SHALL considerarse una canción distinta del original. Si la lista indica una versión, solo SHALL aceptarse una copia con esa versión. Si no la indica, las copias con otra versión con nombre propio MUST NOT aceptarse, salvo que esa versión lleve solo el nombre de los artistas de la lista ("Rising (Raul Soto & Miguel Serna Remix)" para "Raúl Soto & Miguel Serna – Rising"). Las indicaciones neutras (`Original Mix`, `Extended Mix`, `Remaster`, `Remastered`, `Radio Edit`, el año) MUST NOT impedir la coincidencia. Si la lista pide una versión neutra de forma explícita (`Original Mix`), MUST NOT aceptarse ningún remix, aunque sea de los propios artistas.

Si no hay ninguna copia de la versión pedida, las copias de otras versiones SHALL ofrecerse como candidatos para que el usuario elija una a mano, con la canción marcada para revisión. MUST NOT aceptarse solas, y MUST NOT ofrecerse si existe alguna copia de la versión pedida.

#### Scenario: Remix pedido
- **WHEN** la lista pide "Dasha – My Way (DJ Juanma Remix)" y existen `Dasha - My Way (DJ Juanma Remix).wav` y `B. Dasha - My Way (Tim Wokan Remix).wav`
- **THEN** solo la copia del DJ Juanma Remix es candidata

#### Scenario: Original pedido
- **WHEN** la lista pide "Distortion – Raveworld" sin versión y existen `Distortion - Raveworld (Remastered).mp3` y `Distortion - Raveworld (X Remix).mp3`
- **THEN** la copia Remastered es candidata y la del remix no

#### Scenario: Remix de los propios artistas
- **WHEN** la lista pide "Raúl Soto & Miguel Serna – Rising" sin versión y existe un archivo con la etiqueta de título "Rising (Raul Soto & Miguel Serna Remix)"
- **THEN** el archivo es una copia aceptada de la canción

#### Scenario: Solo existen otras versiones
- **WHEN** la lista pide "DJ Litos & Barracas – I Kissed a Girl" sin versión y solo existen sus remixes "Di Carlo Remix" y "Raul Soto & Miguel Serna Remix"
- **THEN** los dos remixes son candidatos sin aceptar, la canción queda no encontrada y marcada para revisión, y el usuario puede elegir uno a mano

#### Scenario: Versión del archivo sin paréntesis frente a artistas del nombre
- **WHEN** la lista pide "Jordan James – Livin’ on a Prayer (Miguel Serna & Raúl Soto Remix)" y existen `… Living On A Prayer (Raul Soto & Miguel Serna Mix).MP3` y `Dj Raul Soto & Dj Miguel Serna … - Living On A Prayer (Original Mix).MP3`
- **THEN** solo se acepta el remix, con confianza segura: los nombres del artista en el Original Mix no cuentan como su versión

### Requirement: Confianza de la coincidencia
Cada canción con candidatos SHALL tener una confianza: **segura** si la copia elegida coincide en artista, título y versión, y **dudosa** si falta alguno o hay candidatos muy parecidos entre sí que podrían ser otra canción. Las canciones dudosas SHALL marcarse para revisión, y entran en la playlist con la copia elegida mientras el usuario no indique lo contrario.

#### Scenario: Archivo sin artista
- **WHEN** la lista pide "Versus – Weekend" y el único candidato es `D2. Weekend.wav`, sin artista en el nombre, la carpeta ni las etiquetas
- **THEN** la canción tiene ese candidato con confianza dudosa y aparece marcada para revisión

### Requirement: Analizar solo los candidatos y recordar los análisis
La búsqueda SHALL analizar únicamente los archivos candidatos, con el mismo análisis y clasificación que el resto de la aplicación. Cada análisis SHALL guardarse y reutilizarse en búsquedas posteriores mientras el archivo conserve su tamaño y su fecha de modificación. Un archivo modificado MUST volver a analizarse.

#### Scenario: Segunda búsqueda
- **WHEN** el usuario repite la búsqueda de una lista sobre las mismas carpetas sin cambiar ningún archivo
- **THEN** no se vuelve a analizar ningún archivo y el resultado es el mismo

#### Scenario: Archivo sustituido
- **WHEN** entre dos búsquedas el usuario sustituye un candidato por una copia nueva con el mismo nombre
- **THEN** la segunda búsqueda analiza la copia nueva

### Requirement: Elegir la mejor copia
De los candidatos de cada canción SHALL elegirse uno, aplicando en orden: 1) clasificación (legítimo, sospechoso, fake, error); 2) WAV o FLAC antes que MP3; 3) en MP3, mayor bitrate; en ambos, mayor frecuencia de corte; 4) mayor duración. Si todo empata, SHALL ganar la primera por ruta, para que la elección sea siempre la misma.

#### Scenario: El formato no gana a la calidad real
- **WHEN** una canción tiene un FLAC clasificado como fake y un MP3 de 320 kbps legítimo
- **THEN** se elige el MP3 de 320 kbps

#### Scenario: Sin pérdida antes que MP3
- **WHEN** una canción tiene un WAV legítimo y un MP3 de 320 kbps legítimo
- **THEN** se elige el WAV

#### Scenario: Desempate por duración
- **WHEN** una canción tiene dos FLAC legítimos con la misma frecuencia de corte, de 3:10 y de 5:42
- **THEN** se elige el de 5:42

### Requirement: Estado de calidad de cada canción
Cada canción SHALL quedar en un estado: **óptima** si la copia elegida es legítima y es WAV, FLAC o un MP3 de al menos 320 kbps; **baja calidad** si la copia elegida es sospechosa, fake, un MP3 de menos de 320 kbps o no se ha podido analizar; **no encontrada** si no tiene candidatos.

#### Scenario: Solo copias fake
- **WHEN** todas las copias de una canción son FLAC clasificados como fake
- **THEN** la canción queda en baja calidad, con la mejor de esas copias como copia actual

#### Scenario: MP3 de 256 kbps legítimo
- **WHEN** la única copia es un MP3 de 256 kbps legítimo
- **THEN** la canción queda en baja calidad

### Requirement: Revisión manual de una canción
El usuario SHALL poder elegir para una canción otro de sus candidatos, o indicar que ninguno es la canción. La elección SHALL guardarse, recalcular el estado de la canción y prevalecer sobre la elección automática si se repite la búsqueda, mientras el archivo elegido siga existiendo.

#### Scenario: Elegir otra copia
- **WHEN** el usuario cambia la copia de una canción por otro candidato que es un MP3 de 192 kbps
- **THEN** la canción pasa a baja calidad y la playlist y el listado reflejan el cambio

#### Scenario: Ningún candidato es la canción
- **WHEN** el usuario indica que ningún candidato de una canción dudosa es correcto
- **THEN** la canción pasa a no encontrada

### Requirement: Progreso y cancelación de la búsqueda
La búsqueda SHALL ejecutarse como un trabajo en segundo plano que informe de su fase (indexando, buscando, analizando), de los archivos analizados sobre el total de candidatos y del recuento parcial por estado. SHALL poder cancelarse; lo ya analizado se conserva y las canciones sin terminar quedan pendientes.

#### Scenario: Cancelar mientras analiza
- **WHEN** el usuario cancela la búsqueda con 40 de 120 candidatos analizados
- **THEN** el trabajo queda cancelado, esos 40 análisis quedan guardados y las canciones sin analizar aparecen como pendientes

### Requirement: Listado de canciones por mejorar
La API SHALL devolver y permitir descargar en CSV y XLSX las canciones en baja calidad y las no encontradas de una búsqueda, en el orden de sus listas. Cada fila SHALL incluir la lista de origen, su posición, el artista, el título, la versión, el estado, el motivo y, si la hay, la copia actual con su ruta en el Mac, formato, clasificación y bitrate.

#### Scenario: Descargar el listado en XLSX
- **WHEN** una búsqueda tiene 150 canciones óptimas, 30 en baja calidad y 20 no encontradas y el usuario descarga el listado en XLSX
- **THEN** el archivo tiene 50 filas, con el motivo de cada una ("Solo copias fake", "MP3 de 192 kbps", "No encontrada"…)

### Requirement: Conservación de las búsquedas
Cada búsqueda, con sus listas, la asignación de columnas, los candidatos, las elecciones y las revisiones manuales, SHALL guardarse y conservarse el mismo periodo que los trabajos de análisis. El archivo subido MUST NOT conservarse tras leerlo.

#### Scenario: Reiniciar el contenedor
- **WHEN** el usuario reinicia el contenedor con el mismo directorio de datos
- **THEN** sus búsquedas anteriores siguen disponibles con sus revisiones manuales
