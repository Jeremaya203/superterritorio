"""Plugin de QGIS para superterritorio: georreferencia automáticamente la imagen de un mapa.

El plugin no importa el núcleo (OCR, ONNX Runtime) dentro de QGIS: ejecuta el
CLI `superterritorio` como subproceso y lee su resultado en JSON.
"""


def classFactory(iface):  # noqa: N802 (nombre exigido por QGIS)
    from .plugin import SuperterritorioPlugin

    return SuperterritorioPlugin(iface)
