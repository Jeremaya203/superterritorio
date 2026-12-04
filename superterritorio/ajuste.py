"""Ajuste robusto de la georreferencia a partir de etiquetas de cuadrícula.

Cada etiqueta da una restricción sobre UNA coordenada en una posición de la
imagen: una longitud/este fija el valor de X en el centro de la etiqueta, una
latitud/norte fija el de Y. Por cada eje se ajusta

    valor = p0 * columna + p1 * fila + p2

con RANSAC exhaustivo sobre pares de etiquetas, de modo que las lecturas
erradas del OCR quedan fuera y se reportan. Supuestos, declarados:

- El mapa está aproximadamente «con el norte arriba» (giro menor de 45°): la
  longitud/este crece hacia la derecha y la latitud/norte hacia arriba. Con eso
  se deduce el signo de las etiquetas que no traen letra (74°05' sin W).
- La etiqueta está centrada sobre su marca. El error de ese supuesto queda en
  los residuos.
- Se exigen al menos tres etiquetas coherentes por eje: con dos, cualquier
  lectura encaja y no hay nada que verificar.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .modelos import Eje, Etiqueta, PuntoControl

MIN_POR_EJE = 3
TOLERANCIA_RELATIVA = 0.012  # fracción del lado mayor de la imagen
METROS_POR_GRADO = 111_320.0


@dataclass
class AjusteEje:
    eje: Eje
    p: np.ndarray  # (p0, p1, p2)
    usados: list[tuple[Etiqueta, float]]  # (etiqueta, valor con signo final)
    descartados: list[tuple[Etiqueta, str]]
    completo: bool  # True si p1 (o p0 para Y) se estimó con datos
    giro: float = 0.0  # radianes, el de la hipótesis ganadora

    def valor(self, col: float, fila: float) -> float:
        return float(self.p[0] * col + self.p[1] * fila + self.p[2])

    @property
    def pendiente(self) -> float:
        """Unidades de mapa por píxel a lo largo del eje."""
        return float(math.hypot(self.p[0], self.p[1]))


def _candidatos(etqs: list[Etiqueta], eje: Eje, negar_sin_signo: bool) -> list[tuple[Etiqueta, float]]:
    salida = []
    for e in etqs:
        if e.clase == "minutos" or e.eje not in (None, eje):
            continue
        v = e.valor
        if not e.con_signo and negar_sin_signo:
            v = -v
        salida.append((e, v))
    return salida


def _resolver_lineal(cs: np.ndarray, fs: np.ndarray, vs: np.ndarray, eje: Eje, completo: bool) -> np.ndarray:
    if completo:
        A = np.column_stack([cs, fs, np.ones_like(cs)])
        p, *_ = np.linalg.lstsq(A, vs, rcond=None)
        return p
    if eje == "X":
        A = np.column_stack([cs, np.ones_like(cs)])
        (a, c), *_ = np.linalg.lstsq(A, vs, rcond=None)
        return np.array([a, 0.0, c])
    A = np.column_stack([fs, np.ones_like(fs)])
    (b, c), *_ = np.linalg.lstsq(A, vs, rcond=None)
    return np.array([0.0, b, c])


GIROS = np.radians(np.arange(-8.0, 8.01, 0.5))


def _posicion(cs: np.ndarray, fs: np.ndarray, eje: Eje, giro: float) -> np.ndarray:
    """Posición a lo largo del eje en una imagen girada `giro` radianes.

    X crece con c·cosθ + f·senθ; Y decrece con f·cosθ − c·senθ.
    """
    if eje == "X":
        return cs * math.cos(giro) + fs * math.sin(giro)
    return fs * math.cos(giro) - cs * math.sin(giro)


def _ransac(cands: list[tuple[Etiqueta, float]], eje: Eje, ancho: int, alto: int,
            giros: np.ndarray = GIROS, minimo: int = MIN_POR_EJE) -> AjusteEje | None:
    """RANSAC exhaustivo y vectorizado sobre pares de etiquetas y giros pequeños."""
    # varias candidatas pueden venir del mismo texto (hipótesis de grados): se
    # agrupan para que cada texto cuente una sola vez, con su mejor hipótesis
    cands = sorted(cands, key=lambda c: id(c[0].texto))
    grupo = np.array([id(e.texto) for e, _ in cands])
    n = len(cands)
    if len(set(grupo.tolist())) < minimo:
        return None
    inicios = np.flatnonzero(np.r_[True, grupo[1:] != grupo[:-1]])
    tol_px = TOLERANCIA_RELATIVA * max(ancho, alto)
    cs = np.array([e.punto[0] for e, _ in cands])
    fs = np.array([e.punto[1] for e, _ in cands])
    vs = np.array([v for _, v in cands])
    ii, jj = np.triu_indices(n, 1)
    lado = ancho if eje == "X" else alto
    mejor = None  # (n_inliers, costo, inl, giro)
    for giro in giros:
        pos = _posicion(cs, fs, eje, giro)
        dp = pos[jj] - pos[ii]
        dv = vs[jj] - vs[ii]
        with np.errstate(divide="ignore", invalid="ignore"):
            pend = dv / dp
        # norte arriba: X crece a la derecha (pendiente > 0); Y crece hacia arriba (dv/dpos < 0)
        ok = (np.abs(dp) > 0.05 * lado) & (dv != 0) & ((pend > 0) if eje == "X" else (pend < 0))
        if not ok.any():
            continue
        a, b, pd = ii[ok], jj[ok], pend[ok]
        pred = vs[a][:, None] + pd[:, None] * (pos[None, :] - pos[a][:, None])
        res_px = np.abs(vs[None, :] - pred) / np.abs(pd)[:, None]
        res_g = np.minimum.reduceat(res_px, inicios, axis=1)  # mejor hipótesis de cada texto
        cuenta = (res_g < tol_px).sum(axis=1)
        costo = np.minimum(res_g, tol_px).sum(axis=1)
        k = int(np.lexsort((costo, -cuenta))[0])
        if mejor is None or cuenta[k] > mejor[0] or (cuenta[k] == mejor[0] and costo[k] < mejor[1] - 1e-9):
            mejor = (int(cuenta[k]), float(costo[k]), _uno_por_grupo(res_px[k], inicios, tol_px), float(giro))
    if mejor is None or mejor[0] < minimo:
        return None
    _, _, inl, giro = mejor
    if len(set(np.round(vs[inl], 9))) < 2:
        return None
    perp_lado = alto if eje == "X" else ancho
    for _ in range(4):
        perp = fs[inl] if eje == "X" else cs[inl]
        completo = bool(np.ptp(perp) > 0.25 * perp_lado) and inl.sum() >= 4
        if completo:
            p = _resolver_lineal(cs[inl], fs[inl], vs[inl], eje, True)
            g = math.degrees(math.atan2(p[1], p[0]) if eje == "X" else math.atan2(p[0], -p[1]))
            if abs(g) > 10:  # las etiquetas no sostienen un giro así: se usa el de la hipótesis
                completo = False
        if not completo:
            pos = _posicion(cs[inl], fs[inl], eje, giro)
            (m, k0), *_ = np.linalg.lstsq(np.column_stack([pos, np.ones_like(pos)]), vs[inl], rcond=None)
            p = (np.array([m * math.cos(giro), m * math.sin(giro), k0]) if eje == "X"
                 else np.array([-m * math.sin(giro), m * math.cos(giro), k0]))
        pend = math.hypot(p[0], p[1])
        res_px = np.abs(vs - (p[0] * cs + p[1] * fs + p[2])) / pend
        nuevo = _uno_por_grupo(res_px, inicios, tol_px)
        if nuevo.sum() < minimo or (nuevo == inl).all():
            break
        inl = nuevo
    usados = [cands[k] for k in range(n) if inl[k]]
    # descartado: un texto ninguna de cuyas hipótesis encajó (se reporta una vez, la mejor)
    usados_g = {id(e.texto) for e, _ in usados}
    descartados = []
    for ini, fin in zip(inicios, list(inicios[1:]) + [n]):
        if grupo[ini] in usados_g:
            continue
        k = ini + int(np.argmin(res_px[ini:fin]))
        descartados.append((cands[k][0], f"no encaja con las demás etiquetas del eje {eje} ({res_px[k]:.0f} px)"))
    return AjusteEje(eje, p, usados, descartados, completo, giro)


def _uno_por_grupo(res: np.ndarray, inicios: np.ndarray, tol_px: float) -> np.ndarray:
    """Máscara de inliers con a lo sumo una candidata por texto: la de menor residuo."""
    inl = np.zeros(len(res), dtype=bool)
    fines = list(inicios[1:]) + [len(res)]
    for ini, fin in zip(inicios, fines):
        k = ini + int(np.argmin(res[ini:fin]))
        if res[k] < tol_px:
            inl[k] = True
    return inl


def giro_grados(aj: "AjusteEje") -> float:
    """Giro del eje respecto a «norte arriba», en grados, según su gradiente en la imagen."""
    if aj.eje == "X":
        return math.degrees(math.atan2(aj.p[1], aj.p[0]))
    return math.degrees(math.atan2(aj.p[0], -aj.p[1]))


def geometria_coherente(ax: "AjusteEje", ay: "AjusteEje", max_giro: float = 10.0,
                        max_diferencia: float = 3.0) -> tuple[bool, str]:
    """Los dos ejes deben estar casi sin girar y casi perpendiculares entre sí."""
    gx, gy = giro_grados(ax), giro_grados(ay)
    if abs(gx) > max_giro or abs(gy) > max_giro:
        return False, f"el ajuste implica un giro de {gx:.0f}° / {gy:.0f}°"
    if abs(gx - gy) > max_diferencia:
        return False, f"los ejes no quedan perpendiculares ({gx:.1f}° frente a {gy:.1f}°)"
    return True, ""


def intervalo_regular(aj: "AjusteEje", geografica: bool) -> bool:
    """Las etiquetas de una cuadrícula van a intervalos regulares (5', 10 km…).

    Se exige que todos los valores sean múltiplos de un paso común y que el
    rango no abarque más de 40 pasos: números sueltos al azar no lo cumplen.
    """
    vs = sorted({round(v * 3600) if geografica else round(v) for _, v in aj.usados})
    if len(vs) < 2:
        return False
    paso = 0
    for a, b in zip(vs, vs[1:]):
        paso = math.gcd(paso, b - a)
    return paso > 0 and (vs[-1] - vs[0]) / paso <= 40


def ajustar_eje(etqs: list[Etiqueta], eje: Eje, ancho: int, alto: int,
                giros: np.ndarray = GIROS, minimo: int = MIN_POR_EJE) -> AjusteEje | None:
    """Prueba las dos hipótesis de signo para las etiquetas sin letra y elige la mejor."""
    opciones = []
    for negar in (False, True):
        a = _ransac(_candidatos(etqs, eje, negar), eje, ancho, alto, giros, minimo)
        if a:
            opciones.append(a)
        if all(e.con_signo for e in etqs):
            break
    if not opciones:
        return None
    return max(opciones, key=lambda a: len(a.usados))


def ajustar_ejes(etqs: list[Etiqueta], ancho: int, alto: int,
                 minimo: int = MIN_POR_EJE) -> tuple[AjusteEje | None, AjusteEje | None]:
    """Ajusta X e Y de forma conjunta: comparten el giro y no comparten etiquetas.

    Se prueba empezar por cada eje y se queda la combinación con más etiquetas.
    """
    mejor: tuple[int, AjusteEje | None, AjusteEje | None] = (-1, None, None)
    for primero, segundo in (("X", "Y"), ("Y", "X")):
        a1 = ajustar_eje(etqs, primero, ancho, alto, minimo=minimo)
        if a1 is None:
            continue
        usados = {id(e.texto) for e, _ in a1.usados}
        resto = [e for e in etqs if id(e.texto) not in usados]
        cerca = GIROS[np.abs(GIROS - a1.giro) <= math.radians(1.01)]
        a2 = ajustar_eje(resto, segundo, ancho, alto, cerca, minimo)
        total = len(a1.usados) + (len(a2.usados) if a2 else 0)
        if a2 is not None and total > mejor[0]:
            par = (a1, a2) if primero == "X" else (a2, a1)
            mejor = (total, *par)
        elif mejor[0] < 0 and a2 is None:
            par = (a1, None) if primero == "X" else (None, a1)
            mejor = (0, *par)
    return mejor[1], mejor[2]


def _reajustar(aj: AjusteEje) -> None:
    """Reajusta con aj.usados; si el eje no es completo, conserva su término de giro."""
    cs = np.array([e.punto[0] for e, _ in aj.usados])
    fs = np.array([e.punto[1] for e, _ in aj.usados])
    vs = np.array([v for _, v in aj.usados])
    if aj.completo:
        aj.p = _resolver_lineal(cs, fs, vs, aj.eje, True)
        return
    k = 1 if aj.eje == "X" else 0
    giro = aj.p[k]
    p = _resolver_lineal(cs, fs, vs - giro * (fs if aj.eje == "X" else cs), aj.eje, False)
    p[k] = giro
    aj.p = p


def completar_giro(ax: AjusteEje, ay: AjusteEje) -> None:
    """Si un eje no tuvo datos para estimar el giro, lo toma del otro.

    Con ejes ortogonales en el mapa: p1_X = -p0_Y * p0_X / p1_Y y viceversa.
    """
    if ax.completo and not ay.completo and ax.p[0] != 0:
        ay.p[0] = -ax.p[1] * ay.p[1] / ax.p[0]
        _reajustar(ay)
    elif ay.completo and not ax.completo and ay.p[1] != 0:
        ax.p[1] = -ay.p[0] * ax.p[0] / ay.p[1]
        _reajustar(ax)


def armonizar_planos(ax: AjusteEje, ay: AjusteEje, tol_px: float, etqs: list[Etiqueta] | None = None,
                     max_giro: float = 0.25, max_escala: float = 0.02) -> str | None:
    """En una cuadrícula plana los dos ejes comparten giro y escala (metros por píxel).
    Si uno queda torcido respecto al otro (más de `max_giro` grados o `max_escala` de
    diferencia de escala), es que se coló un grupo de números ajenos que encajan entre
    sí, como las coordenadas de un mapa de localización o la columna de una tabla de
    áreas. Se rehace un eje con el giro y la escala del otro, buscando entre todas las
    etiquetas planas (`etqs`) y no solo entre las que había tomado; se prueban los dos
    sentidos y gana el que conserva más etiquetas. Devuelve una explicación si cambió algo."""
    if abs(giro_grados(ax) - giro_grados(ay)) <= max_giro and abs(ax.pendiente / ay.pendiente - 1) <= max_escala:
        return None
    opciones = []
    for guia, otro in ((ax, ay), (ay, ax)):
        candidatas = _candidatas_otro_eje(guia, otro, etqs or [])
        r = _rehacer_con_guia(guia, otro.eje, candidatas, tol_px, otro.pendiente)
        if r is not None:
            opciones.append((len(guia.usados) + int(r[0].sum()), guia, otro, candidatas, r))
    if not opciones:
        return None
    _, guia, otro, candidatas, (dentro, p0, p1, interceptos) = max(opciones, key=lambda o: o[0])
    nuevas = [candidatas[i] for i in range(len(candidatas)) if dentro[i]]
    ids_nuevas = {id(e.texto) for e, _ in nuevas}
    fuera = [(e, v) for e, v in otro.usados if id(e.texto) not in ids_nuevas]
    if not fuera and len(nuevas) == len(otro.usados):
        return None
    otro.usados = nuevas
    otro.descartados += [(e, "no encaja con el giro y la escala del otro eje") for e, _ in fuera]
    otro.p = np.array([p0, p1, float(np.median(interceptos[dentro]))])
    otro.completo = False
    _reajustar(otro)
    return (f"el eje {otro.eje} se rehízo con el giro y la escala del eje {guia.eje}: "
            f"{len(fuera)} etiquetas que no encajaban (probablemente de otro mapa dentro de la hoja o de una "
            f"tabla) se descartaron y quedaron {len(nuevas)}.")


def _candidatas_otro_eje(guia: AjusteEje, otro: AjusteEje, etqs: list[Etiqueta]) -> list[tuple[Etiqueta, float]]:
    """Etiquetas que pueden ir en el otro eje: las que ya tenía y las planas sin eje (o de ese
    eje) que no use la guía."""
    de_guia = {id(e.texto) for e, _ in guia.usados}
    vistas = {id(e.texto) for e, _ in otro.usados}
    out = list(otro.usados)
    for e in etqs:
        if e.clase == "plana" and e.eje in (None, otro.eje) and id(e.texto) not in de_guia | vistas:
            vistas.add(id(e.texto))
            out.append((e, e.valor))
    return out


def _rehacer_con_guia(guia: AjusteEje, eje: str, candidatas: list[tuple[Etiqueta, float]], tol_px: float,
                      escala_otro: float):
    """Gradiente del otro eje impuesto por la guía y qué candidatas encajan con él."""
    s, th = guia.pendiente, math.radians(giro_grados(guia))
    if eje == "Y":
        p0, p1 = s * math.sin(th), -s * math.cos(th)
    else:
        p0, p1 = s * math.cos(th), s * math.sin(th)
    if not candidatas:
        return None
    cs = np.array([e.punto[0] for e, _ in candidatas])
    fs = np.array([e.punto[1] for e, _ in candidatas])
    vs = np.array([v for _, v in candidatas])
    interceptos = vs - p0 * cs - p1 * fs
    # la tolerancia en metros sale de la escala menor de los dos ejes: con la de un eje
    # absurdo (la columna de una tabla da cientos de metros por píxel) todo encajaría
    tol = tol_px * min(s, escala_otro)
    mejor = max(range(len(vs)), key=lambda i: int((np.abs(interceptos - interceptos[i]) < tol).sum()))
    dentro = np.abs(interceptos - interceptos[mejor]) < tol
    if dentro.sum() < MIN_POR_EJE:
        return None
    return dentro, p0, p1, interceptos


def incorporar_minutos(etqs: list[Etiqueta], ax: AjusteEje, ay: AjusteEje, ancho: int, alto: int) -> None:
    """Usa las marcas intermedias que solo dicen minutos (52'30") tomando los
    grados del ajuste inicial, y reajusta. Cada marca va al eje donde encaja mejor."""
    tol_px = TOLERANCIA_RELATIVA * max(ancho, alto)
    nuevos: dict[str, list] = {"X": [], "Y": []}
    ya = {id(e.texto) for aj in (ax, ay) for e, _ in aj.usados}
    for e in etqs:
        if e.clase != "minutos" or id(e.texto) in ya:
            continue
        c, f = e.punto
        mejor = None  # (residuo_px, eje, valor)
        for aj in (ax, ay):
            pred = aj.valor(c, f)
            grados = math.floor(abs(pred) + 0.5 / 60)
            for g in (grados - 1, grados, grados + 1):
                v = math.copysign(g + e.valor, pred)
                r = abs(v - pred) / aj.pendiente
                if r < tol_px and (mejor is None or r < mejor[0]):
                    mejor = (r, aj.eje, v)
        if mejor:
            nuevos[mejor[1]].append((e, mejor[2]))
    for aj in (ax, ay):
        if nuevos[aj.eje]:
            aj.usados = aj.usados + nuevos[aj.eje]
            _reajustar(aj)


def escala_coherente(ax: AjusteEje, ay: AjusteEje, geografica: bool) -> tuple[bool, float]:
    """Compara las escalas de los dos ejes en metros por píxel.

    Devuelve (coherente, razón). Una razón lejos de 1 indica que se mezclaron
    etiquetas de cosas distintas.
    """
    sx = math.hypot(ax.p[0], ax.p[1])
    sy = math.hypot(ay.p[0], ay.p[1])
    if geografica:
        lat = ay.valor(0, 0)
        sx *= METROS_POR_GRADO * max(math.cos(math.radians(lat)), 0.05)
        sy *= METROS_POR_GRADO
    if sx == 0 or sy == 0:
        return False, float("inf")
    razon = sx / sy
    return 0.6 < razon < 1.67, razon


def puntos_de_control(aj: AjusteEje, metros_por_unidad: float) -> list[PuntoControl]:
    puntos = []
    for e, v in aj.usados:
        c, f = e.punto
        puntos.append(
            PuntoControl(c, f, aj.eje, v, e.texto.texto, True, (v - aj.valor(c, f)) * metros_por_unidad)
        )
    for e, motivo in aj.descartados:
        c, f = e.punto
        puntos.append(PuntoControl(c, f, aj.eje, e.valor, e.texto.texto, False, None, motivo))
    return puntos
