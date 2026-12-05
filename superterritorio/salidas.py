"""Archivos de salida: GeoTIFF, world file, .prj, .aux.xml, puntos de QGIS, JSON y reporte HTML."""

from __future__ import annotations

import base64
import html
import io
import json
import math
from dataclasses import asdict
from pathlib import Path

import numpy as np
from PIL import Image
from pyproj import CRS

from .modelos import Resultado

_EXT_WORLD = {".png": ".pgw", ".jpg": ".jgw", ".jpeg": ".jgw", ".tif": ".tfw", ".tiff": ".tfw", ".gif": ".gfw"}


def world_file(gt) -> str:
    """Seis líneas A, D, B, E, C, F; C y F en el centro del píxel superior izquierdo."""
    g0, g1, g2, g3, g4, g5 = gt
    c = g0 + g1 / 2 + g2 / 2
    f = g3 + g4 / 2 + g5 / 2
    return "\n".join(f"{v:.12f}" for v in (g1, g4, g2, g5, c, f)) + "\n"


def puntos_qgis(res: Resultado, crs: CRS) -> str:
    """Archivo .points del georreferenciador de QGIS (sourceY = -fila)."""
    lineas = [f"#CRS: {crs.to_wkt()}", "mapX,mapY,sourceX,sourceY,enable,dX,dY,residual"]
    g0, g1, g2, g3, g4, g5 = res.geotransform
    from pyproj import Transformer

    a_crs = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    # Un topónimo da la posición completa (la del nomenclátor). Una etiqueta de
    # cuadrícula fija una sola coordenada: se exporta la posición según el ajuste.
    for p in res.puntos:
        if not p.usado:
            continue
        if isinstance(p.valor_mapa, tuple):
            x, y = a_crs.transform(*p.valor_mapa)
        else:
            x = g0 + p.columna * g1 + p.fila * g2
            y = g3 + p.columna * g4 + p.fila * g5
        lineas.append(f"{x:.6f},{y:.6f},{p.columna:.3f},{-p.fila:.3f},1,0,0,0")
    return "\n".join(lineas) + "\n"


def escribir(res: Resultado, img: np.ndarray, entrada: Path, salida: Path) -> list[Path]:
    salida.mkdir(parents=True, exist_ok=True)
    base = salida / entrada.stem
    escritos: list[Path] = []

    datos = asdict(res)
    (base.with_suffix(".json")).write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    escritos.append(base.with_suffix(".json"))

    if res.estado == "ubicado":
        crs = CRS.from_user_input(res.crs)
        ext = entrada.suffix.lower()
        if ext not in _EXT_WORLD:  # PDF u otro: se guarda la imagen rasterizada en PNG
            Image.fromarray(img).save(base.with_suffix(".png"))
            escritos.append(base.with_suffix(".png"))
            ext = ".png"
        wf = base.with_suffix(_EXT_WORLD[ext])
        wf.write_text(world_file(res.geotransform))
        prj = base.with_suffix(".prj")
        prj.write_text(crs.to_wkt("WKT1_ESRI") or crs.to_wkt())
        aux = Path(str(base) + ext + ".aux.xml")
        aux.write_text(f"<PAMDataset>\n  <SRS>{html.escape(crs.to_wkt())}</SRS>\n</PAMDataset>\n")
        pts = Path(str(base) + ext + ".points")
        pts.write_text(puntos_qgis(res, crs))
        escritos += [wf, prj, aux, pts]
        # la imagen y su georreferencia en un solo archivo, que cualquier SIG abre ubicado
        from . import geotiff

        escritos += geotiff.escribir(salida / f"{entrada.stem}-georreferenciado.tif", img, res.geotransform, res.crs)

    rep = base.with_suffix(".html")
    rep.write_text(reporte_html(res, img, entrada.name), encoding="utf-8")
    escritos.append(rep)
    return escritos


def _miniatura(img: np.ndarray, lado: int = 1400) -> tuple[str, float]:
    im = Image.fromarray(img)
    f = min(1.0, lado / max(im.size))
    if f < 1:
        im = im.resize((round(im.width * f), round(im.height * f)))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode(), f


def reporte_html(res: Resultado, img: np.ndarray, nombre: str) -> str:
    b64, f = _miniatura(img)
    alto, ancho = img.shape[:2]
    marcas = []
    for p in res.puntos:
        color = "#16a34a" if p.usado else "#dc2626"
        marcas.append(
            f'<circle cx="{p.columna * f:.1f}" cy="{p.fila * f:.1f}" r="7" fill="none" '
            f'stroke="{color}" stroke-width="3"><title>{html.escape(p.origen)}</title></circle>'
        )
    filas = []
    for p in res.puntos:
        valor = p.valor_mapa if isinstance(p.valor_mapa, float) else f"{p.valor_mapa[0]:.5f}, {p.valor_mapa[1]:.5f}"
        if isinstance(valor, float):
            valor = f"{valor:.6f}"
        residuo = "—" if p.residuo is None else f"{abs(p.residuo):,.1f} m".replace(",", " ")
        filas.append(
            f"<tr class={'usado' if p.usado else 'descartado'}><td>{html.escape(p.origen)}</td>"
            f"<td>{p.eje or 'lugar'}</td><td>{valor}</td><td>{p.columna:.0f}, {p.fila:.0f}</td>"
            f"<td>{residuo}</td><td>{'sí' if p.usado else html.escape(p.motivo or 'no')}</td></tr>"
        )
    if res.estado == "ubicado":
        titular = (f"Ubicado por {res.metodo} en {nombre_crs(res.crs)}. Error medio en los puntos de control: "
                   f"{res.error_medio_m:,.1f} m.".replace(",", " "))
    else:
        titular = "No se ubicó: la evidencia no alcanza y la herramienta prefiere no inventar."
    motivos = "".join(f"<li>{html.escape(m)}</li>" for m in res.motivos)
    detalle = []
    if res.escala:
        detalle.append(f"escala impresa 1:{res.escala:,}".replace(",", " "))
    if res.pixel_m:
        detalle.append(f"1 px ≈ {res.pixel_m:,.1f} m en el terreno".replace(",", " "))
    if res.error_px is not None:
        detalle.append(f"error medio {res.error_px:.1f} px")
    aptitud = ""
    if res.indicado:
        aptitud += f'<p class="nota"><strong>Indicado por ti:</strong> {html.escape("; ".join(res.indicado))}.</p>'
    if res.aptitud_texto:
        aptitud += (f'<p class="aptitud"><strong>Para qué sirve:</strong> {html.escape(res.aptitud_texto)}</p>'
                   + (f'<p class="nota">{html.escape(" · ".join(detalle))}</p>' if detalle else ""))
    usados = sum(p.usado for p in res.puntos)
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>superterritorio — {html.escape(nombre)}</title>
<style>
body{{font-family:system-ui,sans-serif;margin:2rem;max-width:1200px;color:#1c1917}}
h1{{font-size:1.3rem}} .estado{{font-size:1.1rem;font-weight:600}}
table{{border-collapse:collapse;width:100%;font-size:.9rem}} td,th{{border-bottom:1px solid #e7e5e4;padding:.3rem .5rem;text-align:left}}
tr.descartado{{color:#991b1b}} .lienzo{{position:relative;display:inline-block}} svg{{position:absolute;left:0;top:0}}
.nota{{color:#57534e;font-size:.9rem}} .aptitud{{background:#fff7ed;border-left:4px solid #C2410C;padding:.6rem .8rem}}
</style></head><body>
<h1>{html.escape(nombre)}</h1>
<p class="estado">{html.escape(titular)}</p>
{aptitud}
<ul>{motivos}</ul>
<p class="nota">Imagen de {ancho} × {alto} px · {res.textos_leidos} textos leídos · {usados} puntos usados de {len(res.puntos)} · {res.segundos:.1f} s.
Verde: usado en el ajuste. Rojo: descartado, con su motivo en la tabla. Los residuos son la distancia entre lo que dice la etiqueta y lo que dice el ajuste.</p>
<div class="lienzo"><img src="data:image/jpeg;base64,{b64}" alt="Mapa analizado">
<svg width="{ancho * f:.0f}" height="{alto * f:.0f}">{''.join(marcas)}</svg></div>
<h2>Puntos de control</h2>
<table><tr><th>Texto leído</th><th>Eje</th><th>Valor</th><th>Píxel (col, fila)</th><th>Residuo</th><th>¿Usado?</th></tr>
{''.join(filas)}</table>
<p class="nota">Generado por superterritorio. Lo que se afirma se puede verificar: cada punto viene de un texto visible en la imagen.</p>
<p class="nota">superterritorio es abierto; lo hizo Fabián Orlando López Cruz, creador de <a href="https://provident-ia.com">Provident.ia</a>. ¿Tu empresa tiene planos o datos sin ubicar? <a href="https://provident-ia.com/inteligencia-de-datos.html">Pide un diagnóstico</a>.</p>
</body></html>"""


def nombre_crs(crs: str) -> str:
    """EPSG:4326 para los de catálogo; el nombre para uno a la medida (su WKT va en el .prj)."""
    c = CRS.from_user_input(crs)
    autoridad = c.to_authority()
    return ":".join(autoridad) if autoridad else c.name


def metros_por_unidad(crs: str, lat: float | None = None, eje: str | None = None) -> float:
    c = CRS.from_user_input(crs)
    if c.is_geographic:
        k = 111_320.0
        if eje == "X" and lat is not None:
            k *= math.cos(math.radians(lat))
        return k
    return c.axis_info[0].unit_conversion_factor if c.axis_info else 1.0
