# superterritorio para QGIS

Panel acoplable que georreferencia automáticamente la imagen de un mapa (escaneo, página de PDF, pantallazo) leyendo sus coordenadas o sus topónimos, y la agrega al proyecto ya ubicada. Compatible con QGIS 3.28 a 4.x.

## Instalación

1. En QGIS: *Complementos › Administrar e instalar complementos*, busca «superterritorio» e instálalo (o *Instalar desde ZIP* con `superterritorio_qgis-<versión>.zip`, que se genera con `python herramientas/empaquetar_plugin.py`).

2. La primera vez, el panel ofrece **Instalar la herramienta**. Ese botón crea un entorno virtual de Python en tu perfil de QGIS (`<perfil>/superterritorio/entorno`) e instala ahí, con pip, la herramienta de línea de comandos desde su código fuente en GitHub (la etiqueta de la versión que acompaña al plugin) y sus dependencias desde PyPI. Descarga unos 150 MB, ocupa unos 500 MB y no pide permisos de administrador; no se descarga ningún ejecutable. Lo que imprime queda en `<perfil>/superterritorio/instalacion.log`.

   El plugin ejecuta la herramienta aparte, como subproceso, para que sus dependencias (OCR, ONNX Runtime) no choquen con el Python de QGIS. La busca en este orden: la ruta que indiques en el panel, el entorno propio, el `PATH` y `~/.local/bin` (donde la deja pipx).

   **Otras formas** (en el panel, «Otras formas de instalarla»):

   ```bash
   pipx install git+https://github.com/Jeremaya203/superterritorio
   ```

   o el ejecutable de Windows, macOS (Apple Silicon o Intel) o Linux de [la última versión](https://github.com/Jeremaya203/superterritorio/releases/latest), indicado en el panel.

   En Debian o Ubuntu, si el botón avisa que falta el módulo para crear entornos: `sudo apt install python3-venv`.

## Uso

*Ráster › superterritorio › Ubicar mapa* abre el panel. Elige una capa ráster del proyecto o un archivo (PNG, JPEG, TIFF, GIF o PDF) y pulsa **Ubicar mapa**. En *Opciones* están el país para los topónimos, el CRS (si el mapa no lo dice), solo cuadrícula, página y dpi del PDF, la carpeta de salida (por defecto `superterritorio/` junto al mapa) y la ruta del ejecutable.

Si lo ubica, agrega la imagen georreferenciada (el GeoTIFF que escribe el núcleo; con versiones anteriores, la imagen con su world file), acerca la vista y, si quieres, una capa de puntos de control (verde: usados; rojo: descartados, con texto leído y residuo). Si se abstiene, dice por qué y qué probar. **Abrir reporte** muestra el HTML punto por punto; **Comparar** activa un barrido: arrastra sobre el mapa, de lado a lado o de arriba abajo, y la imagen ubicada se destapa para dejar ver las capas de abajo (un mapa base, por ejemplo); la línea se queda donde la sueltas. Se apaga pulsando otra vez o eligiendo otra herramienta, y no modifica capas ni archivos. **Georreferenciador** abre el de QGIS y copia la ruta del archivo `.points` para cargarlo (QGIS no ofrece una API para cargarlo directamente).

## Licencia

El plugin es GPL-2.0-or-later (requisito del repositorio oficial de complementos de QGIS). El núcleo de superterritorio está bajo AGPL-3.0-or-later; el plugin no lo incluye, lo ejecuta como programa aparte. Detalle en [LICENSE](LICENSE).

Hecho por Fabián Orlando López Cruz ([Provident.ia](https://provident-ia.com)).
