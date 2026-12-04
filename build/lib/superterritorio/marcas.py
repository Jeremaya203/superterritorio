"""Afinado de la posición de una etiqueta de coordenada con su marca en el marco.

Una etiqueta de longitud escrita arriba del marco está centrada, más o menos,
sobre su meridiano; la línea o marca de ese meridiano está justo debajo, hacia
el interior del mapa. Se busca esa línea en una franja pegada a la etiqueta y,
si aparece nítida, se usa su posición en lugar del centro del texto. Si no
aparece, la etiqueta conserva su centro: no se inventa una marca.
"""

from __future__ import annotations

import numpy as np

from .modelos import Etiqueta


def afinar(etqs: list[Etiqueta], img: np.ndarray) -> None:
    if img is None or not img.any():
        return
    gris = img.mean(axis=2) if img.ndim == 3 else img.astype(float)
    alto, ancho = gris.shape
    for e in etqs:
        if e.eje is None:
            # sin letra: el eje probable lo da el borde más cercano
            c, f = e.texto.centro
            d_vert = min(f, alto - f) / alto
            d_hor = min(c, ancho - c) / ancho
            eje = "X" if d_vert < d_hor else "Y"
        else:
            eje = e.eje
        pos = _buscar(e, eje, gris)
        if pos is not None:
            e.posicion = pos


def _buscar(e: Etiqueta, eje: str, gris: np.ndarray) -> tuple[float, float] | None:
    alto, ancho = gris.shape
    xs = [p[0] for p in e.texto.caja]
    ys = [p[1] for p in e.texto.caja]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    h = max(y1 - y0, 6.0)
    w = max(x1 - x0, 6.0)
    c, f = e.texto.centro
    if eje == "X":
        # franja vertical hacia el interior (abajo si la etiqueta está en la mitad superior)
        if f < alto / 2:
            fa, fb = int(y1 + 2), int(y1 + 2 + 1.5 * h)
        else:
            fa, fb = int(y0 - 2 - 1.5 * h), int(y0 - 2)
        ca, cb = int(c - 0.6 * w), int(c + 0.6 * w)
        franja = _recorte(gris, fa, fb, ca, cb)
        if franja is None:
            return None
        perfil = 255 - franja.mean(axis=0)  # oscuridad por columna
        k = _pico(perfil)
        return None if k is None else (ca + k + 0.5, f)
    if c < ancho / 2:
        ca, cb = int(x1 + 2), int(x1 + 2 + 1.5 * h)
    else:
        ca, cb = int(x0 - 2 - 1.5 * h), int(x0 - 2)
    fa, fb = int(f - 1.2 * h), int(f + 1.2 * h)
    franja = _recorte(gris, fa, fb, ca, cb)
    if franja is None:
        return None
    perfil = 255 - franja.mean(axis=1)  # oscuridad por fila
    k = _pico(perfil)
    return None if k is None else (c, fa + k + 0.5)


def _recorte(gris, fa, fb, ca, cb):
    alto, ancho = gris.shape
    fa, fb = max(0, fa), min(alto, fb)
    ca, cb = max(0, ca), min(ancho, cb)
    if fb - fa < 4 or cb - ca < 4:
        return None
    return gris[fa:fb, ca:cb]


def _pico(perfil: np.ndarray) -> float | None:
    """Posición (con decimales) de una línea nítida y única en el perfil, o None."""
    base = float(np.median(perfil))
    k = int(np.argmax(perfil))
    alto_pico = perfil[k] - base
    if alto_pico < 60:
        return None
    # única: ningún otro pico comparable lejos de este (eso sería texto o trama)
    lejos = np.abs(np.arange(len(perfil)) - k) > 3
    if lejos.any() and (perfil[lejos] - base).max() > 0.6 * alto_pico:
        return None
    a, b = max(0, k - 2), min(len(perfil), k + 3)
    pesos = np.clip(perfil[a:b] - base, 0, None)
    return float((np.arange(a, b) * pesos).sum() / pesos.sum())
