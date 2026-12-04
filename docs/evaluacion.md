# Evaluación (2026-12-04)

44 mapas con georreferencia verdadera conocida: 10 hojas topográficas históricas del USGS
(dominio público; 5 de Puerto Rico, con topónimos en español), 12 mapas sintéticos de Colombia,
9 pantallazos de OpenStreetMap (4 de ellos, o06–o09, de control) y 13 planos municipales de Colombia
(5 de ellos, c01–c05, de control). Además, 12 planos municipales de control sin verdad exacta
(c06–c17) que se revisan a ojo. El conjunto se regenera con `herramientas/descargar_prueba.py`,
`herramientas/generar_sinteticos.py` y `herramientas/verdad_planos.py`; las imágenes y los planos
no van en el repositorio.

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

**Planos municipales (p01–p08, c01–c17):** planos en PDF de los planes municipales que
son públicos. Se usan solo para medir y **no se
distribuyen**. La verdad no sale de superterritorio: los PDF exportados de ArcMap traen las
coordenadas del margen como texto vectorial; cada una se ajusta a su línea de cuadrícula, el sistema
de coordenadas es el que nombra el plano (o el .prj del SHP/GDB que publica el municipio), y cada
verdad se revisó con una superposición de lugares de GeoNames. Ojo: ArcGIS llama
«MAGNA_Colombia_Este» a un sistema con meridiano -71,0775, que es Este Central (EPSG:3117).

- Antes: p01 Tunja a 729 km, p06 Villavicencio a 580 km y p08 Palmira a 972 km, los tres
  *ubicados* por topónimos en otro sitio; p02, p03, p05 y p07 por topónimos a 0,1–1 km; p04 se abstenía.
- Cambios: leer el origen MAGNA como lo escriben los planos municipales («MAGNA Colombia Bogotá», «longitud de
  origen 77°04'39"»…); si no lo nombran, probar los orígenes de Colombia y elegir el que pone los
  topónimos del mapa en su sitio (y preguntar si ninguno se distingue); leer «845.000» como
  coordenada plana; releer girados los números verticales; rehacer un eje con el giro y la escala
  del otro para descartar números de un mapa de localización o de una tabla; buscar la marca de
  cada etiqueta en el margen; y, por topónimos, abstenerse si las coincidencias no superan las
  esperables por azar o si la escala que implican no cuadra con la impresa.
- Después: los 8 por cuadrícula, de 0,3 a 3,3 m.
- **Control (c01–c17), medido una sola vez tras afinar:** Sogamoso 4,9 m, Riohacha 0,9 m, Pereira
  4,4 m y Yopal 6,0 m; Arauca se abstuvo porque la columna de una tabla de áreas tapó el eje norte.
  Se corrigió (el eje se rehace buscando entre todas las etiquetas planas) y quedó a 0,1 m, sin
  cambiar los demás. De los 12 sin verdad exacta, 4 se ubicaron (Barranquilla por su cuadrícula
  geográfica; Bucaramanga, Rionegro y Mocoa) y, revisados a ojo con lugares de GeoNames, quedaron
  en su sitio; 8 se abstuvieron. Ninguna ubicación falsa.

**Cambio del 2026-12-04, hojas que abarcan grados enteros:** u10 (San Francisco, 1:250 000,
2° × 1°) quedaba a 400 m. No era el OCR: en una hoja así los meridianos convergen y el marco es un
trapecio, que un ajuste afín en grados no puede representar (residuos de ±450 m de signo opuesto
arriba y abajo). Ahora una cuadrícula geográfica se ajusta también en una transversa de Mercator
centrada en el mapa, por mínimos cuadrados no lineales (cada etiqueta fija su meridiano o su
paralelo), y se usa esa solución solo si baja el residuo al menos un 30 % y un píxel. u10 pasó a
118 m (3,6 px); el resto es el datum: el mapa no lo nombra, la herramienta lo pregunta y con NAD27
queda en 42 m. Ningún otro mapa cambió, porque en hojas pequeñas la convergencia no se nota.

**Prueba a ciegas del 2026-12-04 (Fusagasugá):** Fabián probó en la app un plano municipal elegido al azar
(«Áreas de actividad», 2023, 1:20 000), con el mapa principal y dos cartelas
en la misma hoja. Se abstuvo: el plano nombra el sistema como «MAGNA_Colombia_Origen_Unico»
(el nombre de ArcGIS para CTM12), que no se reconocía, y direcciones como «Cra 7 Este» se
tomaban por el origen Este. Corregido (también se reconoce CTM12 por sus parámetros: falso este
5 000 000 y factor 0,9992): ahora se ubica en EPSG:9377 sin indicar nada, con las etiquetas de
las cartelas descartadas por no encajar con el mapa principal, y queda a 1,8 m de mediana frente a
la cuadrícula vectorial del PDF. No entra en la tabla porque el plano se miró para corregir la falla.

**Advertencia honesta:** los parámetros de la herramienta se ajustaron mirando este mismo
conjunto. Las cifras son optimistas hasta medir con mapas que no se usaron para afinarla.

## PP-OCRv5 (motor por defecto)

- Mapas con verdad: 44 · ubicados: 42 · abstenciones: 2
- Ubicados con error mediano ≤ 10 píxeles: 42
- Sin verdad exacta (se revisan a ojo): 12, ubicados: 4
- Error mediano (mediana entre mapas ubicados): 9.4 m
- Tiempo mediano por mapa: 9.8 s

| id | tipo | variante | estado | método | puntos | error mediano | error máx. | px | s |
|---|---|---|---|---|---|---|---|---|---|
| u01 | usgs | topo-historico-1:20000 | ubicado | cuadricula-geografica | 12 | 3.1 m | 5.0 m | 1.1 | 17.1 |
| u02 | usgs | topo-historico-1:30000 | ubicado | cuadricula-geografica | 14 | 17.0 m | 28.4 m | 6.2 | 13.2 |
| u03 | usgs | topo-historico-1:20000 | ubicado | cuadricula-geografica | 15 | 4.6 m | 8.7 m | 1.7 | 17.6 |
| u04 | usgs | topo-historico-1:20000 | ubicado | cuadricula-geografica | 15 | 6.8 m | 9.9 m | 2.5 | 14.4 |
| u05 | usgs | topo-historico-1:25000 | ubicado | cuadricula-geografica | 12 | 10.5 m | 29.8 m | 3.7 | 10.4 |
| u06 | usgs | topo-historico-1:24000 | ubicado | cuadricula-geografica | 13 | 9.3 m | 16.4 m | 3.4 | 20.6 |
| u07 | usgs | topo-historico-1:24000 | ubicado | cuadricula-geografica | 15 | 3.4 m | 10.5 m | 1.2 | 20.5 |
| u08 | usgs | topo-historico-1:62500 | ubicado | cuadricula-geografica | 12 | 15.0 m | 38.8 m | 2.7 | 17.1 |
| u09 | usgs | topo-historico-1:125000 | ubicado | cuadricula-geografica | 9 | 74.4 m | 209.7 m | 6.9 | 12.6 |
| u10 | usgs | topo-historico-1:250000 | ubicado | cuadricula-geografica | 19 | 117.6 m | 148.8 m | 3.6 | 18.6 |
| s01 | sintetico | a-geografica-dms | ubicado | cuadricula-geografica | 18 | 79.1 m | 192.0 m | 1.0 | 1.7 |
| s02 | sintetico | a-geografica-dms-espaciada | ubicado | cuadricula-geografica | 21 | 395.3 m | 435.8 m | 4.5 | 2.1 |
| s03 | sintetico | a-geografica-decimal | ubicado | cuadricula-geografica | 20 | 355.6 m | 397.9 m | 3.7 | 2.0 |
| s04 | sintetico | a-geografica-dms-oeste | ubicado | cuadricula-geografica | 19 | 471.5 m | 510.5 m | 4.2 | 2.0 |
| s05 | sintetico | b-plana-9377 | ubicado | cuadricula-plana | 25 | 148.5 m | 407.6 m | 1.3 | 2.7 |
| s12 | sintetico | b-plana-9377-pdf | ubicado | cuadricula-plana | 28 | 120.7 m | 165.9 m | 1.1 | 2.3 |
| s06 | sintetico | b-plana-9377 | ubicado | cuadricula-plana | 14 | 454.1 m | 1247.3 m | 3.6 | 2.4 |
| s07 | sintetico | c-utm18n | ubicado | cuadricula-plana | 27 | 157.5 m | 400.5 m | 1.9 | 2.0 |
| s08 | sintetico | c-utm18n | ubicado | cuadricula-plana | 26 | 201.4 m | 345.2 m | 2.5 | 1.9 |
| s09 | sintetico | d-sin-cuadricula | ubicado | toponimos | 13 | 15.8 m | 43.1 m | 0.1 | 2.5 |
| s10 | sintetico | d-sin-cuadricula-pantallazo | ubicado | toponimos | 10 | 8.7 m | 13.5 m | 0.0 | 1.5 |
| s11 | sintetico | d-sin-cuadricula | ubicado | toponimos | 14 | 297.9 m | 978.9 m | 2.4 | 1.9 |
| o01 | osm | ciudad | ubicado | toponimos | 15 | 9.5 m | 18.8 m | 2.0 | 0.6 |
| o02 | osm | ciudad-pantallazo | ubicado | toponimos | 5 | 88.3 m | 107.0 m | 9.2 | 0.4 |
| o03 | osm | regional | ubicado | toponimos | 43 | 147.9 m | 284.9 m | 1.0 | 1.3 |
| o04 | osm | regional-pantallazo | ubicado | toponimos | 36 | 61.3 m | 122.2 m | 0.2 | 1.1 |
| o05 | osm | regional | ubicado | toponimos | 23 | 28.1 m | 47.8 m | 0.4 | 0.7 |
| o06 | osm | ciudad-control | ubicado | toponimos | 30 | 3.4 m | 6.2 m | 0.7 | 1.9 |
| o07 | osm | ciudad-control | ubicado | toponimos | 7 | 7.6 m | 13.7 m | 0.8 | 0.5 |
| o08 | osm | ciudad-control | abstencion | — | 0 | — m | — m | — | 0.3 |
| o09 | osm | ciudad-control | abstencion | — | 0 | — m | — m | — | 0.2 |
| p01 | plano | plano-pdf | ubicado | cuadricula-plana | 16 | 0.8 m | 1.4 m | 0.3 | 24.1 |
| p02 | plano | plano-pdf | ubicado | cuadricula-plana | 29 | 1.1 m | 2.5 m | 0.2 | 19.2 |
| p03 | plano | plano-pdf | ubicado | cuadricula-plana | 22 | 3.3 m | 6.1 m | 0.2 | 15.1 |
| p04 | plano | plano-pdf | ubicado | cuadricula-plana | 27 | 0.3 m | 0.6 m | 0.3 | 19.5 |
| p05 | plano | plano-pdf | ubicado | cuadricula-plana | 44 | 0.7 m | 1.2 m | 0.4 | 41.4 |
| p06 | plano | plano-pdf | ubicado | cuadricula-plana | 22 | 1.7 m | 4.1 m | 0.2 | 16.0 |
| p07 | plano | plano-pdf | ubicado | cuadricula-plana | 26 | 0.6 m | 1.1 m | 0.2 | 15.6 |
| p08 | plano | plano-pdf | ubicado | cuadricula-plana | 18 | 0.9 m | 1.1 m | 0.6 | 27.5 |
| c01 | plano | plano-control | ubicado | cuadricula-plana | 32 | 4.9 m | 8.4 m | 3.9 | 32.8 |
| c02 | plano | plano-control | ubicado | cuadricula-plana | 8 | 0.9 m | 1.6 m | 0.7 | 32.8 |
| c03 | plano | plano-control | ubicado | cuadricula-geografica | 26 | 4.4 m | 5.4 m | 1.7 | 24.4 |
| c04 | plano | plano-control | ubicado | cuadricula-plana | 28 | 6.0 m | 8.7 m | 0.5 | 19.9 |
| c05 | plano | plano-control | ubicado | cuadricula-plana | 28 | 0.1 m | 0.3 m | 0.1 | 23.9 |
| c06 | plano | plano-control-origen-local | ubicado | cuadricula-geografica | 14 | sin verdad exacta (centro a 6.7 km de la cabecera) | — m | — | 15.5 |
| c07 | plano | plano-control-origen-local | abstencion | — | 0 | — m | — m | — | 27.0 |
| c08 | plano | plano-control-origen-local | ubicado | cuadricula-plana | 34 | sin verdad exacta (centro a 3.6 km de la cabecera) | — m | — | 32.2 |
| c09 | plano | plano-control-sin-verdad | abstencion | — | 0 | — m | — m | — | 45.1 |
| c10 | plano | plano-control-sin-verdad | ubicado | cuadricula-plana | 21 | sin verdad exacta (centro a 1.8 km de la cabecera) | — m | — | 4.8 |
| c11 | plano | plano-control-sin-verdad | abstencion | — | 0 | — m | — m | — | 2.5 |
| c12 | plano | plano-control-sin-verdad | abstencion | — | 0 | — m | — m | — | 9.1 |
| c13 | plano | plano-control-sin-verdad | abstencion | — | 0 | — m | — m | — | 13.6 |
| c14 | plano | plano-control-sin-verdad | abstencion | — | 0 | — m | — m | — | 1.3 |
| c15 | plano | plano-control-sin-verdad | abstencion | — | 0 | — m | — m | — | 4.2 |
| c16 | plano | plano-control-sin-verdad | abstencion | — | 0 | — m | — m | — | 1.5 |
| c17 | plano | plano-control-sin-verdad | ubicado | cuadricula-plana | 11 | sin verdad exacta (centro a 6.6 km de la cabecera) | — m | — | 4.8 |

## Motivos de abstención y advertencias

- **u09**: El mapa no nombra su datum: se asume WGS 84 (puede desplazar decenas a cientos de metros).
- **u10**: El mapa no nombra su datum: se asume WGS 84 (puede desplazar decenas a cientos de metros). / El mapa abarca lo suficiente para que los meridianos converjan: se ajustó en una transversa de Mercator local y no en grados (error medio 183 m → 29 m).
- **s01**: El mapa no nombra su datum: se asume WGS 84 (puede desplazar decenas a cientos de metros).
- **s02**: El mapa no nombra su datum: se asume WGS 84 (puede desplazar decenas a cientos de metros).
- **s03**: El mapa no nombra su datum: se asume WGS 84 (puede desplazar decenas a cientos de metros).
- **s04**: El mapa no nombra su datum: se asume WGS 84 (puede desplazar decenas a cientos de metros).
- **s05**: Cuadrícula geográfica: no hay al menos 3 etiquetas coherentes en X (longitud/este) ni en Y (latitud/norte) (2 etiquetas leídas). / Sistema de coordenadas: EPSG:9377 (el mapa nombra el origen nacional (CTM12)).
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
- **p01**: Cuadrícula geográfica: no hay al menos 3 etiquetas coherentes en X (longitud/este) ni en Y (latitud/norte) (3 etiquetas leídas). / Sistema de coordenadas: EPSG:3116 (el mapa nombra el origen Bogotá, MAGNA-SIRGAS).
- **p02**: Cuadrícula geográfica: no hay al menos 3 etiquetas coherentes en Y (latitud/norte) (5 etiquetas leídas). / Sistema de coordenadas: EPSG:3115 (el mapa nombra el origen Oeste, MAGNA-SIRGAS).
- **p03**: Cuadrícula geográfica: no hay al menos 3 etiquetas coherentes en X (longitud/este) ni en Y (latitud/norte) (1 etiquetas leídas). / Sistema de coordenadas: EPSG:3115 (el mapa nombra el origen Oeste, MAGNA-SIRGAS).
- **p04**: Sistema de coordenadas: EPSG:3116 (el mapa nombra el origen Bogotá, MAGNA-SIRGAS).
- **p05**: Cuadrícula geográfica: no hay al menos 3 etiquetas coherentes en Y (latitud/norte) (5 etiquetas leídas). / Sistema de coordenadas: EPSG:3116 (el mapa no nombra su origen; se prueban los orígenes de Colombia; con EPSG:3116 caen en su sitio 11 nombres de lugares del mapa y con el siguiente, 0).
- **p06**: Cuadrícula geográfica: no hay al menos 3 etiquetas coherentes en X (longitud/este) ni en Y (latitud/norte) (2 etiquetas leídas). / Cuadrícula plana: el eje Y se rehízo con el giro y la escala del eje X: 4 etiquetas que no encajaban (probablemente de otro mapa dentro de la hoja o de una tabla) se descartaron y quedaron 8. / Sistema de coordenadas: EPSG:3116 (el mapa nombra el origen Bogotá, MAGNA-SIRGAS).
- **p07**: Cuadrícula geográfica: no hay al menos 3 etiquetas coherentes en X (longitud/este) ni en Y (latitud/norte) (1 etiquetas leídas). / Sistema de coordenadas: EPSG:3117 (el mapa nombra el origen de forma ambigua (Oeste o Este Central o Este); con EPSG:3117 caen en su sitio 34 nombres de lugares del mapa y con el siguiente, 0).
- **p08**: Cuadrícula geográfica: no hay al menos 3 etiquetas coherentes en X (longitud/este) ni en Y (latitud/norte) (2 etiquetas leídas). / Sistema de coordenadas: EPSG:3115 (el mapa nombra el origen Oeste, MAGNA-SIRGAS).
- **c01**: Sistema de coordenadas: EPSG:3116 (el mapa nombra el origen Bogotá, MAGNA-SIRGAS).
- **c02**: Sistema de coordenadas: EPSG:3116 (el mapa nombra el origen Bogotá, MAGNA-SIRGAS).
- **c04**: Sistema de coordenadas: EPSG:3117 (el mapa nombra el origen Este Central, MAGNA-SIRGAS).
- **c05**: Cuadrícula geográfica: los valores no siguen un intervalo regular; parecen números sueltos y no una cuadrícula. / Cuadrícula plana: el eje Y se rehízo con el giro y la escala del eje X: 15 etiquetas que no encajaban (probablemente de otro mapa dentro de la hoja o de una tabla) se descartaron y quedaron 10. / Sistema de coordenadas: EPSG:3117 (el mapa no nombra su origen; se prueban los orígenes de Colombia; con EPSG:3117 caen en su sitio 3 nombres de lugares del mapa y con el siguiente, 0).
- **c07**: Cuadrícula geográfica: los valores no siguen un intervalo regular; parecen números sueltos y no una cuadrícula. / Hay una cuadrícula plana coherente, pero el mapa no nombra su origen; se prueban los orígenes de Colombia y los nombres de lugares no deciden entre ellos (EPSG:3118: 0, EPSG:3117: 0, EPSG:3116: 0 coincidencias). Indica el sistema con --crs (por ejemplo --crs EPSG:9377). / Los 8 topónimos que coinciden están amontonados en una parte pequeña de la imagen (803 × 2002 px): no alcanzan para ubicar el mapa entero sin arriesgarse.
- **c08**: Cuadrícula geográfica: no hay al menos 3 etiquetas coherentes en X (longitud/este) ni en Y (latitud/norte) (1 etiquetas leídas). / Sistema de coordenadas: EPSG:3116 (el mapa no nombra su origen; se prueban los orígenes de Colombia; con EPSG:3116 caen en su sitio 9 nombres de lugares del mapa y con el siguiente, 0).
- **c09**: Cuadrícula geográfica: no hay al menos 3 etiquetas coherentes en X (longitud/este) ni en Y (latitud/norte) (2 etiquetas leídas). / Hay una cuadrícula plana coherente, pero el mapa no nombra su origen; se prueban los orígenes de Colombia y los nombres de lugares no deciden entre ellos (EPSG:3116: 1, EPSG:3118: 0, EPSG:3117: 0 coincidencias). Indica el sistema con --crs (por ejemplo --crs EPSG:9377). / Los 4 topónimos que coinciden están amontonados en una parte pequeña de la imagen (1590 × 3370 px): no alcanzan para ubicar el mapa entero sin arriesgarse.
- **c10**: Sistema de coordenadas: EPSG:3116 (el mapa nombra el origen Bogotá, MAGNA-SIRGAS).
- **c11**: Cuadrícula geográfica: no hay al menos 3 etiquetas coherentes en X (longitud/este) ni en Y (latitud/norte) (2 etiquetas leídas). / Los topónimos no forman una ubicación coherente (se necesitan 4).
- **c12**: Cuadrícula geográfica: no hay al menos 3 etiquetas coherentes en X (longitud/este) ni en Y (latitud/norte) (2 etiquetas leídas). / Hay una cuadrícula plana coherente, pero el mapa no nombra su origen; se prueban los orígenes de Colombia y los nombres de lugares no deciden entre ellos (EPSG:3116: 1, EPSG:3118: 0, EPSG:3117: 0 coincidencias). Indica el sistema con --crs (por ejemplo --crs EPSG:9377). / Los 4 topónimos que coinciden están amontonados en una parte pequeña de la imagen (800 × 476 px): no alcanzan para ubicar el mapa entero sin arriesgarse.
- **c13**: Hay una cuadrícula plana coherente, pero el mapa no nombra su origen; se prueban los orígenes de Colombia y los nombres de lugares no deciden entre ellos (EPSG:3118: 0, EPSG:3117: 0, EPSG:3116: 0 coincidencias). Indica el sistema con --crs (por ejemplo --crs EPSG:9377). / Los topónimos no forman una ubicación coherente (se necesitan 4).
- **c14**: Solo 0 textos coinciden con lugares conocidos; se necesitan 4.
- **c15**: Cuadrícula plana: el eje Y se rehízo con el giro y la escala del eje X: 3 etiquetas que no encajaban (probablemente de otro mapa dentro de la hoja o de una tabla) se descartaron y quedaron 3. / Cuadrícula plana: el ajuste implica un giro de 4° / 10°; las etiquetas no describen una cuadrícula con el norte arriba. / Los topónimos no forman una ubicación coherente (se necesitan 4).
- **c16**: Solo 0 textos coinciden con lugares conocidos; se necesitan 4.
- **c17**: Cuadrícula geográfica: no hay al menos 3 etiquetas coherentes en X (longitud/este) ni en Y (latitud/norte) (3 etiquetas leídas). / Sistema de coordenadas: EPSG:3115 (el mapa nombra el origen Oeste, MAGNA-SIRGAS). / No hubo etiquetas en bordes opuestos para medir el giro: se asume el mapa sin girar.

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
