"""Ubicación por topónimos cuando el mapa no trae cuadrícula.

Cruza los nombres leídos por el OCR con GeoNames (CC BY 4.0) y busca, con
RANSAC, una transformación de similitud (escala, giro pequeño y traslación en
Web Mercator) con la que muchos nombres caigan cerca de donde están escritos.
Un nombre solo no basta: se exigen al menos cuatro coincidencias coherentes.

El nomenclátor se descarga una vez y queda en caché (~/.cache/superterritorio).
"""

from __future__ import annotations

import csv
import gzip
import io
import math
import os
import re
import unicodedata
import urllib.request
import zipfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from pyproj import Transformer

from .modelos import PuntoControl, Texto

URL_GEONAMES = "https://download.geonames.org/export/dump/{nombre}.zip"
MIN_COINCIDENCIAS = 4
TOLERANCIA_FINA_MIN_PX = 10.0  # piso del ajuste fino: el ruido normal de anclaje es de pocos píxeles
MAX_CANDIDATOS = 8
MAX_GIRO_GRADOS = 20
DISPERSION_MIN = 0.3  # los topónimos usados deben abarcar al menos esta fracción del ancho y del alto
_A_MERC = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
_DE_MERC = Transformer.from_crs("EPSG:3857", "EPSG:4326", always_xy=True)

# palabras que el OCR lee en cualquier mapa y que coinciden con algún lugar
_VACIAS = {"mapa", "escala", "leyenda", "norte", "fuente", "convenciones", "rio", "via", "kilometros", "metros"}


def cache_dir() -> Path:
    d = Path(os.environ.get("SUPERTERRITORIO_CACHE", Path.home() / ".cache" / "superterritorio"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def normalizar(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


@dataclass(frozen=True)
class Lugar:
    nombre: str
    lon: float
    lat: float
    clase: str
    poblacion: int


# prefijos genéricos que un mapa puede escribir o no («Cerro de Monserrate» / «Monserrate»)
_PREFIJOS = re.compile(
    r"^(localidad|barrio|sector|urbanizacion|cerro|pico|alto|loma|estacion)( de| del| el| la| los| las)? "
)


def _variantes(n: str) -> set[str]:
    sin = _PREFIJOS.sub("", n)
    return {n, sin} if len(sin) >= 4 else {n}


@lru_cache(maxsize=4)
def nomenclator(pais: str | None) -> dict[str, list[Lugar]]:
    """Índice nombre normalizado → lugares. pais=None usa cities15000 (mundo).

    Con un país, además de GeoNames se carga, si viene en el paquete, el
    nomenclátor fino de OpenStreetMap (barrios y cerros, `XX-osm.tsv.gz`).
    Los homónimos se conservan todos: el recorte se hace al ubicar, según el
    resto de nombres leídos (ver `_podar`).
    """
    nombre = pais.upper() if pais else "cities15000"
    carpeta = Path(__file__).parent / "nomenclator"  # ver nomenclator/NOTICE.md
    incluido = carpeta / f"{nombre}.zip"
    ruta = incluido if incluido.exists() else cache_dir() / f"{nombre}.zip"
    if not ruta.exists():
        req = urllib.request.Request(URL_GEONAMES.format(nombre=nombre), headers={"User-Agent": "superterritorio"})
        with urllib.request.urlopen(req, timeout=120) as r, open(ruta.with_suffix(".tmp"), "wb") as f:
            f.write(r.read())
        ruta.with_suffix(".tmp").rename(ruta)
    indice: dict[str, list[Lugar]] = {}

    def agregar(nombres, lugar):
        claves = set()
        for n in nombres:
            claves |= _variantes(normalizar(n))
        for n in claves:
            if len(n) >= 4:
                indice.setdefault(n, []).append(lugar)

    with zipfile.ZipFile(ruta) as z:
        with z.open(f"{nombre}.txt") as f:
            lector = csv.reader(io.TextIOWrapper(f, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE)
            for fila in lector:
                if len(fila) < 15 or fila[6] not in ("P", "A", "H", "L", "T", "S"):
                    continue
                agregar((fila[1], fila[2]), Lugar(fila[1], float(fila[5]), float(fila[4]), fila[6], int(fila[14] or 0)))
    fino = carpeta / f"{nombre}-osm.tsv.gz"
    if pais and fino.exists():
        with gzip.open(fino, "rt", encoding="utf-8") as f:
            next(f)
            for linea in f:
                nom, otros, lon, lat, clase = linea.rstrip("\n").split("\t")
                agregar([nom] + (otros.split("|") if otros else []), Lugar(nom, float(lon), float(lat), clase, 0))
    for lugares in indice.values():
        lugares.sort(key=lambda l: (l.clase != "P", -l.poblacion))
    return indice


def _podar(obs: list[tuple[Texto, list[Lugar]]]) -> list[tuple[Texto, list[Lugar]]]:
    """Deja a lo sumo MAX_CANDIDATOS lugares por nombre, prefiriendo los que tienen cerca
    lugares de otros nombres leídos: en un mapa de ciudad, el «San Francisco» correcto es
    el que queda junto a «Las Aguas» y «La Candelaria», no el de otro departamento."""
    celda = 0.1  # grados, unos 11 km
    vecinos: dict[tuple[int, int], set[int]] = {}
    for k, (_, ls) in enumerate(obs):
        for l in ls:
            ci, cj = int(math.floor(l.lon / celda)), int(math.floor(l.lat / celda))
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    vecinos.setdefault((ci + di, cj + dj), set()).add(k)
    podados = []
    for k, (t, ls) in enumerate(obs):
        if len(ls) > MAX_CANDIDATOS:
            def apoyo(l):
                return len(vecinos[(int(math.floor(l.lon / celda)), int(math.floor(l.lat / celda)))] - {k})
            ls = sorted(ls, key=lambda l: (-apoyo(l), l.clase != "P", -l.poblacion))[:MAX_CANDIDATOS]
        podados.append((t, ls))
    return podados


def _unir_lineas(textos: list[Texto]) -> list[tuple[Texto, list[Texto]]]:
    """Nombres partidos en dos o tres renglones («Cerro El» / «Volador»): devuelve
    (texto unido, partes) para cada pila de renglones centrados uno bajo otro."""
    def debajo(a: Texto, b: Texto) -> bool:
        (ca, fa), (cb, fb) = a.centro, b.centro
        h = max(a.alto, b.alto, 1.0)
        return (0.4 * h < fb - fa < 1.8 * h and abs(ca - cb) < 0.35 * max(a.ancho, b.ancho)
                and 0.6 < a.alto / max(b.alto, 1.0) < 1.67)

    def unir(partes: list[Texto]) -> Texto:
        xs = [p[0] for t in partes for p in t.caja]
        ys = [p[1] for t in partes for p in t.caja]
        caja = ((min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys)))
        return Texto(" ".join(t.texto for t in partes), caja, min(t.confianza for t in partes))

    import bisect

    orden = sorted(textos, key=lambda t: t.centro[1])
    filas = [t.centro[1] for t in orden]

    def bajo(a: Texto) -> list[Texto]:
        """Textos cuyo centro está entre 0,4 y 1,8 alturas por debajo de a (candidatos)."""
        h_max = 1.8 * max(a.alto, 1.0) * 1.67  # la otra caja puede ser algo más alta
        i = bisect.bisect_right(filas, a.centro[1])
        j = bisect.bisect_right(filas, a.centro[1] + h_max)
        return [b for b in orden[i:j] if b is not a and debajo(a, b)]

    pilas = []
    for a in orden:
        for b in bajo(a):
            pilas.append([a, b])
            for c in bajo(b):
                if c is not a:
                    pilas.append([a, b, c])
    pilas.sort(key=len, reverse=True)  # primero las de tres renglones
    return [(unir(p), p) for p in pilas]


def _buscar(indice, n: str):
    for v in sorted(_variantes(n), key=len, reverse=True):
        if v in _VACIAS:
            continue
        lugares = indice.get(v) or indice.get(re.sub(r"^(rio|quebrada|cano|laguna) ", "", v))
        if lugares:
            return lugares
    return None


def _similitud(px: np.ndarray, mapa: np.ndarray) -> np.ndarray:
    """Ajusta X = a c + b f + tx, Y = b c - a f + ty (similitud con eje Y invertido)."""
    c, f = px[:, 0], px[:, 1]
    n = len(c)
    A = np.zeros((2 * n, 4))
    A[0::2] = np.column_stack([c, f, np.ones(n), np.zeros(n)])
    A[1::2] = np.column_stack([-f, c, np.zeros(n), np.ones(n)])
    rhs = np.empty(2 * n)
    rhs[0::2] = mapa[:, 0]
    rhs[1::2] = mapa[:, 1]
    p, *_ = np.linalg.lstsq(A, rhs, rcond=None)
    return p  # a, b, tx, ty


def _aplicar(p: np.ndarray, px: np.ndarray) -> np.ndarray:
    a, b, tx, ty = p
    return np.column_stack([a * px[:, 0] + b * px[:, 1] + tx, b * px[:, 0] - a * px[:, 1] + ty])


def anclaje(img: np.ndarray | None, t: Texto) -> tuple[float, float]:
    """Punto al que se refiere una etiqueta de lugar.

    La convención cartográfica pone el nombre a la derecha del símbolo del
    lugar. Si a la izquierda de la etiqueta hay una mancha compacta (el punto
    o círculo de la ciudad), se usa su centro; si no, el centro de la etiqueta.
    """
    c, f = t.centro
    if img is None:
        return c, f
    xs = [p[0] for p in t.caja]
    h = max(t.alto, 6.0)
    x1 = int(min(xs)) + int(0.9 * h)  # dentro de la caja: el OCR a veces incluye el símbolo
    x0 = max(0, int(min(xs) - 1.8 * h))
    y0, y1 = max(0, int(f - h)), min(img.shape[0], int(f + h))
    if x1 - x0 < 3 or y1 - y0 < 3:
        return c, f
    gris = img[y0:y1, x0:x1].astype(np.float32).mean(axis=2)
    fondo = float(np.median(gris))
    mascara = np.abs(gris - fondo) > 60
    mejor = None  # (distancia al borde izquierdo de la etiqueta, cx, cy)
    for filas, cols in _componentes(mascara):
        if cols.min() == 0 or filas.min() == 0 or cols.max() == mascara.shape[1] - 1 or filas.max() == mascara.shape[0] - 1:
            continue  # cortada por el borde de la ventana: una letra o una línea, no un símbolo entero
        alto_c, ancho_c = np.ptp(filas) + 1, np.ptp(cols) + 1
        relleno = len(filas) / (alto_c * ancho_c)
        # un símbolo de lugar: compacto, de tamaño parecido a una letra, casi lleno (círculo, cuadrado)
        if not (0.25 * h <= max(alto_c, ancho_c) <= 1.2 * h and 0.6 < alto_c / ancho_c < 1.67 and relleno > 0.55):
            continue
        cx, cy = x0 + cols.mean() + 0.5, y0 + filas.mean() + 0.5
        d = abs(min(xs) - cx) + abs(f - cy)
        if mejor is None or d < mejor[0]:
            mejor = (d, float(cx), float(cy))
    return (mejor[1], mejor[2]) if mejor else (c, f)


def _componentes(m: np.ndarray):
    """Componentes conexas (4-vecinos) de una máscara pequeña."""
    visto = np.zeros_like(m, dtype=bool)
    alto, ancho = m.shape
    for f0, c0 in zip(*np.nonzero(m)):
        if visto[f0, c0]:
            continue
        pila = [(f0, c0)]
        visto[f0, c0] = True
        fs, cs = [], []
        while pila:
            f, c = pila.pop()
            fs.append(f)
            cs.append(c)
            for df, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                g, d = f + df, c + dc
                if 0 <= g < alto and 0 <= d < ancho and m[g, d] and not visto[g, d]:
                    visto[g, d] = True
                    pila.append((g, d))
        yield np.array(fs), np.array(cs)


def _observaciones(textos: list[Texto], indice) -> list[tuple[Texto, list[Lugar]]]:
    """Textos leídos que coinciden con lugares del nomenclátor (todos sus homónimos)."""
    obs = []  # (texto, [lugares])
    vistos: set[str] = set()
    usados: set[int] = set()  # renglones ya consumidos por un nombre de varias líneas

    def probar(t: Texto) -> bool:
        n = normalizar(t.texto)
        if t.confianza < 0.7 or len(n) < 4 or n in _VACIAS or n.replace(" ", "").isdigit() or n in vistos:
            return False
        lugares = _buscar(indice, n)
        if lugares:
            vistos.add(n)
            obs.append((t, lugares))
        return bool(lugares)

    for unido, partes in _unir_lineas(textos):
        if not any(id(p) in usados for p in partes) and probar(unido):
            usados |= {id(p) for p in partes}
    for t in textos:
        if id(t) not in usados:
            probar(t)
    return obs


def observaciones(textos: list[Texto], pais: str | None) -> list[tuple[Texto, list[Lugar]]]:
    try:
        return _observaciones(textos, nomenclator(pais or "CO"))
    except OSError:
        return []


def acuerdo(obs: list[tuple[Texto, list[Lugar]]], gt, crs: str, ancho: int, alto: int) -> int:
    """Cuántos nombres de lugares leídos (`obs`, de `observaciones`) caen cerca de donde
    están escritos si el mapa tuviera la georreferencia `gt` en `crs`. Sirve para elegir
    entre sistemas posibles."""
    if not obs:
        return 0
    tr = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    a, b, c, d = gt[1], gt[2], gt[4], gt[5]
    det = a * d - b * c
    tol = max(60.0, 0.03 * math.hypot(ancho, alto))
    n = 0
    for t, lugares in obs:
        x, y = tr.transform(np.array([l.lon for l in lugares]), np.array([l.lat for l in lugares]))
        dx, dy = np.asarray(x) - gt[0], np.asarray(y) - gt[3]
        col = (d * dx - b * dy) / det
        fil = (-c * dx + a * dy) / det
        if np.min(np.hypot(col - t.centro[0], fil - t.centro[1])) < tol:
            n += 1
    return n


def ubicar(textos: list[Texto], ancho: int, alto: int, pais: str | None, semilla: int = 0,
           img: np.ndarray | None = None):
    """Devuelve (geotransform en EPSG:3857, puntos, motivos) o (None, puntos, motivos)."""
    try:
        indice = nomenclator(pais)
    except OSError as e:
        return None, [], [f"No se pudo cargar el nomenclátor GeoNames ({e})."]

    obs = _podar(_observaciones(textos, indice))
    if len(obs) < MIN_COINCIDENCIAS:
        return None, [], [f"Solo {len(obs)} textos coinciden con lugares conocidos; se necesitan {MIN_COINCIDENCIAS}."]

    cand = [np.array([_A_MERC.transform(l.lon, l.lat) for l in ls]) for _, ls in obs]
    tol_px = max(40.0, 0.03 * math.hypot(ancho, alto))
    centros = np.array([t.centro for t, _ in obs])
    anclas = np.array([anclaje(img, t) for t, _ in obs])
    # ¿Mapa impreso (nombre a la derecha de un símbolo) o mapa web (nombre centrado)?
    # Si la mayoría de los nombres tiene su símbolo al lado, se usan los símbolos.
    con_simbolo = float(np.mean(np.any(np.abs(anclas - centros) > 1e-6, axis=1)))
    px = anclas if con_simbolo >= 0.6 else centros
    p, elegidos, _ = _ransac_similitud(px, cand, ancho, alto, tol_px, semilla)
    if p is None:
        return None, [], [f"Los topónimos no forman una ubicación coherente (se necesitan {MIN_COINCIDENCIAS})."]
    planos = _Planos(cand)

    idx = [k for k, e in enumerate(elegidos) if e is not None]
    ancho_usado = float(np.ptp(px[idx, 0]))
    alto_usado = float(np.ptp(px[idx, 1]))
    if ancho_usado < DISPERSION_MIN * ancho or alto_usado < DISPERSION_MIN * alto:
        return None, [], [
            f"Los {len(idx)} topónimos que coinciden están amontonados en una parte pequeña de la imagen "
            f"({ancho_usado:.0f} × {alto_usado:.0f} px): no alcanzan para ubicar el mapa entero sin arriesgarse."
        ]
    # ¿Más coincidencias de las que daría el azar? Cada homónimo tiene una probabilidad
    # de caer por casualidad dentro de la tolerancia; con cientos de nombres (veredas que
    # se repiten en todo el país) unas decenas de coincidencias pueden ser azar.
    area = math.pi * tol_px ** 2 / (ancho * alto)
    azar = sum(min(1.0, len(c) * area) for c in cand)
    if len(idx) < 3 * azar + 3:
        return None, [], [
            f"Coinciden {len(idx)} de {len(obs)} nombres de lugares, pero con tantos nombres unas "
            f"{azar:.0f} coincidencias se esperarían por azar: no es evidencia suficiente."
        ]
    pred = _aplicar(p, px)
    puntos = []
    for k, (t, ls) in enumerate(obs):
        c, f = px[k]
        if elegidos[k] is None:
            puntos.append(PuntoControl(c, f, None, (ls[0].lon, ls[0].lat), t.texto, False, None,
                                       "el lugar del nomenclátor no cae cerca de donde está escrito"))
            continue
        x, y = cand[k][elegidos[k]]
        lon, lat = _DE_MERC.transform(x, y)
        res = math.dist(pred[k], (x, y)) * math.cos(math.radians(lat))
        puntos.append(PuntoControl(c, f, None, (lon, lat), t.texto, True, res))
    a, b, tx, ty = p
    gt = (float(tx), float(a), float(b), float(ty), float(b), float(-a))
    motivos = [
        "Ubicado por topónimos: las etiquetas suelen ir al lado del lugar y no encima, "
        "así que el error es mayor que con una cuadrícula."
    ]
    return gt, puntos, motivos


def _ransac_similitud(px, cand, ancho, alto, tol_px, semilla):
    """Devuelve (parámetros, elegidos, rms_px) o (None, None, None)."""
    planos = _Planos(cand)
    rng = np.random.default_rng(semilla)
    n = len(px)
    mejor = None
    pares = [(i, j) for i in range(n) for j in range(i + 1, n)]
    if len(pares) > 1500:
        pares = [pares[k] for k in rng.choice(len(pares), 1500, replace=False)]
    for i, j in pares:
        if math.dist(px[i], px[j]) < 0.1 * max(ancho, alto):
            continue
        for ci in cand[i]:
            for cj in cand[j]:
                # similitud con Y invertido como número complejo: X + iY = k (c - i f) + t
                wi, wj = complex(px[i, 0], -px[i, 1]), complex(px[j, 0], -px[j, 1])
                k = (complex(*cj) - complex(*ci)) / (wj - wi)
                t = complex(*ci) - k * wi
                p = np.array([k.real, k.imag, t.real, t.imag])
                escala = math.hypot(p[0], p[1])
                giro = math.degrees(math.atan2(p[1], p[0]))
                if not 0.01 < escala < 50_000 or abs(giro) > MAX_GIRO_GRADOS:
                    continue
                ok, costo = _puntaje(p, px, planos, tol_px)
                if mejor is None or ok > mejor[0] or (ok == mejor[0] and costo < mejor[1]):
                    mejor = (ok, costo, p)
    if mejor is None or mejor[0] < MIN_COINCIDENCIAS:
        return None, None, None

    elegidos, _ = _emparejar(mejor[2], px, planos, 0, tol_px)
    for _ in range(3):
        idx = [k for k, e in enumerate(elegidos) if e is not None]
        p = _similitud(px[idx], np.array([cand[k][elegidos[k]] for k in idx]))
        nuevos, _ = _emparejar(p, px, planos, math.hypot(p[0], p[1]), tol_px)
        if nuevos == elegidos or sum(e is not None for e in nuevos) < MIN_COINCIDENCIAS:
            break
        elegidos = nuevos

    # Ajuste fino: la tolerancia de búsqueda es amplia (para hallar la ubicación), pero un
    # nombre cuyo símbolo no se halló queda decenas de píxeles corrido, y por mínimos
    # cuadrados arrastra el ajuste. Se saca el peor punto, se reajusta sin él y, si queda
    # lejos de lo que predicen los demás (más de 3 veces su residuo típico), se descarta.
    elegidos = list(elegidos)
    while True:
        idx = [k for k, e in enumerate(elegidos) if e is not None]
        if len(idx) <= MIN_COINCIDENCIAS:
            break
        geo = np.array([cand[k][elegidos[k]] for k in idx])
        d, _ = _distancias(p, px, planos)
        res = np.array([d[planos.inicio[k] + elegidos[k]] for k in idx])
        peor = int(np.argmax(res))
        resto = [m for m in range(len(idx)) if m != peor]
        q = _similitud(px[[idx[m] for m in resto]], geo[resto])
        dq, _ = _distancias(q, px, planos)
        res_resto = np.array([dq[planos.inicio[idx[m]] + elegidos[idx[m]]] for m in resto])
        res_peor = dq[planos.inicio[idx[peor]] + elegidos[idx[peor]]]
        if res_peor <= max(TOLERANCIA_FINA_MIN_PX, 3.0 * float(np.median(res_resto))):
            break
        elegidos[idx[peor]] = None
        p = q

    idx = [k for k, e in enumerate(elegidos) if e is not None]
    if len(idx) < MIN_COINCIDENCIAS:
        return None, None, None
    d, _ = _distancias(p, px, planos)
    rms = float(np.sqrt(np.mean([d[planos.inicio[k] + elegidos[k]] ** 2 for k in idx])))
    return p, elegidos, rms


class _Planos:
    """Candidatos aplanados para emparejar de forma vectorizada."""

    def __init__(self, cand: list[np.ndarray]):
        self.xy = np.concatenate(cand)
        self.dueno = np.concatenate([np.full(len(c), k) for k, c in enumerate(cand)])
        self.inicio = np.cumsum([0] + [len(c) for c in cand[:-1]])
        self.n = len(cand)


def _distancias(p, px, planos: "_Planos"):
    a, b, tx, ty = p
    det = a * a + b * b
    dx = planos.xy[:, 0] - tx
    dy = planos.xy[:, 1] - ty
    col = (a * dx + b * dy) / det
    fil = (b * dx - a * dy) / det
    d = np.hypot(col - px[planos.dueno, 0], fil - px[planos.dueno, 1])
    return d, np.minimum.reduceat(d, planos.inicio)


def _puntaje(p, px, planos: "_Planos", tol_px):
    _, dmin = _distancias(p, px, planos)
    return int((dmin < tol_px).sum()), float(np.minimum(dmin, tol_px).sum())


def _emparejar(p, px, planos: "_Planos", escala, tol_px):
    """Para cada texto, el candidato más cercano a la predicción si está dentro de tolerancia."""
    d, dmin = _distancias(p, px, planos)
    elegidos = []
    for k in range(planos.n):
        if dmin[k] < tol_px:
            ini = planos.inicio[k]
            fin = planos.inicio[k + 1] if k + 1 < planos.n else len(d)
            elegidos.append(int(np.argmin(d[ini:fin])))
        else:
            elegidos.append(None)
    costo = float(np.minimum(dmin, tol_px).sum())
    return elegidos, costo
