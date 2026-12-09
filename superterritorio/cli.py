"""Línea de comandos: superterritorio ubicar MAPA [opciones] · superterritorio app."""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
from dataclasses import asdict
from pathlib import Path

from . import imagen, salidas
from .ubicar import ubicar_imagen


PREGUNTAS = {
    "escala": "No leí la escala del mapa: si la sabes, indícala con --escala para compararlo con la norma NMAS.",
    "datum": "El mapa no nombra su datum: si lo sabes, indícalo con --datum (p. ej. --datum magna).",
    "crs": "Indica el sistema de las coordenadas planas con --crs (p. ej. --crs EPSG:9377).",
    "pais": "Si el mapa no tiene cuadrícula, indica el país con --pais (p. ej. --pais CO).",
}


def _escala(v: str) -> int:
    n = int(v.split(":")[-1].replace(".", "").replace(" ", "").replace(",", ""))
    if not 100 <= n <= 50_000_000:
        raise argparse.ArgumentTypeError("escala fuera de rango")
    return n


def _datum(v: str) -> str:
    from .crs import datum_indicado

    try:
        return datum_indicado(v)
    except Exception as e:  # noqa: BLE001
        raise argparse.ArgumentTypeError(str(e)) from e


def _excluir(v: str) -> tuple[str, float, float]:
    texto, _, pos = v.rpartition("@")
    try:
        col, fila = (float(x) for x in pos.split(","))
    except ValueError as e:
        raise argparse.ArgumentTypeError("usa TEXTO@COLUMNA,FILA") from e
    return texto, col, fila


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="superterritorio",
        description="Pega un mapa, te lo devuelvo en su lugar: georreferencia automáticamente la imagen de un mapa.",
    )
    from . import __version__

    ap.add_argument("--version", action="version", version=f"superterritorio {__version__}")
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
    u.add_argument("--escala", type=_escala,
                   help="escala del mapa si no se lee (p. ej. 25000 o 1:25000): permite compararlo con la norma NMAS")
    u.add_argument("--datum", type=_datum,
                   help="datum de la cuadrícula en grados si el mapa no lo nombra: wgs84, magna, bogota, nad27, nad83, "
                        "puerto-rico o un código EPSG geográfico")
    u.add_argument("--excluir", action="append", type=_excluir, default=[], metavar="TEXTO@COL,FILA",
                   help="descartar un texto leído (p. ej. \"74°05'@1520,88\"); se puede repetir")
    u.add_argument("--json", action="store_true",
                   help="imprimir el resultado como JSON en stdout (los mensajes van a stderr)")
    g = sub.add_parser("app", help="abrir la interfaz gráfica en el navegador (servidor local en 127.0.0.1)")
    g.add_argument("--puerto", type=int, default=0, help="puerto local (por defecto, uno libre)")
    g.add_argument("--no-abrir", action="store_true", help="no abrir el navegador")
    g.add_argument("--permitir-host", action="append", default=[], metavar="NOMBRE",
                   help="atender también este nombre público por HTTPS (p. ej. el de un túnel "
                        "abc.trycloudflare.com para probar desde el teléfono); se puede repetir")
    a = ap.parse_args(argv)

    if a.orden == "app":
        from .app import iniciar

        return iniciar(a.puerto, abrir=not a.no_abrir, hosts_extra=tuple(a.permitir_host))

    if not a.mapa.exists():
        if a.json:
            print(json.dumps({"estado": "error", "motivos": [f"No existe: {a.mapa}"]}, ensure_ascii=False))
        print(f"No existe: {a.mapa}", file=sys.stderr)
        return 1
    # Con --json, stdout queda reservado al JSON: cualquier otra impresión va a stderr.
    salida_texto = sys.stderr if a.json else sys.stdout
    with contextlib.redirect_stdout(salida_texto):
        img = imagen.cargar(a.mapa, a.pagina, a.dpi)
        res = ubicar_imagen(img, a.ocr, a.crs, a.pais, not a.sin_toponimos,
                            escala=a.escala, datum=a.datum, excluir=a.excluir,
                            dpi=a.dpi if str(a.mapa).lower().endswith(".pdf") else None)
        archivos = salidas.escribir(res, img, a.mapa, a.salida)
        if res.estado == "ubicado":
            print(f"Ubicado por {res.metodo} en {salidas.nombre_crs(res.crs)}; error medio en los puntos de control: {res.error_medio_m:.1f} m.")
        else:
            print("No se ubicó (la herramienta prefiere abstenerse a inventar):")
        if res.aptitud_texto:
            print(f"Para qué sirve: {res.aptitud_texto}")
        for m in res.motivos:
            print(f"  - {m}")
        if res.indicado:
            print("Indicado por ti: " + "; ".join(res.indicado) + ".")
        for q in res.preguntas:
            print(f"  ? {PREGUNTAS[q]}")
        print("Archivos:")
        for f in archivos:
            print(f"  {f}")
    if a.json:
        datos = asdict(res)
        datos["archivos"] = [str(f.resolve()) for f in archivos]
        datos["entrada"] = str(a.mapa.resolve())
        print(json.dumps(datos, ensure_ascii=False))
    return 0 if res.estado == "ubicado" else 2


if __name__ == "__main__":
    raise SystemExit(main())
