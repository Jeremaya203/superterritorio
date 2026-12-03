"""El ajuste debe recuperar una georreferencia conocida a partir de etiquetas sintéticas."""

import math

import numpy as np
import pytest

from superterritorio.modelos import Texto
from superterritorio.ubicar import ubicar_imagen

ANCHO, ALTO = 2000, 1500


def _texto(s, c, f, conf=0.99):
    return Texto(s, ((c - 30, f - 8), (c + 30, f - 8), (c + 30, f + 8), (c - 30, f + 8)), conf)


def _dms(v, pos, neg, sufijo=True):
    h = pos if v >= 0 else neg
    v = abs(v)
    g = int(v)
    m = round((v - g) * 60)
    return f"{g}°{m:02d}'" + (h if sufijo else "")


def _marco(gt, valores_x, valores_y, fmt_x, fmt_y, margen=40):
    """Etiquetas en los cuatro bordes del marco para una georreferencia gt."""
    g0, g1, g2, g3, g4, g5 = gt
    inv = np.linalg.inv(np.array([[g1, g2], [g4, g5]]))
    textos = []
    for vx in valores_x:
        for f_borde in (margen, ALTO - margen):
            # columna donde X = vx a la altura de ese borde (Y libre): resolver con la fila fija
            c = (vx - g0 - g2 * f_borde) / g1
            textos.append(_texto(fmt_x(vx), c, f_borde))
    for vy in valores_y:
        for c_borde in (margen, ANCHO - margen):
            f = (vy - g3 - g4 * c_borde) / g5
            textos.append(_texto(fmt_y(vy), c_borde, f))
    return textos


def _error_max_px(gt_real, gt_est):
    peor = 0.0
    a = np.array([[gt_real[1], gt_real[2]], [gt_real[4], gt_real[5]]])
    for c, f in [(0, 0), (ANCHO, 0), (0, ALTO), (ANCHO, ALTO), (ANCHO / 2, ALTO / 2)]:
        xr = gt_real[0] + c * gt_real[1] + f * gt_real[2]
        yr = gt_real[3] + c * gt_real[4] + f * gt_real[5]
        xe = gt_est[0] + c * gt_est[1] + f * gt_est[2]
        ye = gt_est[3] + c * gt_est[4] + f * gt_est[5]
        d = np.linalg.solve(a, [xe - xr, ye - yr])
        peor = max(peor, float(np.hypot(*d)))
    return peor


def _gt_geografico(giro_grados=0.0):
    s = 0.0005  # grados por píxel
    t = math.radians(giro_grados)
    lon0, lat0 = -74.6, 5.0
    return (lon0, s * math.cos(t), s * math.sin(t), lat0, s * math.sin(t), -s * math.cos(t))


def test_cuadricula_geografica_sin_giro():
    gt = _gt_geografico()
    xs = [-74.5, -74.25, -74.0, -73.75]
    ys = [4.75, 4.5]
    textos = _marco(gt, xs, ys, lambda v: _dms(v, "E", "W"), lambda v: _dms(v, "N", "S"))
    res = ubicar_imagen(np.zeros((ALTO, ANCHO, 3), np.uint8), textos=textos, usar_toponimos=False)
    assert res.estado == "ubicado" and res.metodo == "cuadricula-geografica"
    assert _error_max_px(gt, res.geotransform) < 2


def test_signo_deducido_sin_letras():
    """Como en las hojas USGS: «74°30'» sin W; el signo sale de que la longitud crece a la derecha."""
    gt = _gt_geografico()
    xs = [-74.5, -74.25, -74.0, -73.75]
    ys = [4.75, 4.5]
    textos = _marco(gt, xs, ys, lambda v: _dms(v, "", "", False), lambda v: _dms(v, "", "", False))
    res = ubicar_imagen(np.zeros((ALTO, ANCHO, 3), np.uint8), textos=textos, usar_toponimos=False)
    assert res.estado == "ubicado"
    assert res.geotransform[0] < 0  # oeste
    assert _error_max_px(gt, res.geotransform) < 2


def test_giro_pequeno():
    gt = _gt_geografico(2.5)
    xs = [-74.5, -74.25, -74.0, -73.75]
    ys = [4.75, 4.5]
    textos = _marco(gt, xs, ys, lambda v: _dms(v, "E", "W"), lambda v: _dms(v, "N", "S"))
    res = ubicar_imagen(np.zeros((ALTO, ANCHO, 3), np.uint8), textos=textos, usar_toponimos=False)
    assert res.estado == "ubicado"
    assert _error_max_px(gt, res.geotransform) < 3


def test_descarta_lectura_errada():
    gt = _gt_geografico()
    xs = [-74.5, -74.25, -74.0, -73.75]
    ys = [4.75, 4.5]
    textos = _marco(gt, xs, ys, lambda v: _dms(v, "E", "W"), lambda v: _dms(v, "N", "S"))
    malo = textos[2]
    textos[2] = Texto("71°15'W", malo.caja, malo.confianza)  # el OCR confundió 74 con 71
    res = ubicar_imagen(np.zeros((ALTO, ANCHO, 3), np.uint8), textos=textos, usar_toponimos=False)
    assert res.estado == "ubicado"
    descartados = [p for p in res.puntos if not p.usado]
    assert [p.origen for p in descartados] == ["71°15'W"]
    assert _error_max_px(gt, res.geotransform) < 2


def test_plana_con_sistema_nombrado():
    s = 25.0  # metros por píxel
    gt = (4_880_000.0, s, 0.0, 2_090_000.0, 0.0, -s)
    xs = [4_890_000, 4_900_000, 4_910_000, 4_920_000]
    ys = [2_080_000, 2_070_000, 2_060_000]
    fmt = lambda h: (lambda v: f"{int(v):,}".replace(",", ".") + f" {h}")  # noqa: E731
    textos = _marco(gt, xs, ys, fmt("E"), fmt("N"))
    textos.append(_texto("MAGNA-SIRGAS / Origen Nacional", 1000, 1450))
    res = ubicar_imagen(np.zeros((ALTO, ANCHO, 3), np.uint8), textos=textos, usar_toponimos=False)
    assert res.estado == "ubicado" and res.crs == "EPSG:9377"
    assert _error_max_px(gt, res.geotransform) < 2


def test_plana_sin_sistema_se_abstiene():
    s = 25.0
    gt = (480_000.0, s, 0.0, 600_000.0, 0.0, -s)
    xs = [490_000, 500_000, 510_000, 520_000]
    ys = [590_000, 580_000, 570_000]
    fmt = lambda h: (lambda v: f"{int(v)}m{h}")  # noqa: E731
    textos = _marco(gt, xs, ys, fmt("E"), fmt("N"))
    res = ubicar_imagen(np.zeros((ALTO, ANCHO, 3), np.uint8), textos=textos, usar_toponimos=False)
    assert res.estado == "abstencion"
    assert any("--crs" in m for m in res.motivos)
    res = ubicar_imagen(np.zeros((ALTO, ANCHO, 3), np.uint8), textos=textos, crs_forzado="EPSG:32618",
                        usar_toponimos=False)
    assert res.estado == "ubicado" and res.crs == "EPSG:32618"


def test_pocas_etiquetas_se_abstiene():
    gt = _gt_geografico()
    textos = _marco(gt, [-74.5, -74.25], [4.75], lambda v: _dms(v, "E", "W"), lambda v: _dms(v, "N", "S"))
    res = ubicar_imagen(np.zeros((ALTO, ANCHO, 3), np.uint8), textos=textos[:3], usar_toponimos=False)
    assert res.estado == "abstencion"


def test_numeros_al_azar_no_se_ubican():
    rng = np.random.default_rng(1)
    textos = [_texto(f"{rng.integers(10, 80)}°{rng.integers(0, 59):02d}'", rng.uniform(0, ANCHO), rng.uniform(0, ALTO))
              for _ in range(12)]
    res = ubicar_imagen(np.zeros((ALTO, ANCHO, 3), np.uint8), textos=textos, usar_toponimos=False)
    assert res.estado == "abstencion"


@pytest.mark.parametrize("datum, epsg", [("1927 North American Datum", "EPSG:4267"),
                                         ("Datum de Puerto Rico", "EPSG:4139"),
                                         ("Datum MAGNA-SIRGAS", "EPSG:4686")])
def test_datum_nombrado(datum, epsg):
    gt = _gt_geografico()
    textos = _marco(gt, [-74.5, -74.25, -74.0], [4.75, 4.5], lambda v: _dms(v, "E", "W"), lambda v: _dms(v, "N", "S"))
    textos.append(_texto(datum, 1000, 1480))
    res = ubicar_imagen(np.zeros((ALTO, ANCHO, 3), np.uint8), textos=textos, usar_toponimos=False)
    assert res.crs == epsg


def test_hoja_tipo_usgs_con_minutos_sueltos():
    """Grados completos solo en las esquinas y marcas intermedias que dicen solo minutos."""
    gt = _gt_geografico()  # lon -74.6 .. -73.6, lat 5.0 .. 4.25
    def fmt(v):
        return _dms(v, "", "", False)
    textos = _marco(gt, [-74.5, -73.75], [4.75, 4.5], fmt, fmt)
    # marcas intermedias: «15'» y «00'» de longitud, «37'30″» de latitud
    for vx, txt in ((-74.25, "15'"), (-74.0, "00'")):
        c = (vx - gt[0]) / gt[1]
        textos += [_texto(txt, c, 40), _texto(txt, c, ALTO - 40)]
    f = (4.625 - gt[3]) / gt[5]
    textos += [_texto("37'30″", 40, f), _texto("37'30″", ANCHO - 40, f)]
    res = ubicar_imagen(np.zeros((ALTO, ANCHO, 3), np.uint8), textos=textos, usar_toponimos=False)
    assert res.estado == "ubicado"
    assert _error_max_px(gt, res.geotransform) < 2
    assert sum(p.usado for p in res.puntos) == len(textos)
