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
            eje = _eje_probable(e, etqs, ancho, alto)
        else:
            eje = e.eje
        pos = _buscar(e, eje, gris)
        if pos is not None:
            e.posicion = pos


def _eje_probable(e: Etiqueta, etqs: list[Etiqueta], ancho: int, alto: int) -> str:
    """Eje de una etiqueta sin letra. Las de X (este/longitud) van en fila a lo largo del
    borde superior o inferior del marco; las de Y, en columna a lo largo de los lados. Se
    cuenta con cuántas etiquetas comparte fila y con cuántas columna; si no queda claro
    (una esquina tiene compañeras en las dos direcciones), decide el borde de la imagen
    más cercano, que falla si hay una leyenda debajo del mapa."""
    c, f = e.texto.centro
    h = max(e.texto.alto, e.texto.ancho * 0.2, 6.0)
    en_fila = en_columna = 0
    for o in etqs:
        if o is e or o.clase != e.clase or o.valor == e.valor:  # la gemela del borde opuesto no cuenta
            continue
        oc, of = o.texto.centro
        if abs(of - f) < h and abs(oc - c) > 3 * h:
            en_fila += 1
        elif abs(oc - c) < h and abs(of - f) > 3 * h:
            en_columna += 1
    # solo sin ambigüedad: una etiqueta de esquina tiene compañeras en las dos direcciones
    if en_fila >= 2 and en_columna == 0:
        return "X"
    if en_columna >= 2 and en_fila == 0:
        return "Y"
    d_vert = min(f, alto - f) / alto
    d_hor = min(c, ancho - c) / ancho
    return "X" if d_vert < d_hor else "Y"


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
        # primero la franja completa; si no hay una marca nítida (rellenos y textos del
        # mapa al otro lado del marco), solo el margen entre la etiqueta y el marco
        for a_, b_ in ((fa, fb), _hasta_el_marco(gris, fa, fb, ca, cb, desde_arriba=f < alto / 2, filas=True)):
            franja = _recorte(gris, a_, b_, ca, cb)
            if franja is None:
                continue
            k = _pico(255 - franja.mean(axis=0))  # oscuridad por columna
            if k is not None:
                return (ca + k + 0.5, f)
        return None
    if c < ancho / 2:
        ca, cb = int(x1 + 2), int(x1 + 2 + 1.5 * h)
    else:
        ca, cb = int(x0 - 2 - 1.5 * h), int(x0 - 2)
    fa, fb = int(f - 1.2 * h), int(f + 1.2 * h)
    for a_, b_ in ((ca, cb), _hasta_el_marco(gris, ca, cb, fa, fb, desde_arriba=c < ancho / 2, filas=False)):
        franja = _recorte(gris, fa, fb, a_, b_)
        if franja is None:
            continue
        k = _pico(255 - franja.mean(axis=1))  # oscuridad por fila
        if k is not None:
            return (c, fa + k + 0.5)
    return None


def _hasta_el_marco(gris, a, b, otro_a, otro_b, desde_arriba: bool, filas: bool) -> tuple[int, int]:
    """Recorta la franja [a, b) en la línea del marco del mapa, si la hay: una fila (o
    columna) oscura de lado a lado. La marca de la coordenada está en el margen, entre
    la etiqueta y el marco; más allá empiezan los rellenos y textos del mapa."""
    alto, ancho = gris.shape
    a, b = max(0, a), min(alto if filas else ancho, b)
    oa, ob = max(0, otro_a), min(ancho if filas else alto, otro_b)
    if b - a < 4 or ob - oa < 4:
        return a, b
    zona = gris[a:b, oa:ob] if filas else gris[oa:ob, a:b].T
    oscuro = (zona < 110).mean(axis=1)  # fracción oscura de cada fila (o columna) de la franja
    llenas = np.nonzero(oscuro > 0.9)[0]
    if not len(llenas):
        return a, b
    if desde_arriba:  # etiqueta arriba (o a la izquierda): la franja baja hacia el marco
        corte = a + int(llenas[0])
        return (a, corte) if corte - a >= 4 else (a, b)
    corte = a + int(llenas[-1]) + 1
    return (corte, b) if b - corte >= 4 else (a, b)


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
