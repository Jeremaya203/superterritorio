"""Lectura de la entrada: imagen (PNG, JPEG, TIFF…) o una página de PDF."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = 400_000_000  # hojas escaneadas grandes son normales

DPI_PDF = 200


def cargar(ruta: str | Path, pagina: int = 1, dpi: int = DPI_PDF) -> np.ndarray:
    """Devuelve la imagen como arreglo RGB uint8 (filas, columnas, 3).

    Para un PDF rasteriza la página indicada (contando desde 1) al `dpi` dado;
    la georreferencia resultante corresponde a esa rasterización.
    """
    ruta = Path(ruta)
    if ruta.suffix.lower() == ".pdf":
        import pypdfium2 as pdfium

        doc = pdfium.PdfDocument(str(ruta))
        try:
            if not 1 <= pagina <= len(doc):
                raise ValueError(f"El PDF tiene {len(doc)} páginas; pediste la {pagina}.")
            img = doc[pagina - 1].render(scale=dpi / 72).to_pil()
        finally:
            doc.close()
    else:
        img = Image.open(ruta)
        img.load()
    return np.asarray(img.convert("RGB"))
