"""Línea de comandos: superterritorio ubicar MAPA [opciones]."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import imagen, salidas
from .ubicar import ubicar_imagen


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="superterritorio",
        description="Pega un mapa, te lo devuelvo en su lugar: georreferencia automáticamente la imagen de un mapa.",
    )
    sub = ap.add_subparsers(dest="orden", required=True)
    u = sub.add_parser("ubicar", help="georreferenciar una imagen o una página de PDF")
    u.add_argument("mapa", type=Path, help="PNG, JPEG, TIFF o PDF")
    u.add_argument("-o", "--salida", type=Path, default=Path("salida"), help="carpeta de salida (por defecto ./salida)")
    u.add_argument("--crs", help="sistema de las coordenadas del mapa si el mapa no lo dice (p. ej. EPSG:9377)")
    u.add_argument("--pais", help="código de país para buscar topónimos (p. ej. CO); sin él, ciudades del mundo")
    u.add_argument("--sin-toponimos", action="store_true", help="usar solo la cuadrícula")
    u.add_argument("--ocr", default="pp-ocrv5", choices=["pp-ocrv5", "tesseract"], help="motor de OCR")
    u.add_argument("--pagina", type=int, default=1, help="página del PDF (desde 1)")
    u.add_argument("--dpi", type=int, default=imagen.DPI_PDF, help="resolución para rasterizar el PDF")
    a = ap.parse_args(argv)

    if not a.mapa.exists():
        print(f"No existe: {a.mapa}", file=sys.stderr)
        return 1
    img = imagen.cargar(a.mapa, a.pagina, a.dpi)
    res = ubicar_imagen(img, a.ocr, a.crs, a.pais, not a.sin_toponimos)
    archivos = salidas.escribir(res, img, a.mapa, a.salida)
    if res.estado == "ubicado":
        print(f"Ubicado por {res.metodo} en {res.crs}; error medio en los puntos de control: {res.error_medio_m:.1f} m.")
    else:
        print("No se ubicó (la herramienta prefiere abstenerse a inventar):")
    for m in res.motivos:
        print(f"  - {m}")
    print("Archivos:")
    for f in archivos:
        print(f"  {f}")
    return 0 if res.estado == "ubicado" else 2


if __name__ == "__main__":
    raise SystemExit(main())
