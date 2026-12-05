"""Servidor local de la interfaz gráfica (solo stdlib, solo 127.0.0.1).

Flujo: el navegador sube el mapa (`POST /api/ubicar`, multipart) y recibe el
id de un trabajo; consulta su etapa (`GET /api/trabajo/<id>`) mientras se lee
el texto y se ajusta; al terminar, el mismo JSON trae el resultado y los
enlaces de descarga. Si la persona completa lo que la máquina no pudo leer
(escala, datum, sistema, país) o descarta puntos, `POST /api/reubicar/<id>`
(JSON) vuelve a ajustar con los textos ya leídos, sin repetir el OCR. Todo queda en un directorio temporal que se borra al
cerrar. Nada sale del equipo: las teselas del mapa base las pide el navegador.
"""

from __future__ import annotations

import io
import json
import math
import re
import shutil
import sys
import tempfile
import threading
import time
import traceback
import unicodedata
import uuid
import webbrowser
import zipfile
from dataclasses import dataclass, field
from email.message import Message
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import numpy as np
from PIL import Image, UnidentifiedImageError

from .. import imagen, ocr, salidas
from ..crs import DATUMS, datum_indicado
from ..modelos import Resultado, Texto
from ..ubicar import ubicar_imagen

ESTATICO = Path(__file__).parent / "estatico"
MAX_SUBIDA = 200 * 1024 * 1024
LADO_SUPERPOSICION = 2048
LADO_VISTA = 1600
EXTENSIONES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".gif", ".bmp", ".webp", ".pdf"}
TRABAJOS_MAX = 30  # los más viejos se borran
MAX_AYUDA = 256 * 1024  # cuerpo JSON de /api/reubicar
MAX_EXCLUIR = 500

_NOMBRE = re.compile(r"^[\w\-][\w.\-]{0,159}$")
_ID = re.compile(r"^[0-9a-f]{32}$")
_PAIS = re.compile(r"^[A-Z]{2}$")

_TIPOS = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8", ".zip": "application/zip",
    ".tif": "image/tiff", ".tiff": "image/tiff", ".gif": "image/gif", ".bmp": "image/bmp",
    ".webp": "image/webp", ".pdf": "application/pdf", ".xml": "application/xml",
}

METODOS = {
    "cuadricula-geografica": "Por la cuadrícula geográfica del margen (latitud y longitud).",
    "cuadricula-plana": "Por la cuadrícula de coordenadas planas del margen.",
    "toponimos": "Por los nombres de lugares que aparecen en el mapa.",
}

_CSP = ("default-src 'self'; img-src 'self' data: blob: https://tile.openstreetmap.org https://*.tile.openstreetmap.org; "
        "style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; "
        "font-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


# ---------------------------------------------------------------- trabajos

@dataclass
class Trabajo:
    id: str
    carpeta: Path
    nombre: str  # nombre original, solo para mostrar
    etapa: str = "en-cola"  # en-cola, cargando, leyendo, ajustando, listo, error
    vista: bool = False
    resultado: dict | None = None
    error: str | None = None
    creado: float = field(default_factory=time.monotonic)
    # para volver a ubicar sin repetir el OCR
    entrada: Path | None = None
    op: dict = field(default_factory=dict)
    textos: list[Texto] | None = None
    ayuda: dict = field(default_factory=dict)  # lo último que indicó la persona
    version: int = 0
    rehaciendo: threading.Lock = field(default_factory=threading.Lock)  # un recálculo a la vez por trabajo

    def estado(self) -> dict:
        d = {"id": self.id, "nombre": self.nombre, "etapa": self.etapa,
             "segundos": round(time.monotonic() - self.creado, 1)}
        if self.vista:
            d["vista"] = f"/api/interno/{self.id}/vista.jpg"
        if self.resultado is not None:
            d["resultado"] = self.resultado
        if self.error:
            d["error"] = self.error
        return d


class Almacen:
    """Trabajos de la sesión, en un directorio temporal propio."""

    def __init__(self, raiz: Path | None = None) -> None:
        self._tmp = None if raiz else tempfile.TemporaryDirectory(prefix="superterritorio-")
        self.raiz = Path(raiz or self._tmp.name)
        self.trabajos: dict[str, Trabajo] = {}
        self.cerrojo = threading.Lock()
        self.turno = threading.Lock()  # un mapa a la vez: el OCR ya usa todos los núcleos

    def nuevo(self, nombre: str) -> Trabajo:
        t = Trabajo(uuid.uuid4().hex, Path(), nombre)
        t.carpeta = self.raiz / t.id
        (t.carpeta / "interno").mkdir(parents=True)
        with self.cerrojo:
            self.trabajos[t.id] = t
            viejos = sorted(self.trabajos.values(), key=lambda x: x.creado)[:-TRABAJOS_MAX]
            for v in viejos:
                if v.etapa in ("listo", "error"):
                    self.trabajos.pop(v.id, None)
                    shutil.rmtree(v.carpeta, ignore_errors=True)
        return t

    def get(self, id_: str) -> Trabajo | None:
        if not _ID.match(id_ or ""):
            return None
        with self.cerrojo:
            return self.trabajos.get(id_)

    def cerrar(self) -> None:
        if self._tmp is not None:
            self._tmp.cleanup()


def nombre_seguro(nombre: str) -> tuple[str, str]:
    """(raíz, extensión) seguras para guardar en disco a partir del nombre que mandó el navegador."""
    nombre = unicodedata.normalize("NFC", Path(nombre.replace("\\", "/")).name)
    raiz, ext = Path(nombre).stem, Path(nombre).suffix.lower()
    raiz = re.sub(r"[^\w\-]+", "-", raiz).strip("-_.")[:80] or "mapa"
    return raiz, ext


def procesar(alm: Almacen, t: Trabajo, entrada: Path, op: dict) -> None:
    with alm.turno:
        t0 = time.perf_counter()
        try:
            t.etapa = "cargando"
            img = imagen.cargar(entrada, op["pagina"], op["dpi"])
            _vista(img, t.carpeta / "interno" / "vista.jpg")
            t.vista = True
            t.etapa = "leyendo"
            textos = ocr.leer_por_mosaicos(img, ocr.motor(op["ocr"]))
            t.etapa = "ajustando"
            res = ubicar_imagen(img, op["ocr"], op["crs"], op["pais"], op["toponimos"], textos=textos,
                                dpi=op["dpi"] if entrada.suffix.lower() == ".pdf" else None)
            res.segundos = time.perf_counter() - t0
            t.entrada, t.op, t.textos = entrada, op, textos
            np.save(t.carpeta / "interno" / "imagen.npy", img)
            t.resultado = publicar(t, res, img)
            t.etapa = "listo"
        except (UnidentifiedImageError, Image.DecompressionBombError):
            t.error = "No pude abrir el archivo como imagen. Prueba con PNG, JPEG, TIFF o PDF."
            t.etapa = "error"
        except ValueError as e:
            t.error = str(e)
            t.etapa = "error"
        except Exception as e:  # noqa: BLE001 — la interfaz debe decir algo, no colgarse
            traceback.print_exc(file=sys.stderr)
            t.error = f"Algo falló al procesar el mapa ({type(e).__name__}: {e})."
            t.etapa = "error"


def publicar(t: Trabajo, res: Resultado, img: np.ndarray) -> dict:
    """Escribe las salidas del trabajo (reemplazando las anteriores) y devuelve el resumen JSON."""
    entrada = t.entrada
    nueva = t.carpeta / "salida.nueva"
    shutil.rmtree(nueva, ignore_errors=True)
    salidas.escribir(res, img, entrada, nueva)
    imagenes = [p for p in nueva.iterdir() if p.stem == entrada.stem and p.suffix.lower() in EXTENSIONES]
    if not imagenes and entrada.suffix.lower() != ".pdf":
        shutil.copy2(entrada, nueva / entrada.name)
    elif not imagenes:  # PDF sin ubicar: se entrega la página rasterizada
        Image.fromarray(img).save(nueva / f"{entrada.stem}.png")
    sobre = None
    png = t.carpeta / "interno" / "superposicion.png"
    if res.estado == "ubicado":
        sobre = superposicion(res, img, png)
    else:
        png.unlink(missing_ok=True)
    # se reemplaza la carpeta entera: si el nuevo resultado es una abstención no quedan world files viejos
    salida, vieja = t.carpeta / "salida", t.carpeta / "salida.vieja"
    shutil.rmtree(vieja, ignore_errors=True)
    if salida.exists():
        salida.rename(vieja)
    nueva.rename(salida)
    shutil.rmtree(vieja, ignore_errors=True)
    t.version += 1
    return resumen(t, res, img, salida, sobre, {**t.op, **{k: v for k, v in t.ayuda.items() if k in ("crs", "pais")}})


def ayuda_valida(datos) -> dict:
    """Valida lo que la persona indica en «Ayúdame a afinar». Lanza ValueError con un mensaje para ella."""
    if not isinstance(datos, dict):
        raise ValueError("Se esperaba un objeto JSON.")
    desconocidas = set(datos) - {"escala", "datum", "crs", "pais", "excluir"}
    if desconocidas:
        raise ValueError(f"Campo desconocido: {sorted(desconocidas)[0]}.")
    a: dict = {}

    def texto(k: str, largo: int = 120) -> str | None:
        v = datos.get(k)
        if v is None or v == "":
            return None
        if not isinstance(v, str) or len(v) > largo:
            raise ValueError(f"«{k}» no es válido.")
        return v.strip() or None

    if "escala" in datos:
        v = datos["escala"]
        if v is None or v == "":
            a["escala"] = None
        elif isinstance(v, bool) or not isinstance(v, int) or not 100 <= v <= 50_000_000:
            raise ValueError("La escala va como el número después de «1:», entre 100 y 50 000 000 "
                             "(por ejemplo 25000).")
        else:
            a["escala"] = v
    if "datum" in datos:
        v = texto("datum")
        if v is None:
            a["datum"] = None
        else:
            try:
                a["datum"] = datum_indicado(v)
            except Exception:  # noqa: BLE001
                raise ValueError(f"No reconozco el datum «{v}». Elige uno de la lista o escribe un código "
                                 "EPSG geográfico (por ejemplo EPSG:4686).") from None
    if "crs" in datos:
        v = texto("crs")
        if v is not None:
            from pyproj import CRS

            try:
                CRS.from_user_input(v)
            except Exception:  # noqa: BLE001
                raise ValueError(f"No reconozco el sistema de coordenadas «{v}». "
                                 "Prueba con un código EPSG, por ejemplo EPSG:9377.") from None
        a["crs"] = v
    if "pais" in datos:
        v = texto("pais", 8)
        v = v.upper() if v else None
        if v and not _PAIS.match(v):
            raise ValueError("El país va como código de dos letras (por ejemplo CO).")
        a["pais"] = v
    if "excluir" in datos:
        v = datos["excluir"]
        if v is None:
            v = []
        if not isinstance(v, list) or len(v) > MAX_EXCLUIR:
            raise ValueError(f"«excluir» va como una lista de hasta {MAX_EXCLUIR} puntos.")
        excluir = []
        for x in v:
            if (not isinstance(x, list) or len(x) != 3 or not isinstance(x[0], str) or len(x[0]) > 200
                    or not all(isinstance(n, (int, float)) and not isinstance(n, bool) and math.isfinite(n)
                               for n in x[1:])):
                raise ValueError("Cada punto a descartar va como [texto, columna, fila].")
            excluir.append((x[0], float(x[1]), float(x[2])))
        a["excluir"] = excluir
    return a


def reubicar(t: Trabajo, nueva: dict) -> dict:
    """Vuelve a ubicar con los textos ya leídos y lo que indicó la persona (sin OCR)."""
    with t.rehaciendo:
        ayuda = {**t.ayuda, **nueva}
        t0 = time.perf_counter()
        img = np.load(t.carpeta / "interno" / "imagen.npy")
        op = t.op
        res = ubicar_imagen(img, op["ocr"], ayuda.get("crs") or op["crs"], ayuda.get("pais") or op["pais"],
                            op["toponimos"], textos=t.textos, escala=ayuda.get("escala"),
                            datum=ayuda.get("datum"), excluir=ayuda.get("excluir") or None,
                            dpi=op["dpi"] if t.entrada.suffix.lower() == ".pdf" else None)
        res.segundos = time.perf_counter() - t0
        t.ayuda = ayuda
        t.resultado = publicar(t, res, img)
        return t.estado()


def _vista(img: np.ndarray, destino: Path) -> None:
    im = Image.fromarray(img)
    im.thumbnail((LADO_VISTA, LADO_VISTA), Image.Resampling.LANCZOS)
    im.save(destino, "JPEG", quality=82)


# ------------------------------------------------- remuestreo a Web Mercator

MARGEN_VENTANA = 0.02  # fracción de la imagen que se deja alrededor de los puntos usados


def ventana_del_mapa(res: Resultado, ancho: int, alto: int) -> tuple[float, float, float, float]:
    """Parte de la imagen que corresponde al mapa ubicado: (col_min, col_max, fila_min, fila_max).

    Con cuadrícula, las etiquetas usadas rodean el marco del mapa principal: lo que queda
    lejos de ellas (cartelas, mapas de localización, leyendas) tiene otra escala y otra
    ubicación, y dibujarlo con la georreferencia del principal lo pondría donde no es.
    Con topónimos (los nombres están dentro del mapa) o pocos puntos, la imagen entera."""
    usados = [p for p in res.puntos if p.usado]
    if not res.metodo.startswith("cuadricula") or len(usados) < 4:
        return 0.0, float(ancho), 0.0, float(alto)
    cs = [p.columna for p in usados]
    fs = [p.fila for p in usados]
    mc, mf = MARGEN_VENTANA * ancho, MARGEN_VENTANA * alto
    c0, c1 = max(0.0, min(cs) - mc), min(float(ancho), max(cs) + mc)
    f0, f1 = max(0.0, min(fs) - mf), min(float(alto), max(fs) + mf)
    if (c1 - c0) < 0.2 * ancho or (f1 - f0) < 0.2 * alto:  # puntos en una sola franja: no se recorta
        return 0.0, float(ancho), 0.0, float(alto)
    return c0, c1, f0, f1


def superposicion(res: Resultado, img: np.ndarray, destino: Path) -> dict | None:
    """PNG de la imagen remuestreada a Web Mercator (vecino más cercano, transparente
    fuera del mapa) y sus límites en grados, para ponerlo con un imageOverlay."""
    from pyproj import Transformer

    alto, ancho = img.shape[:2]
    g0, g1, g2, g3, g4, g5 = res.geotransform
    c_min, c_max, f_min, f_max = ventana_del_mapa(res, ancho, alto)
    a_merc = Transformer.from_crs(res.crs, "EPSG:3857", always_xy=True)
    de_merc = Transformer.from_crs("EPSG:3857", res.crs, always_xy=True)
    a_geo = Transformer.from_crs("EPSG:3857", "EPSG:4326", always_xy=True)

    t = np.linspace(0.0, 1.0, 65)
    an, al = c_max - c_min, f_max - f_min
    cols = c_min + np.concatenate([t * an, np.full_like(t, an), (1 - t) * an, np.zeros_like(t)])
    filas = f_min + np.concatenate([np.zeros_like(t), t * al, np.full_like(t, al), (1 - t) * al])
    mx, my = a_merc.transform(g0 + cols * g1 + filas * g2, g3 + cols * g4 + filas * g5)
    mx, my = np.asarray(mx), np.asarray(my)
    if not (np.all(np.isfinite(mx)) and np.all(np.isfinite(my))):
        return None
    lim = 20037508.342789244
    x0, x1 = float(mx.min()), float(mx.max())
    y0, y1 = float(max(my.min(), -lim)), float(min(my.max(), lim))
    if x1 <= x0 or y1 <= y0:
        return None

    lado = min(LADO_SUPERPOSICION, max(ancho, alto))
    escala = max(x1 - x0, y1 - y0) / lado
    w, h = max(1, round((x1 - x0) / escala)), max(1, round((y1 - y0) / escala))

    # Si cada píxel de salida cubre varios de la imagen, se reduce antes (promedio por
    # bloques) para que el vecino más cercano no produzca moiré en hojas escaneadas.
    px_merc = math.hypot(mx[64] - mx[0], my[64] - my[0]) / an  # lado superior
    factor = max(1, int(escala / px_merc)) if px_merc > 0 else 1
    fuente = img
    if factor > 1:
        fuente = np.asarray(Image.fromarray(img).resize(
            (max(1, ancho // factor), max(1, alto // factor)), Image.Resampling.BOX))
    fa, fw = fuente.shape[0] / alto, fuente.shape[1] / ancho

    xs = x0 + (np.arange(w) + 0.5) * escala
    ys = y1 - (np.arange(h) + 0.5) * escala
    gx, gy = np.meshgrid(xs, ys)
    X, Y = de_merc.transform(gx.ravel(), gy.ravel())
    X, Y = np.asarray(X).reshape(h, w), np.asarray(Y).reshape(h, w)
    det = g1 * g5 - g2 * g4
    dx, dy = X - g0, Y - g3
    c = (g5 * dx - g2 * dy) / det
    f = (-g4 * dx + g1 * dy) / det
    dentro = np.isfinite(c) & np.isfinite(f) & (c >= c_min) & (c < c_max) & (f >= f_min) & (f < f_max)
    ci = np.clip(np.nan_to_num(c * fw), 0, fuente.shape[1] - 1).astype(np.intp)
    fi = np.clip(np.nan_to_num(f * fa), 0, fuente.shape[0] - 1).astype(np.intp)
    rgba = np.zeros((h, w, 4), np.uint8)
    rgba[..., :3] = fuente[fi, ci]
    rgba[..., 3] = np.where(dentro, 255, 0)
    Image.fromarray(rgba, "RGBA").save(destino, compress_level=6)

    lon0, lat0 = a_geo.transform(x0, y0)
    lon1, lat1 = a_geo.transform(x1, y1)
    return {"limites": [[lat0, lon0], [lat1, lon1]], "ancho": w, "alto": h}


# ------------------------------------------------------------ resumen JSON

_PARA = [
    (re.compile(r"\.(pgw|jgw|tfw|gfw)$"), "World file: QGIS y GDAL ubican la imagen al abrirla"),
    (re.compile(r"\.prj$"), "Sistema de coordenadas (formato ESRI)"),
    (re.compile(r"\.aux\.xml$"), "Sistema de coordenadas para GDAL y QGIS"),
    (re.compile(r"\.points$"), "Puntos de control para el georreferenciador de QGIS"),
    (re.compile(r"\.html$"), "Reporte con cada punto usado o descartado"),
    (re.compile(r"\.json$"), "El mismo resultado, para máquinas"),
    (re.compile(r"\.(png|jpe?g|tiff?|gif|bmp|webp)$"), "La imagen del mapa"),
]


def _para(nombre: str) -> str:
    for patron, texto in _PARA:
        if patron.search(nombre.lower()):
            return texto
    return ""


def en_llano(m: str) -> str:
    """Los motivos del núcleo hablan en términos de la línea de comandos; aquí, de la interfaz."""
    m = re.sub(r"Indica el sistema con --crs \(por ejemplo --crs ([^)]+)\)",
               r"Indícalo en Opciones, en «Sistema de coordenadas» (por ejemplo \1)", m)
    return m.replace("--crs", "«Sistema de coordenadas» (en Opciones)")


def sugerencias(res: Resultado, op: dict) -> list[str]:
    """Qué probar tras una abstención. Lo que se puede indicar en «Ayúdame a afinar»
    (sistema, país) no se repite aquí."""
    if res.estado == "ubicado":
        return []
    texto = " ".join(res.motivos)
    s = []
    if "--crs" in texto and not op["crs"] and "crs" not in res.preguntas:
        s.append("Indica el sistema de coordenadas del mapa en Opciones (por ejemplo EPSG:9377 para el origen "
                 "nacional de Colombia, o EPSG:32618 para UTM 18 N).")
    if op["toponimos"] and not op["pais"] and "pais" not in res.preguntas:
        s.append("Indica el país en Opciones: el nomenclátor de un país tiene muchos más lugares que la lista "
                 "mundial de ciudades.")
    if not op["toponimos"]:
        s.append("Activa los topónimos: si el mapa no tiene cuadrícula, los nombres de lugares pueden bastar.")
    if res.textos_leidos < 5:
        s.append("Se leyó muy poco texto. Si es un PDF, sube la resolución (dpi); si es una foto, prueba con un "
                 "escaneo más nítido.")
    s.append("Si el mapa es de una ciudad con nombres de barrios o calles, es normal que no alcance: esos nombres "
             "no están en GeoNames.")
    return s


def resumen(t: Trabajo, res: Resultado, img: np.ndarray, salida: Path, sobre: dict | None, op: dict) -> dict:
    from pyproj import CRS, Transformer

    alto, ancho = img.shape[:2]
    puntos = []
    a_geo = None
    if res.estado == "ubicado" and res.geotransform:
        a_geo = Transformer.from_crs(res.crs, "EPSG:4326", always_xy=True)
    for p in res.puntos:
        d = {"col": round(p.columna, 1), "fila": round(p.fila, 1), "texto": p.origen, "usado": p.usado,
             "eje": p.eje, "residuo_m": None if p.residuo is None else abs(float(p.residuo)), "motivo": p.motivo}
        if a_geo is not None:
            g0, g1, g2, g3, g4, g5 = res.geotransform
            lon, lat = a_geo.transform(g0 + p.columna * g1 + p.fila * g2, g3 + p.columna * g4 + p.fila * g5)
            if math.isfinite(lon) and math.isfinite(lat):
                d["lat"], d["lon"] = lat, lon
        puntos.append(d)
    crs_nombre = crs_corto = None
    if res.crs:
        try:
            c = CRS.from_user_input(res.crs)
            crs_nombre = c.name
            autoridad = c.to_authority()
            # un CRS a la medida (transversa de Mercator local) va completo en el .prj
            crs_corto = ":".join(autoridad) if autoridad else "a la medida (WKT en el .prj)"
        except Exception:  # noqa: BLE001
            crs_nombre = None
    archivos = sorted(salida.iterdir(), key=lambda p: (p.suffix.lower() in EXTENSIONES, p.name))
    return {
        "estado": res.estado,
        "metodo": res.metodo,
        "metodo_llano": METODOS.get(res.metodo or "", None),
        "crs": crs_corto or res.crs,
        "crs_nombre": crs_nombre,
        "error_medio_m": res.error_medio_m,
        "error_px": res.error_px,
        "pixel_m": res.pixel_m,
        "escala": res.escala,
        "tolerancia_nmas_m": res.tolerancia_nmas_m,
        "aptitud": res.aptitud,
        "aptitud_texto": res.aptitud_texto,
        "usados": sum(p.usado for p in res.puntos),
        "descartados": sum(not p.usado for p in res.puntos),
        "textos_leidos": res.textos_leidos,
        "segundos": round(res.segundos, 1),
        "ancho": ancho,
        "alto": alto,
        "motivos": [en_llano(m) for m in res.motivos],
        "sugerencias": sugerencias(res, op),
        # vale la pena volver a Opciones (repite el OCR) solo si algo de allá puede cambiar el resultado
        "reabrir_opciones": res.estado != "ubicado" and (not op["toponimos"] or res.textos_leidos < 5),
        "preguntas": list(res.preguntas),
        "indicado": list(res.indicado),
        "ayuda": {k: (v if k != "excluir" else [list(x) for x in v]) for k, v in t.ayuda.items() if v},
        "puntos": puntos,
        "vista": f"/api/interno/{t.id}/vista.jpg",
        # ?v= evita que el navegador reutilice la superposición anterior tras volver a ubicar
        "superposicion": None if sobre is None else {
            **sobre, "url": f"/api/interno/{t.id}/superposicion.png?v={t.version}"},
        "archivos": [{"nombre": p.name, "bytes": p.stat().st_size, "para": _para(p.name),
                      "url": f"/api/resultado/{t.id}/{p.name}"} for p in archivos],
        "zip": f"/api/resultado/{t.id}.zip",
    }


# ------------------------------------------------------------- multipart

def leer_multipart(cuerpo: bytes, tipo: str) -> dict[str, tuple[str | None, bytes]]:
    """{campo: (nombre de archivo o None, bytes)}. Suficiente para lo que manda el navegador."""
    m = Message()
    m["content-type"] = tipo
    limite = m.get_param("boundary")
    if not limite or m.get_content_type() != "multipart/form-data":
        raise ValueError("Se esperaba multipart/form-data.")
    sep = b"--" + str(limite).encode("latin-1")
    campos: dict[str, tuple[str | None, bytes]] = {}
    for parte in cuerpo.split(sep)[1:]:
        if parte.startswith(b"--"):
            break
        cab, _, datos = parte.partition(b"\r\n\r\n")
        if datos.endswith(b"\r\n"):
            datos = datos[:-2]
        h = Message()
        for linea in cab.decode("utf-8", "replace").split("\r\n"):
            if ":" in linea:
                k, v = linea.split(":", 1)
                h[k.strip()] = v.strip()
        nombre = h.get_param("name", header="content-disposition")
        if not nombre:
            continue
        archivo = h.get_param("filename", header="content-disposition")
        if isinstance(archivo, tuple):  # filename*=utf-8''...
            archivo = unquote(archivo[2])
        campos[str(nombre)] = (None if archivo is None else str(archivo), datos)
    return campos


def opciones(campos: dict) -> dict:
    def texto(k: str) -> str:
        return campos.get(k, (None, b""))[1].decode("utf-8", "replace").strip()

    def entero(k: str, defecto: int, lo: int, hi: int, nombre: str) -> int:
        v = texto(k)
        if not v:
            return defecto
        try:
            n = int(v)
        except ValueError:
            raise ValueError(f"{nombre} debe ser un número entero.") from None
        if not lo <= n <= hi:
            raise ValueError(f"{nombre} debe estar entre {lo} y {hi}.")
        return n

    pais = texto("pais").upper() or None
    if pais and not _PAIS.match(pais):
        raise ValueError("El país va como código de dos letras (por ejemplo CO).")
    crs = texto("crs") or None
    if crs:
        from pyproj import CRS

        try:
            CRS.from_user_input(crs)
        except Exception:  # noqa: BLE001
            raise ValueError(f"No reconozco el sistema de coordenadas «{crs}». "
                             "Prueba con un código EPSG, por ejemplo EPSG:9377.") from None
    motor = texto("ocr") or "pp-ocrv5"
    if motor not in ("pp-ocrv5", "tesseract"):
        raise ValueError("Motor de OCR desconocido.")
    return {
        "pais": pais,
        "crs": crs,
        "pagina": entero("pagina", 1, 1, 100000, "La página"),
        "dpi": entero("dpi", imagen.DPI_PDF, 50, 600, "La resolución (dpi)"),
        "toponimos": texto("sin_toponimos") not in ("1", "on", "true"),
        "ocr": motor,
    }


# ---------------------------------------------------------------- HTTP

class Manejador(BaseHTTPRequestHandler):
    server_version = "superterritorio"
    sys_version = ""
    almacen: Almacen  # lo fija crear_servidor
    hosts_extra: tuple[str, ...] = ()  # nombres públicos permitidos (túnel), solo HTTPS

    def log_message(self, formato, *args):  # silencioso salvo errores
        pass

    # -- utilidades
    def _host_valido(self) -> bool:
        """Protege contra DNS rebinding: solo se atiende a 127.0.0.1/localhost en nuestro puerto."""
        puerto = self.server.server_address[1]
        host = (self.headers.get("Host") or "").lower()
        return host in (f"127.0.0.1:{puerto}", f"localhost:{puerto}") or host in self.hosts_extra

    def _origen_valido(self) -> bool:
        origen = self.headers.get("Origin")
        if origen is None:
            return True
        puerto = self.server.server_address[1]
        origen = origen.lower()
        return origen in (f"http://127.0.0.1:{puerto}", f"http://localhost:{puerto}") or \
            any(origen == f"https://{h}" for h in self.hosts_extra)

    def _cabeceras(self, codigo: int, tipo: str, largo: int, extra: dict | None = None) -> None:
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(largo))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", _CSP)
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()

    def _json(self, datos: dict, codigo: int = 200) -> None:
        cuerpo = json.dumps(datos, ensure_ascii=False).encode()
        self._cabeceras(codigo, _TIPOS[".json"], len(cuerpo))
        self.wfile.write(cuerpo)

    def _error(self, codigo: int, mensaje: str) -> None:
        self._json({"error": mensaje}, codigo)

    def _archivo(self, ruta: Path, descarga: str | None = None) -> None:
        datos = ruta.read_bytes()
        extra = {}
        if descarga:
            extra["Content-Disposition"] = f"attachment; filename*=UTF-8''{_cita(descarga)}"
        self._cabeceras(200, _TIPOS.get(ruta.suffix.lower(), "application/octet-stream"), len(datos), extra)
        self.wfile.write(datos)

    # -- verbos
    def do_GET(self) -> None:  # noqa: N802
        if not self._host_valido():
            return self._error(HTTPStatus.FORBIDDEN, "Host no permitido.")
        ruta = urlsplit(self.path).path
        if ruta == "/":
            return self._archivo(ESTATICO / "index.html")
        if ruta.startswith("/estatico/"):
            p = _dentro(ESTATICO, unquote(ruta[len("/estatico/"):]))
            return self._archivo(p) if p else self._error(404, "No existe.")
        partes = ruta.strip("/").split("/")
        if len(partes) == 3 and partes[:2] == ["api", "trabajo"]:
            t = self.almacen.get(partes[2])
            return self._json(t.estado()) if t else self._error(404, "Trabajo desconocido.")
        if len(partes) == 3 and partes[:2] == ["api", "resultado"] and partes[2].endswith(".zip"):
            t = self.almacen.get(partes[2][:-4])
            if not t or t.etapa != "listo":
                return self._error(404, "Trabajo desconocido o sin terminar.")
            return self._zip(t)
        if len(partes) == 4 and partes[:2] == ["api", "resultado"]:
            t = self.almacen.get(partes[2])
            p = _dentro(t.carpeta / "salida", unquote(partes[3])) if t and t.etapa == "listo" else None
            return self._archivo(p, descarga=p.name) if p else self._error(404, "No existe.")
        if len(partes) == 4 and partes[:2] == ["api", "interno"]:
            t = self.almacen.get(partes[2])
            nombre = unquote(partes[3])
            if t and nombre in ("vista.jpg", "superposicion.png"):
                p = _dentro(t.carpeta / "interno", nombre)
                if p:
                    return self._archivo(p)
            return self._error(404, "No existe.")
        return self._error(404, "No existe.")

    def do_POST(self) -> None:  # noqa: N802
        if not self._host_valido() or not self._origen_valido():
            return self._error(HTTPStatus.FORBIDDEN, "Origen no permitido.")
        ruta = urlsplit(self.path).path
        partes = ruta.strip("/").split("/")
        if len(partes) == 3 and partes[:2] == ["api", "reubicar"]:
            return self._reubicar(partes[2])
        if ruta != "/api/ubicar":
            return self._error(404, "No existe.")
        try:
            largo = int(self.headers.get("Content-Length") or "")
        except ValueError:
            return self._error(HTTPStatus.LENGTH_REQUIRED, "Falta Content-Length.")
        if largo > MAX_SUBIDA + 64 * 1024:
            self.close_connection = True
            return self._error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                               f"El archivo pasa de {MAX_SUBIDA // 2**20} MB. Prueba con una versión más liviana.")
        cuerpo = self.rfile.read(largo)
        try:
            campos = leer_multipart(cuerpo, self.headers.get("Content-Type", ""))
            nombre, datos = campos.get("mapa", (None, b""))
            if not nombre or not datos:
                raise ValueError("No llegó ningún archivo.")
            raiz, ext = nombre_seguro(nombre)
            if ext not in EXTENSIONES:
                raise ValueError("Ese tipo de archivo no lo leo. Prueba con PNG, JPEG, TIFF o PDF.")
            op = opciones(campos)
        except ValueError as e:
            return self._error(HTTPStatus.BAD_REQUEST, str(e))
        del cuerpo
        t = self.almacen.nuevo(Path(nombre.replace("\\", "/")).name)
        entrada = t.carpeta / f"{raiz}{ext}"
        entrada.write_bytes(datos)
        threading.Thread(target=procesar, args=(self.almacen, t, entrada, op), daemon=True).start()
        return self._json(t.estado(), HTTPStatus.ACCEPTED)

    def _reubicar(self, id_: str) -> None:
        t = self.almacen.get(id_)
        if not t or t.etapa != "listo" or t.textos is None:
            return self._error(404, "Trabajo desconocido o sin terminar.")
        # solo JSON: un formulario de otro sitio no puede mandarlo sin una consulta previa (CORS)
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            return self._error(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "Se esperaba application/json.")
        try:
            largo = int(self.headers.get("Content-Length") or "")
        except ValueError:
            return self._error(HTTPStatus.LENGTH_REQUIRED, "Falta Content-Length.")
        if largo > MAX_AYUDA:
            self.close_connection = True
            return self._error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "La petición es demasiado grande.")
        try:
            ayuda = ayuda_valida(json.loads(self.rfile.read(largo) or b"{}"))
        except json.JSONDecodeError:
            return self._error(HTTPStatus.BAD_REQUEST, "JSON ilegible.")
        except ValueError as e:
            return self._error(HTTPStatus.BAD_REQUEST, str(e))
        try:
            return self._json(reubicar(t, ayuda))
        except Exception as e:  # noqa: BLE001 — la interfaz debe decir algo
            traceback.print_exc(file=sys.stderr)
            return self._error(HTTPStatus.INTERNAL_SERVER_ERROR,
                               f"No pude volver a ubicarlo ({type(e).__name__}: {e}).")

    def _zip(self, t: Trabajo) -> None:
        buf = io.BytesIO()
        carpeta = t.carpeta / "salida"
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted(carpeta.iterdir()):
                comp = zipfile.ZIP_STORED if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".gif", ".webp") \
                    else zipfile.ZIP_DEFLATED
                z.write(p, p.name, compress_type=comp)
        raiz = next((p.stem for p in carpeta.glob("*.json")), "superterritorio")
        datos = buf.getvalue()
        self._cabeceras(200, _TIPOS[".zip"], len(datos),
                        {"Content-Disposition": f"attachment; filename*=UTF-8''{_cita(raiz + '-superterritorio.zip')}"})
        self.wfile.write(datos)


def _cita(s: str) -> str:
    from urllib.parse import quote

    return quote(s, safe="")


def _dentro(base: Path, nombre: str) -> Path | None:
    """Ruta de un archivo de `base` (o de una subcarpeta) solo si el nombre es inofensivo."""
    partes = nombre.split("/")
    if not partes or any(not _NOMBRE.match(p) or p in (".", "..") for p in partes):
        return None
    p = base.joinpath(*partes)
    try:
        p.resolve().relative_to(base.resolve())
    except ValueError:
        return None
    return p if p.is_file() else None


# ------------------------------------------------------------- arranque

def crear_servidor(puerto: int = 0, almacen: Almacen | None = None,
                   hosts_extra: tuple[str, ...] = ()) -> ThreadingHTTPServer:
    """Servidor en 127.0.0.1 (puerto 0: el sistema elige uno libre). No lo arranca.

    `hosts_extra`: nombres públicos que se atienden además de 127.0.0.1, por ejemplo el
    de un túnel (abc.trycloudflare.com) para probar desde el teléfono. Solo por HTTPS."""
    hosts = tuple(h.strip().lower().removeprefix("https://").rstrip("/") for h in hosts_extra if h.strip())
    manejador = type("ManejadorSesion", (Manejador,), {"almacen": almacen or Almacen(), "hosts_extra": hosts})
    srv = ThreadingHTTPServer(("127.0.0.1", puerto), manejador)
    srv.daemon_threads = True
    return srv


def iniciar(puerto: int = 0, abrir: bool = True, hosts_extra: tuple[str, ...] = ()) -> int:
    srv = crear_servidor(puerto, hosts_extra=hosts_extra)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"superterritorio está en {url}", flush=True)
    for h in srv.RequestHandlerClass.hosts_extra:
        print(f"También atiende https://{h}/ (cualquiera con ese enlace puede usarla).", flush=True)
    print("Todo se procesa en este computador. Ctrl+C para cerrar.", flush=True)
    if abrir:
        threading.Timer(0.3, webbrowser.open, args=(url,)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nHasta pronto.")
    finally:
        srv.server_close()
        srv.RequestHandlerClass.almacen.cerrar()
    return 0
