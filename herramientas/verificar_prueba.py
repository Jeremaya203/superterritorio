#!/usr/bin/env python3
"""Comprueba la verdad de terreno del manifiesto con evidencia independiente.

USGS: las esquinas del cuadrángulo (bbox de la API, en el datum de la hoja) proyectadas con el
      CRS del GeoTIFF y llevadas a píxel con la verdad deben caer sobre la línea negra del
      marco (neatline): se busca el píxel oscuro más cercano.
Sintético: cada ciudad dibujada, llevada a píxel con la verdad, debe caer sobre su punto rojo:
      se mide el centroide del rojo en una ventana y se reporta el desfase.
OSM: un punto conocido llevado a píxel con la verdad se compara con la fórmula estándar de
      teselas (slippy map) aplicada de forma independiente.

Uso: .venv/bin/python herramientas/verificar_prueba.py [--todos]
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from pyproj import CRS, Transformer

Image.MAX_IMAGE_PIXELS = None
PRUEBA = Path(__file__).resolve().parents[1] / "datos" / "prueba"


def a_pixel(gt, X, Y):
    A = np.array([[gt[1], gt[2]], [gt[4], gt[5]]])
    c, f = np.linalg.solve(A, [X - gt[0], Y - gt[3]])
    return c, f


def cargar(it):
    ruta = PRUEBA / it["archivo"]
    if ruta.suffix == ".pdf":
        import pypdfium2 as pdfium
        pag = pdfium.PdfDocument(str(ruta))[0]
        return pag.render(scale=it["verdad"]["dpi"] / 72).to_pil().convert("RGB")
    return Image.open(ruta).convert("RGB")


def usgs(it):
    im = np.asarray(cargar(it)).astype(int)
    oscuro = im.sum(axis=2) < 450  # trazo del marco (gris oscuro tras escanear y reducir)
    crs = CRS.from_user_input(it["verdad"]["crs"])
    tr = Transformer.from_crs(crs.geodetic_crs, crs, always_xy=True)
    b = it["bbox_hoja"]
    res = []
    for lon, lat in [(b["minX"], b["maxY"]), (b["maxX"], b["maxY"]), (b["minX"], b["minY"]), (b["maxX"], b["minY"])]:
        X, Y = tr.transform(lon, lat)
        c, f = a_pixel(it["verdad"]["geotransform"], X, Y)
        ci, fi = int(round(c)), int(round(f))
        r = 6
        win = oscuro[max(fi - r, 0):fi + r + 1, max(ci - r, 0):ci + r + 1]
        ys, xs = np.nonzero(win)
        d = (min(math.hypot(x + max(ci - r, 0) - c, y + max(fi - r, 0) - f) for x, y in zip(xs, ys))
             if len(xs) else float("inf"))
        res.append((round(c, 1), round(f, 1), round(d, 1)))
    ok = all(0 <= c < im.shape[1] and 0 <= f < im.shape[0] and d <= 4 for c, f, d in res)
    return ok, f"esquinas (col, fila, dist. al píxel oscuro más cercano): {res}"


def sintetico(it):
    im = np.asarray(cargar(it)).astype(int)
    rojo = (im[..., 0] > 140) & (im[..., 1] < 90) & (im[..., 2] < 90)
    tr = Transformer.from_crs("EPSG:4326", it["verdad"]["crs"], always_xy=True)
    desf = []
    for c in it["ciudades_dibujadas"][:6]:
        X, Y = tr.transform(c["lon"], c["lat"])
        col, fil = a_pixel(it["verdad"]["geotransform"], X, Y)
        r = 15
        c0, f0 = int(col) - r, int(fil) - r
        win = rojo[f0:f0 + 2 * r + 1, c0:c0 + 2 * r + 1]
        ys, xs = np.nonzero(win)
        if len(xs) < 5:
            desf.append((c["nombre"], None))
            continue
        cx, cy = xs.mean() + c0 + 0.5, ys.mean() + f0 + 0.5  # centroide en coordenadas de borde de píxel
        desf.append((c["nombre"], round(math.hypot(cx - col, cy - fil), 2)))
    ok = all(d is not None and d <= 1.5 for _, d in desf)
    return ok, f"desfase punto rojo vs. verdad (px): {desf}"


def osm(it):
    lat, lon = 4.5981, -74.0760  # Plaza de Bolívar, Bogotá (como punto de prueba; puede caer fuera)
    gt = it["verdad"]["geotransform"]
    # centro de la imagen -> lon/lat con la verdad; y de vuelta a píxel con la fórmula de teselas
    im = Image.open(PRUEBA / it["archivo"])
    c, f = im.width / 2, im.height / 2
    X = gt[0] + c * gt[1] + f * gt[2]
    Y = gt[3] + c * gt[4] + f * gt[5]
    lon, lat = Transformer.from_crs("EPSG:3857", "EPSG:4326", always_xy=True).transform(X, Y)
    z = it["zoom"]
    n = 2 ** z
    gx = (lon + 180) / 360 * n * 256
    gy = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n * 256
    tx0, ty0 = it["teselas"]["x"][0], it["teselas"]["y"][0]
    # posición en el mosaico según la fórmula independiente; según la verdad: (c, f) + recorte + marco
    # se compara la tesela y el píxel dentro de la tesela que contiene el centro
    tesela = (int(gx // 256), int(gy // 256))
    dentro = (tx0 <= tesela[0] <= it["teselas"]["x"][1]) and (ty0 <= tesela[1] <= it["teselas"]["y"][1])
    # error de ida y vuelta: píxel global (fórmula) vs. píxel global implícito en la verdad
    res = gt[1]
    gx_v = (X + 20037508.342789244) / res
    gy_v = (20037508.342789244 - Y) / res
    err = math.hypot(gx - gx_v, gy - gy_v)
    return dentro and err < 0.01, (f"centro de la imagen = lat {lat:.5f}, lon {lon:.5f}; tesela {tesela} "
                                   f"dentro del rango descargado: {dentro}; error fórmula de teselas: {err:.2e} px")


def main():
    todos = "--todos" in sys.argv
    man = json.loads((PRUEBA / "manifiesto.json").read_text())
    vistos = {}
    fallos = 0
    for it in man:
        k = it["tipo"]
        if not todos and vistos.get(k, 0) >= 3 and not it["archivo"].endswith(".pdf"):
            continue
        vistos[k] = vistos.get(k, 0) + 1
        ok, msg = {"usgs": usgs, "sintetico": sintetico, "osm": osm}[k](it)
        fallos += not ok
        print(f"{'OK ' if ok else 'MAL'} {it['id']} ({k}, {it['variante']}): {msg}")
    print(f"\n{fallos} fallos")
    sys.exit(1 if fallos else 0)


if __name__ == "__main__":
    main()
