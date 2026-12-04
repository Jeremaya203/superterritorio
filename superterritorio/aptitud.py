"""¿Para qué sirve esta georreferencia? Escala del mapa, error en píxeles y norma NMAS.

El error que la herramienta conoce es el de sus propios puntos de control (residuos).
Es una cota optimista: no ve el error del datum ni la deformación del papel. Por eso
la clasificación nunca afirma «apto para medir»: como mucho dice que los puntos de
control cumplen la tolerancia, que es condición necesaria y no garantía.

NMAS (National Map Accuracy Standards, EE. UU., 1947): el 90 % de los puntos bien
definidos debe quedar a menos de 1/50 de pulgada (0,508 mm) a la escala del mapa, o
1/30 de pulgada (0,847 mm) en escalas mayores que 1:20 000.
"""

from __future__ import annotations

import math
import re
from collections import Counter

import numpy as np
from pyproj import Geod, Transformer

from .modelos import Resultado, Texto

_GEOD = Geod(ellps="WGS84")
_ESCALA = re.compile(r"1\s*[:：]\s*(\d{1,3}(?:[ ., ]?\d{3})+|\d{3,8})(?!\d)")
_PALABRA = re.compile(r"(escala|scale)\W{0,3}$", re.IGNORECASE)  # la palabra justo antes de «1:»


def escala(textos: list[Texto]) -> int | None:
    """Denominador de la escala impresa (p. ej. 24000 de «SCALE 1:24 000»), o None.

    Se prefieren los textos con la palabra «escala» o «scale»: una hoja puede citar
    otras escalas («compilado de mapas 1:24 000»). Sin esa palabra, solo se acepta si
    todos los candidatos coinciden.
    """
    con, sin = [], []
    for t in textos:
        for m in _ESCALA.finditer(t.texto):
            n = int(re.sub(r"\D", "", m.group(1)))
            if 500 <= n <= 10_000_000:
                (con if _PALABRA.search(t.texto[: m.start()]) else sin).append(n)
    if con:
        return Counter(con).most_common(1)[0][0]
    if sin and len(set(sin)) == 1:
        return sin[0]
    return None


def tamano_pixel_m(res: Resultado) -> float | None:
    """Lado de un píxel en el terreno, en metros, en el centro de la imagen."""
    if res.geotransform is None or not res.crs:
        return None
    g = res.geotransform
    a_geo = Transformer.from_crs(res.crs, "EPSG:4326", always_xy=True)
    cx, cy = res.ancho / 2, res.alto / 2

    def lonlat(c, f):
        return a_geo.transform(g[0] + c * g[1] + f * g[2], g[3] + c * g[4] + f * g[5])

    lon0, lat0 = lonlat(cx, cy)
    lon1, lat1 = lonlat(cx + 1, cy)
    lon2, lat2 = lonlat(cx, cy + 1)
    dx = _GEOD.inv(lon0, lat0, lon1, lat1)[2]
    dy = _GEOD.inv(lon0, lat0, lon2, lat2)[2]
    return math.sqrt(dx * dy) if dx > 0 and dy > 0 else None


def residuos_m(res: Resultado) -> list[float]:
    """Residuos de los puntos usados, en metros (el ajuste ya los da en metros)."""
    return [abs(p.residuo) for p in res.puntos if p.usado and p.residuo is not None]


def _m(x: float) -> str:
    """Metros en español: 12,2 m · 1 234,5 m."""
    return f"{x:,.1f}".replace(",", " ").replace(".", ",") + " m"


def tolerancia_nmas_m(denominador: int) -> float:
    mm = 0.847 if denominador < 20_000 else 0.508
    return mm / 1000 * denominador


def evaluar(res: Resultado, textos: list[Texto], escala_indicada: int | None = None) -> None:
    """Completa escala, error en píxeles, tolerancia NMAS y aptitud del resultado.

    Si la persona indicó la escala, esa manda y queda anotada como suya.
    """
    res.escala = escala_indicada or escala(textos)
    if escala_indicada:
        res.indicado.append(f"escala 1:{escala_indicada:,} (indicada por ti)".replace(",", " "))
    if res.estado != "ubicado":
        return
    px = tamano_pixel_m(res)
    res.pixel_m = px
    rs = residuos_m(res)
    p90 = float(np.percentile(rs, 90)) if rs else None
    if px and res.error_medio_m is not None:
        res.error_px = res.error_medio_m / px
    escala_txt = f"1:{res.escala:,}".replace(",", " ") if res.escala else None  # 1:24 000

    if res.metodo == "toponimos":
        res.aptitud = "visualizar"
        res.aptitud_texto = (
            "Para ver dónde queda el mapa y superponerlo, no para medir. Se ubicó por nombres de lugares: "
            "el nomenclátor da un punto por lugar y el símbolo del mapa puede estar a cientos de metros de él."
        )
        return
    if res.escala and p90 is not None:
        tol = tolerancia_nmas_m(res.escala)
        res.tolerancia_nmas_m = tol
        if p90 > tol:
            res.aptitud = "visualizar"
            res.aptitud_texto = (
                f"No cumple la norma NMAS a escala {escala_txt}: el 90 % de sus propios puntos de control "
                f"tiene un error de hasta {_m(p90)} y la tolerancia es {_m(tol)}. Sirve para visualizar; "
                "para trabajar con precisión, revisa y corrige los puntos en el georreferenciador de QGIS."
            )
        else:
            res.aptitud = "verificar"
            res.aptitud_texto = (
                f"Sus puntos de control cumplen la norma NMAS a escala {escala_txt} "
                f"(90 % dentro de {_m(p90)}; tolerancia {_m(tol)}). Es condición necesaria, no garantía: "
                "el datum y la deformación del papel no se ven en los puntos de control. Antes de medir, "
                "compara con puntos propios de posición conocida."
            )
        return
    res.aptitud = "superponer"
    err = f"{res.error_px:.1f} px".replace(".", ",") if res.error_px is not None else "pocos píxeles"
    res.aptitud_texto = (
        f"Error de {err} en los puntos de control. El mapa no muestra su escala, así que no se puede comparar "
        "con una norma cartográfica. Sirve para superponer y trabajar a la escala del mapa; antes de medir, "
        "compara con puntos propios de posición conocida."
    )
