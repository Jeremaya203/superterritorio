#!/usr/bin/env python3
"""Genera mapas sintéticos de Colombia con verdad de terreno exacta (reproducible, semilla fija).

Uso:
    .venv/bin/python herramientas/generar_sinteticos.py

Datos base (se descargan una vez a datos/prueba/base/):
    Natural Earth 1:10m (dominio público): costa, ríos, límites departamentales y nacionales.
    GeoNames cities15000 (CC BY 4.0): topónimos en español con tildes.

Variantes:
    a) cuadrícula geográfica con etiquetas en el margen (4°35'N, 4° 35' N, -74.05, 74°05'O)
    b) cuadrícula plana EPSG:9377 (MAGNA-SIRGAS / Origen Nacional), etiquetas «1.000.000 E»
    c) cuadrícula UTM 18N (EPSG:32618), etiquetas «500000 mE»
    d) sin cuadrícula, solo topónimos
Degradaciones: rotación 0–3°, ruido, JPEG, desenfoque, pantallazo con márgenes de interfaz.
Un mapa se exporta además como PDF de una página (verdad para rasterizar a 200 dpi).

La verdad (`geotransform`, orden GDAL) se compone exactamente con cada transformación
geométrica aplicada (rotación, recorte, escala), así que gt2/gt4 != 0 en los rotados.
"""
from __future__ import annotations

import io
import json
import math
import sys
import zipfile
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Ellipse  # noqa: E402
import numpy as np  # noqa: E402
import requests  # noqa: E402
import shapefile  # noqa: E402  (pyshp)
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402
from pyproj import Transformer  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from descargar_prueba import fuente_ttf, guardar_fragmento  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
PRUEBA = RAIZ / "datos" / "prueba"
BASE = PRUEBA / "base"
IMGS = PRUEBA / "imagenes"
UA = "superterritorio-prueba/0.1"
SEMILLA = 20261203
DPI = 200
W, H = 2400, 1800  # 12 x 9 pulgadas a 200 dpi
MARCO = (230, 190, W - 230, H - 250)  # rectángulo del mapa en píxeles: izq, arriba, der, abajo

FUENTES_BASE = {
    "ne_10m_coastline.zip": "https://naciscdn.org/naturalearth/10m/physical/ne_10m_coastline.zip",
    "ne_10m_rivers_lake_centerlines.zip": "https://naciscdn.org/naturalearth/10m/physical/ne_10m_rivers_lake_centerlines.zip",
    "ne_10m_admin_1_states_provinces_lines.zip": "https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_1_states_provinces_lines.zip",
    "ne_10m_admin_0_boundary_lines_land.zip": "https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_0_boundary_lines_land.zip",
    "cities15000.zip": "https://download.geonames.org/export/dump/cities15000.zip",
}

RIOS_ROTULADOS = {"Magdalena", "Cauca", "Atrato", "Sinú"}

# --------------------------------------------------------------------------------------
# Definición de los mapas
# --------------------------------------------------------------------------------------
MAPAS = [
    dict(id="s01", variante="a-geografica-dms", estilo="dms", crs="EPSG:4326", centro=(-74.10, 4.80), alto_km=110,
         paso=15 / 60, titulo="Sabana de Bogotá y alrededores", deg=dict()),
    dict(id="s02", variante="a-geografica-dms-espaciada", estilo="dms_esp", crs="EPSG:4326", centro=(-75.55, 6.25), alto_km=120,
         paso=15 / 60, titulo="Valle de Aburrá y Oriente antioqueño", deg=dict(rot=1.5, jpeg=85)),
    dict(id="s03", variante="a-geografica-decimal", estilo="dec", crs="EPSG:4326", centro=(-76.40, 3.80), alto_km=130,
         paso=0.25, titulo="Valle del Cauca, sector central", deg=dict(ruido=9, desenfoque=1.0)),
    dict(id="s04", variante="a-geografica-dms-oeste", estilo="dms_o", crs="EPSG:4326", centro=(-75.20, 10.55), alto_km=150,
         paso=20 / 60, titulo="Litoral Caribe: Cartagena y Barranquilla", deg=dict(rot=-2.7, jpeg=70)),
    dict(id="s05", variante="b-plana-9377", estilo="origen_nacional", crs="EPSG:9377", centro=(-75.60, 4.90), alto_km=150,
         paso=25000, titulo="Eje Cafetero", deg=dict(), pdf="s12"),
    dict(id="s06", variante="b-plana-9377", estilo="origen_nacional", crs="EPSG:9377", centro=(-73.25, 6.90), alto_km=170,
         paso=50000, titulo="Santander", deg=dict(rot=0.8, ruido=7, jpeg=80)),
    dict(id="s07", variante="c-utm18n", estilo="utm", crs="EPSG:32618", centro=(-75.10, 4.40), alto_km=110,
         paso=20000, titulo="Tolima: Ibagué y la cordillera Central", deg=dict()),
    dict(id="s08", variante="c-utm18n", estilo="utm", crs="EPSG:32618", centro=(-77.35, 1.20), alto_km=110,
         paso=20000, titulo="Nariño: Pasto y alrededores", deg=dict(rot=2.0, desenfoque=1.3, jpeg=88)),
    dict(id="s09", variante="d-sin-cuadricula", estilo=None, crs="EPSG:4326", centro=(-73.50, 5.50), alto_km=160,
         paso=None, titulo="Boyacá y Cundinamarca", deg=dict(jpeg=90)),
    dict(id="s10", variante="d-sin-cuadricula-pantallazo", estilo=None, crs="EPSG:3857", centro=(-75.40, 3.30), alto_km=230,
         paso=None, titulo="Alto Magdalena: Tolima y Huila", deg=dict(pantallazo=0.75)),
    dict(id="s11", variante="d-sin-cuadricula", estilo=None, crs="EPSG:9377", centro=(-75.45, 8.90), alto_km=170,
         paso=None, titulo="Córdoba y Sucre", deg=dict(rot=1.0, ruido=6)),
]


# --------------------------------------------------------------------------------------
# Datos base
# --------------------------------------------------------------------------------------
def asegurar_base() -> None:
    BASE.mkdir(parents=True, exist_ok=True)
    for nombre, url in FUENTES_BASE.items():
        ruta = BASE / nombre
        if not ruta.exists():
            print(f"descargando {url}")
            r = requests.get(url, headers={"User-Agent": UA}, timeout=300)
            r.raise_for_status()
            ruta.write_bytes(r.content)


def lineas(nombre: str, bbox, filtro=None):
    """Devuelve [(nombre, array Nx2 lon/lat)] de un shapefile zip de Natural Earth."""
    out = []
    r = shapefile.Reader(str(BASE / nombre))
    for sr in r.iterShapeRecords():
        if not getattr(sr.shape, "points", None):
            continue
        b = sr.shape.bbox
        if b[0] > bbox[2] or b[2] < bbox[0] or b[1] > bbox[3] or b[3] < bbox[1]:
            continue
        if filtro and not filtro(sr.record):
            continue
        pts = np.array(sr.shape.points)
        partes = list(sr.shape.parts) + [len(pts)]
        nom = sr.record["name"] if "name" in sr.record.as_dict() else ""
        for i in range(len(partes) - 1):
            out.append((nom, pts[partes[i]:partes[i + 1]]))
    return out


def ciudades():
    z = zipfile.ZipFile(BASE / "cities15000.zip")
    filas = []
    for l in z.read("cities15000.txt").decode("utf-8").splitlines():
        c = l.split("\t")
        if c[8] == "CO" and c[7] != "PPLX":  # sin sectores/localidades urbanas (p. ej. Kennedy)
            filas.append(dict(nombre=c[1], lat=float(c[4]), lon=float(c[5]), pob=int(c[14] or 0), geonameid=c[0]))
    filas.sort(key=lambda f: -f["pob"])
    return filas


# --------------------------------------------------------------------------------------
# Formato de etiquetas
# --------------------------------------------------------------------------------------
def _gm(v):
    v = abs(v)
    g = int(math.floor(v + 1e-9))
    m = int(round((v - g) * 60))
    if m == 60:
        g, m = g + 1, 0
    return g, m


def etiqueta(v, eje, estilo):
    if estilo == "dms":
        g, m = _gm(v)
        h = ("N" if v >= 0 else "S") if eje == "y" else ("E" if v >= 0 else "W")
        return f"{g}°{m:02d}'{h}"
    if estilo == "dms_esp":
        g, m = _gm(v)
        h = ("N" if v >= 0 else "S") if eje == "y" else ("E" if v >= 0 else "W")
        return f"{g}° {m:02d}' {h}"
    if estilo == "dms_o":
        g, m = _gm(v)
        h = ("N" if v >= 0 else "S") if eje == "y" else ("E" if v >= 0 else "O")
        return f"{g}°{m:02d}'{h}"
    if estilo == "dec":
        return f"{v:.2f}"
    if estilo == "origen_nacional":
        return f"{int(round(v)):,}".replace(",", ".") + (" E" if eje == "x" else " N")
    if estilo == "utm":
        return f"{int(round(v))} " + ("mE" if eje == "x" else "mN")
    raise ValueError(estilo)


# --------------------------------------------------------------------------------------
# Geometría
# --------------------------------------------------------------------------------------
def gt_base(m):
    """Calcula extensión y geotransform (sin degradaciones) del rectángulo MARCO."""
    L, T, R, B = MARCO
    lon0, lat0 = m["centro"]
    if m["crs"] == "EPSG:4326":
        sy = m["alto_km"] / 111.32 / (B - T)
        sx = sy / math.cos(math.radians(lat0))
        cx, cy = lon0, lat0
    else:
        tr = Transformer.from_crs("EPSG:4326", m["crs"], always_xy=True)
        cx, cy = tr.transform(lon0, lat0)
        sy = m["alto_km"] * 1000 / (B - T)
        sx = sy
    xmin = cx - sx * (R - L) / 2
    xmax = cx + sx * (R - L) / 2
    ymin = cy - sy * (B - T) / 2
    ymax = cy + sy * (B - T) / 2
    gt = [xmin - L * sx, sx, 0.0, ymax + T * sy, 0.0, -sy]
    return (xmin, xmax, ymin, ymax), gt


def gt_a_matriz(gt):
    return np.array([[gt[1], gt[2], gt[0]], [gt[4], gt[5], gt[3]], [0, 0, 1.0]])


def matriz_a_gt(A):
    return [float(A[0, 2]), float(A[0, 0]), float(A[0, 1]), float(A[1, 2]), float(A[1, 0]), float(A[1, 1])]


# --------------------------------------------------------------------------------------
# Dibujo
# --------------------------------------------------------------------------------------
def dibujar(m, extension, cities):
    xmin, xmax, ymin, ymax = extension
    L, T, R, B = MARCO
    a_crs = Transformer.from_crs("EPSG:4326", m["crs"], always_xy=True)
    a_geo = Transformer.from_crs(m["crs"], "EPSG:4326", always_xy=True)
    # bbox geográfico (con holgura) para filtrar datos
    xs = np.linspace(xmin, xmax, 20)
    ys = np.linspace(ymin, ymax, 20)
    gx, gy = np.meshgrid(xs, ys)
    lo, la = a_geo.transform(gx.ravel(), gy.ravel())
    bb = (min(lo) - 0.3, min(la) - 0.3, max(lo) + 0.3, max(la) + 0.3)

    fig = plt.figure(figsize=(W / DPI, H / DPI), dpi=DPI)
    fig.patch.set_facecolor("white")
    ax = fig.add_axes([L / W, 1 - B / H, (R - L) / W, (B - T) / H])
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_aspect("auto")
    ax.set_facecolor("#F7F4EC")
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_linewidth(1.6)
        s.set_color("black")

    def proy(arr):
        x, y = a_crs.transform(arr[:, 0], arr[:, 1])
        return np.asarray(x), np.asarray(y)

    for _, arr in lineas("ne_10m_admin_1_states_provinces_lines.zip", bb):
        x, y = proy(arr)
        ax.plot(x, y, color="#8A8A8A", lw=0.9, ls=(0, (6, 3)), zorder=2)
    for _, arr in lineas("ne_10m_admin_0_boundary_lines_land.zip", bb):
        x, y = proy(arr)
        ax.plot(x, y, color="#444444", lw=1.6, ls="-.", zorder=2)
    for _, arr in lineas("ne_10m_coastline.zip", bb):
        x, y = proy(arr)
        ax.plot(x, y, color="#2F6FA3", lw=1.3, zorder=3)
    rios = {}
    for nom, arr in lineas("ne_10m_rivers_lake_centerlines.zip", bb):
        x, y = proy(arr)
        ax.plot(x, y, color="#4A90C8", lw=1.2, zorder=3)
        dentro = (x > xmin) & (x < xmax) & (y > ymin) & (y < ymax)
        if nom in RIOS_ROTULADOS and dentro.sum() > 3:
            prev = rios.get(nom)
            if prev is None or dentro.sum() > prev[0]:
                rios[nom] = (int(dentro.sum()), x[dentro], y[dentro])
    for nom, (_, x, y) in rios.items():
        i = len(x) // 2
        i2 = min(i + 2, len(x) - 1)
        ang = math.degrees(math.atan2((y[i2] - y[i]) / (ymax - ymin) * (B - T), (x[i2] - x[i]) / (xmax - xmin) * (R - L)))
        if ang > 90:
            ang -= 180
        if ang < -90:
            ang += 180
        ax.text(x[i], y[i], f"Río {nom}", color="#1F5F95", fontsize=9, style="italic", rotation=ang,
                rotation_mode="anchor", ha="center", va="bottom", zorder=4, clip_on=True)

    # Cuadrícula
    if m["paso"]:
        p = m["paso"]
        vx = np.arange(math.ceil(xmin / p) * p, xmax, p)
        vy = np.arange(math.ceil(ymin / p) * p, ymax, p)
        for v in vx:
            ax.axvline(v, color="#6B6B6B", lw=0.6, zorder=1.5)
            t = etiqueta(v, "x", m["estilo"])
            ax.text(v, ymin - (ymax - ymin) * 0.012, t, ha="center", va="top", fontsize=10, clip_on=False)
            ax.text(v, ymax + (ymax - ymin) * 0.012, t, ha="center", va="bottom", fontsize=10, clip_on=False)
        for v in vy:
            ax.axhline(v, color="#6B6B6B", lw=0.6, zorder=1.5)
            t = etiqueta(v, "y", m["estilo"])
            rot = 90 if m["estilo"] in ("origen_nacional", "utm") else 0
            ax.text(xmin - (xmax - xmin) * 0.008, v, t, ha="right", va="center", fontsize=10, clip_on=False, rotation=rot)
            ax.text(xmax + (xmax - xmin) * 0.008, v, t, ha="left", va="center", fontsize=10, clip_on=False, rotation=rot)

    # Ciudades
    puestos = []
    dibujadas = []
    for c in cities:
        x, y = a_crs.transform(c["lon"], c["lat"])
        if not (xmin < x < xmax and ymin < y < ymax):
            continue
        px = L + (x - xmin) / (xmax - xmin) * (R - L)
        py = T + (ymax - y) / (ymax - ymin) * (B - T)
        if any((px - a) ** 2 + (py - b) ** 2 < 70 ** 2 for a, b in puestos):
            continue
        ancho = 14 * len(c["nombre"]) + 30  # ancho aproximado del rótulo en píxeles
        if px < L + 40 or px > R - ancho or py < T + 25 or py > B - 25:
            continue
        if px > R - 430 and py > B - 210:  # zona de la leyenda
            continue
        puestos.append((px, py))
        # elipse en datos con radio fijo en píxeles (los marcadores de Agg se ajustan a la rejilla
        # de píxeles y meterían hasta 1 px de error en la posición dibujada)
        rx, ry = 8.5 * (xmax - xmin) / (R - L), 8.5 * (ymax - ymin) / (B - T)
        ax.add_patch(Ellipse((x, y), 2 * rx, 2 * ry, fc="#C00000", ec="black", lw=0.6, zorder=5))
        grande = c["pob"] > 300000
        ax.text(x, y, "  " + c["nombre"], fontsize=12 if grande else 10, fontweight="bold" if grande else "normal",
                ha="left", va="center", zorder=6, color="#1A1A1A")
        dibujadas.append(dict(nombre=c["nombre"], lon=c["lon"], lat=c["lat"], geonameid=c["geonameid"]))
        if len(dibujadas) >= 22:
            break

    # Título, leyenda, fuentes
    fig.text(0.5, 1 - 60 / H, m["titulo"].upper(), ha="center", va="center", fontsize=20, fontweight="bold")
    sub = {
        "EPSG:4326": "Coordenadas geográficas",
        "EPSG:9377": "Sistema de referencia: MAGNA-SIRGAS / Origen Nacional",
        "EPSG:32618": "Proyección UTM zona 18N, datum WGS84",
        "EPSG:3857": "",
    }[m["crs"]]
    if m["paso"] is None:
        sub = ""
    if sub:
        fig.text(0.5, 1 - 110 / H, sub, ha="center", va="center", fontsize=12)
    ley_x, ley_y = (R - 12) / W, 1 - (B - 12) / H
    lin = ["Convenciones", "● Cabecera municipal", "— Río", "- - Límite departamental"]
    if m["variante"].startswith("b"):
        lin += ["MAGNA-SIRGAS / Origen Nacional", f"Cuadrícula cada {m['paso'] // 1000:.0f} km"]
    if m["variante"].startswith("c"):
        lin += ["WGS 84 / UTM zona 18N", f"Cuadrícula cada {m['paso'] // 1000:.0f} km"]
    fig.text(ley_x, ley_y, "\n".join(lin), ha="right", va="bottom", fontsize=9,
             bbox=dict(boxstyle="square,pad=0.5", fc="white", ec="black", lw=0.8), zorder=10)
    fig.text(L / W, 30 / H, "Fuentes: Natural Earth (dominio público); topónimos GeoNames (CC BY 4.0). "
             "Mapa sintético de prueba — superterritorio.", ha="left", va="bottom", fontsize=8, color="#444444")
    # flecha norte
    fig.text(L / W + 0.01, 1 - (T + 30) / H, "N\n↑", ha="center", va="top", fontsize=14, fontweight="bold", zorder=10,
             bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#666666", lw=0.6))
    return fig, dibujadas


# --------------------------------------------------------------------------------------
# Degradaciones (cada una devuelve la matriz M que lleva píxel de salida -> píxel de entrada)
# --------------------------------------------------------------------------------------
def rotar(im: Image.Image, grados: float):
    th = math.radians(grados)
    c, s = math.cos(th), math.sin(th)
    w, h = im.size
    W2 = int(math.ceil(abs(w * c) + abs(h * s)))
    H2 = int(math.ceil(abs(w * s) + abs(h * c)))
    # entrada = centro_in + Rot(-θ) (salida - centro_out), con y hacia abajo
    M = (np.array([[1, 0, w / 2], [0, 1, h / 2], [0, 0, 1]])
         @ np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
         @ np.array([[1, 0, -W2 / 2], [0, 1, -H2 / 2], [0, 0, 1]]))
    out = im.transform((W2, H2), Image.AFFINE, data=tuple(M[:2].ravel()), resample=Image.BICUBIC,
                       fillcolor=(255, 255, 255))
    return out, M


def pantallazo(im: Image.Image, escala: float, rng):
    w, h = im.size
    w2, h2 = round(w * escala), round(h * escala)
    peq = im.resize((w2, h2), Image.LANCZOS)
    arriba, izq, abajo, der = 96, 300, 40, 70
    lienzo = Image.new("RGB", (w2 + izq + der, h2 + arriba + abajo), (236, 238, 241))
    d = ImageDraw.Draw(lienzo)
    f = fuente_ttf(18)
    d.rectangle([0, 0, lienzo.width, 40], fill=(32, 33, 36))
    d.text((16, 10), "documento_final_v3.pdf — Visor", fill=(230, 230, 230), font=f)
    d.rectangle([0, 40, lienzo.width, arriba - 1], fill=(250, 250, 250))
    for i, t in enumerate(["Archivo", "Editar", "Ver", "Herramientas", "Ayuda"]):
        d.text((16 + i * 130, 58), t, fill=(40, 40, 40), font=f)
    d.text((lienzo.width - 180, 58), f"{int(escala * 100)} %  ▾", fill=(40, 40, 40), font=f)
    for i in range(6):
        y0 = arriba + 20 + i * 150
        d.rectangle([40, y0, 240, y0 + 120], fill=(255, 255, 255), outline=(180, 180, 180))
        d.text((44, y0 + 124), f"Página {i + 1}", fill=(90, 90, 90), font=fuente_ttf(13))
    d.rectangle([lienzo.width - 20, arriba, lienzo.width, lienzo.height - abajo], fill=(210, 210, 210))
    d.rectangle([0, lienzo.height - abajo, lienzo.width, lienzo.height], fill=(225, 225, 225))
    d.text((izq, lienzo.height - abajo + 10), "Página 3 de 6", fill=(60, 60, 60), font=fuente_ttf(14))
    lienzo.paste(peq, (izq, arriba))
    sx, sy = w / w2, h / h2
    M = np.array([[sx, 0, -izq * sx], [0, sy, -arriba * sy], [0, 0, 1]])
    return lienzo, M


def ruido(im, sigma, rng):
    a = np.asarray(im).astype(np.float32)
    a += rng.normal(0, sigma, a.shape)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


# --------------------------------------------------------------------------------------
def main() -> None:
    asegurar_base()
    IMGS.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEMILLA)
    cities = ciudades()
    items = []
    for m in MAPAS:
        extension, gt = gt_base(m)
        fig, dibujadas = dibujar(m, extension, cities)
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=DPI)
        if m.get("pdf"):
            pdf = IMGS / f"{m['pdf']}.pdf"
            fig.savefig(pdf, format="pdf", dpi=DPI)
        plt.close(fig)
        im = Image.open(buf).convert("RGB")
        assert im.size == (W, H), im.size
        A = gt_a_matriz(gt)
        d = m["deg"]
        pasos = []
        if "pantallazo" in d:
            im, M = pantallazo(im, d["pantallazo"], rng)
            A = A @ M
            pasos.append(f"pantallazo con márgenes de interfaz y escala {d['pantallazo']}")
        if "rot" in d:
            im, M = rotar(im, d["rot"])
            A = A @ M
            pasos.append(f"rotación {d['rot']}°")
        if "desenfoque" in d:
            im = im.filter(ImageFilter.GaussianBlur(d["desenfoque"]))
            pasos.append(f"desenfoque gaussiano r={d['desenfoque']}")
        if "ruido" in d:
            im = ruido(im, d["ruido"], rng)
            pasos.append(f"ruido gaussiano σ={d['ruido']}")
        if "jpeg" in d:
            salida = IMGS / f"{m['id']}.jpg"
            im.save(salida, "JPEG", quality=d["jpeg"])
            pasos.append(f"JPEG calidad {d['jpeg']}")
        else:
            salida = IMGS / f"{m['id']}.png"
            im.save(salida, "PNG")
        verdad = dict(crs=m["crs"], geotransform=matriz_a_gt(A))
        ejes = " Ejes: X = longitud, Y = latitud (grados)." if m["crs"] == "EPSG:4326" else ""
        base = dict(
            tipo="sintetico",
            idioma="es",
            tiene_cuadricula=m["paso"] is not None,
            fuente="Sintético (herramientas/generar_sinteticos.py) con Natural Earth 1:10m y GeoNames cities15000",
            licencia="Natural Earth: dominio público; GeoNames: CC BY 4.0",
            url="https://www.naturalearthdata.com/ ; https://www.geonames.org/",
            atribucion="Topónimos: GeoNames (CC BY 4.0). Cartografía base: Natural Earth.",
            estilo_etiquetas=m["estilo"],
            ciudades_dibujadas=dibujadas,
        )
        notas = ("Verdad exacta (WGS84/MAGNA-SIRGAS, sin desplazamiento de datum relevante)." + ejes
                 + (" Degradaciones: " + "; ".join(pasos) + "." if pasos else " Sin degradaciones."))
        items.append(dict(id=m["id"], archivo=f"imagenes/{salida.name}", variante=m["variante"], **base,
                          verdad=verdad, notas=notas))
        if m.get("pdf"):
            items.append(dict(id=m["pdf"], archivo=f"imagenes/{m['pdf']}.pdf", variante=m["variante"] + "-pdf", **base,
                              verdad=dict(crs=m["crs"], geotransform=gt, dpi=DPI),
                              notas=f"PDF vectorial de una página de {m['id']} (sin degradaciones). La verdad vale "
                                    f"para la página rasterizada a {DPI} dpi ({W}x{H} px)." + ejes))
        print(f"{m['id']}: {salida.name} {im.size}")
    guardar_fragmento("sinteticos", items)


if __name__ == "__main__":
    main()
