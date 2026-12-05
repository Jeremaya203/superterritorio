"""GeoTIFF: la imagen y su georreferencia en un solo archivo.

Se escribe con Pillow (ya es dependencia) y las etiquetas GeoTIFF 1.1: la
transformación píxel → mapa y las GeoKeys del sistema de coordenadas. Así
cualquier SIG (QGIS, ArcGIS, GDAL) lo abre ubicado sin archivos acompañantes.

Sistemas que se describen con GeoKeys: los que tienen código EPSG y la
transversa de Mercator local que usa superterritorio en hojas grandes. Para
cualquier otro se escribe además un .aux.xml con el WKT, que GDAL lee.
"""

from __future__ import annotations

import html
import unicodedata
from pathlib import Path

import numpy as np
from PIL import Image, TiffImagePlugin
from pyproj import CRS

# Etiquetas TIFF de GeoTIFF
_ESCALA, _AMARRE, _TRANSFORMACION = 33550, 33922, 34264
_CLAVES, _DOBLES, _TEXTO = 34735, 34736, 34737
_SHORT, _ASCII, _DOUBLE = 3, 2, 12

# GeoKeys (GeoTIFF 1.1)
_MODELO, _RASTER, _CITA = 1024, 1025, 1026
_GEOGRAFICO, _GEOG_CITA, _UNIDAD_ANGULAR = 2048, 2049, 2054
_PROYECTADO, _PROY_CITA, _PROYECCION, _TRANSF_COORD, _UNIDAD_LINEAL = 3072, 3073, 3074, 3075, 3076
_LON_ORIGEN, _LAT_ORIGEN, _FALSO_ESTE, _FALSO_NORTE, _FACTOR = 3080, 3081, 3082, 3083, 3092
_DEFINIDO_POR_USUARIO = 32767
_GRADO, _METRO = 9102, 9001
_CT_TRANSVERSA_MERCATOR = 1


def _claves(crs: CRS) -> list[tuple[int, int | float | str]] | None:
    """GeoKeys del CRS como (clave, valor), o None si no se pueden describir."""
    nombre = crs.name
    epsg = crs.to_epsg()
    if crs.is_geographic and epsg:
        return [(_MODELO, 2), (_RASTER, 1), (_GEOGRAFICO, epsg), (_GEOG_CITA, nombre), (_UNIDAD_ANGULAR, _GRADO)]
    if crs.is_projected and epsg:
        return [(_MODELO, 1), (_RASTER, 1), (_PROYECTADO, epsg), (_PROY_CITA, nombre), (_UNIDAD_LINEAL, _METRO)]
    op = crs.coordinate_operation
    base = crs.geodetic_crs.to_epsg() if crs.geodetic_crs else None
    if crs.is_projected and op and base and op.method_name == "Transverse Mercator":
        p = {q.name: q.value for q in op.params}
        return [
            (_MODELO, 1), (_RASTER, 1), (_CITA, nombre),
            (_GEOGRAFICO, base), (_UNIDAD_ANGULAR, _GRADO),
            (_PROYECTADO, _DEFINIDO_POR_USUARIO), (_PROY_CITA, nombre),
            (_PROYECCION, _DEFINIDO_POR_USUARIO), (_TRANSF_COORD, _CT_TRANSVERSA_MERCATOR), (_UNIDAD_LINEAL, _METRO),
            (_LON_ORIGEN, float(p["Longitude of natural origin"])),
            (_LAT_ORIGEN, float(p["Latitude of natural origin"])),
            (_FALSO_ESTE, float(p["False easting"])),
            (_FALSO_NORTE, float(p["False northing"])),
            (_FACTOR, float(p["Scale factor at natural origin"])),
        ]
    return None


def _directorio_claves(claves) -> tuple[list[int], list[float], str]:
    """Empaqueta las GeoKeys en GeoKeyDirectory, GeoDoubleParams y GeoAsciiParams."""
    cortos: list[int] = []
    dobles: list[float] = []
    texto = ""
    for clave, valor in sorted(claves, key=lambda c: c[0]):
        if isinstance(valor, str):
            # GeoAsciiParams es ASCII: sin tildes ni «°»; «|» separa los textos
            v = unicodedata.normalize("NFKD", valor.replace("°", "")).encode("ascii", "ignore").decode()
            v = v.replace("|", "/") + "|"
            cortos += [clave, _TEXTO, len(v), len(texto)]
            texto += v
        elif isinstance(valor, float):
            cortos += [clave, _DOBLES, 1, len(dobles)]
            dobles.append(valor)
        else:
            cortos += [clave, 0, 1, int(valor)]
    return [1, 1, 0, len(claves)] + cortos, dobles, texto


def escribir(ruta: Path, img: np.ndarray, gt, crs_texto: str) -> list[Path]:
    """Escribe la imagen como GeoTIFF comprimido. Devuelve los archivos escritos."""
    crs = CRS.from_user_input(crs_texto)
    g0, g1, g2, g3, g4, g5 = (float(v) for v in gt)
    ifd = TiffImagePlugin.ImageFileDirectory_v2()

    def poner(etiqueta, tipo, valor):
        ifd[etiqueta] = valor
        ifd.tagtype[etiqueta] = tipo

    if g2 == 0.0 and g4 == 0.0:  # sin giro: amarre + escala, lo más compatible
        poner(_ESCALA, _DOUBLE, (g1, -g5, 0.0))
        poner(_AMARRE, _DOUBLE, (0.0, 0.0, 0.0, g0, g3, 0.0))
    else:
        poner(_TRANSFORMACION, _DOUBLE, (g1, g2, 0.0, g0, g4, g5, 0.0, g3, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0))
    claves = _claves(crs)
    escritos = [ruta]
    if claves:
        cortos, dobles, texto = _directorio_claves(claves)
        poner(_CLAVES, _SHORT, tuple(cortos))
        if dobles:
            poner(_DOBLES, _DOUBLE, tuple(dobles))
        if texto:
            poner(_TEXTO, _ASCII, texto)
    Image.fromarray(img).save(ruta, format="TIFF", compression="tiff_adobe_deflate", tiffinfo=ifd)
    if not claves:  # el WKT completo, para un CRS que las GeoKeys no describen
        aux = Path(str(ruta) + ".aux.xml")
        aux.write_text(f"<PAMDataset>\n  <SRS>{html.escape(crs.to_wkt())}</SRS>\n</PAMDataset>\n")
        escritos.append(aux)
    return escritos
