"""Deducción del sistema de coordenadas a partir del texto del propio mapa.

Solo se afirma lo que el mapa dice. Si el texto no nombra un datum, las
coordenadas geográficas se asumen en WGS 84 y se advierte; si no nombra el
sistema de unas coordenadas planas, la herramienta se abstiene y pide --crs.
"""

from __future__ import annotations

import re
import unicodedata

from .modelos import Texto


def _normalizar(textos: list[Texto]) -> str:
    unido = " ".join(t.texto for t in sorted(textos, key=lambda t: (round(t.centro[1] / 20), t.centro[0])))
    sin_tildes = unicodedata.normalize("NFKD", unido).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sin_tildes.upper())


# Datums geográficos que una persona puede indicar cuando el mapa no lo nombra.
DATUMS = {
    "wgs84": ("EPSG:4326", "WGS 84"),
    "magna": ("EPSG:4686", "MAGNA-SIRGAS"),
    "bogota": ("EPSG:4218", "Bogotá 1975"),
    "nad27": ("EPSG:4267", "NAD27"),
    "nad83": ("EPSG:4269", "NAD83"),
    "puerto-rico": ("EPSG:4139", "Puerto Rico"),
}


def datum_indicado(valor: str) -> str:
    """Nombre corto (magna, nad27…) o código EPSG de un CRS geográfico → código EPSG."""
    v = valor.strip().lower()
    if v in DATUMS:
        return DATUMS[v][0]
    from pyproj import CRS

    c = CRS.from_user_input(valor)
    if not c.is_geographic:
        raise ValueError(f"{valor} no es un sistema geográfico (latitud y longitud)")
    return f"EPSG:{c.to_epsg()}" if c.to_epsg() else valor


def datum_geografico(textos: list[Texto]) -> tuple[str, str | None]:
    """Devuelve (CRS geográfico, advertencia o None)."""
    t = _normalizar(textos)
    if re.search(r"PUERTO RIC(?:O|AN) DATUM|OLD PUERTO RICO|DATUM DE PUERTO RICO", t):
        return "EPSG:4139", None
    if re.search(r"1927|NAD\s?27", t):
        return "EPSG:4267", None
    if "MAGNA" in t:
        return "EPSG:4686", None
    if re.search(r"NAD\s?83|NORTH AMERICAN DATUM OF 1983|1983 NORTH AMERICAN", t):
        return "EPSG:4269", None
    if re.search(r"WGS\s?-?\s?84", t):
        return "EPSG:4326", None
    return "EPSG:4326", "El mapa no nombra su datum: se asume WGS 84 (puede desplazar decenas a cientos de metros)."


def sistema_plano(textos: list[Texto]) -> tuple[str | None, str]:
    """Devuelve (CRS plano o None, explicación)."""
    t = _normalizar(textos)
    if re.search(r"ORIGEN (UNICO )?NACIONAL|CTM\s?-?12", t):
        return "EPSG:9377", "el mapa nombra el origen nacional (CTM12)"
    m = re.search(r"(?:ZONA|ZONE)\s*(\d{1,2})\s*([NS])?\b", t)
    if m and "UTM" in t or (m and "UNIVERSAL TRANSVERSE" in t):
        zona = int(m.group(1))
        sur = m.group(2) == "S"
        if not 1 <= zona <= 60:
            return None, f"zona UTM inválida ({zona})"
        if re.search(r"1927|NAD\s?27", t) and not sur and zona <= 22:
            return f"EPSG:{26700 + zona}", f"UTM zona {zona} N, NAD27 (nombrados en el mapa)"
        if re.search(r"NAD\s?83|1983", t) and not sur and zona <= 23:
            return f"EPSG:{26900 + zona}", f"UTM zona {zona} N, NAD83 (nombrados en el mapa)"
        base = 32700 if sur else 32600
        return f"EPSG:{base + zona}", f"UTM zona {zona} {'S' if sur else 'N'}, WGS 84 (datum asumido si no se nombra)"
    return None, "el mapa no nombra un sistema de coordenadas planas reconocible"
