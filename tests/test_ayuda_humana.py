"""Lo que una persona puede completar cuando la máquina no puede sola."""

import argparse

import numpy as np
import pytest

from superterritorio import cli, crs, toponimos
from superterritorio.ubicar import ubicar_imagen

from test_toponimos import ALTO, ANCHO, A_MERC, LUGARES, _indice, _textos


def test_datum_indicado():
    assert crs.datum_indicado("magna") == "EPSG:4686"
    assert crs.datum_indicado("NAD27") == "EPSG:4267"
    assert crs.datum_indicado("EPSG:4218") == "EPSG:4218"
    with pytest.raises(ValueError):
        crs.datum_indicado("EPSG:9377")  # plano, no geográfico


def test_cli_parsea_ayuda():
    assert cli._escala("1:25.000") == 25000 and cli._escala("250000") == 250000
    with pytest.raises(argparse.ArgumentTypeError):
        cli._escala("1:5")
    assert cli._excluir("74°05'@1520,88") == ("74°05'", 1520.0, 88.0)
    assert cli._excluir("a@b@10,20") == ("a@b", 10.0, 20.0)


def _ubicar(monkeypatch, **kw):
    monkeypatch.setattr(toponimos, "nomenclator", lambda pais: _indice())
    x0, y0 = A_MERC.transform(-75.0, 5.2)
    return ubicar_imagen(np.zeros((ALTO, ANCHO, 3), np.uint8), textos=_textos((70.0, 0.0, x0, y0)), **kw)


def test_excluir_y_anotar(monkeypatch):
    base = _ubicar(monkeypatch, pais="CO")
    assert sum(p.usado for p in base.puntos) == len(LUGARES)
    p = next(p for p in base.puntos if p.origen == "Girardot")
    r = _ubicar(monkeypatch, pais="CO", excluir=[("Girardot", p.columna, p.fila)])
    assert "Girardot" not in {q.origen for q in r.puntos}
    assert any("descartado por ti" in i for i in r.indicado)
    assert any("país CO" in i for i in r.indicado)


def test_preguntas_en_abstencion(monkeypatch):
    monkeypatch.setattr(toponimos, "nomenclator", lambda pais: {})
    r = ubicar_imagen(np.zeros((100, 100, 3), np.uint8), textos=[])
    assert r.estado == "abstencion" and r.preguntas == ["pais"]
    r = ubicar_imagen(np.zeros((100, 100, 3), np.uint8), textos=[], pais="CO")
    assert r.preguntas == []
