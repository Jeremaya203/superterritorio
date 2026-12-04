# Evaluación (2026-12-04)

31 mapas con georreferencia verdadera conocida: 10 hojas topográficas históricas del USGS
(dominio público; 5 de Puerto Rico, con topónimos en español), 12 mapas sintéticos de Colombia
y 9 pantallazos de OpenStreetMap (4 de ellos, o06–o09, de control: ver abajo). El conjunto se regenera con `herramientas/descargar_prueba.py`
y `herramientas/generar_sinteticos.py`; las imágenes no van en el repositorio.

El error se mide así: se transforma una malla de 5 × 5 píxeles con la georreferencia estimada y
con la verdadera, y se toma la mediana de las distancias geodésicas. Una abstención no cuenta
como error, pero tampoco como acierto.

**Cambio del 2026-12-04, ajuste fino por topónimos:** cuando un nombre no tiene su símbolo
bien localizado (por ejemplo, el punto de la ciudad toca un río), queda decenas de píxeles corrido.
Ahora se saca el peor punto, se reajusta sin él y se descarta si cae a más de 3 veces el residuo
típico de los demás. Con eso el error mediano por topónimos bajó en s10 de 3,7 km a 7 m, en s11 de
1,4 km a 294 m y en los pantallazos de OpenStreetMap de 316–466 m a 32–181 m; los mapas con
cuadrícula no cambian. El umbral (3 veces y un piso de 10 px) se fijó de antemano, no se afinó.

**Cambio del 2026-12-04, nomenclátor fino de OpenStreetMap:** GeoNames no trae los barrios ni
los cerros que rotulan un mapa de ciudad, así que o01 (Bogotá, centro) y o02 (Medellín, centro)
se abstenían. Ahora, con `--pais CO`, también se buscan 61 681 barrios, sectores, veredas y cerros
de OpenStreetMap (0,7 MB en el paquete, ODbL), se unen los nombres escritos en dos o tres renglones
(«Cerro El / Volador»), se acepta un prefijo genérico opcional («Cerro de Monserrate» / «Monserrate»)
y, entre homónimos, se prefieren los que tienen cerca otros nombres leídos. Resultado: o01 a 9,5 m,
o02 a 88 m, o04 de 163 a 61 m; el resto, igual o con cambios de pocos metros.

**Mapas de control (o06–o09):** Cali, Bucaramanga, Barranquilla y Pereira se agregaron *después*
de afinar con o01 y o02 y se midieron una sola vez: 2 ubicados (Cali a 3,4 m, Bucaramanga a 7,6 m),
2 abstenciones (solo 3 nombres reconocidos en cada uno) y 0 ubicaciones falsas.

**Circularidad, dicha de frente:** los pantallazos de prueba son teselas de OpenStreetMap y el
nomenclátor fino sale de los mismos datos, así que cada etiqueta cae justo sobre su punto. En un
mapa impreso por otra fuente (un plano municipal) los barrios se rotulan donde el
cartógrafo quiso y el error será mayor. Falta medir con mapas de ciudad que no vengan de OSM.

**Advertencia honesta:** los parámetros de la herramienta se ajustaron mirando este mismo
conjunto. Las cifras son optimistas hasta medir con mapas que no se usaron para afinarla.

## PP-OCRv5 (motor por defecto)

- Mapas: 31 · ubicados: 29 · abstenciones: 2
- Ubicados con error mediano ≤ 10 píxeles: 28
- Error mediano (mediana entre mapas ubicados): 61.3 m
- Tiempo mediano por mapa: 2.4 s

| id | tipo | variante | estado | método | puntos | error mediano | error máx. | px | s |
|---|---|---|---|---|---|---|---|---|---|
| u01 | usgs | topo-historico-1:20000 | ubicado | cuadricula-geografica | 12 | 4.6 m | 9.8 m | 1.7 | 16.2 |
| u02 | usgs | topo-historico-1:30000 | ubicado | cuadricula-geografica | 14 | 25.2 m | 28.2 m | 9.1 | 12.2 |
| u03 | usgs | topo-historico-1:20000 | ubicado | cuadricula-geografica | 15 | 6.4 m | 14.8 m | 2.3 | 17.4 |
| u04 | usgs | topo-historico-1:20000 | ubicado | cuadricula-geografica | 15 | 6.8 m | 9.9 m | 2.5 | 17.9 |
| u05 | usgs | topo-historico-1:25000 | ubicado | cuadricula-geografica | 12 | 20.6 m | 33.6 m | 7.3 | 12.3 |
| u06 | usgs | topo-historico-1:24000 | ubicado | cuadricula-geografica | 13 | 9.3 m | 16.4 m | 3.4 | 27.3 |
| u07 | usgs | topo-historico-1:24000 | ubicado | cuadricula-geografica | 15 | 3.4 m | 10.5 m | 1.2 | 27.1 |
| u08 | usgs | topo-historico-1:62500 | ubicado | cuadricula-geografica | 12 | 15.0 m | 38.8 m | 2.7 | 21.3 |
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
| s09 | sintetico | d-sin-cuadricula | ubicado | toponimos | 13 | 15.8 m | 43.1 m | 0.1 | 2.7 |
| s10 | sintetico | d-sin-cuadricula-pantallazo | ubicado | toponimos | 10 | 8.7 m | 13.5 m | 0.0 | 1.7 |
| s11 | sintetico | d-sin-cuadricula | ubicado | toponimos | 14 | 297.9 m | 978.9 m | 2.4 | 2.1 |
| o01 | osm | ciudad | ubicado | toponimos | 15 | 9.5 m | 18.8 m | 2.0 | 0.6 |
| o02 | osm | ciudad-pantallazo | ubicado | toponimos | 5 | 88.3 m | 107.0 m | 9.2 | 0.4 |
| o03 | osm | regional | ubicado | toponimos | 43 | 147.9 m | 284.9 m | 1.0 | 1.6 |
| o04 | osm | regional-pantallazo | ubicado | toponimos | 36 | 61.3 m | 122.2 m | 0.2 | 1.2 |
| o05 | osm | regional | ubicado | toponimos | 23 | 28.1 m | 47.8 m | 0.4 | 0.8 |
| o06 | osm | ciudad-control | ubicado | toponimos | 30 | 3.4 m | 6.2 m | 0.7 | 1.8 |
| o07 | osm | ciudad-control | ubicado | toponimos | 7 | 7.6 m | 13.7 m | 0.8 | 0.5 |
| o08 | osm | ciudad-control | abstencion | — | 0 | — m | — m | — | 0.3 |
| o09 | osm | ciudad-control | abstencion | — | 0 | — m | — m | — | 0.2 |

## Motivos de abstención y advertencias

- **u09**: El mapa no nombra su datum: se asume WGS 84 (puede desplazar decenas a cientos de metros).
- **u10**: El mapa no nombra su datum: se asume WGS 84 (puede desplazar decenas a cientos de metros).
- **s01**: El mapa no nombra su datum: se asume WGS 84 (puede desplazar decenas a cientos de metros).
- **s02**: El mapa no nombra su datum: se asume WGS 84 (puede desplazar decenas a cientos de metros).
- **s03**: El mapa no nombra su datum: se asume WGS 84 (puede desplazar decenas a cientos de metros).
- **s04**: El mapa no nombra su datum: se asume WGS 84 (puede desplazar decenas a cientos de metros).
- **s05**: Sistema de coordenadas: EPSG:9377 (el mapa nombra el origen nacional (CTM12)).
- **s12**: Sistema de coordenadas: EPSG:9377 (el mapa nombra el origen nacional (CTM12)).
- **s06**: Cuadrícula geográfica: no hay al menos 3 etiquetas coherentes en X (longitud/este) ni en Y (latitud/norte) (1 etiquetas leídas). / Sistema de coordenadas: EPSG:9377 (el mapa nombra el origen nacional (CTM12)).
- **s07**: Sistema de coordenadas: EPSG:32618 (UTM zona 18 N, WGS 84 (datum asumido si no se nombra)).
- **s08**: Sistema de coordenadas: EPSG:32618 (UTM zona 18 N, WGS 84 (datum asumido si no se nombra)).
- **s09**: Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, así que el error es mayor que con una cuadrícula.
- **s10**: Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, así que el error es mayor que con una cuadrícula.
- **s11**: Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, así que el error es mayor que con una cuadrícula.
- **o01**: Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, así que el error es mayor que con una cuadrícula.
- **o02**: Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, así que el error es mayor que con una cuadrícula.
- **o03**: Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, así que el error es mayor que con una cuadrícula.
- **o04**: Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, así que el error es mayor que con una cuadrícula.
- **o05**: Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, así que el error es mayor que con una cuadrícula.
- **o06**: Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, así que el error es mayor que con una cuadrícula.
- **o07**: Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, así que el error es mayor que con una cuadrícula.
- **o08**: Solo 3 textos coinciden con lugares conocidos; se necesitan 4.
- **o09**: Solo 3 textos coinciden con lugares conocidos; se necesitan 4.

## Tesseract (comparación)

Medido antes del nomenclátor fino, con los 27 mapas originales.

- Mapas: 27 · ubicados: 13 · abstenciones: 14
- Ubicados con error mediano ≤ 10 píxeles: 13
- Error mediano (mediana entre mapas ubicados): 228.0 m
- Tiempo mediano por mapa: 2.5 s

| id | tipo | variante | estado | método | puntos | error mediano | error máx. | px | s |
|---|---|---|---|---|---|---|---|---|---|
| u01 | usgs | topo-historico-1:20000 | ubicado | cuadricula-geografica | 7 | 6.2 m | 16.5 m | 2.3 | 39.5 |
| u02 | usgs | topo-historico-1:30000 | abstencion | — | 0 | — m | — m | — | 43.1 |
| u03 | usgs | topo-historico-1:20000 | abstencion | — | 0 | — m | — m | — | 42.9 |
| u04 | usgs | topo-historico-1:20000 | abstencion | — | 0 | — m | — m | — | 20.5 |
| u05 | usgs | topo-historico-1:25000 | abstencion | — | 0 | — m | — m | — | 53.3 |
| u06 | usgs | topo-historico-1:24000 | abstencion | — | 0 | — m | — m | — | 29.3 |
| u07 | usgs | topo-historico-1:24000 | abstencion | — | 0 | — m | — m | — | 26.4 |
| u08 | usgs | topo-historico-1:62500 | ubicado | cuadricula-geografica | 9 | 51.5 m | 149.0 m | 9.4 | 50.6 |
| u09 | usgs | topo-historico-1:125000 | abstencion | — | 0 | — m | — m | — | 33.5 |
| u10 | usgs | topo-historico-1:250000 | abstencion | — | 0 | — m | — m | — | 20.8 |
| s01 | sintetico | a-geografica-dms | ubicado | cuadricula-geografica | 18 | 228.0 m | 241.7 m | 2.8 | 1.9 |
| s02 | sintetico | a-geografica-dms-espaciada | ubicado | cuadricula-geografica | 15 | 524.7 m | 1040.0 m | 5.9 | 2.1 |
| s03 | sintetico | a-geografica-decimal | ubicado | cuadricula-geografica | 18 | 258.1 m | 294.5 m | 2.7 | 2.7 |
| s04 | sintetico | a-geografica-dms-oeste | ubicado | cuadricula-geografica | 19 | 323.8 m | 336.4 m | 2.9 | 2.2 |
| s05 | sintetico | b-plana-9377 | abstencion | — | 0 | — m | — m | — | 3.0 |
| s12 | sintetico | b-plana-9377-pdf | abstencion | — | 0 | — m | — m | — | 2.5 |
| s06 | sintetico | b-plana-9377 | ubicado | toponimos | 5 | 347.2 m | 949.6 m | 2.8 | 2.4 |
| s07 | sintetico | c-utm18n | ubicado | toponimos | 9 | 210.7 m | 411.6 m | 2.6 | 2.0 |
| s08 | sintetico | c-utm18n | abstencion | — | 0 | — m | — m | — | 1.9 |
| s09 | sintetico | d-sin-cuadricula | ubicado | toponimos | 11 | 17.0 m | 50.8 m | 0.1 | 1.7 |
| s10 | sintetico | d-sin-cuadricula-pantallazo | ubicado | toponimos | 6 | 12.8 m | 25.2 m | 0.1 | 1.5 |
| s11 | sintetico | d-sin-cuadricula | ubicado | toponimos | 7 | 268.3 m | 944.8 m | 2.1 | 2.5 |
| o01 | osm | ciudad | abstencion | — | 0 | — m | — m | — | 1.5 |
| o02 | osm | ciudad-pantallazo | abstencion | — | 0 | — m | — m | — | 1.3 |
| o03 | osm | regional | abstencion | — | 0 | — m | — m | — | 1.1 |
| o04 | osm | regional-pantallazo | ubicado | toponimos | 8 | 304.3 m | 498.3 m | 1.0 | 1.2 |
| o05 | osm | regional | ubicado | toponimos | 11 | 119.7 m | 219.6 m | 1.6 | 1.1 |

## Motivos de abstención y advertencias

- **u02**: Cuadrícula geográfica: los valores no siguen un intervalo regular; parecen números sueltos y no una cuadrícula. / Solo 2 textos coinciden con lugares conocidos; se necesitan 4.
- **u03**: Cuadrícula geográfica: los valores no siguen un intervalo regular; parecen números sueltos y no una cuadrícula. / Los topónimos no forman una ubicación coherente (se necesitan 4).
- **u04**: Cuadrícula geográfica: el eje Y tiene menos de 3 etiquetas coherentes, incluidas las marcas de minutos. / Los topónimos no forman una ubicación coherente (se necesitan 4).
- **u05**: Cuadrícula geográfica: el eje X tiene menos de 3 etiquetas coherentes, incluidas las marcas de minutos. / Solo 0 textos coinciden con lugares conocidos; se necesitan 4.
- **u06**: Cuadrícula geográfica: las escalas de los dos ejes no concuerdan (razón 3.79); probablemente se mezclaron números que no son coordenadas. / Cuadrícula plana: no hay al menos 3 etiquetas coherentes en X (longitud/este) ni en Y (latitud/norte) (6 etiquetas leídas). / Los topónimos no forman una ubicación coherente (se necesitan 4).
- **u07**: Cuadrícula geográfica: los valores no siguen un intervalo regular; parecen números sueltos y no una cuadrícula. / Cuadrícula plana: no hay al menos 3 etiquetas coherentes en Y (latitud/norte) (7 etiquetas leídas). / Los topónimos no forman una ubicación coherente (se necesitan 4).
- **u09**: Cuadrícula geográfica: no hay al menos 3 etiquetas coherentes en X (longitud/este) ni en Y (latitud/norte) (1 etiquetas leídas). / Cuadrícula plana: no hay al menos 3 etiquetas coherentes en X (longitud/este) ni en Y (latitud/norte) (7 etiquetas leídas). / Solo 2 textos coinciden con lugares conocidos; se necesitan 4.
- **u10**: Cuadrícula geográfica: no hay al menos 3 etiquetas coherentes en Y (latitud/norte) (7 etiquetas leídas). / Cuadrícula plana: no hay al menos 3 etiquetas coherentes en Y (latitud/norte) (8 etiquetas leídas). / Los topónimos no forman una ubicación coherente (se necesitan 4).
- **s01**: El mapa no nombra su datum: se asume WGS 84 (puede desplazar decenas a cientos de metros).
- **s02**: El mapa no nombra su datum: se asume WGS 84 (puede desplazar decenas a cientos de metros).
- **s03**: El mapa no nombra su datum: se asume WGS 84 (puede desplazar decenas a cientos de metros).
- **s04**: El mapa no nombra su datum: se asume WGS 84 (puede desplazar decenas a cientos de metros).
- **s05**: Cuadrícula plana: las escalas de los dos ejes no concuerdan (razón 0.06); probablemente se mezclaron números que no son coordenadas. / Los 4 topónimos que coinciden están amontonados en una parte pequeña de la imagen (578 × 589 px): no alcanzan para ubicar el mapa entero sin arriesgarse.
- **s12**: Cuadrícula plana: las escalas de los dos ejes no concuerdan (razón 0.06); probablemente se mezclaron números que no son coordenadas. / Los 4 topónimos que coinciden están amontonados en una parte pequeña de la imagen (693 × 525 px): no alcanzan para ubicar el mapa entero sin arriesgarse.
- **s06**: Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, así que el error es mayor que con una cuadrícula.
- **s07**: Cuadrícula plana: las escalas de los dos ejes no concuerdan (razón 0.05); probablemente se mezclaron números que no son coordenadas. / Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, así que el error es mayor que con una cuadrícula.
- **s08**: Cuadrícula plana: las escalas de los dos ejes no concuerdan (razón 0.10); probablemente se mezclaron números que no son coordenadas. / Los topónimos no forman una ubicación coherente (se necesitan 4).
- **s09**: Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, así que el error es mayor que con una cuadrícula.
- **s10**: Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, así que el error es mayor que con una cuadrícula.
- **s11**: Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, así que el error es mayor que con una cuadrícula.
- **o01**: Solo 0 textos coinciden con lugares conocidos; se necesitan 4.
- **o02**: Solo 3 textos coinciden con lugares conocidos; se necesitan 4.
- **o03**: Los topónimos no forman una ubicación coherente (se necesitan 4).
- **o04**: Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, así que el error es mayor que con una cuadrícula.
- **o05**: Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, así que el error es mayor que con una cuadrícula.
