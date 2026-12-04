#!/usr/bin/env python3
"""Descarga reproducible e idempotente de la parte USGS y OSM del conjunto de prueba.

Uso:
    .venv/bin/python herramientas/descargar_prueba.py            # USGS + OSM
    .venv/bin/python herramientas/descargar_prueba.py --solo usgs
    .venv/bin/python herramientas/descargar_prueba.py --solo osm

Escribe en datos/prueba/:
    originales/   GeoTIFF originales de USGS (sin tocar)
    imagenes/     copias SIN georreferencia (JPEG/PNG) que ve la herramienta
    cache/osm/    teselas de OpenStreetMap (caché local; no se vuelven a pedir)
    fragmentos/   usgs.json, osm.json (partes del manifiesto)
    manifiesto.json  (unión de todos los fragmentos presentes)

Verdad de terreno: `verdad.geotransform` en orden GDAL mapea (columna, fila) de la
imagen TAL COMO QUEDÓ en imagenes/ (esquina superior izquierda del píxel) al CRS.

Política de uso de teselas OSM: pocas teselas (<= 100), User-Agent genérico, caché,
pausa de 1,5 s entre peticiones. Atribución: © OpenStreetMap contributors (ODbL).
"""
from __future__ import annotations

import argparse
import io
import json
import math
import shutil
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

import numpy as np
import rasterio
import requests
from PIL import Image, ImageDraw, ImageFont

Image.MAX_IMAGE_PIXELS = None

RAIZ = Path(__file__).resolve().parents[1]
PRUEBA = RAIZ / "datos" / "prueba"
ORIG = PRUEBA / "originales"
IMGS = PRUEBA / "imagenes"
CACHE = PRUEBA / "cache"
FRAG = PRUEBA / "fragmentos"
UA = "superterritorio-prueba/0.1"
TNM_API = "https://tnmaccess.nationalmap.gov/api/v1/products"

# --------------------------------------------------------------------------------------
# USGS: cada hoja queda fijada por el nombre de archivo del GeoTIFF (id de producto USGS).
# `bbox` es solo la consulta a la API para recuperar los metadatos de esa hoja.
# --------------------------------------------------------------------------------------
USGS_HOJAS = [
    # Puerto Rico (topónimos en español)
    dict(id="u01", archivo="PR_Caguas_362057_1964_20000_geo.tif", bbox=(-66.1, 18.15, -66.02, 18.22), idioma="es"),
    dict(id="u02", archivo="PR_Adjuntas_362313_1952_30000_geo.tif", bbox=(-66.74, 18.13, -66.63, 18.24), idioma="es"),
    dict(id="u03", archivo="PR_Arecibo_362030_1957_20000_geo.tif", bbox=(-66.74, 18.38, -66.63, 18.49), idioma="es"),
    dict(id="u04", archivo="PR_Cabo Rojo_362051_1957_20000_geo.tif", bbox=(-67.24, 17.88, -67.13, 17.99), idioma="es"),
    dict(id="u05", archivo="PR_Sabana Grande_362305_1937_25000_geo.tif", bbox=(-66.99, 18.01, -66.88, 18.12), idioma="es"),
    # EE. UU. continental
    dict(id="u06", archivo="CO_Arvada_400264_1965_24000_geo.tif", bbox=(-105.12, 39.76, -105.01, 39.87), idioma="en"),
    dict(id="u07", archivo="CA_Oakland West_293621_1959_24000_geo.tif", bbox=(-122.37, 37.76, -122.26, 37.87), idioma="en"),
    dict(id="u08", archivo="CA_Concord_297168_1959_62500_geo.tif", bbox=(-122.24, 37.76, -122.01, 37.99), idioma="en"),
    dict(id="u09", archivo="CO_Castle Rock_402978_1913_125000_geo.tif", bbox=(-104.99, 39.01, -104.51, 39.49), idioma="en"),
    dict(id="u10", archivo="CA_San Francisco_302118_1956_250000_geo.tif", bbox=(-123.9, 37.1, -122.1, 37.9), idioma="en"),
]
USGS_MAX_LADO = 6000  # px; si la hoja es mayor se reduce (factor mínimo 0,5)
USGS_FACTOR_MIN = 0.5


def fuente_ttf(tam: int) -> ImageFont.FreeTypeFont:
    """DejaVu Sans (incluida en matplotlib) para que las tildes se vean bien."""
    import matplotlib
    return ImageFont.truetype(str(Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf"), tam)


def _get(url: str, destino: Path | None = None, pausa: float = 0.0) -> bytes:
    """Descarga con curl (más robusto aquí que requests, que a veces se queda colgado en S3);
    si no hay curl, usa requests. Reintenta hasta 5 veces."""
    datos = None
    for intento in range(5):
        try:
            if shutil.which("curl"):
                datos = subprocess.run(
                    ["curl", "-sSfL", "--connect-timeout", "20", "--max-time", "600",
                     "--speed-limit", "20000", "--speed-time", "15", "-A", UA, url],
                    check=True, capture_output=True).stdout
            else:
                r = requests.get(url, headers={"User-Agent": UA}, timeout=(20, 60))
                r.raise_for_status()
                datos = r.content
            break
        except (subprocess.CalledProcessError, requests.RequestException) as e:
            print(f"  reintento {intento + 1} ({e.__class__.__name__})")
            time.sleep(3)
    if datos is None:
        sys.exit(f"no pude descargar {url}")
    if destino is not None:
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_suffix(destino.suffix + ".part")
        tmp.write_bytes(datos)
        tmp.replace(destino)
    if pausa:
        time.sleep(pausa)
    return datos


def _consulta_tnm(bbox) -> list[dict]:
    q = urllib.parse.urlencode({
        "datasets": "Historical Topographic Maps",
        "bbox": ",".join(str(v) for v in bbox),
        "prodFormats": "GeoTIFF",
        "max": 1000,
    })
    cache = CACHE / "tnm" / (urllib.parse.quote(q, safe="") [:200] + ".json")
    if cache.exists():
        return json.loads(cache.read_text())["items"]
    datos = _get(f"{TNM_API}?{q}", cache, pausa=0.5)
    return json.loads(datos)["items"]


def _leer_rgb(src) -> np.ndarray:
    if src.count >= 3:
        return np.dstack([src.read(i) for i in (1, 2, 3)])
    banda = src.read(1)
    try:
        cmap = src.colormap(1)
        lut = np.zeros((256, 3), np.uint8)
        for k, v in cmap.items():
            lut[k] = v[:3]
        return lut[banda]
    except ValueError:
        return np.dstack([banda] * 3)


def usgs() -> list[dict]:
    ORIG.mkdir(parents=True, exist_ok=True)
    IMGS.mkdir(parents=True, exist_ok=True)
    items = []
    for hoja in USGS_HOJAS:
        cands = [it for it in _consulta_tnm(hoja["bbox"])
                 if urllib.parse.unquote(it["urls"].get("GeoTIFF", "")).endswith("/" + hoja["archivo"])]
        if not cands:
            sys.exit(f"[usgs] no encontré {hoja['archivo']} en la API de TNM")
        it = cands[0]
        url = it["urls"]["GeoTIFF"]
        orig = ORIG / hoja["archivo"].replace(" ", "_")
        if not orig.exists():
            print(f"[usgs] descargando {hoja['archivo']} ({it['sizeInBytes'] / 1e6:.0f} MB)")
            _get(url, orig, pausa=0.5)
        salida = IMGS / f"{hoja['id']}.jpg"
        with rasterio.open(orig) as src:
            W, H = src.width, src.height
            t = src.transform
            wkt = src.crs.to_wkt()
            epsg = src.crs.to_epsg()
            f = min(1.0, USGS_MAX_LADO / max(W, H))
            f = max(f, USGS_FACTOR_MIN)
            W2, H2 = round(W * f), round(H * f)
            if not salida.exists():
                rgb = _leer_rgb(src)
                im = Image.fromarray(rgb, "RGB")
                if (W2, H2) != (W, H):
                    im = im.resize((W2, H2), Image.LANCZOS)
                im.save(salida, "JPEG", quality=92)  # sin metadatos geográficos
        sx, sy = W / W2, H / H2
        gt = [t.c, t.a * sx, t.b * sy, t.f, t.d * sx, t.e * sy]
        escala = it["title"].split("1:")[1].split("-")[0]
        es_pr = hoja["archivo"].startswith("PR_")
        datum_etq = ("datum «Puerto Rico» (Old Puerto Rico Datum, EPSG:4139)" if es_pr
                     else "NAD27 (EPSG:4267)")
        notas = (
            f"Hoja USGS 1:{escala} completa con margen (collar). Imagen reducida x{W2 / W:.4f} "
            f"desde {W}x{H} px a {W2}x{H2} px; la verdad ya está ajustada a esa escala. "
            f"La georreferencia del GeoTIFF (y las etiquetas lat/lon del margen) están en {datum_etq}; "
            "respecto a WGS84 eso desplaza decenas a cientos de metros (en Puerto Rico, del orden de 200–400 m). "
            f"Esquinas del cuadrángulo (en ese datum): lon {it['boundingBox']['minX']}..{it['boundingBox']['maxX']}, "
            f"lat {it['boundingBox']['minY']}..{it['boundingBox']['maxY']}. "
            "CRS sin código EPSG (proyección propia de la hoja), por eso va en WKT."
        )
        if int(escala) >= 125000 and int(hoja["archivo"].split("_")[-3]) < 1930:
            notas += (" Hoja anterior a NAD27: el dibujo original usaba el datum estándar de EE. UU.; "
                      "USGS la georreferenció en NAD27, así que puede haber residuos de decenas de metros.")
        items.append(dict(
            id=hoja["id"],
            archivo=f"imagenes/{salida.name}",
            tipo="usgs",
            variante=f"topo-historico-1:{escala}",
            idioma=hoja["idioma"],
            tiene_cuadricula=True,
            fuente=f"USGS Historical Topographic Map Collection — {it['title']}",
            licencia="Dominio público (U.S. Government work)",
            url=url,
            atribucion="U.S. Geological Survey, Historical Topographic Map Collection",
            verdad=dict(crs=f"EPSG:{epsg}" if epsg else wkt, geotransform=gt),
            original=f"originales/{orig.name}",
            bbox_hoja=it["boundingBox"],
            notas=notas,
        ))
        print(f"[usgs] {hoja['id']} listo: {it['title']} -> {W2}x{H2}")
    return items


# --------------------------------------------------------------------------------------
# OSM: pantallazos armados con teselas estándar, verdad exacta en EPSG:3857.
# --------------------------------------------------------------------------------------
R_MERC = 20037508.342789244
OSM_VISTAS = [
    # id, nombre, centro (lat, lon), zoom, tamaño de ventana (px), ui (bool), variante
    dict(id="o01", nombre="Bogotá, centro", centro=(4.6040, -74.0700), z=15, tam=(1000, 700), ui=False, variante="ciudad"),
    dict(id="o02", nombre="Medellín, centro", centro=(6.2480, -75.5700), z=14, tam=(1000, 700), ui=True, variante="ciudad-pantallazo"),
    dict(id="o03", nombre="Eje Cafetero", centro=(4.9000, -75.6000), z=10, tam=(900, 900), ui=False, variante="regional"),
    dict(id="o04", nombre="Costa Caribe (Cartagena–Barranquilla)", centro=(10.6500, -75.1500), z=9, tam=(1000, 700), ui=True, variante="regional-pantallazo"),
    dict(id="o05", nombre="Boyacá (Tunja y alrededores)", centro=(5.5500, -73.3500), z=11, tam=(1000, 700), ui=False, variante="regional"),
    # Control: mapas de ciudad agregados después de afinar el nomenclátor fino con o01 y o02.
    # Se miden una sola vez y no se usan para ajustar parámetros.
    dict(id="o06", nombre="Cali, centro", centro=(3.4500, -76.5320), z=15, tam=(1000, 700), ui=False, variante="ciudad-control"),
    dict(id="o07", nombre="Bucaramanga", centro=(7.1190, -73.1220), z=14, tam=(1000, 700), ui=True, variante="ciudad-control"),
    dict(id="o08", nombre="Barranquilla, centro", centro=(10.9900, -74.7950), z=14, tam=(1000, 700), ui=False, variante="ciudad-control"),
    dict(id="o09", nombre="Pereira, centro", centro=(4.8130, -75.6950), z=15, tam=(1000, 700), ui=False, variante="ciudad-control"),
]
OSM_MAX_TESELAS = 100


def _lonlat_a_merc(lon, lat):
    x = math.radians(lon) * 6378137.0
    y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137.0
    return x, y


def _tesela(z, x, y, contador) -> Image.Image:
    ruta = CACHE / "osm" / str(z) / str(x) / f"{y}.png"
    if not ruta.exists():
        if contador[0] >= OSM_MAX_TESELAS:
            sys.exit("[osm] se alcanzó el tope de teselas descargadas")
        _get(f"https://tile.openstreetmap.org/{z}/{x}/{y}.png", ruta, pausa=1.5)
        contador[0] += 1
    return Image.open(ruta).convert("RGB")


def _marco_ui(mapa: Image.Image, titulo: str) -> tuple[Image.Image, int, int]:
    """Simula un pantallazo: barra superior, panel lateral y barra de estado."""
    arriba, izq, abajo = 64, 220, 26
    W, H = mapa.size
    lienzo = Image.new("RGB", (W + izq, H + arriba + abajo), (243, 243, 243))
    d = ImageDraw.Draw(lienzo)
    d.rectangle([0, 0, lienzo.width, arriba - 1], fill=(60, 64, 72))
    d.rounded_rectangle([izq + 20, 14, izq + 560, 48], radius=8, fill=(255, 255, 255))
    fuente = fuente_ttf(16)
    d.text((izq + 32, 22), f"Buscar: {titulo}", fill=(90, 90, 90), font=fuente)
    d.text((14, 22), "Visor de mapas", fill=(255, 255, 255), font=fuente)
    for i, txt in enumerate(["Capas", "Mapa base", "Medir", "Imprimir", "Compartir"]):
        d.text((18, arriba + 24 + i * 34), txt, fill=(40, 40, 40), font=fuente)
    d.line([izq - 1, arriba, izq - 1, lienzo.height], fill=(200, 200, 200))
    d.rectangle([0, lienzo.height - abajo, lienzo.width, lienzo.height], fill=(225, 225, 225))
    d.text((izq + 8, lienzo.height - abajo + 5), "Listo", fill=(60, 60, 60), font=fuente_ttf(13))
    lienzo.paste(mapa, (izq, arriba))
    return lienzo, izq, arriba


def osm() -> list[dict]:
    IMGS.mkdir(parents=True, exist_ok=True)
    contador = [0]
    items = []
    for v in OSM_VISTAS:
        z = v["z"]
        n = 2 ** z
        res = 2 * R_MERC / (256 * n)  # m/píxel en EPSG:3857
        cx, cy = _lonlat_a_merc(v["centro"][1], v["centro"][0])
        # píxel global (desde la esquina superior izquierda del mundo)
        gpx = (cx + R_MERC) / res
        gpy = (R_MERC - cy) / res
        w, h = v["tam"]
        x0 = int(round(gpx - w / 2))
        y0 = int(round(gpy - h / 2))
        tx0, ty0 = x0 // 256, y0 // 256
        tx1, ty1 = (x0 + w - 1) // 256, (y0 + h - 1) // 256
        mosaico = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256))
        for tx in range(tx0, tx1 + 1):
            for ty in range(ty0, ty1 + 1):
                mosaico.paste(_tesela(z, tx, ty, contador), ((tx - tx0) * 256, (ty - ty0) * 256))
        ox, oy = x0 - tx0 * 256, y0 - ty0 * 256
        mapa = mosaico.crop((ox, oy, ox + w, oy + h))
        d = ImageDraw.Draw(mapa)
        atr = "© OpenStreetMap contributors"
        fuente = fuente_ttf(12)
        tw = d.textlength(atr, font=fuente)
        d.rectangle([w - tw - 10, h - 18, w, h], fill=(255, 255, 255))
        d.text((w - tw - 5, h - 16), atr, fill=(50, 50, 50), font=fuente)
        dx = dy = 0
        if v["ui"]:
            mapa, dx, dy = _marco_ui(mapa, v["nombre"])
        salida = IMGS / f"{v['id']}.png"
        mapa.save(salida, "PNG")
        gt0 = -R_MERC + (x0 - dx) * res
        gt3 = R_MERC - (y0 - dy) * res
        items.append(dict(
            id=v["id"],
            archivo=f"imagenes/{salida.name}",
            tipo="osm",
            variante=v["variante"],
            idioma="es",
            tiene_cuadricula=False,
            fuente=f"Teselas estándar de OpenStreetMap (tile.openstreetmap.org), zoom {z}: {v['nombre']}",
            licencia="ODbL 1.0 (datos) / CC BY-SA 2.0 (teselas renderizadas)",
            url="https://www.openstreetmap.org/copyright",
            atribucion="© OpenStreetMap contributors",
            verdad=dict(crs="EPSG:3857", geotransform=[gt0, res, 0.0, gt3, 0.0, -res]),
            zoom=z,
            teselas=dict(x=[tx0, tx1], y=[ty0, ty1]),
            notas=(f"Pantallazo armado con {(tx1 - tx0 + 1) * (ty1 - ty0 + 1)} teselas, recortado a una "
                   "ventana no alineada a teselas. Verdad exacta (Web Mercator, WGS84)."
                   + (f" Incluye márgenes de interfaz simulados: el mapa empieza en el píxel ({dx}, {dy})." if v["ui"] else "")),
        ))
        print(f"[osm] {v['id']} listo ({contador[0]} teselas descargadas en esta corrida)")
    return items


# --------------------------------------------------------------------------------------
def guardar_fragmento(nombre: str, items: list[dict]) -> None:
    FRAG.mkdir(parents=True, exist_ok=True)
    (FRAG / f"{nombre}.json").write_text(json.dumps(items, ensure_ascii=False, indent=2))
    unir_manifiesto()


def unir_manifiesto() -> None:
    todos = []
    for nombre in ("usgs", "sinteticos", "osm", "planos"):  # planos: herramientas/verdad_planos.py
        f = FRAG / f"{nombre}.json"
        if f.exists():
            todos.extend(json.loads(f.read_text()))
    (PRUEBA / "manifiesto.json").write_text(json.dumps(todos, ensure_ascii=False, indent=2))
    print(f"manifiesto.json: {len(todos)} mapas")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--solo", choices=["usgs", "osm"])
    a = ap.parse_args()
    if a.solo in (None, "usgs"):
        guardar_fragmento("usgs", usgs())
    if a.solo in (None, "osm"):
        guardar_fragmento("osm", osm())


if __name__ == "__main__":
    main()
