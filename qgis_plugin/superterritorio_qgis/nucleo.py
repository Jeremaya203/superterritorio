"""Lógica del plugin que no depende de Qt ni de QGIS.

Aquí vive lo que se puede probar con cualquier Python: encontrar el ejecutable
de `superterritorio`, armar el comando, limpiar el entorno del subproceso,
interpretar el JSON que devuelve y redactar el resumen para el panel.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

NOMBRE = "superterritorio"
COMANDO_INSTALAR = "pipx install git+https://github.com/Jeremaya203/superterritorio"
REPOSITORIO = "https://github.com/Jeremaya203/superterritorio"
DESCARGAS = REPOSITORIO + "/releases/latest"

EXT_IMAGEN = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".gif"}
EXT_ADMITIDAS = EXT_IMAGEN | {".pdf"}

METODOS = {
    "cuadricula-geografica": "cuadrícula geográfica",
    "cuadricula-plana": "cuadrícula plana",
    "toponimos": "topónimos",
}

# Variables que el Python de QGIS fija y que romperían el Python del CLI.
_VARIABLES_AJENAS = ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONEXECUTABLE",
                     "PYTHONUSERBASE", "VIRTUAL_ENV", "__PYVENV_LAUNCHER__")


# --- Ejecutable -------------------------------------------------------------

def _nombres(sistema: str | None = None) -> list[str]:
    return [NOMBRE + ".exe", NOMBRE] if (sistema or os.name) == "nt" else [NOMBRE]


def es_ejecutable(ruta: str | os.PathLike | None) -> bool:
    if not ruta:
        return False
    p = Path(ruta).expanduser()
    return p.is_file() and os.access(p, os.X_OK)


def localizar_ejecutable(ajuste: str | None = None, path: str | None = None,
                         home: str | os.PathLike | None = None,
                         sistema: str | None = None) -> str | None:
    """Ruta del CLI: ajuste guardado → PATH → ~/.local/bin (pipx). None si no está."""
    if es_ejecutable(ajuste):
        return str(Path(ajuste).expanduser())
    nombres = _nombres(sistema)
    for n in nombres:
        encontrado = shutil.which(n, path=path if path is not None else os.environ.get("PATH", ""))
        if encontrado:
            return encontrado
    base = Path(home).expanduser() if home else Path.home()
    for n in nombres:
        p = base / ".local" / "bin" / n
        if es_ejecutable(p):
            return str(p)
    return None


def entorno_limpio(entorno: dict[str, str] | None = None) -> dict[str, str]:
    """Copia del entorno sin las variables de Python de QGIS y con UTF-8 forzado."""
    env = dict(os.environ if entorno is None else entorno)
    for v in _VARIABLES_AJENAS:
        env.pop(v, None)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


# --- Comando ----------------------------------------------------------------

@dataclass
class Opciones:
    pais: str = ""
    crs: str = ""
    sin_toponimos: bool = False
    pagina: int = 1
    dpi: int = 0  # 0: el valor por defecto del CLI


# Datums que la persona puede indicar (los mismos nombres cortos que entiende `--datum`).
DATUMS = [
    ("wgs84", "WGS 84"), ("magna", "MAGNA-SIRGAS"), ("bogota", "Bogotá 1975"),
    ("nad27", "NAD27"), ("nad83", "NAD83"), ("puerto-rico", "Puerto Rico"),
]
ESCALA_MIN, ESCALA_MAX = 100, 50_000_000


@dataclass
class Ayuda:
    """Lo que la persona completa tras un resultado («Ayúdame a afinar»)."""

    escala: int = 0  # 0: no la indicó
    datum: str = ""  # nombre corto (magna, nad27…) o código EPSG geográfico
    crs: str = ""
    pais: str = ""
    excluir: list[tuple[str, float, float]] = field(default_factory=list)

    def vacia(self) -> bool:
        return not (self.escala or self.datum or self.crs or self.pais or self.excluir)


def combinar(anterior: Ayuda | None, nueva: Ayuda) -> Ayuda:
    """Lo nuevo manda; lo que no se vuelve a indicar se conserva; los descartes se acumulan."""
    a = anterior or Ayuda()
    excluir = list(a.excluir) + [x for x in nueva.excluir if x not in a.excluir]
    return Ayuda(escala=nueva.escala or a.escala, datum=nueva.datum.strip() or a.datum,
                 crs=nueva.crs.strip() or a.crs, pais=nueva.pais.strip().upper() or a.pais, excluir=excluir)


def _epsg(codigo: str) -> str:
    codigo = codigo.strip()
    return f"EPSG:{codigo}" if codigo.isdigit() else codigo


def es_pdf(mapa: str | os.PathLike) -> bool:
    return Path(mapa).suffix.lower() == ".pdf"


def admitido(mapa: str | os.PathLike) -> bool:
    return Path(mapa).suffix.lower() in EXT_ADMITIDAS


def carpeta_salida_por_defecto(mapa: str | os.PathLike) -> Path:
    """Una subcarpeta junto al mapa, para no regar archivos al lado del original."""
    return Path(mapa).parent / NOMBRE


def construir_comando(ejecutable: str, mapa: str | os.PathLike, salida: str | os.PathLike,
                      opciones: Opciones | None = None, ayuda: Ayuda | None = None) -> list[str]:
    o = opciones or Opciones()
    h = ayuda or Ayuda()
    cmd = [ejecutable, "ubicar", str(mapa), "-o", str(salida), "--json"]
    pais = (h.pais or o.pais).strip().upper()  # lo indicado tras el resultado manda sobre las Opciones
    if pais:
        cmd += ["--pais", pais]
    crs = _epsg(h.crs or o.crs)
    if crs:
        cmd += ["--crs", crs]
    if h.escala:
        cmd += ["--escala", str(int(h.escala))]
    if h.datum.strip():
        datum = h.datum.strip()
        cmd += ["--datum", datum if datum.lower() in dict(DATUMS) else _epsg(datum)]
    # con «=», un texto que empieza por «-» (p. ej. «-74.5») no se confunde con una opción
    cmd += [f"--excluir={t}@{c:.1f},{f:.1f}" for t, c, f in h.excluir]
    if o.sin_toponimos:
        cmd.append("--sin-toponimos")
    if es_pdf(mapa):
        cmd += ["--pagina", str(max(1, int(o.pagina)))]
        if o.dpi:
            cmd += ["--dpi", str(int(o.dpi))]
    return cmd


def ruta_de_capa(fuente: str) -> str:
    """Ruta de archivo de la fuente de una capa GDAL («ruta|layername=…» → «ruta»)."""
    return fuente.split("|", 1)[0].strip()


# --- Resultado --------------------------------------------------------------

@dataclass
class Punto:
    columna: float
    fila: float
    eje: str | None
    valor: str
    texto: str
    usado: bool
    residuo_m: float | None
    motivo: str


@dataclass
class Resultado:
    estado: str  # "ubicado", "abstencion" o "error"
    metodo: str | None = None
    crs: str | None = None
    geotransform: tuple[float, ...] | None = None
    error_medio_m: float | None = None
    error_px: float | None = None
    escala: int | None = None
    aptitud: str | None = None
    aptitud_texto: str = ""
    motivos: list[str] = field(default_factory=list)
    puntos: list[Punto] = field(default_factory=list)
    archivos: list[str] = field(default_factory=list)
    entrada: str | None = None
    ancho: int = 0
    alto: int = 0
    segundos: float = 0.0
    codigo: int | None = None
    preguntas: list[str] = field(default_factory=list)  # "escala", "datum", "crs", "pais"
    indicado: list[str] = field(default_factory=list)  # lo que indicó la persona, ya redactado

    @property
    def ubicado(self) -> bool:
        return self.estado == "ubicado" and self.geotransform is not None and bool(self.crs)

    def archivo(self, sufijo: str) -> str | None:
        """Primer archivo de salida que termina en `sufijo` (p. ej. «.html», «.points»)."""
        for f in self.archivos:
            if f.lower().endswith(sufijo.lower()):
                return f
        return None


def _ultimo_json(texto: str) -> dict | None:
    for linea in reversed(texto.strip().splitlines()):
        linea = linea.strip()
        if linea.startswith("{") and linea.endswith("}"):
            try:
                d = json.loads(linea)
            except ValueError:
                continue
            if isinstance(d, dict) and "estado" in d:
                return d
    return None


def _valor(v) -> str:
    if isinstance(v, (list, tuple)) and len(v) == 2:
        return f"{float(v[0]):.5f}, {float(v[1]):.5f}"
    try:
        return f"{float(v):.6f}"
    except (TypeError, ValueError):
        return str(v)


def desde_dict(d: dict, codigo: int | None = None) -> Resultado:
    puntos = []
    for p in d.get("puntos") or []:
        r = p.get("residuo")
        puntos.append(Punto(
            columna=float(p.get("columna", 0)), fila=float(p.get("fila", 0)), eje=p.get("eje"),
            valor=_valor(p.get("valor_mapa")), texto=str(p.get("origen", "")),
            usado=bool(p.get("usado", False)), residuo_m=None if r is None else abs(float(r)),
            motivo=str(p.get("motivo") or "")))
    gt = d.get("geotransform")
    return Resultado(
        estado=str(d.get("estado", "error")), metodo=d.get("metodo"), crs=d.get("crs"),
        geotransform=tuple(float(x) for x in gt) if gt else None,
        error_medio_m=d.get("error_medio_m"),
        error_px=None if d.get("error_px") is None else float(d["error_px"]),
        escala=None if d.get("escala") is None else int(d["escala"]),
        aptitud=d.get("aptitud"), aptitud_texto=str(d.get("aptitud_texto") or ""), motivos=[str(m) for m in d.get("motivos") or []],
        puntos=puntos, archivos=[str(a) for a in d.get("archivos") or []], entrada=d.get("entrada"),
        ancho=int(d.get("ancho") or 0), alto=int(d.get("alto") or 0),
        segundos=float(d.get("segundos") or 0.0), codigo=codigo,
        preguntas=[str(q) for q in d.get("preguntas") or [] if q in PREGUNTAS],
        indicado=[str(x) for x in d.get("indicado") or []])


def interpretar_salida(stdout: str, codigo: int | None, stderr: str = "") -> Resultado:
    """Convierte lo que imprimió `superterritorio ubicar --json` en un Resultado."""
    d = _ultimo_json(stdout or "")
    if d is not None:
        return desde_dict(d, codigo)
    cola = [l for l in (stderr or "").strip().splitlines() if l.strip()][-6:]
    if codigo is not None and "--json" in (stderr or "") and "unrecognized" in (stderr or ""):
        motivo = ("Tu versión de superterritorio no entiende --json. Actualízala con: "
                  "pipx upgrade superterritorio")
    else:
        motivo = f"superterritorio terminó con el código {codigo} sin entregar un resultado legible."
    return Resultado("error", motivos=[motivo] + cola, codigo=codigo)


# --- Geometría ----------------------------------------------------------------

def pixel_a_mapa(gt, columna: float, fila: float) -> tuple[float, float]:
    g0, g1, g2, g3, g4, g5 = gt
    return g0 + columna * g1 + fila * g2, g3 + columna * g4 + fila * g5


def extension(gt, ancho: int, alto: int) -> tuple[float, float, float, float]:
    """(xmin, ymin, xmax, ymax) de las cuatro esquinas de la imagen."""
    esquinas = [pixel_a_mapa(gt, c, f) for c, f in ((0, 0), (ancho, 0), (0, alto), (ancho, alto))]
    xs = [p[0] for p in esquinas]
    ys = [p[1] for p in esquinas]
    return min(xs), min(ys), max(xs), max(ys)


def preparar_imagen(res: Resultado, mapa: str | os.PathLike, salida: str | os.PathLike) -> Path:
    """La imagen que debe abrirse ya ubicada.

    Si el CLI escribió el GeoTIFF, ese es: lleva la georreferencia dentro. Con un CLI
    anterior, sin GeoTIFF: para un PDF, la página guardada como PNG; para una imagen,
    se copia a la carpeta de salida junto a su world file (el original no se toca).
    """
    mapa, salida = Path(mapa), Path(salida)
    tif = res.archivo("-georreferenciado.tif")
    if tif and Path(tif).exists():
        return Path(tif)
    if es_pdf(mapa):
        png = res.archivo(".png")
        return Path(png) if png else salida / (mapa.stem + ".png")
    destino = salida / mapa.name
    if destino.resolve() != mapa.resolve():
        shutil.copy2(mapa, destino)
    return destino


# --- Textos para el panel ---------------------------------------------------------

def _metros(v: float) -> str:
    return f"{v:,.1f}".replace(",", " ").replace(".", ",") + " m"


APTITUDES = {
    "visualizar": "visualizar",
    "superponer": "superponer",
    "verificar": "cumple NMAS; verifica antes de medir",
}


PREGUNTAS = {
    "escala": "Escala del mapa",
    "datum": "Datum de la cuadrícula",
    "crs": "Sistema (CRS)",
    "pais": "País del mapa",
}


def texto_indicado(res: Resultado) -> str:
    """«escala 1:250 000 · datum NAD27»: lo que indicó la persona, sin repetir «por ti»."""
    limpio = [re.sub(r"\s*\(indicad[oa] por ti\)", "", x).removesuffix(" por ti") for x in res.indicado]
    return " · ".join(limpio)


def resumen(res: Resultado) -> list[tuple[str, str]]:
    """Pares (etiqueta, valor) para mostrar un resultado ubicado."""
    usados = sum(p.usado for p in res.puntos)
    filas = [
        ("Método", METODOS.get(res.metodo or "", res.metodo or "—")),
        ("Sistema", res.crs or "—"),
        ("Error medio", (_metros(res.error_medio_m) if res.error_medio_m is not None else "—")
         + (f" ({res.error_px:.1f} px)".replace(".", ",") if res.error_px is not None else "")),
        ("Puntos", f"{usados} usados, {len(res.puntos) - usados} descartados"),
    ]
    if res.escala:
        filas.append(("Escala", f"1:{res.escala:,}".replace(",", " ")))
    if res.aptitud:
        filas.append(("Sirve para", APTITUDES.get(res.aptitud, res.aptitud)))
    if res.segundos:
        filas.append(("Tiempo", f"{res.segundos:.0f} s"))
    return filas


def sugerencias(res: Resultado, opciones: Opciones | None, mapa: str | os.PathLike | None = None) -> list[str]:
    """Qué probar cuando la herramienta se abstiene."""
    o = opciones or Opciones()
    texto = " ".join(res.motivos).lower()
    s: list[str] = []
    # lo que se pregunta en «Ayúdame a afinar» no se repite aquí
    if ("--crs" in texto or "sistema de coordenadas" in texto) and not o.crs and "crs" not in res.preguntas:
        s.append("Si el mapa usa coordenadas planas y no dice su sistema, indícalo en Opciones › CRS "
                 "(p. ej. EPSG:9377 para el origen nacional de Colombia).")
    if not o.pais and not o.sin_toponimos and "pais" not in res.preguntas:
        s.append("Si el mapa no tiene cuadrícula, indica el país en Opciones (p. ej. CO): "
                 "los topónimos se buscan con más precisión.")
    if o.sin_toponimos:
        s.append("Quita «Solo cuadrícula» para que también intente con los nombres de lugares.")
    if mapa is not None and es_pdf(mapa):
        s.append("Sube la resolución del PDF (dpi 300 o más) o revisa que la página sea la correcta.")
    s.append("Usa una imagen más nítida o recórtala dejando el margen con las coordenadas.")
    s.append("Si aun así no se ubica, georreferéncialo a mano en el Georreferenciador de QGIS.")
    return s
