# superterritorio

**Pega un mapa, te lo devuelvo en su lugar.**

`superterritorio` georreferencia automáticamente la imagen de un mapa (un escaneo, una página de PDF, un pantallazo) leyendo lo que el propio mapa dice: las coordenadas del margen o, si no hay cuadrícula, los nombres de lugares. Corre en tu computador, sin cuenta y sin conexión: los modelos del OCR (unos 13 MB) y el nomenclátor de Colombia y de las ciudades del mundo vienen dentro del paquete. Entrega archivos que QGIS abre directamente.

Cuando la evidencia no alcanza, **no inventa una ubicación**: se abstiene y dice por qué.

```bash
superterritorio ubicar oakland-west-1959.jpg
# Ubicado por cuadricula-geografica en EPSG:4267; error medio en los puntos de control: 4.1 m.
```

## Qué hace

1. **Lee el texto** de la imagen con un OCR pequeño: PP-OCRv5 (reconocedor latino de unos 2 millones de parámetros, Apache-2.0) sobre ONNX Runtime, en CPU. Las imágenes grandes se leen por mosaicos para no perder las etiquetas pequeñas del margen.
2. **Interpreta las etiquetas de coordenadas**: `4°35'N`, `74°05'W`, `74°05'O`, `-74.05`, minutos sueltos de las marcas intermedias (`52'30"`), coordenadas planas (`1.005.000 E`, `500000mE`, `4 15 000m E`).
3. **Ajusta la georreferencia con RANSAC**: cada etiqueta fija una coordenada en un punto de la imagen; las lecturas erradas del OCR quedan fuera y se reportan. Estima el giro del escaneo y deduce el signo de las etiquetas sin letra de hemisferio.
4. **Verifica antes de afirmar**: al menos tres etiquetas coherentes por eje, valores a intervalos regulares, escalas de los dos ejes que concuerden. Si algo no cuadra, se abstiene.
5. **Deduce el sistema de coordenadas del texto del mapa** (NAD27, datum de Puerto Rico, MAGNA-SIRGAS con su origen —Bogotá, Oeste, Este Central…—, origen nacional CTM12, UTM con zona…). Si un plano colombiano no nombra su origen, prueba los de Colombia y se queda con el que pone los nombres de lugares del mapa en su sitio; si ninguno se distingue, pide `--crs` en lugar de adivinar.
6. **Sin cuadrícula, usa topónimos**: cruza los nombres leídos con [GeoNames](https://www.geonames.org/) (CC BY 4.0) y, en Colombia, con 61 681 barrios, veredas y cerros de [OpenStreetMap](https://www.openstreetmap.org/copyright) (ODbL); une los nombres escritos en varios renglones y exige al menos cuatro lugares coherentes entre sí.

## Qué entrega

Por cada mapa, en la carpeta de salida:

| Archivo | Para qué |
|---|---|
| `mapa-georreferenciado.tif` | **GeoTIFF**: la imagen con su ubicación y su sistema de coordenadas dentro del mismo archivo; QGIS, ArcGIS y GDAL lo abren en su sitio |
| `mapa.pgw` / `.jgw` / `.tfw` | *World file*: la misma ubicación como archivo acompañante de la imagen original (o del PNG, si la entrada era un PDF) |
| `mapa.prj` y `mapa.png.aux.xml` | El sistema de coordenadas |
| `mapa.png.points` | Puntos de control para el georreferenciador de QGIS, por si quieres revisarlos o ajustar a mano |
| `mapa.html` | Reporte: cada punto usado (verde) o descartado (rojo) con su motivo y su residuo |
| `mapa.json` | Lo mismo, para máquinas |
| `mapa.png` | Solo si la entrada es un PDF: la página convertida en imagen |

Recibe PNG, JPEG, TIFF, GIF, BMP, WebP y PDF (con `--pagina` y `--dpi` para elegir la página y la resolución).

## Instalación

**Sin instalar nada:** descarga el ejecutable de Windows, macOS o Linux en [la última versión](https://github.com/Jeremaya203/superterritorio/releases/latest). Con doble clic se abre la aplicación en tu navegador; todo se procesa en tu computador.

**Con Python** (3.10 o más reciente):

```bash
pip install git+https://github.com/Jeremaya203/superterritorio
superterritorio ubicar mi-mapa.png -o salida/
```

Opciones útiles: `--pais CO` (buscar topónimos en un país, más preciso que la lista mundial de ciudades), `--crs EPSG:9377` (si el mapa no nombra su sistema), `--pagina 3 --dpi 300` (PDF), `--sin-toponimos`, `--ocr tesseract` (comparar con Tesseract), `--json` (resultado en JSON por stdout).

## Interfaz

```bash
superterritorio app
```

Abre en el navegador una pantalla para soltar o pegar (Ctrl+V) un mapa o un PDF. Muestra el avance real (leyendo el texto, ajustando), pone tu mapa en su lugar sobre OpenStreetMap con control de opacidad, marca cada punto de control (verde usado, rojo descartado, con su residuo) y deja descargar cada archivo o un ZIP con todo. Si se abstiene, dice por qué y qué probar.

El servidor escucha solo en `127.0.0.1` y los archivos quedan en una carpeta temporal que se borra al cerrar. Lo único que sale del equipo son las peticiones de teselas del mapa base; sin conexión se ve solo tu mapa con sus puntos.

![Interfaz de superterritorio: una hoja topográfica del USGS superpuesta en su lugar sobre OpenStreetMap, con el panel de resultado a la derecha](docs/app-resultado.png)

## Plugin de QGIS

![Panel de superterritorio en QGIS tras ubicar la hoja Oakland West](docs/plugin-qgis.png)

Un panel acoplable para QGIS 3.28 a 4.x: eliges una capa ráster o un archivo, pulsas **Ubicar mapa** y la imagen entra al proyecto ya georreferenciada, con una capa opcional de puntos de control (verde: usados; rojo: descartados) el reporte a un clic y un barrido para comparar el resultado con un mapa base sin instalar otro complemento. El plugin ejecuta el CLI aparte, en segundo plano, para que sus dependencias no choquen con el Python de QGIS; la primera vez, el botón **Instalar la herramienta** lo deja listo en un entorno de Python propio (pip, desde este repositorio; sin descargar ejecutables).

En QGIS: *Complementos › Administrar e instalar complementos*, busca «superterritorio». Para generar el ZIP: `python herramientas/empaquetar_plugin.py` (→ `dist/superterritorio_qgis-<versión>.zip`). El plugin es GPL-2.0-or-later (lo exige el repositorio de complementos de QGIS); el núcleo está bajo AGPL-3.0-or-later. Detalle en [qgis_plugin/superterritorio_qgis/README.md](qgis_plugin/superterritorio_qgis/README.md).

## Qué tan bien funciona

![Hoja topográfica de Oakland West (USGS, 1959) ubicada por superterritorio: en verde las etiquetas del margen usadas en el ajuste, en rojo una descartada](docs/ejemplo-usgs.jpg)

*Hoja Oakland West, 1:24.000 (USGS, 1959, dominio público). Verde: etiquetas del margen usadas; rojo: descartadas. Error medio en los puntos de control: 4 m.*

Medido con 44 mapas cuya georreferencia verdadera se conoce ([detalle](docs/evaluacion.md)):

| Conjunto | Mapas | Ubicados | Error mediano | Ubicaciones falsas |
|---|---|---|---|---|
| Hojas topográficas históricas del USGS (5 de Puerto Rico, con topónimos en español) | 10 | 10 | 3 px · 10 m | 0 |
| Mapas sintéticos de Colombia (cuadrícula geográfica, CTM12, UTM, solo topónimos, PDF, girados) | 12 | 12 | 2 px | 0 |
| Pantallazos de OpenStreetMap de Colombia | 5 | 5 | 1 px | 0 |
| Control: mapas de ciudad agregados después de afinar (Cali, Bucaramanga, Barranquilla, Pereira) | 4 | 2 | 0,8 px | 0 |
| Planos en PDF de 8 municipios de Colombia | 8 | 8 | 0,3 px · 0,9 m | 0 |
| Control: planos de otros 5 municipios, medidos una sola vez | 5 | 4 (5 tras corregir la falla que mostró Arauca) | 0,7 px · 4,4 m | 0 |

- Los mapas de ciudad se ubican gracias a los barrios y cerros de OpenStreetMap: Bogotá centro a 9,5 m, Medellín a 88 m. En los de control, Barranquilla y Pereira se abstienen (solo 3 nombres reconocidos); abstenerse ahí es lo correcto.
- **Ojo con esa cifra:** los pantallazos de prueba y el nomenclátor fino salen de los mismos datos de OSM, así que cada etiqueta cae justo sobre su punto. En un plano municipal hecho por otra fuente el error será mayor.
- **Planos municipales:** se probó con planos de los planes municipales públicos (Tunja, Manizales, Montería, Zipaquirá, Neiva, Villavicencio, Cúcuta y Palmira; de control, Sogamoso, Riohacha, Pereira, Yopal y Arauca). Esos planos **no se distribuyen** con el proyecto: el repositorio guarda solo el script que calcula su georreferencia verdadera desde la cuadrícula vectorial del PDF ([`herramientas/verdad_planos.py`](herramientas/verdad_planos.py)) y las cifras. Otros 12 planos de control sin cuadrícula vectorial o con origen cartesiano local se revisaron a ojo: 4 ubicados en su sitio, 8 abstenciones, ninguno fuera de lugar.
- Antes de estos cambios, 3 de los 8 planos municipales quedaban **ubicados en otro sitio** (a 580–970 km) por topónimos. Ahora la herramienta lee el origen MAGNA que nombra el plano, descarta los números de mapas de localización y tablas, y se abstiene por topónimos cuando las coincidencias no superan las esperables por azar o cuando la escala que implican no cuadra con la impresa.
- Con Tesseract en lugar de PP-OCRv5 se ubicaban 13 de 27 (2 de 10 hojas USGS), medido antes del nomenclátor fino. El OCR pequeño hace la diferencia.
- Por topónimos, el error mediano va de 9 m a 298 m en los sintéticos y de 9 m a 148 m en los pantallazos de OpenStreetMap: un nombre cuyo símbolo no se encuentra se descarta en un ajuste fino en vez de arrastrar la ubicación.
- Tiempo en CPU de portátil: unos 2 s por mapa de tamaño pantalla y unos 18 s por hoja escaneada de 6000 px.
- **¿Y con un modelo de visión (VLM)?** Lo medimos: Florence-2, SmolVLM y Qwen3-VL-2B no rescatan mapas y multiplican el tiempo por 10 a 50, así que no se integran ([experimento](docs/experimento-vlm.md)).
- **Advertencia:** los parámetros se afinaron con este mismo conjunto. Las cifras son optimistas hasta medir con mapas nuevos; si tienes mapas que falla, abre un *issue*.

## Para qué sirve cada resultado

Cada resultado dice para qué sirve, en el reporte, en la interfaz y en el plugin:

| Veredicto | Cuándo | Qué significa |
|---|---|---|
| **Para visualizar** | Ubicado por topónimos, o con cuadrícula pero sus puntos de control no cumplen la norma NMAS a la escala impresa | Sirve para ver dónde queda y superponerlo; no para medir |
| **Para superponer** | Con cuadrícula, pero el mapa no muestra su escala | Error de pocos píxeles; no hay escala contra la cual aplicar una norma |
| **Cumple NMAS · verifica antes de medir** | Con cuadrícula, escala impresa leída, y el 90 % de los puntos de control dentro de la tolerancia NMAS (0,5 mm a la escala del mapa) | Condición necesaria, no garantía |

**Cuando la máquina no puede sola, pregunta.** Si no leyó la escala, si el mapa no nombra su datum, si la cuadrícula plana no dice su sistema o si los topónimos no alcanzan, el resultado pide solo ese dato. En la interfaz y en el plugin aparece el bloque «Ayúdame a afinar» y se vuelve a ubicar sin releer el mapa; también puedes descartar una lectura mala con un clic. En la línea de comandos: `--escala 1:25000`, `--datum magna` (o `nad27`, `bogota`, `wgs84`, `nad83`, `puerto-rico`, o un EPSG geográfico), `--crs EPSG:9377`, `--pais CO` y `--excluir "TEXTO@COL,FILA"`. Lo que indicas queda anotado en el reporte como indicado por ti.

La herramienta solo conoce el error de sus propios puntos de control, y ese error es optimista: no ve el datum ni la deformación del papel. Por eso nunca dice «apto para medir». En la evaluación, 7 hojas USGS dieron «cumple NMAS» y, frente a la georreferencia verdadera, 6 de ellas cumplían de verdad; la séptima (u02) no.

## Límites, dichos de frente

- **Solo transformaciones afines**, en el sistema del mapa. Una cuadrícula geográfica de una hoja grande (uno o dos grados) se ajusta en una transversa de Mercator local, porque en grados el marco es un trapecio; el CRS a la medida va completo en el `.prj`. Un mapa muy deformado (papel arrugado, fotocopia torcida) necesita más puntos y una transformación polinómica; los residuos del reporte lo delatan.
- **Supone el norte aproximadamente arriba** (giro menor de 8°).
- **Cada etiqueta se lleva a su marca en el margen** cuando la encuentra nítida; si no, se toma su centro y el error típico es de algunos píxeles.
- **Los topónimos dan una ubicación aproximada**: la etiqueta de una ciudad va al lado del punto, no encima.
- **Datum**: si el mapa no lo nombra, las coordenadas geográficas se asumen en WGS 84 y se advierte; entre datums puede haber decenas o cientos de metros.
- **No es el primero**: hay servicios comerciales (Mapdex, Bunting Labs, Monarcha) y trabajos académicos (DIGMAPPER, del USGS) que hacen georreferenciación automática. `superterritorio` apuesta por ser abierto, local, verificable punto por punto y honesto cuando no sabe.

## Desarrollo

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev,evaluar]"
.venv/bin/pytest -q
python herramientas/descargar_prueba.py      # mapas USGS y de OpenStreetMap
python herramientas/generar_sinteticos.py    # mapas sintéticos de Colombia
python herramientas/evaluar.py datos/prueba/manifiesto.json
QT_QPA_PLATFORM=offscreen python3 qgis_plugin/pruebas/probar_en_qgis.py   # plugin dentro de QGIS (Python del sistema)
```

## Autoría, licencia y créditos

**Hecho por [Fabián Orlando López Cruz](https://www.linkedin.com/in/fabian-orlando-lopez-cruz-40977b259), creador de [Provident.ia](https://provident-ia.com).** Geógrafo y desarrollador full stack e IA con SIG. superterritorio es un proyecto personal de su autor y lleva la identidad visual de Provident.ia, su marca.

- Código: licencia [AGPL-3.0-or-later](LICENSE), © 2026 Fabián Orlando López Cruz. Puedes usarlo, estudiarlo, modificarlo y redistribuirlo; si lo modificas y lo ofreces a otros, también como servicio en línea, debes publicar tu código bajo la misma licencia. Las versiones publicadas hasta la v0.1 (commit `42854f8`) siguen bajo la licencia MIT con la que salieron.
- **Licencia comercial:** si quieres incluir superterritorio en un producto o servicio cerrado, sin las obligaciones de la AGPL, escribe a provident.iacol@gmail.com.
- El plugin de QGIS (`qgis_plugin/`) se distribuye bajo GPL-2.0-or-later, como exige el repositorio oficial de QGIS; ejecuta el núcleo como programa aparte.
- El nombre y el logo de Provident.ia no están cubiertos por la licencia del código.
- OCR: [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) (Apache-2.0) vía [RapidOCR](https://github.com/RapidAI/RapidOCR) (Apache-2.0). Topónimos: [GeoNames](https://www.geonames.org/) (CC BY 4.0) y [OpenStreetMap](https://www.openstreetmap.org/copyright) (© OpenStreetMap contributors, ODbL 1.0; el archivo `nomenclator/CO-osm.tsv.gz` se distribuye bajo ODbL). Sistemas de coordenadas: [PROJ](https://proj.org/) vía pyproj. Interfaz: [Leaflet](https://leafletjs.com/) (BSD-2) y teselas de [OpenStreetMap](https://www.openstreetmap.org/copyright) (© OpenStreetMap contributors); fuentes Cormorant Garamond, DM Sans y Courier Prime (SIL OFL 1.1).

Si tu empresa tiene datos o mapas que nadie ha puesto en su lugar, [pide un diagnóstico](https://provident-ia.com).
