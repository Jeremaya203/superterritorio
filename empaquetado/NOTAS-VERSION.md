Ejecutables de un solo archivo: no hay que instalar Python ni nada más.

- **Windows:** descarga `superterritorio-…-windows-x64.exe` y ábrelo con doble clic. Windows puede advertir que el programa no está firmado: «Más información» → «Ejecutar de todas formas».
- **Linux:** descarga `superterritorio-…-linux-x64`, dale permiso de ejecución (`chmod +x`) y ábrelo.

Al abrirlo se abre la aplicación en tu navegador, en `http://127.0.0.1`. Todo se procesa en tu computador: los mapas no salen de él. Para cerrarla, cierra la ventana de la consola.

Desde la consola también funciona como línea de órdenes: `superterritorio ubicar mapa.pdf`.

Para QGIS (3.28 o más reciente): `superterritorio_qgis-….zip`, en *Complementos › Instalar desde ZIP*; en el panel, indica el ejecutable que descargaste.

Verifica la descarga con `SHA256SUMS.txt` (cubre los ejecutables).

**Licencia:** AGPL-3.0-or-later; el código fuente de esta versión está en este repositorio, en la etiqueta de la versión. Los ejecutables incluyen componentes de terceros con sus propias licencias (Python, NumPy, Pillow, pyproj y PROJ, ONNX Runtime, OpenCV, RapidOCR y los modelos PP-OCR, pypdfium2 y PDFium, Leaflet, datos de GeoNames y OpenStreetMap); ver `empaquetado/TERCEROS.md`. Licencia comercial: provident.iacol@gmail.com.
