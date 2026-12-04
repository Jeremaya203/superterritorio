"""Experimento: ¿un VLM pequeño mejora la georreferenciación por topónimos?

Dos pasos:

    # 1) lecturas del VLM (lento; una vez por modelo y estrategia; quedan en caché)
    .venv/bin/python -m experimentos.vlm.correr generar --modelo florence2-base --estrategia descubrir

    # 2) evaluación de todas las configuraciones con caché (rápido)
    .venv/bin/python -m experimentos.vlm.correr evaluar

Las lecturas del OCR base se toman de datos/prueba/cache_ocr (las mismas de
herramientas/evaluar.py). La georreferencia se calcula con el código del paquete sin
cambios: ``ubicar_imagen(img, textos=...)`` en modo normal y ``toponimos.ubicar`` en el
modo «solo topónimos» (se ignora la cuadrícula, para tener más mapas de prueba).
"""

from __future__ import annotations

import argparse
import json
import math
import pickle
import resource
import statistics
import sys
import time
from pathlib import Path

import numpy as np
from pyproj import CRS, Transformer

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "herramientas"))

from evaluar import error_m  # noqa: E402

from superterritorio import imagen, toponimos  # noqa: E402
from superterritorio.modelos import Resultado  # noqa: E402
from superterritorio.ubicar import ubicar_imagen  # noqa: E402

PRUEBA = RAIZ / "datos" / "prueba"
CACHE = PRUEBA / "cache_vlm"
CACHE_GPU = PRUEBA / "cache_vlm_gpu"  # mismas lecturas hechas en GPU (tiempos y VRAM aparte)
SALIDA = Path(__file__).resolve().parent / "resultados"
UMBRAL_FALSA_M = 5000.0


def _items(solo=None):
    items = json.loads((PRUEBA / "manifiesto.json").read_text())
    return [it for it in items if not solo or it["id"] in solo]


def _pais(it):
    return it.get("pais") or ("CO" if it.get("tipo") in ("sintetico", "osm") else None)


def _img(it):
    dpi = it.get("verdad", {}).get("dpi", imagen.DPI_PDF)
    return imagen.cargar(PRUEBA / it["archivo"], dpi=dpi)


def _ocr(it):
    textos, t_ocr = pickle.loads((PRUEBA / "cache_ocr" / f"{it['id']}-pp-ocrv5.pkl").read_bytes())
    return textos, t_ocr


# ------------------------------------------------------------------ paso 1: lecturas del VLM
def generar(modelo: str, estrategia: str, solo=None, rehacer=False, gpu=False):
    from . import estrategias, modelos_vlm

    cache = CACHE_GPU if gpu else CACHE
    cache.mkdir(parents=True, exist_ok=True)
    vigia = None
    if gpu:
        modelos_vlm.descargar_ollama()  # VRAM en reposo: sin modelos de Ollama cargados
        vigia = modelos_vlm.VigiaVRAM()
        vigia.start()
    t0 = time.perf_counter()
    vlm = modelos_vlm.cargar(modelo, gpu=gpu)
    t_carga = time.perf_counter() - t0
    f = getattr(estrategias, estrategia)
    resumen = []
    for it in _items(solo):
        ruta = cache / f"{it['id']}-{modelo}-{estrategia}.pkl"
        if ruta.exists() and not rehacer:
            continue
        img = _img(it)
        textos, _ = _ocr(it)
        indice = toponimos.nomenclator(_pais(it))
        c0, w0 = time.process_time(), time.perf_counter()
        nuevos, llamadas = f(img, textos, vlm, indice)
        seg = time.perf_counter() - w0
        cpu = time.process_time() - c0
        ruta.write_bytes(pickle.dumps({"nuevos": nuevos, "seg": seg, "cpu_proceso": cpu, "llamadas": llamadas,
                                       "gpu": gpu}))
        resumen.append((it["id"], len(nuevos), llamadas, round(seg, 1)))
        print(f"{it['id']}  nuevos={len(nuevos):<3} llamadas={llamadas:<3} {seg:6.1f} s  "
              f"{[t.texto for t in nuevos][:8]}", flush=True)
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    if hasattr(vlm, "rss_max"):
        rss = max(rss, vlm.rss_max / 2**20)
    meta = cache / f"_meta-{modelo}-{estrategia}.json"
    previo = json.loads(meta.read_text()) if meta.exists() else {}
    datos = {"modelo": modelo, "estrategia": estrategia, "gpu": gpu, "seg_carga": round(t_carga, 1),
             "rss_max_mb": round(max(rss, previo.get("rss_max_mb", 0))), "hilos": modelos_vlm.HILOS}
    if gpu:
        vigia.parar()
        datos.update(vram_base_mb=round(vigia.base / 2**20), vram_pico_mb=round(vigia.maximo / 2**20),
                     vram_modelo_mb=round((vigia.maximo - vigia.base) / 2**20),
                     ollama_ps=getattr(vlm, "ps", None))
    meta.write_text(json.dumps(datos, indent=2))


# ------------------------------------------------------------------ paso 2: evaluación
def _solo_toponimos(img, textos, pais) -> Resultado:
    """Lo mismo que hace ubicar_imagen cuando no hay cuadrícula, pero sin intentar la cuadrícula."""
    alto, ancho = img.shape[:2]
    gt, puntos, mot = toponimos.ubicar(textos, ancho, alto, pais, img=img if img.any() else None)
    if gt is None:
        return Resultado("abstencion", motivos=mot)
    usados = [p.residuo for p in puntos if p.usado and p.residuo is not None]
    return Resultado("ubicado", "toponimos", "EPSG:3857", gt, puntos,
                     float(np.sqrt(np.mean(np.square(usados)))) if usados else None, mot)


def _fuera_de_la_hoja(gt_est, crs_est, verdad, ancho, alto) -> bool:
    """¿El centro estimado cae fuera de la huella verdadera de la imagen?"""
    c, f = ancho / 2, alto / 2
    x = gt_est[0] + c * gt_est[1] + f * gt_est[2]
    y = gt_est[3] + c * gt_est[4] + f * gt_est[5]
    t = Transformer.from_crs(CRS.from_user_input(crs_est), CRS.from_user_input(verdad["crs"]), always_xy=True)
    X, Y = t.transform(x, y)
    g = verdad["geotransform"]
    det = g[1] * g[5] - g[2] * g[4]
    col = (g[5] * (X - g[0]) - g[2] * (Y - g[3])) / det
    fil = (-g[4] * (X - g[0]) + g[1] * (Y - g[3])) / det
    return not (0 <= col <= ancho and 0 <= fil <= alto)


def _medir(it, img, textos, modo):
    pais = _pais(it)
    alto, ancho = img.shape[:2]
    t0 = time.perf_counter()
    if modo == "normal":
        res = ubicar_imagen(img, textos=textos, pais=pais)
    else:
        res = _solo_toponimos(img, textos, pais)
    seg_ajuste = time.perf_counter() - t0
    fila = {"estado": res.estado, "metodo": res.metodo, "usados": sum(p.usado for p in res.puntos),
            "seg_ajuste": seg_ajuste}
    if res.estado == "ubicado":
        v = it["verdad"]
        med, peor = error_m(res.geotransform, res.crs, v["geotransform"], v["crs"], ancho, alto)
        fuera = _fuera_de_la_hoja(res.geotransform, res.crs, v, ancho, alto)
        fila.update(err_med=med, err_max=peor, falsa=bool(med > UMBRAL_FALSA_M or fuera), fuera=fuera)
    return fila


def evaluar(solo=None):
    SALIDA.mkdir(exist_ok=True)
    configs = sorted({p.stem.split("-", 1)[1] for d in (CACHE, CACHE_GPU) if d.exists() for p in d.glob("*.pkl")})
    filas = []
    for it in _items(solo):
        img = _img(it)
        textos, t_ocr = _ocr(it)
        for modo in ("normal", "solo-toponimos"):
            base = _medir(it, img, textos, modo)
            filas.append({"id": it["id"], "tipo": it["tipo"], "cuadricula": it.get("tiene_cuadricula"),
                          "modo": modo, "config": "pp-ocrv5", "nuevos": 0, "seg_vlm": 0.0,
                          "seg_ocr": t_ocr, **base})
            for cfg in configs + [c + "@gpu" for c in configs]:
                if cfg.endswith("@gpu"):
                    # la corrida en GPU como réplica: el muestreo de Qwen y el orden de las sumas
                    # en punto flotante cambian entre CPU y GPU; mide qué tan estable es el resultado
                    ruta = CACHE_GPU / f"{it['id']}-{cfg[:-4]}.pkl"
                    if not (ruta.exists() and (CACHE / f"{it['id']}-{cfg[:-4]}.pkl").exists()):
                        continue
                else:
                    ruta = CACHE / f"{it['id']}-{cfg}.pkl"
                    if not ruta.exists():
                        ruta = CACHE_GPU / f"{it['id']}-{cfg}.pkl"  # solo exactitud; su tiempo no es de CPU
                if not ruta.exists():
                    continue
                d = pickle.loads(ruta.read_bytes())
                r = _medir(it, img, textos + d["nuevos"], modo)
                filas.append({"id": it["id"], "tipo": it["tipo"], "cuadricula": it.get("tiene_cuadricula"),
                              "modo": modo, "config": cfg, "nuevos": len(d["nuevos"]),
                              "textos_nuevos": [t.texto for t in d["nuevos"]],
                              "seg_vlm": d["seg"], "llamadas": d["llamadas"], "gpu": d.get("gpu", False),
                              "seg_ocr": t_ocr, **r})
    texto = tabla(filas) + tiempos(_items(solo))
    (SALIDA / "resultados.json").write_text(json.dumps(filas, ensure_ascii=False, indent=1, default=float))
    (SALIDA / "resultados.md").write_text(texto)
    print(texto)


def _fmt_m(v):
    return "—" if v is None or (isinstance(v, float) and math.isnan(v)) else f"{v:,.0f}".replace(",", ".")


def resumen(filas, modo, ids):
    """Una fila por configuración, comparada con PP-OCRv5 solo sobre los mismos mapas."""
    cfgs = list(dict.fromkeys(f["config"] for f in filas))
    base = {f["id"]: f for f in filas if f["modo"] == modo and f["config"] == "pp-ocrv5"}
    lineas = ["| configuración | mapas | ubicados | **falsas** | error mediano (m) | peor error máx. (m) | "
              "coincidencias usadas | ganados / perdidos | error mejor / peor | s VLM en CPU por mapa (mediana) |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for c in cfgs:
        fs = [f for f in filas if f["modo"] == modo and f["config"] == c and f["id"] in ids]
        if not fs:
            continue
        ub = [f for f in fs if f["estado"] == "ubicado"]
        fal = [f for f in ub if f["falsa"]]
        med = statistics.median(f["err_med"] for f in ub) if ub else None
        peor = max(f["err_max"] for f in ub) if ub else None
        gan = sum(1 for f in fs if f["estado"] == "ubicado" and not f["falsa"] and base[f["id"]]["estado"] != "ubicado")
        per = sum(1 for f in fs if f["estado"] != "ubicado" and base[f["id"]]["estado"] == "ubicado")
        ambos = [(base[f["id"]]["err_med"], f["err_med"]) for f in ub if base[f["id"]]["estado"] == "ubicado"]
        mejor = sum(1 for b, e in ambos if e < 0.9 * b)
        peor_n = sum(1 for b, e in ambos if e > 1.1 * b)
        cpu = [f["seg_vlm"] for f in fs if not f.get("gpu")]
        nota = "" if len(fs) == len(ids) else f" ({len(fs)} de {len(ids)})"
        lineas.append(f"| {c}{nota} | {len(fs)} | {len(ub)} | {len(fal)} | {_fmt_m(med)} | {_fmt_m(peor)} | "
                      f"{sum(f['usados'] for f in fs)} | {gan} / {per} | {mejor} / {peor_n} | "
                      f"{statistics.median(cpu):.1f}{'' if len(cpu) == len(fs) else f' (n={len(cpu)})'} |"
                      if cpu else f"| {c}{nota} | {len(fs)} | {len(ub)} | {len(fal)} | {_fmt_m(med)} | "
                      f"{_fmt_m(peor)} | {sum(f['usados'] for f in fs)} | {gan} / {per} | {mejor} / {peor_n} | — |")
    return "\n".join(lineas)


def tabla(filas) -> str:
    ids_all = list(dict.fromkeys(f["id"] for f in filas))
    sin_cuad = [i for i in ids_all if any(f["id"] == i and f["cuadricula"] is False for f in filas)]
    out = ["# Resultados del experimento VLM", "",
           f"Ubicación falsa: error mediano > {UMBRAL_FALSA_M:.0f} m o centro estimado fuera de la hoja.", "",
           "## Modo normal, mapas sin cuadrícula (s09–s11, o01–o05)", "", resumen(filas, "normal", sin_cuad), "",
           "## Modo normal, los 27 mapas", "", resumen(filas, "normal", ids_all), "",
           "## Modo «solo topónimos» (se ignora la cuadrícula), los 27 mapas", "",
           resumen(filas, "solo-toponimos", ids_all), "", "## Detalle por mapa (modo solo topónimos)", "",
           "| id | configuración | estado | usados | nuevos | error mediano (m) | error máx. (m) | falsa | s VLM |",
           "|---|---|---|---|---|---|---|---|---|"]
    for f in filas:
        if f["modo"] != "solo-toponimos":
            continue
        out.append(f"| {f['id']} | {f['config']} | {f['estado']} | {f['usados']} | {f['nuevos']} | "
                   f"{_fmt_m(f.get('err_med'))} | {_fmt_m(f.get('err_max'))} | "
                   f"{'**sí**' if f.get('falsa') else ('no' if f['estado'] == 'ubicado' else '—')} | "
                   f"{f['seg_vlm']:.1f}{' (GPU)' if f.get('gpu') else ''} |")
    return "\n".join(out) + "\n"


def tiempos(items) -> str:
    """Segundos de VLM por mapa en CPU y en GPU, sobre los mismos mapas, y memoria de cada modelo."""
    ids = [it["id"] for it in items]
    out = ["", "## Tiempo del VLM por mapa: CPU frente a GPU (mismos mapas)", "",
           "| configuración | mapas con ambos | s CPU (mediana) | s GPU (mediana) | aceleración |", "|---|---|---|---|---|"]
    cfgs = sorted({p.stem.split("-", 1)[1] for p in CACHE_GPU.glob("*.pkl")}) if CACHE_GPU.exists() else []
    for c in cfgs:
        par = []
        for i in ids:
            a, b = CACHE / f"{i}-{c}.pkl", CACHE_GPU / f"{i}-{c}.pkl"
            if a.exists() and b.exists():
                par.append((pickle.loads(a.read_bytes())["seg"], pickle.loads(b.read_bytes())["seg"]))
        if par:
            mc, mg = statistics.median(p[0] for p in par), statistics.median(p[1] for p in par)
            out.append(f"| {c} | {len(par)} | {mc:.1f} | {mg:.1f} | {mc / mg:.1f}× |")
    out += ["", "## Memoria y carga", "", "| modelo · estrategia | dispositivo | carga (s) | RAM pico (MB) | "
            "VRAM en reposo (MB) | VRAM pico (MB) | VRAM del modelo (MB) |", "|---|---|---|---|---|---|---|"]
    for d in (CACHE, CACHE_GPU):
        for m in sorted(d.glob("_meta-*.json")) if d.exists() else []:
            j = json.loads(m.read_text())
            out.append(f"| {j['modelo']} · {j['estrategia']} | {'GPU' if j.get('gpu') else 'CPU'} | "
                       f"{j['seg_carga']} | {j['rss_max_mb']} | {j.get('vram_base_mb', '—')} | "
                       f"{j.get('vram_pico_mb', '—')} | {j.get('vram_modelo_mb', '—')} |")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generar")
    g.add_argument("--modelo", required=True)
    g.add_argument("--estrategia", choices=["releer", "descubrir"], required=True)
    g.add_argument("--solo", nargs="*")
    g.add_argument("--rehacer", action="store_true")
    g.add_argument("--gpu", action="store_true", help="solo Qwen/Ollama: acelera; el tiempo no cuenta como CPU")
    e = sub.add_parser("evaluar")
    e.add_argument("--solo", nargs="*")
    a = ap.parse_args()
    if a.cmd == "generar":
        generar(a.modelo, a.estrategia, a.solo, a.rehacer, a.gpu)
    else:
        evaluar(a.solo)


if __name__ == "__main__":
    main()
