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


# Orígenes Gauss-Krüger de Colombia: (nombre, MAGNA-SIRGAS, Bogotá 1975, longitud de origen entera)
ZONAS_CO = {
    "oeste-oeste": ("Oeste Oeste", "EPSG:3114", None, 80),
    "oeste": ("Oeste", "EPSG:3115", "EPSG:21896", 77),
    "bogota": ("Bogotá", "EPSG:3116", "EPSG:21897", 74),
    "este-central": ("Este Central", "EPSG:3117", "EPSG:21898", 71),
    "este": ("Este", "EPSG:3118", "EPSG:21899", 68),
}
_CONTEXTO = r"(?:MAGNA|SIRGAS|ORIGEN|ZONA|PROYECCION|COORDENADAS|COLOMBIA|GAUSS)"


def _zonas_colombia(t: str) -> list[str]:
    """Claves de ZONAS_CO que el texto del mapa nombra (vacía si no nombra ninguna)."""
    t = t.replace("_", " ")
    zonas: list[str] = []
    # por la longitud de origen: 77°04'39" W, -74,0775…
    # (sin tildes, «77°04'39"» queda «7704'39»)
    for m in re.finditer(r"(?:ORIGEN|MERIDIANO|LONGITUD|CENTRAL)[^0-9]{0,30}-?\s?(\d{2})\s?(?:[°º]?\s?0?4\s?['’]|[°º]\s?0?4\b|[.,]0[78]\d)", t):
        for clave, (_, _, _, lon) in ZONAS_CO.items():
            if int(m.group(1)) == lon and clave not in zonas:
                zonas.append(clave)
    if zonas:
        return zonas
    ventana = _CONTEXTO + r"[^.:;]{0,40}?"
    if re.search(ventana + r"\bOESTE\W{0,3}OESTE\b", t):
        return ["oeste-oeste"]
    if re.search(ventana + r"(?<!O)\bESTE\W{0,3}ESTE\b", t):
        return ["este"]
    if re.search(ventana + r"\bESTE\W{0,3}CENTRAL\b", t):
        return ["este-central"]
    for clave in ("bogota", "oeste"):
        if re.search(ventana + rf"\b{clave.upper()}\b", t):
            zonas.append(clave)
    # «Falso Este = 1 000 000» no es una zona, y «Cra 7 Este» o «Tv 2 este» son direcciones
    if re.search(ventana + r"(?<!O)(?<!\d )(?<!\d)\bESTE\b(?!\s*[=:]?\s*1)", t):
        zonas += ["este-central", "este"]  # «origen Este» se usa para las dos: lo deciden los topónimos
    return zonas


def _datum_bogota(t: str) -> bool:
    return not re.search(r"MAGNA|SIRGAS", t) and bool(re.search(r"DATUM\W{0,3}BOGOTA|BOGOTA\W{0,3}1975", t))


def _codigo_zona(clave: str, t: str) -> str:
    nombre, magna, bogota75, _ = ZONAS_CO[clave]
    return bogota75 if _datum_bogota(t) and bogota75 else magna


def candidatos_planos(textos: list[Texto], pais: str | None) -> tuple[list[str], str]:
    """Sistemas planos posibles cuando el mapa no nombra uno solo.

    Devuelve (lista de EPSG, de dónde sale la lista). La lista se reduce después
    comparando con los topónimos del mapa; aquí solo se acota lo plausible.
    """
    t = _normalizar(textos)
    zonas = _zonas_colombia(t)
    if len(zonas) > 1:
        nombres = " o ".join(ZONAS_CO[z][0] for z in zonas)
        return [_codigo_zona(z, t) for z in zonas], f"el mapa nombra el origen de forma ambigua ({nombres})"
    if (pais or "").upper() == "CO" or re.search(r"MAGNA|SIRGAS|COLOMBIA", t):
        codigos = [_codigo_zona(z, t) for z in ZONAS_CO] + ["EPSG:9377"]
        return codigos, "el mapa no nombra su origen; se prueban los orígenes de Colombia"
    return [], "el mapa no nombra un sistema de coordenadas planas reconocible"


def sistema_plano(textos: list[Texto]) -> tuple[str | None, str]:
    """Devuelve (CRS plano o None, explicación)."""
    t = _normalizar(textos)
    if re.search(r"ORIGEN[\s_-]+(?:UNICO|NACIONAL)|CTM\s?-?12", t):  # ArcGIS: MAGNA_Colombia_Origen_Unico
        return "EPSG:9377", "el mapa nombra el origen nacional (CTM12)"
    # o sus parámetros: falso este 5 000 000 y factor de escala 0,9992 son solo del origen nacional
    if re.search(r"FALSO\W{0,3}ESTE\W{0,5}5[ .,]?000[ .,]?000\b", t) or \
            (re.search(r"\b0[.,]9992\b", t) and re.search(r"MAGNA|SIRGAS|COLOMBIA", t)):
        return "EPSG:9377", "el mapa da los parámetros del origen nacional (CTM12: falso este 5 000 000, factor 0,9992)"
    zonas = _zonas_colombia(t)
    if len(zonas) == 1:
        codigo = _codigo_zona(zonas[0], t)
        datum = "Bogotá 1975" if _datum_bogota(t) else "MAGNA-SIRGAS"
        return codigo, f"el mapa nombra el origen {ZONAS_CO[zonas[0]][0]}, {datum}"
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
