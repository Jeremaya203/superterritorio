import pytest

from superterritorio.coordenadas import interpretar
from superterritorio.modelos import Texto


def T(s: str) -> Texto:
    return Texto(s, ((0, 0), (10, 0), (10, 5), (0, 5)), 0.99)


@pytest.mark.parametrize(
    "texto, valor, eje, con_signo",
    [
        ("4°35'N", 4 + 35 / 60, "Y", True),
        ("4° 35' N", 4 + 35 / 60, "Y", True),
        ("74°05'W", -(74 + 5 / 60), "X", True),
        ("74°05'O", -(74 + 5 / 60), "X", True),
        ("2°30'S", -2.5, "Y", True),
        ("-74.05", -74.05, None, True),
        ("4.58°N", 4.58, "Y", True),
        ("122°15'", 122.25, "X", False),  # > 90: solo puede ser longitud
        ("37°30'", 37.5, None, False),
        ("18°22'30\"", 18 + 22 / 60 + 30 / 3600, None, False),
        ("74o05'W", -(74 + 5 / 60), "X", True),  # el OCR leyó el grado como «o»
    ],
)
def test_geograficas(texto, valor, eje, con_signo):
    e = interpretar(T(texto))
    assert e is not None and e.clase == "geografica"
    assert e.valor == pytest.approx(valor)
    assert e.eje == eje
    assert e.con_signo == con_signo


@pytest.mark.parametrize(
    "texto, valor, eje",
    [
        ("1.005.000 E", 1_005_000, "X"),
        ("2.050.000 N", 2_050_000, "Y"),
        ("500000mE", 500_000, "X"),
        ("4 15 000m E", 415_000, "X"),
        ("1,000,000", 1_000_000, None),
        ("4.9O5.000 E", 4_905_000, "X"),  # O leída en lugar de 0
    ],
)
def test_planas(texto, valor, eje):
    e = interpretar(T(texto))
    assert e is not None and e.clase == "plana"
    assert e.valor == valor
    assert e.eje == eje


def test_minutos_sueltos():
    e = interpretar(T("52'30\""))
    assert e.clase == "minutos"
    assert e.valor == pytest.approx(52.5 / 60)


@pytest.mark.parametrize(
    "texto", ["Bogotá", "1:25.000", "2600", "1927", "Escala 1:100 000", "4.500", "2 100 000 FEET", "", "12345678901"]
)
def test_no_son_coordenadas(texto):
    assert interpretar(T(texto)) is None
