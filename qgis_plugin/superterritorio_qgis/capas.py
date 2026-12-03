"""Del resultado a capas de QGIS: la imagen ubicada y sus puntos de control."""

from __future__ import annotations

from pathlib import Path

from qgis.core import (
    QgsCategorizedSymbolRenderer,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeature,
    QgsGeometry,
    QgsMarkerSymbol,
    QgsPointXY,
    QgsProject,
    QgsRasterLayer,
    QgsRendererCategory,
    QgsVectorLayer,
)

from . import nucleo

VERDE = "#16a34a"
ROJO = "#dc2626"


def crs_de(res: nucleo.Resultado) -> QgsCoordinateReferenceSystem:
    crs = QgsCoordinateReferenceSystem(res.crs or "")
    if not crs.isValid() and res.crs:
        crs = QgsCoordinateReferenceSystem.fromWkt(res.crs)
    return crs


def capa_imagen(ruta: str | Path, res: nucleo.Resultado, nombre: str | None = None) -> QgsRasterLayer:
    """Abre la imagen (GDAL lee el world file) y fija el CRS del resultado."""
    ruta = Path(ruta)
    capa = QgsRasterLayer(str(ruta), nombre or f"{ruta.stem} (ubicado)", "gdal")
    crs = crs_de(res)
    if capa.isValid() and crs.isValid():
        capa.setCrs(crs)
    return capa


def capa_puntos(res: nucleo.Resultado, nombre: str = "puntos de control") -> QgsVectorLayer:
    """Capa en memoria: verde los puntos usados en el ajuste, rojo los descartados."""
    crs = crs_de(res)
    uri = ("Point?crs=" + crs.authid() if crs.authid() else "Point") + "".join(
        f"&field={c}" for c in ("texto:string(120)", "eje:string(5)", "valor:string(40)",
                                "usado:integer", "residuo_m:double", "motivo:string(200)",
                                "columna:double", "fila:double"))
    capa = QgsVectorLayer(uri, nombre, "memory")
    if not crs.authid() and crs.isValid():
        capa.setCrs(crs)
    entidades = []
    for p in res.puntos:
        x, y = nucleo.pixel_a_mapa(res.geotransform, p.columna, p.fila)
        f = QgsFeature(capa.fields())
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
        f.setAttributes([p.texto, p.eje or "lugar", p.valor, 1 if p.usado else 0,
                         p.residuo_m, p.motivo or None, p.columna, p.fila])
        entidades.append(f)
    capa.dataProvider().addFeatures(entidades)
    capa.updateExtents()
    categorias = []
    for valor, color, etiqueta in ((1, VERDE, "Usado en el ajuste"), (0, ROJO, "Descartado")):
        simbolo = QgsMarkerSymbol.createSimple(
            {"name": "circle", "color": color, "size": "2.8", "outline_color": "#ffffff", "outline_width": "0.3"})
        categorias.append(QgsRendererCategory(valor, simbolo, etiqueta))
    capa.setRenderer(QgsCategorizedSymbolRenderer("usado", categorias))
    return capa


def agregar(res: nucleo.Resultado, ruta_imagen: str | Path, con_puntos: bool = True,
            proyecto: QgsProject | None = None) -> tuple[QgsRasterLayer, QgsVectorLayer | None]:
    proyecto = proyecto or QgsProject.instance()
    imagen = capa_imagen(ruta_imagen, res)
    if not imagen.isValid():
        raise RuntimeError(f"QGIS no pudo abrir {ruta_imagen}")
    proyecto.addMapLayer(imagen)
    puntos = None
    if con_puntos and res.puntos:
        puntos = capa_puntos(res, f"{Path(ruta_imagen).stem}: puntos de control")
        proyecto.addMapLayer(puntos)
    return imagen, puntos


def acercar(lienzo, capa, proyecto: QgsProject | None = None) -> None:
    """Zoom del lienzo a la extensión de la capa, en el CRS del lienzo."""
    if lienzo is None:
        return
    proyecto = proyecto or QgsProject.instance()
    destino = lienzo.mapSettings().destinationCrs()
    ext = capa.extent()
    if destino.isValid() and destino != capa.crs():
        ext = QgsCoordinateTransform(capa.crs(), destino, proyecto).transformBoundingBox(ext)
    ext.scale(1.05)
    lienzo.setExtent(ext)
    lienzo.refresh()
