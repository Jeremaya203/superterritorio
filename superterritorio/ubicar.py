"""Proceso completo: imagen → textos → etiquetas → ajuste → resultado."""

from __future__ import annotations

import copy
import math
import time

import numpy as np

from . import ajuste, aptitud, coordenadas, crs as crs_mod, marcas, ocr, toponimos
from .modelos import Etiqueta, Resultado, Texto


def ubicar_imagen(
    img: np.ndarray,
    motor_ocr: str = "pp-ocrv5",
    crs_forzado: str | None = None,
    pais: str | None = None,
    usar_toponimos: bool = True,
    textos: list[Texto] | None = None,
) -> Resultado:
    t0 = time.perf_counter()
    alto, ancho = img.shape[:2]
    if textos is None:
        textos = ocr.leer_por_mosaicos(img, ocr.motor(motor_ocr))
    etqs = coordenadas.etiquetas(textos)
    motivos: list[str] = []

    # Dos lecturas de dónde está cada etiqueta: el centro del texto, o la marca de
    # la cuadrícula pegada a él. Gana la que deja más etiquetas coherentes y, a
    # igualdad, menor residuo: una marca mal encontrada se delata en los residuos.
    res = _por_cuadricula(etqs, textos, ancho, alto, crs_forzado, motivos)
    afinadas = [copy.copy(e) for e in etqs]
    marcas.afinar(afinadas, img)
    if any(e.posicion for e in afinadas):
        mot2: list[str] = []
        res2 = _por_cuadricula(afinadas, textos, ancho, alto, crs_forzado, mot2)
        if res2 is not None and (res is None or _mejor(res2, res)):
            res, motivos = res2, mot2
    if res is None and usar_toponimos:
        gt, puntos, mot = toponimos.ubicar(textos, ancho, alto, pais, img=img if img.any() else None)
        if gt is not None:
            usados = [p.residuo for p in puntos if p.usado and p.residuo is not None]
            res = Resultado("ubicado", "toponimos", "EPSG:3857", gt, puntos,
                            float(np.sqrt(np.mean(np.square(usados)))) if usados else None, motivos + mot)
        else:
            motivos += mot
    if res is None:
        res = Resultado("abstencion", motivos=motivos or ["No se encontró evidencia suficiente."])
    res.ancho, res.alto = ancho, alto
    res.textos_leidos = len(textos)
    aptitud.evaluar(res, textos)
    res.segundos = time.perf_counter() - t0
    return res


def _mejor(a: Resultado, b: Resultado) -> bool:
    """¿El ajuste a es preferible al b? Más puntos usados; a igualdad, menor residuo."""
    na = sum(p.usado for p in a.puntos)
    nb = sum(p.usado for p in b.puntos)
    if na != nb:
        return na > nb
    return (a.error_medio_m or 0) < (b.error_medio_m or 0)


def _por_cuadricula(etqs: list[Etiqueta], textos: list[Texto], ancho: int, alto: int,
                    crs_forzado: str | None, motivos: list[str]) -> Resultado | None:
    geo = coordenadas.expandir_minutos([e for e in etqs if e.clase in ("geografica", "minutos")], ancho, alto)
    planas = [e for e in etqs if e.clase == "plana"]

    # 1) cuadrícula geográfica: no necesita que el usuario diga nada. Primero solo
    #    con etiquetas inequívocas (con °, minutos, letra o signo); después con todas.
    fuertes = [e for e in geo if e.fuerte]
    r = None
    for grupo in ([fuertes, geo] if len(fuertes) < len(geo) else [geo]):
        intento: list[str] = []
        r = _intentar(grupo, ancho, alto, geografica=True, motivos=intento)
        if r:
            break
    if not r:
        motivos += intento
    if r:
        ax, ay = r
        crs, aviso = datum_o_forzado(textos, crs_forzado, geografica=True)
        if aviso:
            motivos.append(aviso)
        return _resultado(ax, ay, crs, "cuadricula-geografica", motivos)

    # 2) cuadrícula plana: necesita saber el sistema
    if len(planas) >= 2 * ajuste.MIN_POR_EJE:
        r = _intentar(planas, ancho, alto, geografica=False, motivos=motivos)
        if r:
            ax, ay = r
            crs, explicacion = (crs_forzado, "indicado con --crs") if crs_forzado else crs_mod.sistema_plano(textos)
            if crs is None:
                motivos.append(
                    f"Hay una cuadrícula plana coherente, pero {explicacion}. "
                    "Indica el sistema con --crs (por ejemplo --crs EPSG:9377)."
                )
                return None
            motivos.append(f"Sistema de coordenadas: {crs} ({explicacion}).")
            return _resultado(ax, ay, crs, "cuadricula-plana", motivos)
    return None


def datum_o_forzado(textos, crs_forzado, geografica: bool):
    if crs_forzado:
        return crs_forzado, None
    return crs_mod.datum_geografico(textos)


def _intentar(etqs: list[Etiqueta], ancho: int, alto: int, geografica: bool, motivos: list[str]):
    nombre = "geográfica" if geografica else "plana"
    if not etqs:
        return None
    ax, ay = ajuste.ajustar_ejes(etqs, ancho, alto)
    if (ax is None or ay is None) and geografica and any(e.clase == "minutos" for e in etqs):
        # pocas etiquetas de grados completos: se siembra con dos y las marcas de minutos verifican
        ax2, ay2 = ajuste.ajustar_ejes(etqs, ancho, alto, minimo=2)
        if ax2 is not None and ay2 is not None:
            ax, ay = ax2, ay2
    if ax is None or ay is None:
        faltan = [e for e, a in (("X (longitud/este)", ax), ("Y (latitud/norte)", ay)) if a is None]
        motivos.append(f"Cuadrícula {nombre}: no hay al menos {ajuste.MIN_POR_EJE} etiquetas coherentes en "
                       + " ni en ".join(faltan) + f" ({len(etqs)} etiquetas leídas).")
        return None
    # una misma etiqueta sin letra no puede ser latitud y longitud a la vez
    comunes = {id(e.texto) for e, _ in ax.usados} & {id(e.texto) for e, _ in ay.usados}
    if comunes:
        motivos.append(f"Cuadrícula {nombre}: las mismas etiquetas encajan en ambos ejes; es ambiguo.")
        return None
    ajuste.completar_giro(ax, ay)
    if geografica:
        ajuste.incorporar_minutos(etqs, ax, ay, ancho, alto)
    cortos = [a.eje for a in (ax, ay) if len(a.usados) < ajuste.MIN_POR_EJE]
    if cortos:
        motivos.append(f"Cuadrícula {nombre}: el eje {' y '.join(cortos)} tiene menos de {ajuste.MIN_POR_EJE} "
                       "etiquetas coherentes, incluidas las marcas de minutos.")
        return None
    ok, porque = ajuste.geometria_coherente(ax, ay)
    if not ok:
        motivos.append(f"Cuadrícula {nombre}: {porque}; las etiquetas no describen una cuadrícula con el norte arriba.")
        return None
    if not (ajuste.intervalo_regular(ax, geografica) and ajuste.intervalo_regular(ay, geografica)):
        motivos.append(f"Cuadrícula {nombre}: los valores no siguen un intervalo regular; "
                       "parecen números sueltos y no una cuadrícula.")
        return None
    ok, razon = ajuste.escala_coherente(ax, ay, geografica)
    if not ok:
        motivos.append(f"Cuadrícula {nombre}: las escalas de los dos ejes no concuerdan (razón {razon:.2f}); "
                       "probablemente se mezclaron números que no son coordenadas.")
        return None
    if geografica:
        lat_s = ay.valor(ancho / 2, 0)
        lat_i = ay.valor(ancho / 2, alto)
        lon_i = ax.valor(0, alto / 2)
        lon_d = ax.valor(ancho, alto / 2)
        if not (-90 <= min(lat_s, lat_i) and max(lat_s, lat_i) <= 90 and -180 <= lon_i and lon_d <= 180):
            motivos.append(f"Cuadrícula {nombre}: el ajuste da coordenadas imposibles.")
            return None
    return ax, ay


def _resultado(ax, ay, crs: str, metodo: str, motivos: list[str]) -> Resultado:
    from .salidas import metros_por_unidad

    lat = ay.valor(0, 0) if metodo == "cuadricula-geografica" else None
    puntos = ajuste.puntos_de_control(ax, metros_por_unidad(crs, lat, "X")) + \
        ajuste.puntos_de_control(ay, metros_por_unidad(crs, lat, "Y"))
    residuos = [p.residuo for p in puntos if p.usado and p.residuo is not None]
    rms = math.sqrt(sum(r * r for r in residuos) / len(residuos)) if residuos else None
    gt = (float(ax.p[2]), float(ax.p[0]), float(ax.p[1]), float(ay.p[2]), float(ay.p[0]), float(ay.p[1]))
    if not (ax.completo or ay.completo):
        motivos.append("No hubo etiquetas en bordes opuestos para medir el giro: se asume el mapa sin girar.")
    return Resultado("ubicado", metodo, crs, gt, puntos, rms, motivos)
