# superterritorio

**Pega un mapa, te lo devuelvo en su lugar.**

`superterritorio` georreferencia automáticamente la imagen de un mapa (un escaneo, una página de PDF, un pantallazo) leyendo lo que el propio mapa dice: las coordenadas del margen o, si no hay cuadrícula, los nombres de lugares. Corre en tu computador, sin cuenta ni conexión (salvo para descargar una vez el nomenclátor de topónimos), y entrega archivos que QGIS abre directamente.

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
5. **Deduce el sistema de coordenadas del texto del mapa** (NAD27, datum de Puerto Rico, MAGNA-SIRGAS, origen nacional CTM12, UTM con zona…). Si el mapa no lo dice y las coordenadas son planas, pide `--crs` en lugar de adivinar.
6. **Sin cuadrícula, usa topónimos**: cruza los nombres leídos con [GeoNames](https://www.geonames.org/) (CC BY 4.0) y exige al menos cuatro lugares coherentes entre sí.

## Qué entrega

Por cada mapa, en la carpeta de salida:

| Archivo | Para qué |
|---|---|
| `mapa.pgw` / `.jgw` / `.tfw` | *World file*: QGIS y GDAL ubican la imagen al abrirla |
| `mapa.prj` y `mapa.png.aux.xml` | El sistema de coordenadas |
| `mapa.png.points` | Puntos de control para el georreferenciador de QGIS, por si quieres revisarlos o ajustar a mano |
| `mapa.html` | Reporte: cada punto usado (verde) o descartado (rojo) con su motivo y su residuo |
| `mapa.json` | Lo mismo, para máquinas |

## Instalación

```bash
pip install git+https://github.com/Jeremaya203/superterritorio
superterritorio ubicar mi-mapa.png -o salida/
```

Opciones útiles: `--pais CO` (buscar topónimos en un país, más preciso que la lista mundial de ciudades), `--crs EPSG:9377` (si el mapa no nombra su sistema), `--pagina 3 --dpi 300` (PDF), `--sin-toponimos`, `--ocr tesseract` (comparar con Tesseract).

## Qué tan bien funciona

![Hoja topográfica de Oakland West (USGS, 1959) ubicada por superterritorio: en verde las etiquetas del margen usadas en el ajuste, en rojo una descartada](docs/ejemplo-usgs.jpg)

*Hoja Oakland West, 1:24.000 (USGS, 1959, dominio público). Verde: etiquetas del margen usadas; rojo: descartadas. Error medio en los puntos de control: 4 m.*

Medido con 27 mapas cuya georreferencia verdadera se conoce ([detalle](docs/evaluacion.md)):

| Conjunto | Mapas | Ubicados | Error mediano | Ubicaciones falsas |
|---|---|---|---|---|
| Hojas topográficas históricas del USGS (5 de Puerto Rico, con topónimos en español) | 10 | 10 | 3 px · 12 m | 0 |
| Mapas sintéticos de Colombia (cuadrícula geográfica, CTM12, UTM, solo topónimos, PDF, girados) | 12 | 12 | 4 px | 0 |
| Pantallazos de OpenStreetMap de Colombia | 5 | 3 | 2 px | 0 |

- Las 2 abstenciones son mapas de ciudad: sus etiquetas son barrios que no están en GeoNames. Abstenerse ahí es lo correcto.
- Con Tesseract en lugar de PP-OCRv5 se ubican 15 de 27 (2 de 10 hojas USGS). El OCR pequeño hace la diferencia.
- Tiempo en CPU de portátil: unos 2 s por mapa de tamaño pantalla y unos 18 s por hoja escaneada de 6000 px.
- **Advertencia:** los parámetros se afinaron con este mismo conjunto. Las cifras son optimistas hasta medir con mapas nuevos; si tienes mapas que falla, abre un *issue*.

## Límites, dichos de frente

- **Solo transformaciones afines.** Un mapa muy deformado (papel arrugado, fotocopia torcida) necesita más puntos y una transformación polinómica; los residuos del reporte lo delatan.
- **Supone el norte aproximadamente arriba** (giro menor de 8°).
- **Las etiquetas se toman en su centro**, no en la marca exacta: el error típico es de algunos píxeles.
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
```

## Licencia y créditos

Código bajo licencia MIT. OCR: [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) (Apache-2.0) vía [RapidOCR](https://github.com/RapidAI/RapidOCR) (Apache-2.0). Topónimos: [GeoNames](https://www.geonames.org/) (CC BY 4.0). Sistemas de coordenadas: [PROJ](https://proj.org/) vía pyproj.

Hecho por [Fabián Orlando López Cruz](https://www.linkedin.com/in/fabian-orlando-lopez-cruz-40977b259), geógrafo y desarrollador full stack e IA con SIG, fundador de [Provident.ia](https://provident-ia.com). Si tu empresa tiene archivos de planos o datos que nadie ha puesto en su lugar, [pide un diagnóstico](https://provident-ia.com).
