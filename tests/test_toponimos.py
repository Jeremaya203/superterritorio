"""Ubicación por topónimos con un nomenclátor de prueba (sin red)."""

import numpy as np
from pyproj import Transformer

from superterritorio import toponimos
from superterritorio.modelos import Texto
from superterritorio.toponimos import Lugar, normalizar
from superterritorio.ubicar import ubicar_imagen

LUGARES = {
    "Bogotá": (-74.0817, 4.6097), "Soacha": (-74.2214, 4.5794), "Chía": (-74.0581, 4.8619),
    "Zipaquirá": (-74.0045, 5.0221), "Fusagasugá": (-74.3646, 4.3367), "Facatativá": (-74.3545, 4.8136),
    "Girardot": (-74.8019, 4.3031),
}
# homónimos lejanos para que el RANSAC tenga que elegir
HOMONIMOS = {"Soacha": (-70.0, 8.0), "Chía": (-75.5, 6.2)}

ANCHO, ALTO = 1600, 1200
A_MERC = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)


def _indice():
    ind = {}
    for n, (lon, lat) in LUGARES.items():
        ind.setdefault(normalizar(n), []).append(Lugar(n, lon, lat, "P", 1000))
    for n, (lon, lat) in HOMONIMOS.items():
        ind[normalizar(n)].append(Lugar(n, lon, lat, "P", 10))
    return ind


def _textos(gt):
    a, b, tx, ty = gt
    det = a * a + b * b
    textos = []
    for n, (lon, lat) in LUGARES.items():
        x, y = A_MERC.transform(lon, lat)
        dx, dy = x - tx, y - ty
        c = (a * dx + b * dy) / det + 25  # la etiqueta va un poco a la derecha del punto
        f = (b * dx - a * dy) / det
        textos.append(Texto(n, ((c - 40, f - 10), (c + 40, f - 10), (c + 40, f + 10), (c - 40, f + 10)), 0.95))
    textos.append(Texto("Convenciones", ((10, 10), (90, 10), (90, 30), (10, 30)), 0.99))
    return textos


def test_ubica_por_toponimos(monkeypatch):
    monkeypatch.setattr(toponimos, "nomenclator", lambda pais: _indice())
    x0, y0 = A_MERC.transform(-75.0, 5.2)
    s = 70.0  # metros por píxel
    gt = (s, 0.0, x0, y0)
    res = ubicar_imagen(np.zeros((ALTO, ANCHO, 3), np.uint8), textos=_textos(gt), pais="CO")
    assert res.estado == "ubicado" and res.metodo == "toponimos" and res.crs == "EPSG:3857"
    assert sum(p.usado for p in res.puntos) == len(LUGARES)
    assert abs(res.geotransform[1] - s) / s < 0.02
    # error en el centro de la imagen menor a 60 px
    cx, cy = ANCHO / 2, ALTO / 2
    xe = res.geotransform[0] + cx * res.geotransform[1] + cy * res.geotransform[2]
    ye = res.geotransform[3] + cx * res.geotransform[4] + cy * res.geotransform[5]
    assert np.hypot(xe - (x0 + cx * s), ye - (y0 - cy * s)) / s < 60


def test_pocos_toponimos_se_abstiene(monkeypatch):
    monkeypatch.setattr(toponimos, "nomenclator", lambda pais: _indice())
    x0, y0 = A_MERC.transform(-75.0, 5.2)
    textos = _textos((70.0, 0.0, x0, y0))[:3]
    res = ubicar_imagen(np.zeros((ALTO, ANCHO, 3), np.uint8), textos=textos, pais="CO")
    assert res.estado == "abstencion"


def test_anclaje_usa_el_simbolo_a_la_izquierda():
    from PIL import Image, ImageDraw

    from superterritorio.toponimos import anclaje

    img = Image.new("RGB", (400, 120), (245, 240, 230))
    d = ImageDraw.Draw(img)
    d.ellipse([92, 52, 108, 68], fill=(200, 0, 0), outline="black")  # símbolo con centro en (100, 60)
    caja = ((120.0, 45.0), (220.0, 45.0), (220.0, 75.0), (120.0, 75.0))
    t = Texto("Neiva", caja, 0.99)
    x, y = anclaje(np.asarray(img), t)
    assert abs(x - 100.5) < 1.5 and abs(y - 60.5) < 1.5
    # sin símbolo: el centro del nombre
    vacia = np.full((120, 400, 3), 240, np.uint8)
    assert anclaje(vacia, t) == t.centro


def test_ajuste_fino_descarta_un_nombre_corrido(monkeypatch):
    """Un nombre cuyo símbolo no se halló (60 px corrido) no debe sesgar la ubicación."""
    monkeypatch.setattr(toponimos, "nomenclator", lambda pais: _indice())
    x0, y0 = A_MERC.transform(-75.0, 5.2)
    s = 70.0
    a, b, tx, ty = s, 0.0, x0, y0
    textos = []
    for n, (lon, lat) in LUGARES.items():
        x, y = A_MERC.transform(lon, lat)
        c, f = (x - tx) / a, (ty - y) / a
        if n == "Girardot":
            c += 60
        textos.append(Texto(n, ((c - 40, f - 10), (c + 40, f - 10), (c + 40, f + 10), (c - 40, f + 10)), 0.95))
    res = ubicar_imagen(np.zeros((ALTO, ANCHO, 3), np.uint8), textos=textos, pais="CO")
    assert res.estado == "ubicado"
    usados = {p.origen for p in res.puntos if p.usado}
    assert "Girardot" not in usados and len(usados) == len(LUGARES) - 1
    cx, cy = ANCHO / 2, ALTO / 2
    xe = res.geotransform[0] + cx * res.geotransform[1] + cy * res.geotransform[2]
    ye = res.geotransform[3] + cx * res.geotransform[4] + cy * res.geotransform[5]
    assert np.hypot(xe - (x0 + cx * s), ye - (y0 - cy * s)) / s < 2


def test_une_nombres_en_varios_renglones():
    from superterritorio.toponimos import _unir_lineas

    def t(txt, c, f):
        return Texto(txt, ((c - 30, f - 6), (c + 30, f - 6), (c + 30, f + 6), (c - 30, f + 6)), 0.95)

    partes = [t("Cerro El", 500, 200), t("Volador", 502, 213), t("Calle 62", 800, 200)]
    unidos = {u.texto for u, _ in _unir_lineas(partes)}
    assert "Cerro El Volador" in unidos
    assert not any("Calle 62" in u for u in unidos)  # al lado, no debajo


def test_prefijo_generico_opcional(monkeypatch):
    """«Cerro de Monserrate» en el mapa encuentra «Monserrate» en el nomenclátor y viceversa."""
    from superterritorio.toponimos import _buscar, _variantes

    ind = {}
    for v in _variantes(normalizar("Monserrate")):
        ind[v] = [Lugar("Monserrate", -74.05, 4.6, "T", 0)]
    assert _buscar(ind, normalizar("Cerro de Monserrate"))
    assert "monserrate" in _variantes(normalizar("Cerro de Monserrate"))


def test_poda_prefiere_el_homonimo_con_vecinos():
    """Con muchos «San Francisco», se queda el que tiene cerca otros nombres leídos."""
    from superterritorio.toponimos import MAX_CANDIDATOS, _podar

    lejanos = [Lugar("San Francisco", -70.0 - k * 0.5, 8.0, "L", 0) for k in range(20)]
    correcto = Lugar("San Francisco", -74.07, 4.60, "B", 0)
    vecino = Lugar("Las Aguas", -74.066, 4.602, "B", 0)
    caja = ((0, 0), (10, 0), (10, 10), (0, 10))
    obs = [(Texto("San Francisco", caja, 0.9), lejanos + [correcto]), (Texto("Las Aguas", caja, 0.9), [vecino])]
    podados = _podar(obs)
    assert len(podados[0][1]) == MAX_CANDIDATOS and podados[0][1][0] == correcto
