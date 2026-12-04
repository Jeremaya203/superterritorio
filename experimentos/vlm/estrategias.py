"""Dos maneras de usar un VLM para conseguir más topónimos con posición.

A. ``releer``: el VLM vuelve a leer el recorte de cada caja del OCR que tiene baja
   confianza o cuyo texto no aparece en el nomenclátor. La posición es la caja del OCR.
B. ``descubrir``: el VLM recorre la imagen en mosaicos (de 2×2 a 3×3) y devuelve nombres
   con su caja. Encuentra lo que el detector del OCR no vio.

En ambos casos se devuelven **solo textos nuevos que coinciden con el nomenclátor**
(con la misma normalización y los mismos filtros que ``superterritorio.toponimos``), con
la caja en píxeles de la imagen completa. Se agregan *después* de los del OCR: si un
nombre ya lo leyó el OCR, ``toponimos.ubicar`` se queda con el del OCR. Así la lógica de
georreferencia es idéntica y lo único que cambia es la evidencia de entrada.
"""

from __future__ import annotations

import math
import re

import numpy as np

from superterritorio import toponimos
from superterritorio.modelos import Texto

from .modelos_vlm import a_pil

CONFIANZA_VLM = 0.8  # el VLM no da una confianza calibrada; 0.8 pasa el filtro de 0.7 de toponimos
MAX_RECORTES = 80  # tope de recortes releídos por mapa (los más altos primero: los nombres suelen ser grandes)
_PREFIJO = re.compile(r"^(rio|quebrada|cano|laguna|cerro) ")


def coincide(texto: str, indice) -> str | None:
    """Nombre normalizado si el texto pasaría el filtro de toponimos.ubicar y está en el nomenclátor."""
    n = toponimos.normalizar(texto)
    if len(n) < 4 or n in toponimos._VACIAS or n.replace(" ", "").isdigit():
        return None
    if n in indice or _PREFIJO.sub("", n) in indice:
        return n
    return None


def _es_candidato_releer(t: Texto, indice) -> bool:
    letras = sum(ch.isalpha() for ch in t.texto)
    if letras < 3 or any(ch in t.texto for ch in "°'\""):
        return False  # números, cotas y etiquetas de coordenadas: no son nombres
    return t.confianza < 0.7 or coincide(t.texto, indice) is None


def releer(img: np.ndarray, textos: list[Texto], vlm, indice) -> tuple[list[Texto], int]:
    """Estrategia A. Devuelve (textos nuevos que coinciden, número de recortes leídos)."""
    alto_img, ancho_img = img.shape[:2]
    cand = [t for t in textos if _es_candidato_releer(t, indice)]
    cand.sort(key=lambda t: -t.alto)
    cand = cand[:MAX_RECORTES]
    ya = {toponimos.normalizar(t.texto) for t in textos}
    nuevos = []
    for t in cand:
        xs = [p[0] for p in t.caja]
        ys = [p[1] for p in t.caja]
        m = 0.35 * max(t.alto, 8)
        x0, x1 = max(0, int(min(xs) - m)), min(ancho_img, int(max(xs) + m))
        y0, y1 = max(0, int(min(ys) - m)), min(alto_img, int(max(ys) + m))
        if x1 - x0 < 4 or y1 - y0 < 4:
            continue
        recorte = a_pil(img[y0:y1, x0:x1])
        if recorte.height < 48:  # los VLM reescalan a su tamaño fijo; un recorte diminuto se lee peor
            f = 48 / recorte.height
            recorte = recorte.resize((max(1, round(recorte.width * f)), 48))
        lectura = vlm.leer(recorte)
        n = coincide(lectura, indice)
        if n and n not in ya:
            ya.add(n)
            nuevos.append(Texto(lectura, t.caja, CONFIANZA_VLM))
    return nuevos, len(cand)


def mosaicos(ancho: int, alto: int, lado: int = 1000, solape: float = 0.1):
    """Rejilla de 2×2 a 3×3 mosaicos solapados (según el tamaño de la imagen)."""
    nx = min(3, max(2, math.ceil(ancho / lado)))
    ny = min(3, max(2, math.ceil(alto / lado)))
    w, h = ancho / nx, alto / ny
    for j in range(ny):
        for i in range(nx):
            x0 = max(0, int(i * w - solape * w))
            y0 = max(0, int(j * h - solape * h))
            x1 = min(ancho, int((i + 1) * w + solape * w))
            y1 = min(alto, int((j + 1) * h + solape * h))
            yield x0, y0, x1, y1


def descubrir(img: np.ndarray, textos: list[Texto], vlm, indice) -> tuple[list[Texto], int]:
    """Estrategia B. Devuelve (textos nuevos que coinciden, número de mosaicos)."""
    alto, ancho = img.shape[:2]
    ya = {toponimos.normalizar(t.texto) for t in textos}
    nuevos = []
    n_mos = 0
    for x0, y0, x1, y1 in mosaicos(ancho, alto):
        n_mos += 1
        for texto, (bx0, by0, bx1, by1) in vlm.ubicar_nombres(a_pil(img[y0:y1, x0:x1])):
            n = coincide(texto, indice)
            if not n or n in ya:
                continue
            cx0, cy0, cx1, cy1 = bx0 + x0, by0 + y0, bx1 + x0, by1 + y0
            if not (0 <= cx0 < cx1 <= ancho + 2 and 0 <= cy0 < cy1 <= alto + 2):
                continue  # caja imposible: alucinación o formato roto
            ya.add(n)
            nuevos.append(Texto(texto, ((cx0, cy0), (cx1, cy0), (cx1, cy1), (cx0, cy1)), CONFIANZA_VLM))
    return nuevos, n_mos
