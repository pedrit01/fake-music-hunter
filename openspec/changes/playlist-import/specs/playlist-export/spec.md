# Spec Delta

## MODIFIED Requirements

### Requirement: Playlist de Traktor
La API SHALL generar, por cada lista de una búsqueda, un archivo `.nml` que Traktor Pro 4 pueda importar como playlist, en el orden de la lista. Si la lista viene de un XLSX o CSV, SHALL contener las canciones óptimas, cada una con la copia elegida y con el nombre de la lista como nombre de la playlist. Si viene de una playlist, SHALL contener todas las entradas que tengan archivo, con la copia elegida o, si no hay, la original. Una entrada cuyo archivo falta y que solo tiene una coincidencia dudosa MUST NOT incluirse hasta que el usuario la elija. Además, su nombre SHALL terminar en "(revisada)".

#### Scenario: Importar en Traktor
- **WHEN** el usuario descarga la playlist de "Hardcore internacional" y la importa en Traktor Pro 4 con "Import Playlist"
- **THEN** Traktor crea la playlist "Hardcore internacional" con las canciones óptimas, en el orden de la lista, y todas se pueden cargar en un deck

#### Scenario: Canciones que no entran
- **WHEN** una lista de un XLSX tiene 200 canciones, de las que 150 son óptimas
- **THEN** la playlist tiene esas 150 canciones, y las 50 restantes están en el listado de canciones por mejorar

#### Scenario: Playlist revisada
- **WHEN** una playlist importada tiene 52 canciones: 40 se conservan, 7 tienen una copia mejor, 4 no la tienen y a 1 le falta el archivo
- **THEN** la playlist descargada tiene 51 canciones en su orden original, 7 de ellas con la copia mejor

#### Scenario: Coincidencia dudosa de un archivo que falta
- **WHEN** falta el archivo de "Free" y lo más parecido es "Flying free"
- **THEN** la playlist descargada no incluye ninguna de las dos hasta que el usuario elija
