"""Escala impresa, error en píxeles y clasificación por uso."""

from superterritorio import aptitud
from superterritorio.modelos import PuntoControl, Resultado, Texto

CAJA = ((0, 0), (10, 0), (10, 10), (0, 10))


def _t(s):
    return Texto(s, CAJA, 0.99)


def test_escala_impresa():
    assert aptitud.escala([_t("SCALE 1:24 000")]) == 24000
    assert aptitud.escala([_t("Escala 1:25.000")]) == 25000
    assert aptitud.escala([_t("Scale 1:250,000")]) == 250000
    assert aptitud.escala([_t("SCALE1:20000")]) == 20000
    # la escala con la palabra «scale» gana a la de un mapa citado
    assert aptitud.escala([_t("Compiled from 1:24 000-scale maps"), _t("SCALE 1:62500")]) == 62500
    # sin la palabra y con candidatos distintos, no se adivina
    assert aptitud.escala([_t("1:24 000"), _t("1:100 000")]) is None
    assert aptitud.escala([_t("Ruta 1:30"), _t("4°35'N")]) is None


def test_tolerancia_nmas():
    assert abs(aptitud.tolerancia_nmas_m(24000) - 12.19) < 0.01
    assert abs(aptitud.tolerancia_nmas_m(10000) - 8.47) < 0.01  # escalas grandes: 1/30 de pulgada


def _res(metodo, residuos_m, px_m=2.7):
    # geotransform geográfico cerca de Bogotá: ~px_m metros por píxel
    d = px_m / 111_320
    puntos = [PuntoControl(0, 0, "X", 0.0, "x", True, r) for r in residuos_m]
    crs = "EPSG:3857" if metodo == "toponimos" else "EPSG:4326"
    gt = (-8_240_000, px_m, 0, 515_000, 0, -px_m) if metodo == "toponimos" else (-74.1, d, 0, 4.6, 0, -d)
    rms = (sum(r * r for r in residuos_m) / len(residuos_m)) ** 0.5
    return Resultado("ubicado", metodo, crs, gt, puntos, rms, ancho=1000, alto=1000)


def test_cumple_nmas_pide_verificar():
    r = _res("cuadricula-geografica", [2.0, 3.0, 4.0, 2.5])
    aptitud.evaluar(r, [_t("SCALE 1:24 000")])
    assert r.aptitud == "verificar" and "condición necesaria" in r.aptitud_texto
    assert 1.0 < r.error_px < 1.3 and abs(r.pixel_m - 2.7) < 0.05


def test_no_cumple_nmas():
    r = _res("cuadricula-geografica", [20.0, 30.0, 25.0, 28.0])
    aptitud.evaluar(r, [_t("SCALE 1:24 000")])
    assert r.aptitud == "visualizar" and "No cumple" in r.aptitud_texto


def test_sin_escala_y_toponimos():
    r = _res("cuadricula-geografica", [2.0, 3.0, 4.0])
    aptitud.evaluar(r, [])
    assert r.aptitud == "superponer" and r.escala is None
    r = _res("toponimos", [200.0, 300.0, 250.0, 100.0], px_m=100)
    aptitud.evaluar(r, [_t("SCALE 1:24 000")])
    assert r.aptitud == "visualizar" and "nombres de lugares" in r.aptitud_texto


def test_escala_indicada_manda_y_queda_anotada():
    r = _res("cuadricula-geografica", [20.0, 30.0, 25.0, 28.0])
    aptitud.evaluar(r, [_t("SCALE 1:24 000")], escala_indicada=250000)
    assert r.escala == 250000 and r.aptitud == "verificar"
    assert r.indicado == ["escala 1:250 000 (indicada por ti)"]
