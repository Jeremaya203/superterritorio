"""Evalúa superterritorio contra un conjunto de mapas con verdad de terreno.

Uso:
    python herramientas/evaluar.py datos/prueba/manifiesto.json [--ocr pp-ocrv5|tesseract] [--solo ID ...]

Para cada mapa: ubica la imagen, transforma una malla de 5×5 píxeles con la
georreferencia estimada y con la verdadera, y mide la distancia geodésica.
Una abstención no es un error: se reporta aparte. Escribe una tabla en
Markdown y un JSON junto al manifiesto.
"""

from __future__ import annotations

import argparse
import json
import pickle
import statistics
import sys
import time
from pathlib import Path

import numpy as np
from pyproj import CRS, Geod, Transformer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from superterritorio import imagen, ocr  # noqa: E402
from superterritorio.ubicar import ubicar_imagen  # noqa: E402

GEOD = Geod(ellps="WGS84")


def _a_wgs84(crs: str, xs, ys):
    c = CRS.from_user_input(crs)
    t = Transformer.from_crs(c, "EPSG:4326", always_xy=True)
    return t.transform(xs, ys)


def error_m(gt_est, crs_est, gt_real, crs_real, ancho, alto) -> tuple[float, float]:
    cols, filas = np.meshgrid(np.linspace(0.1, 0.9, 5) * ancho, np.linspace(0.1, 0.9, 5) * alto)
    cols, filas = cols.ravel(), filas.ravel()

    def aplicar(gt):
        return gt[0] + cols * gt[1] + filas * gt[2], gt[3] + cols * gt[4] + filas * gt[5]

    lon_e, lat_e = _a_wgs84(crs_est, *aplicar(gt_est))
    lon_r, lat_r = _a_wgs84(crs_real, *aplicar(gt_real))
    _, _, d = GEOD.inv(lon_e, lat_e, lon_r, lat_r)
    d = np.abs(np.asarray(d))
    return float(np.median(d)), float(np.max(d))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("manifiesto", type=Path)
    ap.add_argument("--ocr", default="pp-ocrv5")
    ap.add_argument("--solo", nargs="*")
    ap.add_argument("--cache", action="store_true", help="reusar lecturas de OCR guardadas (para iterar el ajuste)")
    ap.add_argument("--pais", default=None, help="país por defecto para topónimos si el ítem no lo trae")
    a = ap.parse_args()

    items = json.loads(a.manifiesto.read_text())
    raiz = a.manifiesto.parent
    motor = ocr.motor(a.ocr)
    filas = []
    for it in items:
        if a.solo and it["id"] not in a.solo:
            continue
        ruta = raiz / it["archivo"]
        dpi = it.get("verdad", {}).get("dpi", imagen.DPI_PDF)
        img = imagen.cargar(ruta, dpi=dpi)
        alto, ancho = img.shape[:2]
        t0 = time.perf_counter()
        cache = raiz / "cache_ocr" / f"{it['id']}-{a.ocr}.pkl"
        if a.cache and cache.exists():
            textos, t_ocr = pickle.loads(cache.read_bytes())
        else:
            textos = ocr.leer_por_mosaicos(img, motor)
            t_ocr = time.perf_counter() - t0
            cache.parent.mkdir(exist_ok=True)
            cache.write_bytes(pickle.dumps((textos, t_ocr)))
        pais = it.get("pais") or ("CO" if it.get("tipo") in ("sintetico", "osm") else a.pais)
        res = ubicar_imagen(img, textos=textos, pais=pais, dpi=dpi if ruta.suffix.lower() == ".pdf" else None)
        fila = {
            "id": it["id"], "tipo": it["tipo"], "variante": it.get("variante", ""),
            "cuadricula": it.get("tiene_cuadricula"), "estado": res.estado, "metodo": res.metodo,
            "crs": res.crs, "puntos_usados": sum(p.usado for p in res.puntos),
            "textos": len(textos), "seg_ocr": round(t_ocr, 1), "seg_total": round(t_ocr + res.segundos, 1),
            "motivos": res.motivos, "ancho": ancho, "alto": alto,
        }
        if "verdad" not in it:
            # sin verdad exacta (origen local que no se puede reconstruir, o plano sin
            # cuadrícula vectorial): se mide solo a qué distancia de la cabecera municipal
            # queda el centro; la revisión es a ojo
            fila["esperado"] = "sin verdad"
            if res.estado == "ubicado":
                lon, lat = _a_wgs84(res.crs, [res.geotransform[0] + res.geotransform[1] * ancho / 2],
                                    [res.geotransform[3] + res.geotransform[5] * alto / 2])
                _, _, d = GEOD.inv(lon[0], lat[0], it["cabecera"][0], it["cabecera"][1])
                fila["distancia_cabecera_km"] = round(d / 1000, 1)
        elif res.estado == "ubicado":
            v = it["verdad"]
            med, peor = error_m(res.geotransform, res.crs, v["geotransform"], v["crs"], ancho, alto)
            px_m = abs(v["geotransform"][1]) * (111_320 if CRS.from_user_input(v["crs"]).is_geographic else 1)
            fila.update(error_mediano_m=round(med, 1), error_max_m=round(peor, 1),
                        error_mediano_px=round(med / px_m, 1) if px_m else None)
        filas.append(fila)
        print(f"{it['id']:<28} {res.estado:<10} {res.metodo or '':<22} "
              f"{fila.get('error_mediano_m', '—')!s:>10} m  {fila['seg_total']:>6} s"
              + (f"  ({fila['esperado']}; centro a {fila.get('distancia_cabecera_km', '—')} km de la cabecera)"
                 if fila.get("esperado") else ""), flush=True)

    sufijo = a.ocr
    (raiz / f"resultados-{sufijo}.json").write_text(json.dumps(filas, ensure_ascii=False, indent=2))
    (raiz / f"resultados-{sufijo}.md").write_text(tabla(filas, a.ocr))
    print(f"\nResultados en {raiz}/resultados-{sufijo}.md")
    return 0


def tabla(filas, motor) -> str:
    ubicados = [f for f in filas if f["estado"] == "ubicado" and not f.get("esperado")]
    buenos = [f for f in ubicados if f["error_mediano_px"] is not None and f["error_mediano_px"] <= 10]
    lineas = [
        f"# Resultados con {motor}",
        "",
        f"- Mapas con verdad: {len(filas) - sum(1 for f in filas if f.get('esperado'))} · ubicados: {len(ubicados)} · "
        f"abstenciones: {sum(1 for f in filas if f['estado'] != 'ubicado' and not f.get('esperado'))}",
        f"- Ubicados con error mediano ≤ 10 píxeles: {len(buenos)}",
    ]
    sin_verdad = [f for f in filas if f.get("esperado")]
    if sin_verdad:
        lineas.append(f"- Sin verdad exacta (se revisan a ojo): {len(sin_verdad)}, ubicados: "
                      f"{sum(1 for f in sin_verdad if f['estado'] == 'ubicado')}")
    if ubicados:
        lineas.append(f"- Error mediano (mediana entre mapas ubicados): "
                      f"{statistics.median(f['error_mediano_m'] for f in ubicados):,.1f} m")
    lineas.append(f"- Tiempo mediano por mapa: {statistics.median(f['seg_total'] for f in filas):.1f} s")
    lineas += ["", "| id | tipo | variante | estado | método | puntos | error mediano | error máx. | px | s |",
               "|---|---|---|---|---|---|---|---|---|---|"]
    for f in filas:
        if f.get("esperado") and f["estado"] == "ubicado":
            med = f"sin verdad exacta (centro a {f.get('distancia_cabecera_km', '—')} km de la cabecera)"
        else:
            med = f"{f.get('error_mediano_m', '—')} m"
        lineas.append(
            f"| {f['id']} | {f['tipo']} | {f['variante']} | {f['estado']} | {f['metodo'] or '—'} | "
            f"{f['puntos_usados']} | {med} | {f.get('error_max_m', '—')} m | "
            f"{f.get('error_mediano_px', '—')} | {f['seg_total']} |"
        )
    lineas += ["", "## Motivos de abstención y advertencias", ""]
    for f in filas:
        if f["motivos"]:
            lineas.append(f"- **{f['id']}**: " + " / ".join(f["motivos"]))
    return "\n".join(lineas) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
