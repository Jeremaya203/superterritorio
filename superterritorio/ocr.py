"""Lectura de texto con OCR pequeño, local y sin conexión.

Motor por defecto: PP-OCRv5 (detector móvil + reconocedor latino, ~2M de
parámetros en el reconocedor, Apache-2.0) a través de RapidOCR y ONNX Runtime.
Alternativa: Tesseract (si está instalado), para comparar.

Las imágenes grandes se leen por mosaicos solapados: el detector reduce la
imagen a un lado máximo fijo, y en una hoja escaneada eso volvería ilegibles
las etiquetas pequeñas del margen.
"""

from __future__ import annotations

import csv
import io
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import numpy as np
from PIL import Image

from .modelos import Texto

MOSAICO = 1600
SOLAPE = 200


class Motor(Protocol):
    nombre: str

    def leer(self, img: np.ndarray) -> list[Texto]: ...


class RapidOCR:
    nombre = "pp-ocrv5"

    def __init__(self) -> None:
        self._motor = _motor_rapidocr()

    def leer(self, img: np.ndarray) -> list[Texto]:
        r = self._motor(img)
        if r.boxes is None:
            return []
        return [
            Texto(str(t), tuple((float(x), float(y)) for x, y in caja), float(s))
            for caja, t, s in zip(r.boxes, r.txts, r.scores)
        ]


@lru_cache(maxsize=1)
def _motor_rapidocr():
    from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR as _R

    # Modelos incluidos en el paquete: nada se descarga al usarlo (ver modelos/NOTICE.md)
    modelos = Path(__file__).parent / "modelos"
    return _R(
        params={
            "Global.log_level": "error",
            "Det.model_path": str(modelos / "ch_PP-OCRv5_det_mobile.onnx"),
            "Rec.model_path": str(modelos / "latin_PP-OCRv5_rec_mobile.onnx"),
            "Cls.model_path": str(modelos / "ch_ppocr_mobile_v2.0_cls_mobile.onnx"),
            "Det.ocr_version": OCRVersion.PPOCRV5,
            "Det.model_type": ModelType.MOBILE,
            "Det.limit_side_len": MOSAICO,
            "Det.limit_type": "max",
            "Rec.lang_type": LangRec.LATIN,
            "Rec.ocr_version": OCRVersion.PPOCRV5,
            "Rec.model_type": ModelType.MOBILE,
            "Global.use_cls": True,
        }
    )


class Tesseract:
    nombre = "tesseract"

    def __init__(self, idioma: str = "spa+eng") -> None:
        if not shutil.which("tesseract"):
            raise RuntimeError("Tesseract no está instalado.")
        self.idioma = idioma

    def leer(self, img: np.ndarray) -> list[Texto]:
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / "m.png"
            Image.fromarray(img).save(ruta)
            salida = subprocess.run(
                ["tesseract", str(ruta), "-", "-l", self.idioma, "--psm", "11", "tsv"],
                capture_output=True, text=True, check=True,
            ).stdout
        textos = []
        for fila in csv.DictReader(io.StringIO(salida), delimiter="\t", quoting=csv.QUOTE_NONE):
            t = (fila.get("text") or "").strip()
            conf = float(fila.get("conf") or -1)
            if not t or conf < 0:
                continue
            x, y, w, h = (float(fila[k]) for k in ("left", "top", "width", "height"))
            textos.append(Texto(t, ((x, y), (x + w, y), (x + w, y + h), (x, y + h)), conf / 100))
        return textos


def motor(nombre: str = "pp-ocrv5") -> Motor:
    if nombre in ("pp-ocrv5", "rapidocr"):
        return RapidOCR()
    if nombre == "tesseract":
        return Tesseract()
    raise ValueError(f"Motor de OCR desconocido: {nombre}")


def leer_por_mosaicos(img: np.ndarray, m: Motor, mosaico: int = MOSAICO, solape: int = SOLAPE) -> list[Texto]:
    """Lee la imagen completa por mosaicos solapados y elimina duplicados."""
    alto, ancho = img.shape[:2]
    if max(alto, ancho) <= mosaico:
        return _releer_verticales(img, m.leer(img), m)
    paso = mosaico - solape
    textos: list[Texto] = []
    for y0 in range(0, max(alto - solape, 1), paso):
        for x0 in range(0, max(ancho - solape, 1), paso):
            parte = img[y0 : y0 + mosaico, x0 : x0 + mosaico]
            for t in m.leer(parte):
                caja = tuple((x + x0, y + y0) for x, y in t.caja)
                textos.append(Texto(t.texto, caja, t.confianza))
    return _releer_verticales(img, _sin_duplicados(textos), m)


def _releer_verticales(img: np.ndarray, textos: list[Texto], m: Motor) -> list[Texto]:
    """Las coordenadas de los bordes laterales suelen ir en vertical. El detector encuentra
    su caja, pero el reconocedor puede girarla al revés («884000» → «00000088»). Cada caja
    alta con cifras se relee girada en los dos sentidos y se queda la lectura más segura."""
    from .coordenadas import interpretar  # aquí para no crear un ciclo al importar

    alto, ancho = img.shape[:2]
    salida = []
    for t in textos:
        if not (t.alto > 1.5 * t.ancho and t.alto > 30 and sum(ch.isdigit() for ch in t.texto) >= 3) \
                or interpretar(t) is not None:  # ya se lee como coordenada (y quizá con su letra N/E)
            salida.append(t)
            continue
        xs = [p[0] for p in t.caja]
        ys = [p[1] for p in t.caja]
        marco = int(0.3 * t.ancho) + 2
        x0, x1 = max(0, int(min(xs)) - marco), min(ancho, int(max(xs)) + marco)
        y0, y1 = max(0, int(min(ys)) - marco), min(alto, int(max(ys)) + marco)
        recorte = np.ascontiguousarray(img[y0:y1, x0:x1])
        mejor = t
        for k in (1, -1):  # de abajo arriba y de arriba abajo
            for r in m.leer(np.ascontiguousarray(np.rot90(recorte, k))):
                if r.confianza > mejor.confianza and sum(ch.isdigit() for ch in r.texto) >= 3:
                    mejor = Texto(r.texto, t.caja, r.confianza)
        salida.append(mejor)
    return salida


def _sin_duplicados(textos: list[Texto]) -> list[Texto]:
    """En el solape un mismo texto aparece dos veces: se queda el de más confianza."""
    textos = sorted(textos, key=lambda t: -t.confianza)
    elegidos: list[Texto] = []
    for t in textos:
        if not any(_solapan(t, e) for e in elegidos):
            elegidos.append(t)
    return elegidos


def _rect(t: Texto) -> tuple[float, float, float, float]:
    xs = [p[0] for p in t.caja]
    ys = [p[1] for p in t.caja]
    return min(xs), min(ys), max(xs), max(ys)


def _solapan(a: Texto, b: Texto) -> bool:
    ax0, ay0, ax1, ay1 = _rect(a)
    bx0, by0, bx1, by1 = _rect(b)
    ix = max(0.0, min(ax1, bx1) - max(ax0, bx0))
    iy = max(0.0, min(ay1, by1) - max(ay0, by0))
    inter = ix * iy
    if inter == 0:
        return False
    menor = min((ax1 - ax0) * (ay1 - ay0), (bx1 - bx0) * (by1 - by0)) or 1.0
    return inter / menor > 0.5
