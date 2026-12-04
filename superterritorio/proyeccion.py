"""Ajuste de una cuadrícula geográfica en la proyección del mapa, no en grados.

Un mapa impreso está proyectado: en una hoja que abarca uno o dos grados, los
meridianos convergen hacia el polo y el marco es un trapecio, no un rectángulo. Un
ajuste afín en grados (lo que guarda un world file en EPSG:4326) no puede
representarlo, y el error crece hacia las esquinas: en una hoja 1:250 000 de 2° de
ancho llega a cientos de metros.

Aquí el mismo ajuste afín se hace en una transversa de Mercator centrada en el
mapa. Cada etiqueta sigue fijando una sola coordenada (su longitud o su latitud),
así que se resuelve por mínimos cuadrados no lineales: se ajustan los seis
parámetros de forma que el meridiano o el paralelo de cada etiqueta pase por ella.
Si no mejora con claridad, se queda el ajuste en grados, que es más fácil de usar.
"""

from __future__ import annotations

import math

import numpy as np
from pyproj import CRS, Transformer
from pyproj.crs import ProjectedCRS
from pyproj.crs.coordinate_operation import TransverseMercatorConversion

# Para cambiar al ajuste proyectado, el residuo medio debe bajar al menos esto (en
# píxeles) y en esta proporción: una mejora menor no compensa un CRS a la medida.
MEJORA_MIN_PX = 1.0
MEJORA_MIN_RAZON = 0.7


def crs_local(crs_geografico: str, lon0: float) -> CRS:
    """Transversa de Mercator con meridiano central lon0 sobre el datum del mapa."""
    base = CRS.from_user_input(crs_geografico)
    nombre = f"Transversa de Mercator local ({base.name}; meridiano {lon0:g}°)"
    conv = TransverseMercatorConversion(latitude_natural_origin=0, longitude_natural_origin=lon0,
                                        false_easting=0, false_northing=0, scale_factor_natural_origin=1)
    return ProjectedCRS(conversion=conv, geodetic_crs=base, name=nombre)


def ajustar(ax, ay, crs_geografico: str, ancho: int, alto: int):
    """Devuelve (crs_wkt, geotransform, residuos en metros por punto usado en el orden
    [ax.usados..., ay.usados...], rms) o None si no se puede o no mejora."""
    obs = [(*e.punto, v, 0) for e, v in ax.usados] + [(*e.punto, v, 1) for e, v in ay.usados]
    if len(obs) < 6:
        return None
    c = np.array([o[0] for o in obs])
    f = np.array([o[1] for o in obs])
    v = np.array([o[2] for o in obs])
    k = np.array([o[3] for o in obs])

    lon_c, lat_c = ax.valor(ancho / 2, alto / 2), ay.valor(ancho / 2, alto / 2)
    lon0 = round(lon_c * 2) / 2
    crs = crs_local(crs_geografico, lon0)
    a_tm = Transformer.from_crs(crs.geodetic_crs, crs, always_xy=True)
    a_geo = Transformer.from_crs(crs, crs.geodetic_crs, always_xy=True)

    # punto de partida: el ajuste en grados, llevado a la proyección
    lon_i = ax.p[0] * c + ax.p[1] * f + ax.p[2]
    lat_i = ay.p[0] * c + ay.p[1] * f + ay.p[2]
    lon_i = np.where(k == 0, v, lon_i)
    lat_i = np.where(k == 1, v, lat_i)
    e_i, n_i = a_tm.transform(lon_i, lat_i)
    m = np.column_stack([c, f, np.ones_like(c)])
    pe, *_ = np.linalg.lstsq(m, e_i, rcond=None)
    pn, *_ = np.linalg.lstsq(m, n_i, rcond=None)
    params = np.concatenate([pe, pn])

    def residuos(p):
        e = m @ p[:3]
        n = m @ p[3:]
        lon, lat = a_geo.transform(e, n)
        pred = np.where(k == 0, lon, lat)
        # gradiente de la coordenada observada respecto a (E, N), por diferencias finitas
        lon_e, lat_e = a_geo.transform(e + 1.0, n)
        lon_n, lat_n = a_geo.transform(e, n + 1.0)
        ge = np.where(k == 0, lon_e - lon, lat_e - lat)
        gn = np.where(k == 0, lon_n - lon, lat_n - lat)
        norma = np.hypot(ge, gn)
        return (pred - v) / norma, ge / norma, gn / norma  # residuo en metros y dirección

    for _ in range(10):
        r, ge, gn = residuos(params)
        j = np.column_stack([ge * c, ge * f, ge, gn * c, gn * f, gn])
        paso, *_ = np.linalg.lstsq(j, -r, rcond=None)
        params = params + paso
        if np.abs(paso[[2, 5]]).max() < 1e-3 and np.abs(paso[[0, 1, 3, 4]]).max() < 1e-9:
            break
    r, _, _ = residuos(params)
    if not np.all(np.isfinite(r)):
        return None
    gt = (float(params[2]), float(params[0]), float(params[1]), float(params[5]), float(params[3]), float(params[4]))
    rms = float(math.sqrt(np.mean(r ** 2)))
    return crs.to_wkt(), gt, [float(x) for x in r], rms


def quizas_proyectar(res, ax, ay, ancho: int, alto: int):
    """Cambia el resultado de una cuadrícula geográfica al ajuste proyectado si este
    explica claramente mejor las etiquetas. Devuelve la nota para los motivos o None."""
    if res.metodo != "cuadricula-geografica" or res.error_medio_m is None:
        return None
    try:
        salida = ajustar(ax, ay, res.crs, ancho, alto)
    except Exception:  # noqa: BLE001 - un datum sin transformación no rompe la ubicación
        return None
    if salida is None:
        return None
    wkt, gt, r, rms = salida
    px_m = math.hypot(gt[1], gt[4])
    antes = res.error_medio_m
    if not (rms <= MEJORA_MIN_RAZON * antes and (antes - rms) / px_m >= MEJORA_MIN_PX):
        return None
    usados = [p for p in res.puntos if p.usado]
    if len(usados) != len(r):
        return None
    for p, x in zip(usados, r):
        p.residuo = -x
    res.crs, res.geotransform, res.error_medio_m = wkt, gt, rms
    return (f"El mapa abarca lo suficiente para que los meridianos converjan: se ajustó en una transversa "
            f"de Mercator local y no en grados (error medio {antes:,.0f} m → {rms:,.0f} m).").replace(",", " ")

