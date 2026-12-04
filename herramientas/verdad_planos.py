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

# Lote de control: municipios distintos, bajados después de afinar con los de arriba y
# evaluados una sola vez. Mismo formato que PLANOS.
CONTROL = [
    ("c01", "ctl-15759-sogamoso.pdf", "Sogamoso", "15759", 13034, "EPSG:3116",
     "texto del plano: «DATUM MAGNA SIRGAS», «ORIGEN EN LA ZONA BOGOTÁ»"),
    ("c02", "ctl-44001-riohacha.pdf", "Riohacha", "44001", 19858, "EPSG:3116",
     "texto del plano: «Datum: MAGNA Colombia Bogotá», meridiano central -74,0775"),
    ("c03", "ctl-66001-pereira.pdf", "Pereira", "66001", 24015, "EPSG:3115",
     "texto del plano: «MAGNA Colombia Oeste EPSG: 3115»"),
    ("c04", "ctl-85001-yopal.pdf", "Yopal", "85001", 30659, "EPSG:3117",
     "texto del plano: «MAGNA_Colombia_Este» con meridiano central -71,0775: es Este Central (EPSG:3117), "
     "no Este (EPSG:3118, meridiano -68,0775); el nombre de ArcGIS confunde"),
    ("c05", "ctl-81001-arauca.pdf", "Arauca", "81001", 30501, "EPSG:3117",
     "texto del plano: «Magna - Sirgas», «Origen de la zona: Este Central»"),
]

# Planos de control con origen cartesiano local de la ciudad: el texto no trae todos los
# parámetros para reconstruirlo, así que no hay verdad exacta. Cerca de la ciudad un origen
# local casi coincide con el nacional (sus falsos este y norte suelen ser las coordenadas
# nacionales del punto de origen), y un plano puede traer además cuadrícula geográfica: se
# mide la distancia a la cabecera y se revisa a ojo con lugares de GeoNames.
LOCALES = [
    ("c06", "ctl-08001-barranquilla.pdf", "Barranquilla", "08001", 9222,
     "texto del plano: «Datum: MAGNA_ATL_BARRANQUILLA», falso este 917 264,4, falso norte 1 699 839,9"),
    ("c07", "ctl-20001-valledupar.pdf", "Valledupar", "20001", 15508,
     "texto del plano: «Origen Cartesiano referido al Datum Magna»"),
    ("c08", "ctl-68001-bucaramanga.pdf", "Bucaramanga", "68001", 24667,
     "texto del plano: coordenadas planas cartesianas con origen local, plano de proyección a 931 m"),
]

# Planos sin cuadrícula vectorial (escaneados o sin coordenadas en texto): sin verdad
# exacta; se mide solo la distancia del centro a la cabecera municipal.
SIN_VERDAD = [
    ("c09", "control/ctl-05001-medellin.pdf", "Medellín", "05001", 49),
    ("c10", "control/ctl-05615-rionegro.pdf", "Rionegro", "05615", 5935),
    ("c11", "control/ctl-15238-duitama.pdf", "Duitama", "15238", 11782),
    ("c12", "control/ctl-25269-facatativa.pdf", "Facatativá", "25269", 17206),
    ("c13", "control/ctl-25754-soacha.pdf", "Soacha", "25754", 18314),
    ("c14", "control/ctl-63001-armenia.pdf", "Armenia", "63001", 23722),
    ("c15", "control/ctl-70001-sincelejo.pdf", "Sincelejo", "70001", 26163),
    ("c16", "control/ctl-73268-espinal.pdf", "Espinal", "73268", 27654),
    ("c17", "control/ctl-86001-mocoa.pdf", "Mocoa", "86001", 31352),
]

_NUM = re.compile(r"[0-9]{1,3}(?:[.,' ]?[0-9]{3}){1,2}")


def etiquetas(pagina, rot) -> list[tuple[float, float, float, float, float]]:
    """(valor, x0, y0, x1, y1) de cada texto que parece una coordenada de seis o siete cifras,
    en el plano tal como se ve (PyMuPDF da el texto sin girar; `rot` lo gira)."""
    out = []
    for b in pagina.get_text("dict")["blocks"]:
        for linea in b.get("lines", []):
            for s in linea["spans"]:
                t = s["text"].strip().replace("m", "").replace("E", "").replace("N", "").strip()
                if _NUM.fullmatch(t):
                    v = float(re.sub(r"\D", "", t))
                    if 100_000 <= v <= 3_000_000:
                        r = pymupdf.Rect(s["bbox"]) * rot
                        out.append((v, r.x0, r.y0, r.x1, r.y1))
    return out


def lineas(pagina, rot, vertical: bool, largo_min: float) -> np.ndarray:
    """Coordenada (x si vertical, y si horizontal) de las líneas largas de la cuadrícula, en el
    plano tal como se ve."""
    pos = []
    for d in pagina.get_drawings():
        for it in d["items"]:
            if it[0] != "l":
                continue
            p, q = it[1] * rot, it[2] * rot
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
    rot = pagina.rotation_matrix  # del plano sin girar al que se ve (y se rasteriza)
    W, H = pagina.rect.width, pagina.rect.height
    ets = etiquetas(pagina, rot)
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
    if len(x_pares) < 2 or len(y_pares) < 2:
        raise ValueError(f"pocas etiquetas emparejadas: {len(x_pares)} E, {len(y_pares)} N")
    a, b, res_x, aj_x = ajustar_eje(x_pares, lineas(pagina, rot, True, 0.3 * H), 15)
    c, d, res_y, aj_y = ajustar_eje(y_pares, lineas(pagina, rot, False, 0.3 * W), 15)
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
    inversa = np.linalg.inv(np.array([[gt[1], gt[2]], [gt[4], gt[5]]]))
    vistos = set()
    for lugares in indice.values():
        for l in lugares:
            if l.clase != "P" or (l.nombre, l.lon) in vistos:
                continue
            vistos.add((l.nombre, l.lon))
            e, n = a_plano.transform(l.lon, l.lat)
            col, fil = inversa @ np.array([e - gt[0], n - gt[3]]) / f
            if 0 <= col < img.width and 0 <= fil < img.height:
                rojo = toponimos.normalizar(l.nombre) == toponimos.normalizar(municipio)
                r = 6 if rojo else 3
                d.ellipse([col - r, fil - r, col + r, fil + r], outline=(220, 0, 0) if rojo else (0, 0, 200), width=2)
                d.text((col + 5, fil - 6), l.nombre, fill=(220, 0, 0) if rojo else (0, 0, 160))
    img.save(destino)


def cabecera(municipio: str) -> list[float]:
    """Lon, lat de la cabecera municipal (el lugar poblado de ese nombre más grande en GeoNames)."""
    lugares = [l for l in toponimos.nomenclator("CO").get(toponimos.normalizar(municipio), []) if l.clase == "P"]
    l = max(lugares, key=lambda l: l.poblacion)
    return [l.lon, l.lat]


def _base(pid, archivo, municipio, dane, doc, variante):
    return dict(
        id=pid, archivo=f"planos/{archivo}", tipo="plano", variante=variante, idioma="es",
        tiene_cuadricula=True, pais="CO", cabecera=cabecera(municipio),
        fuente=f"Plan municipal de {municipio} (código DANE {dane}), "
               f"documento {doc}. No se distribuye.",
    )


def main() -> int:
    (CARPETA / "verificacion").mkdir(parents=True, exist_ok=True)
    items = []
    con_verdad = [(*p, "originales", "plano-pdf") for p in PLANOS] + [(*p, "control", "plano-control") for p in CONTROL]
    for pid, archivo, municipio, dane, doc, crs, fuente_crs, carpeta, variante in con_verdad:
        ruta = CARPETA / carpeta / archivo
        if not ruta.exists():
            print(f"[planos] falta {carpeta}/{archivo}: falta el plano (documento {doc})")
            continue
        gt, info, _ = verdad(ruta)
        superposicion(ruta, gt, crs, CARPETA / "verificacion" / f"{pid}.png", municipio)
        print(f"[planos] {pid} {municipio}: {info}")
        it = _base(pid, f"{carpeta}/{archivo}", municipio, dane, doc, variante)
        it["verdad"] = dict(crs=crs, geotransform=gt, dpi=DPI_PDF, fuente_crs=fuente_crs,
                            metodo="etiquetas vectoriales de la cuadrícula del PDF ajustadas a sus líneas", **info)
        items.append(it)
    for pid, archivo, municipio, dane, doc, nota in LOCALES:
        if (CARPETA / "control" / archivo).exists():
            items.append(_base(pid, f"control/{archivo}", municipio, dane, doc, "plano-control-origen-local")
                         | dict(notas=f"Origen cartesiano local; {nota}"))
    for pid, archivo, municipio, dane, doc in SIN_VERDAD:
        if (CARPETA / archivo).exists():
            items.append(_base(pid, archivo, municipio, dane, doc, "plano-control-sin-verdad") | dict(tiene_cuadricula=None))
    frag = PRUEBA / "fragmentos" / "planos.json"
    frag.write_text(json.dumps(items, ensure_ascii=False, indent=2))
    print(f"{len(items)} planos → {frag}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
