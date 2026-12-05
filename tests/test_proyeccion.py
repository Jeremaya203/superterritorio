"""Cuadrícula geográfica de una hoja grande: el marco es un trapecio, no un rectángulo."""

import numpy as np
from pyproj import CRS, Transformer

from superterritorio.modelos import Texto
from superterritorio.salidas import nombre_crs
from superterritorio.ubicar import ubicar_imagen


def _t(texto, c, f):
    return Texto(texto, ((c - 40, f - 10), (c + 40, f - 10), (c + 40, f + 10), (c - 40, f + 10)), 0.99)


def _hoja(lon_min, lat_min, ancho_g, alto_g, paso_min, px_m):
    """Etiquetas de una hoja dibujada en transversa de Mercator: longitudes arriba y abajo,
    latitudes a los lados, cada una sobre el punto donde su meridiano o paralelo corta el marco."""
    lon0 = lon_min + ancho_g / 2
    tm = Transformer.from_crs("EPSG:4326", f"+proj=tmerc +lon_0={lon0} +datum=WGS84", always_xy=True)
    e0, n1 = tm.transform(lon_min, lat_min + alto_g)
    e0 = min(e0, tm.transform(lon_min, lat_min)[0])
    def px(lon, lat):
        e, n = tm.transform(lon, lat)
        return (e - e0) / px_m + 200, (n1 - n) / px_m + 200
    textos = []
    pasos = int(round(ancho_g * 60 / paso_min))
    for i in range(pasos + 1):
        lon = lon_min + i * paso_min / 60
        g, m = divmod(round(abs(lon) * 60), 60)
        for lat in (lat_min, lat_min + alto_g):
            c, f = px(lon, lat)
            textos.append(_t(f"{g}°{m:02d}'W", c, f + (-30 if lat > lat_min else 30)))
    for i in range(int(round(alto_g * 60 / paso_min)) + 1):
        lat = lat_min + i * paso_min / 60
        g, m = divmod(round(lat * 60), 60)
        for lon in (lon_min, lon_min + ancho_g):
            c, f = px(lon, lat)
            textos.append(_t(f"{g}°{m:02d}'N", c + (-70 if lon == lon_min else 70), f))
    ce, cf = px(lon_min + ancho_g, lat_min)
    return textos, int(ce + 200), int(cf + 200)


def test_hoja_de_dos_grados_se_ajusta_proyectada():
    textos, ancho, alto = _hoja(-124.0, 37.0, 2.0, 1.0, 30, 33.0)
    res = ubicar_imagen(np.zeros((alto, ancho, 3), np.uint8), textos=textos, usar_toponimos=False,
                        datum="EPSG:4326")
    assert res.estado == "ubicado" and res.metodo == "cuadricula-geografica"
    assert not CRS.from_user_input(res.crs).is_geographic
    assert "Transversa de Mercator" in nombre_crs(res.crs)
    assert res.error_medio_m < 33.0  # menos de un píxel; en grados pasaría de 300 m
    assert any("converjan" in m for m in res.motivos)


def test_hoja_pequena_sigue_en_grados():
    """En un plano de pocos minutos la convergencia no se nota: se queda EPSG:4326."""
    textos, ancho, alto = _hoja(-74.2, 4.5, 0.1, 0.1, 2, 2.0)
    res = ubicar_imagen(np.zeros((alto, ancho, 3), np.uint8), textos=textos, usar_toponimos=False,
                        datum="EPSG:4326")
    assert res.estado == "ubicado" and res.crs == "EPSG:4326"


def test_geotiff_lo_lee_gdal(tmp_path):
    """El GeoTIFF lleva la georreferencia dentro: GDAL lee la misma transformación y el
    mismo CRS, también la transversa de Mercator local (sin código EPSG)."""
    rasterio = __import__("pytest").importorskip("rasterio")
    from superterritorio import geotiff, proyeccion

    img = np.zeros((40, 60, 3), np.uint8)
    for crs, gt in [("EPSG:9377", (4842000.0, 1.5, 0.0, 2039000.0, 0.0, -1.5)),
                    ("EPSG:4267", (-122.5, 1e-4, 2e-7, 37.9, 3e-7, -1e-4)),
                    (proyeccion.crs_local("EPSG:4267", -123.0).to_wkt(), (-96547.5, 32.87, 0.0, 4215308.4, 0.0, -32.88))]:
        ruta = tmp_path / "m.tif"
        assert geotiff.escribir(ruta, img, gt, crs) == [ruta]
        with rasterio.open(ruta) as r:
            t = r.transform
            assert np.allclose([t.c, t.a, t.b, t.f, t.d, t.e], gt)
            assert CRS.from_wkt(r.crs.to_wkt()).equals(CRS.from_user_input(crs), ignore_axis_order=True)
