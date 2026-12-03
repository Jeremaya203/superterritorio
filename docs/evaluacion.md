# Evaluación (2026-12-03)

27 mapas con georreferencia verdadera conocida: 10 hojas topográficas históricas del USGS
(dominio público; 5 de Puerto Rico, con topónimos en español), 12 mapas sintéticos de Colombia
y 5 pantallazos de OpenStreetMap. El conjunto se regenera con `herramientas/descargar_prueba.py`
y `herramientas/generar_sinteticos.py`; las imágenes no van en el repositorio.

El error se mide así: se transforma una malla de 5 × 5 píxeles con la georreferencia estimada y
con la verdadera, y se toma la mediana de las distancias geodésicas. Una abstención no cuenta
como error, pero tampoco como acierto.

**Advertencia honesta:** los parámetros de la herramienta se ajustaron mirando este mismo
conjunto. Las cifras son optimistas hasta medir con mapas que no se usaron para afinarla.

## PP-OCRv5 (motor por defecto)

| id | tipo | variante | estado | método | puntos | error mediano | error máx. | px | s |
|---|---|---|---|---|---|---|---|---|---|
| u01 | usgs | topo-historico-1:20000 | ubicado | cuadricula-geografica | 12 | 4.6 m | 9.8 m | 1.7 | 16.2 |
| u02 | usgs | topo-historico-1:30000 | ubicado | cuadricula-geografica | 14 | 25.2 m | 28.2 m | 9.1 | 12.2 |
| u03 | usgs | topo-historico-1:20000 | ubicado | cuadricula-geografica | 15 | 6.4 m | 14.8 m | 2.3 | 17.4 |
| u04 | usgs | topo-historico-1:20000 | ubicado | cuadricula-geografica | 15 | 6.8 m | 9.9 m | 2.5 | 17.9 |
| u05 | usgs | topo-historico-1:25000 | ubicado | cuadricula-geografica | 12 | 20.6 m | 33.6 m | 7.3 | 12.4 |
| u06 | usgs | topo-historico-1:24000 | ubicado | cuadricula-geografica | 13 | 9.3 m | 16.4 m | 3.4 | 27.3 |
| u07 | usgs | topo-historico-1:24000 | ubicado | cuadricula-geografica | 15 | 3.4 m | 10.5 m | 1.2 | 27.1 |
| u08 | usgs | topo-historico-1:62500 | ubicado | cuadricula-geografica | 12 | 15.0 m | 38.8 m | 2.7 | 21.4 |
| u09 | usgs | topo-historico-1:125000 | ubicado | cuadricula-geografica | 9 | 79.9 m | 213.2 m | 7.4 | 15.4 |
| u10 | usgs | topo-historico-1:250000 | ubicado | cuadricula-geografica | 19 | 400.0 m | 1189.4 m | 12.2 | 22.9 |
| s01 | sintetico | a-geografica-dms | ubicado | cuadricula-geografica | 20 | 318.5 m | 381.5 m | 3.9 | 2.2 |
| s02 | sintetico | a-geografica-dms-espaciada | ubicado | cuadricula-geografica | 21 | 395.3 m | 435.8 m | 4.5 | 2.7 |
| s03 | sintetico | a-geografica-decimal | ubicado | cuadricula-geografica | 20 | 355.6 m | 397.9 m | 3.7 | 2.3 |
| s04 | sintetico | a-geografica-dms-oeste | ubicado | cuadricula-geografica | 19 | 471.5 m | 510.5 m | 4.2 | 2.3 |
| s05 | sintetico | b-plana-9377 | ubicado | cuadricula-plana | 25 | 148.5 m | 407.6 m | 1.3 | 3.2 |
| s12 | sintetico | b-plana-9377-pdf | ubicado | cuadricula-plana | 28 | 120.7 m | 165.9 m | 1.1 | 2.9 |
| s06 | sintetico | b-plana-9377 | ubicado | cuadricula-plana | 14 | 454.1 m | 1247.3 m | 3.6 | 2.9 |
| s07 | sintetico | c-utm18n | ubicado | cuadricula-plana | 27 | 157.5 m | 400.5 m | 1.9 | 2.4 |
| s08 | sintetico | c-utm18n | ubicado | cuadricula-plana | 25 | 218.7 m | 392.6 m | 2.7 | 2.2 |
| s09 | sintetico | d-sin-cuadricula | ubicado | toponimos | 13 | 15.8 m | 43.1 m | 0.1 | 2.4 |
| s10 | sintetico | d-sin-cuadricula-pantallazo | ubicado | toponimos | 17 | 3731.2 m | 7196.6 m | 16.5 | 1.7 |
| s11 | sintetico | d-sin-cuadricula | ubicado | toponimos | 18 | 1391.6 m | 2489.6 m | 11.1 | 2.1 |
| o01 | osm | ciudad | abstencion | — | 0 | — m | — m | — | 0.6 |
| o02 | osm | ciudad-pantallazo | abstencion | — | 0 | — m | — m | — | 0.4 |
| o03 | osm | regional | ubicado | toponimos | 47 | 315.8 m | 605.8 m | 2.1 | 1.5 |
| o04 | osm | regional-pantallazo | ubicado | toponimos | 40 | 466.0 m | 979.0 m | 1.5 | 1.2 |
| o05 | osm | regional | ubicado | toponimos | 31 | 452.2 m | 758.2 m | 5.9 | 0.8 |

## Tesseract (comparación)

| id | tipo | variante | estado | método | puntos | error mediano | error máx. | px | s |
|---|---|---|---|---|---|---|---|---|---|
| u01 | usgs | topo-historico-1:20000 | ubicado | cuadricula-geografica | 7 | 6.2 m | 16.5 m | 2.3 | 39.5 |
| u02 | usgs | topo-historico-1:30000 | abstencion | — | 0 | — m | — m | — | 43.1 |
| u03 | usgs | topo-historico-1:20000 | abstencion | — | 0 | — m | — m | — | 42.9 |
| u04 | usgs | topo-historico-1:20000 | abstencion | — | 0 | — m | — m | — | 20.5 |
| u05 | usgs | topo-historico-1:25000 | abstencion | — | 0 | — m | — m | — | 53.4 |
| u06 | usgs | topo-historico-1:24000 | abstencion | — | 0 | — m | — m | — | 29.3 |
| u07 | usgs | topo-historico-1:24000 | abstencion | — | 0 | — m | — m | — | 26.4 |
| u08 | usgs | topo-historico-1:62500 | ubicado | cuadricula-geografica | 9 | 51.5 m | 149.0 m | 9.4 | 50.6 |
| u09 | usgs | topo-historico-1:125000 | abstencion | — | 0 | — m | — m | — | 33.5 |
| u10 | usgs | topo-historico-1:250000 | abstencion | — | 0 | — m | — m | — | 20.8 |
| s01 | sintetico | a-geografica-dms | ubicado | cuadricula-geografica | 18 | 228.0 m | 241.7 m | 2.8 | 1.9 |
| s02 | sintetico | a-geografica-dms-espaciada | ubicado | cuadricula-geografica | 15 | 524.7 m | 1040.0 m | 5.9 | 2.1 |
| s03 | sintetico | a-geografica-decimal | ubicado | cuadricula-geografica | 18 | 258.1 m | 294.5 m | 2.7 | 2.7 |
| s04 | sintetico | a-geografica-dms-oeste | ubicado | cuadricula-geografica | 19 | 323.8 m | 336.4 m | 2.9 | 2.2 |
| s05 | sintetico | b-plana-9377 | ubicado | toponimos | 7 | 3789.8 m | 7321.6 m | 34.4 | 3.1 |
| s12 | sintetico | b-plana-9377-pdf | ubicado | toponimos | 6 | 2937.7 m | 6189.8 m | 26.6 | 2.5 |
| s06 | sintetico | b-plana-9377 | ubicado | toponimos | 6 | 1058.7 m | 2104.3 m | 8.5 | 2.4 |
| s07 | sintetico | c-utm18n | ubicado | toponimos | 11 | 776.8 m | 1251.7 m | 9.6 | 2.0 |
| s08 | sintetico | c-utm18n | abstencion | — | 0 | — m | — m | — | 1.9 |
| s09 | sintetico | d-sin-cuadricula | ubicado | toponimos | 12 | 307.6 m | 564.9 m | 2.6 | 1.7 |
| s10 | sintetico | d-sin-cuadricula-pantallazo | ubicado | toponimos | 10 | 3848.5 m | 6962.2 m | 17.1 | 1.5 |
| s11 | sintetico | d-sin-cuadricula | ubicado | toponimos | 8 | 2328.5 m | 4012.3 m | 18.6 | 2.5 |
| o01 | osm | ciudad | abstencion | — | 0 | — m | — m | — | 1.5 |
| o02 | osm | ciudad-pantallazo | abstencion | — | 0 | — m | — m | — | 1.3 |
| o03 | osm | regional | abstencion | — | 0 | — m | — m | — | 1.1 |
| o04 | osm | regional-pantallazo | ubicado | toponimos | 9 | 2074.5 m | 4671.6 m | 6.8 | 1.2 |
| o05 | osm | regional | ubicado | toponimos | 11 | 119.7 m | 219.6 m | 1.6 | 1.1 |
