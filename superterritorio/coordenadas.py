"""Interpretación de etiquetas de coordenadas leídas por OCR.

Reconoce:
- grados, minutos y segundos: 4°35'N, 4° 35' 20" N, 74°05'W, 74°05'O, -74°05'
- grados decimales: -74.05, 4.58°N, 74,05 W
- minutos sueltos de las marcas intermedias: 52'30", 05'
- coordenadas planas: 1.005.000 E, 2050000 N, 500000mE, 4 15 000m E

No decide aquí si una etiqueta sin letra es latitud o longitud, ni su signo:
eso lo resuelve el ajuste a partir de su posición en la imagen.
"""

from __future__ import annotations

import re
import unicodedata

from .modelos import Etiqueta, Texto

_GRADO = "°º˚o"  # el OCR a veces lee el símbolo de grado como «o» o «º»
_MIN = "'’′´`"
_SEG = '"”″'

_RE_DMS = re.compile(
    rf"""^(?P<h0>[NSEWO])?\s*(?P<signo>[-−])?\s*
    (?P<g>\d{{1,3}}(?:[.,]\d+)?)\s*[{_GRADO}]\s*
    (?:(?P<m>\d{{1,2}}(?:[.,]\d+)?)\s*[{_MIN}]?\s*
       (?:(?P<s>\d{{1,2}}(?:[.,]\d+)?)\s*(?:[{_SEG}]|[{_MIN}]{{1,2}})?)?)?
    \s*(?P<h1>[NSEWO])?\.?$""",
    re.VERBOSE,
)

_RE_DEC = re.compile(
    r"^(?P<h0>[NSEWO])?\s*(?P<signo>[-−])?\s*(?P<v>\d{1,3}[.,]\d{1,7})\s*(?P<h1>[NSEWO])?\.?$"
)

_RE_MIN = re.compile(rf"^(?P<m>\d{{1,2}})\s*[{_MIN}]\s*(?:(?P<s>\d{{1,2}})\s*(?:[{_SEG}]|[{_MIN}]{{1,2}}))?$")

_RE_PLANA = re.compile(
    r"^(?P<h0>[NE])?\s*[:=]?\s*(?P<num>\d[\d\s.,]{3,14}\d)\s*(?:m\.?)?\s*(?P<h1>[NE])?\.?$",
    re.IGNORECASE,
)

_UNIDADES_NO_METRICAS = ("FEET", "FT", "PIES", "PIE ")


def _limpiar(texto: str) -> str:
    t = unicodedata.normalize("NFKC", texto).strip()
    t = t.replace("−", "-").replace("–", "-")
    # «74o05'»: la «o» hace de símbolo de grado (antes de corregir O→0)
    t = re.sub(rf"(?<=\d)[oº](?=\s?\d{{1,2}}(?:[.,]\d+)?\s*[{_MIN}])", "°", t)
    # confusiones típicas del OCR dentro de números: O→0, l/I→1
    t = re.sub(r"(?<=\d)[Oo](?=\d)", "0", t)
    t = re.sub(r"(?<=\d)[lI|](?=\d)", "1", t)
    return t


def _hemisferio(*letras: str | None) -> str | None:
    for h in letras:
        if h:
            return h.upper()
    return None


def _num(s: str) -> float:
    return float(s.replace(",", "."))


def interpretar(t: Texto) -> Etiqueta | None:
    """Convierte un texto en una etiqueta de coordenada, o None si no lo es."""
    s = _limpiar(t.texto)
    if not s or len(s) > 24:
        return None
    if any(u in s.upper() for u in _UNIDADES_NO_METRICAS):
        return None

    m = _RE_DMS.match(s)
    if m and (m.group("m") or m.group("h0") or m.group("h1") or "°" in s or "º" in s):
        g = _num(m.group("g"))
        mi = _num(m.group("m")) if m.group("m") else 0.0
        se = _num(m.group("s")) if m.group("s") else 0.0
        if g > 180 or mi >= 60 or se >= 60:
            return None
        valor = g + mi / 60 + se / 3600
        return _con_hemisferio(t, valor, m.group("signo"), _hemisferio(m.group("h0"), m.group("h1")))

    m = _RE_MIN.match(s)
    if m:
        mi = int(m.group("m"))
        se = int(m.group("s") or 0)
        if mi < 60 and se < 60:
            return Etiqueta(t, mi / 60 + se / 3600, "minutos")
        return None

    m = _RE_DEC.match(s)
    # «845.000» o «4.500» sin signo ni letra: es un número con punto de miles, no 845°;
    # se deja pasar a la lectura de coordenadas planas
    if m and not (m.group("signo") or _hemisferio(m.group("h0"), m.group("h1"))) \
            and len(m.group("v").replace(",", ".").split(".")[1]) == 3:
        m = None
    if m:
        valor = _num(m.group("v"))
        if valor > 180:
            return None
        h = _hemisferio(m.group("h0"), m.group("h1"))
        e = _con_hemisferio(t, valor, m.group("signo"), h)
        if e is not None and not (m.group("signo") or h or "°" in s):
            e.fuerte = False
        return e

    m = _RE_PLANA.match(s)
    if m:
        digitos = re.sub(r"[\s.,]", "", m.group("num"))
        if not digitos.isdigit() or not 5 <= len(digitos) <= 8:
            return None
        # los separadores deben agrupar de a tres cifras (1.005.000, 4 15 000 se tolera)
        grupos = re.split(r"[\s.,]", m.group("num"))
        if len(grupos) > 1 and len(grupos[-1]) != 3:
            return None
        valor = float(digitos)
        if not 10_000 <= valor <= 20_000_000:
            return None
        h = _hemisferio(m.group("h0"), m.group("h1"))
        eje = {"E": "X", "N": "Y"}.get(h) if h else None
        return Etiqueta(t, valor, "plana", eje=eje, con_signo=True)
    return None


def _con_hemisferio(t: Texto, valor: float, signo: str | None, h: str | None) -> Etiqueta | None:
    eje = None
    negativo = bool(signo)
    if h in ("N", "S"):
        eje = "Y"
        if valor > 90:
            return None
        negativo = negativo or h == "S"
    elif h in ("E", "W", "O"):
        eje = "X"
        negativo = negativo or h in ("W", "O")
    elif valor > 90:
        eje = "X"
    return Etiqueta(
        t, -valor if negativo else valor, "geografica", eje=eje, con_signo=bool(signo or h)
    )


def etiquetas(textos: list[Texto]) -> list[Etiqueta]:
    return [e for e in (interpretar(t) for t in textos) if e is not None]


def expandir_minutos(etqs: list[Etiqueta], ancho: int, alto: int) -> list[Etiqueta]:
    """Las marcas que solo dicen minutos (55', 57'30") heredan los grados de las
    etiquetas completas del mismo mapa. Cada hipótesis de grados entra como una
    candidata más; el ajuste se queda con la que encaja y descarta las demás.

    Una marca intermedia va en el borde de su eje: arriba o abajo, longitud;
    a izquierda o derecha, latitud. Eso evita que un «37'30″» de latitud encaje
    por casualidad como longitud."""
    grados = {int(abs(e.valor)) for e in etqs if e.clase == "geografica" and e.fuerte}
    grados |= {g + d for g in grados for d in (-1, 1) if g + d >= 0}
    nuevas = []
    for e in etqs:
        if e.clase != "minutos":
            continue
        c, f = e.texto.centro
        eje = "X" if min(f, alto - f) / alto < min(c, ancho - c) / ancho else "Y"
        for g in sorted(grados):
            nuevas.append(Etiqueta(e.texto, g + e.valor, "geografica", eje=eje, con_signo=False,
                                   fuerte=True, posicion=e.posicion))
    return etqs + nuevas
