"""Georreferencia verdadera de planos municipales en PDF, sin pasar por superterritorio.

Los planos se bajan a mano (son públicos) y quedan en datos/prueba/planos/originales/. No se distribuyen: el repositorio solo
guarda este script, la tabla de abajo y las cifras de la evaluación.

La verdad sale de dos fuentes independientes del OCR:
- la cuadrícula: los PDF exportados de ArcMap traen las coordenadas del margen como
  texto vectorial; cada etiqueta se ajusta a la línea vectorial de la cuadrícula más
  cercana y con ellas se ajusta E = a·x + b, N = c·y + d en puntos del PDF;
- el sistema de coordenadas: el que declara el plano en su texto y, cuando el municipio
  publica su cartografía en SHP/GDB, el .prj de esos archivos.

Para cada plano se escribe una superposición en datos/prueba/planos/verificacion/ con lugares
de GeoNames proyectados con la verdad: hay que mirarla antes de confiar en la cifra.

    .venv/bin/python herramientas/verdad_planos.py      # requiere pymupdf (solo para esto)
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageDraw
from pyproj import Transformer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from superterritorio import toponimos  # noqa: E402
from superterritorio.imagen import DPI_PDF  # noqa: E402

PRUEBA = Path(__file__).resolve().parents[1] / "datos" / "prueba"
CARPETA = PRUEBA / "planos"

# id, archivo, municipio, código DANE, documento, CRS, de dónde sale el CRS
PLANOS = [
    ("p01", "plano-15001-tunja-clasificacion-suelo.pdf", "Tunja", "15001", 11106, "EPSG:3116",
     "texto del plano: «datum MAGNA Colombia Bogotá», meridiano -74,0775"),
    ("p02", "plano-17001-manizales-clasificacion-suelo.pdf", "Manizales", "17001", 13519, "EPSG:3115",
     "texto del plano: Gauss, longitud de origen 77°04'39\" W, MAGNA-SIRGAS"),
    ("p03", "plano-23001-monteria-clasificacion-suelo.pdf", "Montería", "23001", 15968, "EPSG:3115",
     "texto del plano: «MAGNA Colombia Oeste»"),
    ("p04", "plano-25899-zipaquira-areas-actividad.pdf", "Zipaquirá", "25899", 18711, "EPSG:3116",
     "texto del plano «Magna Colombia Bogotá» y .prj del SHP del municipio (MAGNA_Colombia_Bogota)"),
    ("p05", "plano-41001-neiva-division-politica.pdf", "Neiva", "41001", 19124, "EPSG:3116",
     "el plano no lo nombra; origen Bogotá por las coordenadas (E ≈ 863 000 en lon -75,3)"),
    ("p06", "plano-50001-villavicencio-clasificacion-suelo.pdf", "Villavicencio", "50001", 20875, "EPSG:3116",
     "texto del plano «MAGNA_ BOGOTÁ» y GDB del municipio (MAGNA-SIRGAS / Colombia Bogota zone)"),
    ("p07", "plano-54001-cucuta-comunas.pdf", "Cúcuta", "54001", 22558, "EPSG:3117",
     "texto del plano «origen de la zona Este» y .prj del SHP del municipio (MAGNA_Colombia_Este, meridiano -71,0775)"),
    ("p08", "plano-76520-palmira-suelo-urbano.pdf", "Palmira", "76520", 30045, "EPSG:3115",
     "texto del plano: MAGNA-SIRGAS, falsos 1 000 000; origen Oeste por las coordenadas (E ≈ 1 082 000 en lon -76,3)"),
]

_NUM = re.compile(r"[0-9]{1,3}(?:[.,' ]?[0-9]{3}){1,2}")


def etiquetas(pagina) -> list[tuple[float, float, float, float, float]]:
    """(valor, x0, y0, x1, y1) de cada texto que parece una coordenada de seis o siete cifras."""
    out = []
    for b in pagina.get_text("dict")["blocks"]:
        for linea in b.get("lines", []):
            for s in linea["spans"]:
                t = s["text"].strip().replace("m", "").replace("E", "").replace("N", "").strip()
                if _NUM.fullmatch(t):
                    v = float(re.sub(r"\D", "", t))
                    if 100_000 <= v <= 3_000_000:
                        out.append((v, *s["bbox"]))
    return out


def lineas(pagina, vertical: bool, largo_min: float) -> np.ndarray:
    """Coordenada (x si vertical, y si horizontal) de las líneas largas de la cuadrícula."""
    pos = []
    for d in pagina.get_drawings():
        for it in d["items"]:
            if it[0] != "l":
                continue
            p, q = it[1], it[2]
            if vertical and abs(p.x - q.x) < 0.5 and abs(p.y - q.y) > largo_min:
                pos.append((p.x + q.x) / 2)
            if not vertical and abs(p.y - q.y) < 0.5 and abs(p.x - q.x) > largo_min:
                pos.append((p.y + q.y) / 2)
    return np.array(sorted(pos))


def ajustar_eje(pares: list[tuple[float, float]], lineas_eje: np.ndarray, tol: float):
    """pares (valor, posición del centro de la etiqueta) → (pendiente, intercepto, residuos, ajustadas)."""
    vals, pos = [], []
    ajustadas = 0
    for v, c in pares:
        if len(lineas_eje):
            k = int(np.argmin(np.abs(lineas_eje - c)))
            if abs(lineas_eje[k] - c) < tol:
                c = float(lineas_eje[k])
                ajustadas += 1
        vals.append(v)
        pos.append(c)
    pos, vals = np.array(pos), np.array(vals)
    m, b = np.polyfit(pos, vals, 1)
    res = vals - (m * pos + b)
    return m, b, res, ajustadas


def verdad(ruta: Path):
    pagina = pymupdf.open(ruta)[0]
    assert pagina.rotation == 0, "página rotada: no soportado aquí"
    W, H = pagina.rect.width, pagina.rect.height
    ets = etiquetas(pagina)
    por_valor: dict[float, list] = {}
    for e in ets:
        por_valor.setdefault(e[0], []).append(e)
    x_pares, y_pares = [], []
    for v, es in por_valor.items():
        cx = [(e[1] + e[3]) / 2 for e in es]
        cy = [(e[2] + e[4]) / 2 for e in es]
        if len(es) >= 2 and np.ptp(cx) < 3 and np.ptp(cy) > 0.5 * H:  # arriba y abajo: es un E
            x_pares.append((v, float(np.mean(cx))))
        elif len(es) >= 2 and np.ptp(cy) < 3 and np.ptp(cx) > 0.5 * W:  # izquierda y derecha: es un N
            y_pares.append((v, float(np.mean(cy))))
    if len(x_pares) < 3 or len(y_pares) < 3:
        raise ValueError(f"pocas etiquetas emparejadas: {len(x_pares)} E, {len(y_pares)} N")
    a, b, res_x, aj_x = ajustar_eje(x_pares, lineas(pagina, True, 0.3 * H), 15)
    c, d, res_y, aj_y = ajustar_eje(y_pares, lineas(pagina, False, 0.3 * W), 15)
    k = 72.0 / DPI_PDF
    gt = [b, a * k, 0.0, d, 0.0, c * k]
    info = dict(etiquetas_e=len(x_pares), etiquetas_n=len(y_pares), ajustadas_a_linea=aj_x + aj_y,
                residuo_max_m=round(float(max(np.abs(res_x).max(), np.abs(res_y).max())), 2),
                razon_escalas=round(float(abs(a / c)), 4))
    return gt, info, (W, H)


def superposicion(ruta: Path, gt, crs: str, destino: Path, municipio: str):
    """Plano a 40 dpi con lugares de GeoNames (y la cabecera en rojo) proyectados con la verdad."""
    dpi = 40
    pix = pymupdf.open(ruta)[0].get_pixmap(dpi=dpi)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    d = ImageDraw.Draw(img)
    f = DPI_PDF / dpi
    a_plano = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    indice = toponimos.nomenclator("CO")
    vistos = set()
    for lugares in indice.values():
        for l in lugares:
            if l.clase != "P" or (l.nombre, l.lon) in vistos:
                continue
            vistos.add((l.nombre, l.lon))
            e, n = a_plano.transform(l.lon, l.lat)
            col = (e - gt[0]) / gt[1] / f
            fil = (n - gt[3]) / gt[5] / f
            if 0 <= col < img.width and 0 <= fil < img.height:
                rojo = toponimos.normalizar(l.nombre) == toponimos.normalizar(municipio)
                r = 6 if rojo else 3
                d.ellipse([col - r, fil - r, col + r, fil + r], outline=(220, 0, 0) if rojo else (0, 0, 200), width=2)
                d.text((col + 5, fil - 6), l.nombre, fill=(220, 0, 0) if rojo else (0, 0, 160))
    img.save(destino)


def main() -> int:
    (CARPETA / "verificacion").mkdir(parents=True, exist_ok=True)
    items = []
    for pid, archivo, municipio, dane, doc, crs, fuente_crs in PLANOS:
        ruta = CARPETA / "originales" / archivo
        if not ruta.exists():
            print(f"[planos] falta {archivo}: falta el plano (documento {doc})")
            continue
        gt, info, _ = verdad(ruta)
        superposicion(ruta, gt, crs, CARPETA / "verificacion" / f"{pid}.png", municipio)
        print(f"[planos] {pid} {municipio}: {info}")
        items.append(dict(
            id=pid, archivo=f"planos/originales/{archivo}", tipo="plano", variante="plano-pdf",
            idioma="es", tiene_cuadricula=True, pais="CO",
            fuente=f"Plan municipal de {municipio} (código DANE {dane}), "
                   f"documento {doc}. No se distribuye.",
            verdad=dict(crs=crs, geotransform=gt, dpi=DPI_PDF, fuente_crs=fuente_crs,
                        metodo="etiquetas vectoriales de la cuadrícula del PDF ajustadas a sus líneas", **info),
        ))
    frag = PRUEBA / "fragmentos" / "planos.json"
    frag.write_text(json.dumps(items, ensure_ascii=False, indent=2))
    print(f"{len(items)} planos → {frag}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
