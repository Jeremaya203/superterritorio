# Nomenclátor incluido

Datos de [GeoNames](https://www.geonames.org/) bajo licencia
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), descargados el 2026-12-03 sin modificar:

- `cities15000.zip`: ciudades del mundo con más de 15 000 habitantes.
- `CO.zip`: todos los lugares de Colombia.

Se incluyen para que la ubicación por topónimos funcione sin conexión. Otros países
(`--pais XX`) se descargan de GeoNames la primera vez y quedan en caché.

## Nomenclátor fino de OpenStreetMap

- `CO-osm.tsv.gz`: barrios, sectores, veredas y cerros de Colombia con nombre
  (`place=neighbourhood|suburb|quarter|borough|square|locality|hamlet|village|isolated_dwelling`
  y `natural=peak|hill|volcano|ridge`), un punto por lugar. Generado con
  `herramientas/generar_nomenclator_osm.py` a partir del extracto de Colombia de
  [Geofabrik](https://download.geofabrik.de/south-america/colombia.html).

Datos © colaboradores de [OpenStreetMap](https://www.openstreetmap.org/copyright),
disponibles bajo la [Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
Este archivo es una base de datos derivada y se distribuye bajo la misma licencia ODbL;
no la cubre la licencia AGPL del código.
