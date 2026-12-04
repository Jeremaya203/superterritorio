"""Planos municipales de Colombia: orígenes MAGNA, elección por topónimos y frenos a lo falso."""

import numpy as np
import pytest
from pyproj import Transformer

from superterritorio import ajuste, coordenadas, crs, marcas, ocr, toponimos
from superterritorio.modelos import Etiqueta, Resultado, Texto
from superterritorio.toponimos import Lugar, normalizar
from superterritorio.ubicar import _elegir_sistema, _escala_imposible, escalas_mencionadas


def _t(texto, c=100, f=100, w=80, h=20, conf=0.95):
    return Texto(texto, ((c - w / 2, f - h / 2), (c + w / 2, f - h / 2), (c + w / 2, f + h / 2), (c - w / 2, f + h / 2)), conf)


@pytest.mark.parametrize("texto, esperado", [
    ("SISTEMA DE PROYECCIÓN Magna Colombia Bogotá", "EPSG:3116"),
    ("PROYECCIÓN CARTOGRÁFICA MAGNA_ BOGOTÁ", "EPSG:3116"),
    ("SISTEMA DE COORDENADAS MAGNA Colombia Oeste", "EPSG:3115"),
    ("Longitud de origen: 77°04'39\",02850 W", "EPSG:3115"),
    ("MAGNA Colombia Este Central", "EPSG:3117"),
    ("MAGNA Colombia Oeste Oeste", "EPSG:3114"),
    ("Datum Bogotá 1975, origen Bogotá", "EPSG:21897"),
])
def test_origen_nombrado(texto, esperado):
    assert crs.sistema_plano([_t(texto)])[0] == esperado


@pytest.mark.parametrize("textos", [
    ["Sistema de proyección de coordenadas", "MAGNA_Colombia_Origen_Unico"],
    ["Proyección: MAGNA-SIRGAS / Origen-Nacional"],
    ["Falso Este 5000000", "Falso Norte 2000000"],
    ["Factor de escala 0,9992", "D_MAGNA"],
])
def test_origen_nacional_por_nombre_o_parametros(textos):
    ts = [_t(x, f=100 + 40 * i) for i, x in enumerate(textos)]
    assert crs.sistema_plano(ts)[0] == "EPSG:9377"


def test_direcciones_con_este_no_son_el_origen():
    """«Cra 7 Este» o «Tv 2 este» cerca de «Proyección Cll 22» son nomenclatura urbana."""
    ts = [_t("Proyección Cll 22 Cra 7 Este"), _t("Tv 2 este", f=200), _t("MAGNA SIRGAS", f=300)]
    assert crs.candidatos_planos(ts, None)[0][-1] == "EPSG:9377"  # se prueban todos los orígenes


def test_origen_este_es_ambiguo():
    """«Origen de la zona Este» se usa para Este Central y para Este: no se adivina."""
    ts = [_t("ORIGEN DE LA ZONA Este"), _t("DATUM GEODÉSICO MAGNA-SIRGAS", f=200)]
    assert crs.sistema_plano(ts)[0] is None
    candidatos, _ = crs.candidatos_planos(ts, None)
    assert candidatos == ["EPSG:3117", "EPSG:3118"]


def test_falso_este_no_es_una_zona():
    ts = [_t("Falso Este = 1'000.000 metros E"), _t("MAGNA SIRGAS", f=200)]
    assert crs.sistema_plano(ts)[0] is None


def test_bogota_como_lugar_no_es_origen():
    assert crs.sistema_plano([_t("Vía a Bogotá")])[0] is None


def test_numero_con_punto_de_miles_es_plano():
    e = coordenadas.interpretar(_t("845.000"))
    assert e is not None and e.clase == "plana" and e.valor == 845_000


def test_escalas_mencionadas():
    ts = [_t("Escala de presentación 1:40.000"), _t("Planchas 1: 25 000"), _t("31:50")]
    assert escalas_mencionadas(ts) == [25_000, 40_000]


def _res_toponimos(px_m):
    x0, y0 = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True).transform(-74.0, 4.6)
    r = Resultado("ubicado", "toponimos", "EPSG:3857", (x0, px_m, 0.0, y0, 0.0, -px_m), [], 1.0, [])
    r.ancho, r.alto = 2000, 1500
    return r


def test_escala_imposible_en_pdf():
    ts = [_t("ESCALA 1:25.000")]
    a_200dpi = 25_000 * 0.0254 / 200  # 3,2 m por píxel
    assert _escala_imposible(_res_toponimos(a_200dpi), ts, dpi=200) is None
    assert "casualidad" in _escala_imposible(_res_toponimos(250.0), ts, dpi=200)


def test_escala_imposible_en_imagen_sin_dpi():
    ts = [_t("ESCALA 1:25.000")]
    assert _escala_imposible(_res_toponimos(2.0), ts, dpi=None) is None  # unos 300 dpi
    assert _escala_imposible(_res_toponimos(250.0), ts, dpi=None) is not None  # 2,5 dpi


def _etiqueta_plana(valor, c, f):
    return Etiqueta(_t(f"{valor:,.0f}".replace(",", "."), c, f), float(valor), "plana", con_signo=True)


def test_armonizar_descarta_un_mapa_de_localizacion():
    """Cuatro números de un mapa pequeño encajan entre sí en Y, pero no con el giro y la
    escala del eje X: se descartan y queda la cuadrícula del mapa principal."""
    s = 10.0
    ax = ajuste.AjusteEje("X", np.array([s, 0.0, 1_000_000.0]),
                          [(_etiqueta_plana(1_000_000 + k * 10_000, k * 1000, 50), 1_000_000 + k * 10_000)
                           for k in range(1, 7)], [], True)
    buenos = [(_etiqueta_plana(960_000 - k * 10_000, 30, 1000 * k), 960_000 - k * 10_000) for k in range(1, 5)]
    ajenos = [(_etiqueta_plana(920_000, 3000 + k * 300, 4800 + k * 60), 920_000.0) for k in range(3)]
    ay = ajuste.AjusteEje("Y", np.array([0.5, -10.5, 960_000.0]), buenos + ajenos, [], True)
    nota = ajuste.armonizar_planos(ax, ay, tol_px=60)
    assert nota and len(ay.usados) == 4 and len(ay.descartados) == 3
    assert abs(ay.p[1] + s) < 0.01 and abs(ay.p[2] - 960_000) < 1


def test_armonizar_recupera_el_eje_tapado_por_una_tabla():
    """Una columna de tabla de áreas tiene más números que el borde: el eje Y la toma. Con
    la escala del eje X se recuperan las etiquetas verdaderas del borde."""
    s = 1.27
    ax = ajuste.AjusteEje("X", np.array([s, 0.0, 1_032_000.0]),
                          [(_etiqueta_plana(1_033_000 + k * 1000, (1000 + k * 1000) / s, 200), 1_033_000 + k * 1000)
                           for k in range(8)], [], True)
    bordes = [_etiqueta_plana(1_276_000 - k * 1000, 118, 870 + k * 1000 / s) for k in range(5)]
    tabla = [_etiqueta_plana(10_000 + k * 3_217, 2320, 4050 + k * 30) for k in range(12)]
    ay = ajuste.AjusteEje("Y", np.array([1.9, -362.0, 1_579_000.0]), [(e, e.valor) for e in tabla], [], True)
    nota = ajuste.armonizar_planos(ax, ay, tol_px=60, etqs=bordes + tabla)
    assert nota
    assert sorted(v for _, v in ay.usados) == sorted(e.valor for e in bordes)
    assert abs(ay.p[1] + s) < 0.01


def test_eje_probable_por_filas_y_columnas():
    """Una fila de etiquetas sobre una leyenda (lejos del borde inferior) sigue siendo X."""
    fila = [_etiqueta_plana(1_082_000 + k * 1000, 700 + k * 630, 4787) for k in range(6)]
    gemelas = [_etiqueta_plana(1_082_000 + k * 1000, 700 + k * 630, 127) for k in range(6)]  # borde superior
    columna = [_etiqueta_plana(880_000 + k * 1000, 6880, 4086 - k * 630) for k in range(4)]
    todas = fila + gemelas + columna
    assert all(marcas._eje_probable(e, todas, 7088, 5907) == "X" for e in fila)
    assert all(marcas._eje_probable(e, todas, 7088, 5907) == "Y" for e in columna)


class _MotorGirado:
    """Lee bien solo si la caja vertical se gira en el sentido correcto."""

    def leer(self, img):
        if img.shape[1] > img.shape[0]:  # horizontal tras girar
            ok = img[0, 0, 0] == 1  # marca dejada en una esquina para saber el sentido
            return [Texto("884000" if ok else "000488", ((0, 0), (10, 0), (10, 5), (0, 5)), 0.99 if ok else 0.5)]
        return []


def test_releer_verticales():
    img = np.zeros((400, 100, 3), np.uint8)
    img[300:350, 40:50] = 1  # la esquina que queda arriba a la izquierda al girar 90°
    t = Texto("00000088", ((40, 100), (60, 100), (60, 350), (40, 350)), 0.8)
    otro = Texto("Calle 5", ((0, 0), (50, 0), (50, 10), (0, 10)), 0.9)
    salida = ocr._releer_verticales(img, [t, otro], _MotorGirado())
    assert salida[1] is otro
    assert salida[0].texto in ("884000", "00000088")  # nunca peor que la lectura original
    assert salida[0].confianza >= t.confianza


def test_elegir_sistema_por_toponimos(monkeypatch):
    """Una cuadrícula plana sin origen nombrado: gana el origen con el que los nombres
    de lugares del mapa caen donde están escritos."""
    lugares = {"Neiva": (-75.2819, 2.9273), "Fortalecillas": (-75.21, 3.03), "Palermo": (-75.4339, 2.8897),
               "Rivera": (-75.2569, 2.7787), "Tello": (-75.1389, 3.0667)}
    indice = {normalizar(n): [Lugar(n, lon, lat, "P", 1000)] for n, (lon, lat) in lugares.items()}
    monkeypatch.setattr(toponimos, "nomenclator", lambda pais: indice)
    s, ancho, alto = 20.0, 2000, 2000
    a_plano = Transformer.from_crs("EPSG:4326", "EPSG:3116", always_xy=True)
    e0, n0 = a_plano.transform(-75.28, 2.93)
    gt = (e0 - s * ancho / 2, s, 0.0, n0 + s * alto / 2, 0.0, -s)
    textos = []
    for nombre, (lon, lat) in lugares.items():
        e, n = a_plano.transform(lon, lat)
        textos.append(_t(nombre, (e - gt[0]) / s + 30, (gt[3] - n) / s))
    ax = ajuste.AjusteEje("X", np.array([s, 0.0, gt[0]]), [], [], True)
    ay = ajuste.AjusteEje("Y", np.array([0.0, -s, gt[3]]), [], [], True)
    elegido, porque = _elegir_sistema(ax, ay, textos, ancho, alto, "CO", "sin nombre")
    assert elegido == "EPSG:3116", porque
