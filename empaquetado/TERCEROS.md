# Componentes de terceros en los ejecutables

Los ejecutables empaquetan, además del código de superterritorio (AGPL-3.0-or-later):

| Componente | Licencia |
|---|---|
| Python (intérprete y biblioteca estándar) | PSF License |
| NumPy | BSD-3-Clause |
| Pillow | MIT-CMU (HPND) |
| pyproj | MIT; PROJ (MIT) y sus datos |
| ONNX Runtime | MIT |
| OpenCV (opencv-python-headless) | Apache-2.0 |
| RapidOCR | Apache-2.0 |
| Modelos PP-OCRv5 de PaddleOCR | Apache-2.0 (ver `superterritorio/modelos/NOTICE.md`) |
| pypdfium2 y PDFium | Apache-2.0 o BSD-3-Clause; PDFium BSD-3-Clause |
| Leaflet | BSD-2-Clause |
| Fuentes tipográficas de la interfaz | SIL Open Font License 1.1 |
| Nomenclátor de GeoNames | CC BY 4.0 |
| Barrios, veredas y cerros de OpenStreetMap | ODbL 1.0 (© colaboradores de OpenStreetMap) |

Las versiones exactas son las que instala `pip install .` en el momento de compilar; sus textos de licencia van dentro de cada paquete.
