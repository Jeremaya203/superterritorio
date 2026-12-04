"""Proceso completo: imagen → textos → etiquetas → ajuste → resultado."""

from __future__ import annotations

import copy
import math
import re
import time

import numpy as np

from . import ajuste, aptitud, coordenadas, crs as crs_mod, marcas, ocr, proyeccion, toponimos
from .modelos import Etiqueta, Resultado, Texto


def ubicar_imagen(
    img: np.ndarray,
    motor_ocr: str = "pp-ocrv5",
    crs_forzado: str | None = None,
    pais: str | None = None,
    usar_toponimos: bool = True,
    textos: list[Texto] | None = None,
    escala: int | None = None,
    datum: str | None = None,
    excluir: list[tuple[str, float, float]] | None = None,
    dpi: float | None = None,
) -> Resultado:
    """Ubica la imagen de un mapa.

    Ayuda humana opcional (cuando la máquina no pudo resolverlo sola): `escala`
    (denominador), `datum` (CRS geográfico, p. ej. EPSG:4686) y `excluir`
    (textos que la persona descarta, como (texto, columna, fila)). Lo indicado
    queda anotado en el resultado como indicado por la persona.

    `dpi`: resolución a la que se rasterizó un PDF. Con ella se conoce el tamaño real
    de cada píxel y la escala impresa sirve para descartar ubicaciones imposibles.
    """
    t0 = time.perf_counter()
    alto, ancho = img.shape[:2]
    if textos is None:
        textos = ocr.leer_por_mosaicos(img, ocr.motor(motor_ocr))
    indicado: list[str] = []
    if excluir:
        antes = len(textos)
        textos = [t for t in textos if not _excluido(t, excluir)]
        n = antes - len(textos)
        if n:
            indicado.append(f"{n} {'texto descartado' if n == 1 else 'textos descartados'} por ti")
    if datum:
        nombre = next((n for c, n in crs_mod.DATUMS.values() if c == datum), datum)
        indicado.append(f"datum {nombre} (indicado por ti)")
    if crs_forzado:
        indicado.append(f"sistema {crs_forzado} (indicado por ti)")
    if pais:
        indicado.append(f"país {pais.upper()} para los topónimos (indicado por ti)")
    etqs = coordenadas.etiquetas(textos)
    motivos: list[str] = []

    # Dos lecturas de dónde está cada etiqueta: el centro del texto, o la marca de
    # la cuadrícula pegada a él. Gana la que deja más etiquetas coherentes y, a
    # igualdad, menor residuo: una marca mal encontrada se delata en los residuos.
    res = _por_cuadricula(etqs, textos, ancho, alto, crs_forzado, motivos, datum, pais)
    afinadas = [copy.copy(e) for e in etqs]
    marcas.afinar(afinadas, img)
    if any(e.posicion for e in afinadas):
        mot2: list[str] = []
        res2 = _por_cuadricula(afinadas, textos, ancho, alto, crs_forzado, mot2, datum, pais)
        if res2 is not None and (res is None or _mejor(res2, res) or _afinado_aceptable(res2, res)):
            res, motivos = res2, mot2
    if res is None and usar_toponimos:
        gt, puntos, mot = toponimos.ubicar(textos, ancho, alto, pais, img=img if img.any() else None)
        if gt is not None:
            usados = [p.residuo for p in puntos if p.usado and p.residuo is not None]
            res = Resultado("ubicado", "toponimos", "EPSG:3857", gt, puntos,
                            float(np.sqrt(np.mean(np.square(usados)))) if usados else None, motivos + mot)
            res.ancho, res.alto = ancho, alto
            fuera = _escala_imposible(res, textos, dpi)
            if fuera:
                motivos += [fuera]
                res = None
        else:
            motivos += mot
    if res is None:
        res = Resultado("abstencion", motivos=motivos or ["No se encontró evidencia suficiente."])
    res.ancho, res.alto = ancho, alto
    res.textos_leidos = len(textos)
    res.indicado = indicado
    aptitud.evaluar(res, textos, escala)
    res.preguntas = _preguntas(res, pais, datum, crs_forzado, usar_toponimos)
    res.segundos = time.perf_counter() - t0
    return res


def _excluido(t: Texto, excluir: list[tuple[str, float, float]]) -> bool:
    c, f = t.centro
    tol = max(40.0, 2 * t.alto)
    return any(t.texto == x and math.hypot(c - col, f - fil) <= tol for x, col, fil in excluir)


def _preguntas(res: Resultado, pais, datum, crs_forzado, usar_toponimos) -> list[str]:
    """Lo que una persona podría completar para mejorar el resultado."""
    q = []
    texto = " ".join(res.motivos)
    if res.estado == "ubicado":
        if (res.metodo or "").startswith("cuadricula") and res.escala is None:
            q.append("escala")
        if res.metodo == "cuadricula-geografica" and not datum and "no nombra su datum" in texto:
            q.append("datum")
    else:
        if "--crs" in texto and not crs_forzado:
            q.append("crs")
        if usar_toponimos and not pais:
            q.append("pais")
    return q


def _afinado_aceptable(afinado: Resultado, crudo: Resultado) -> bool:
    """Con las marcas de la cuadrícula se prefiere aunque el residuo sea algo mayor: si
    todas las etiquetas están corridas lo mismo respecto a su marca (texto alineado a un
    lado), los centros dan un residuo bajísimo y un mapa entero desplazado. Se tolera
    perder un punto o el 10 %: una marca mal encontrada queda fuera del ajuste."""
    na = sum(p.usado for p in afinado.puntos)
    nb = sum(p.usado for p in crudo.puntos)
    ea, eb = afinado.error_medio_m or 0.0, crudo.error_medio_m or 0.0
    return afinado.crs == crudo.crs and na >= nb - max(1, 0.1 * nb) and ea <= 2 * eb + 1.0


def _mejor(a: Resultado, b: Resultado) -> bool:
    """¿El ajuste a es preferible al b? Más puntos usados; a igualdad, menor residuo."""
    na = sum(p.usado for p in a.puntos)
    nb = sum(p.usado for p in b.puntos)
    if na != nb:
        return na > nb
    return (a.error_medio_m or 0) < (b.error_medio_m or 0)


def _por_cuadricula(etqs: list[Etiqueta], textos: list[Texto], ancho: int, alto: int,
                    crs_forzado: str | None, motivos: list[str], datum: str | None = None,
                    pais: str | None = None) -> Resultado | None:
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
        crs, aviso = datum_o_forzado(textos, crs_forzado, geografica=True, datum=datum)
        if aviso:
            motivos.append(aviso)
        res = _resultado(ax, ay, crs, "cuadricula-geografica", motivos)
        nota = proyeccion.quizas_proyectar(res, ax, ay, ancho, alto)
        if nota:
            motivos.append(nota)
        return res

    # 2) cuadrícula plana: necesita saber el sistema
    if len(planas) >= 2 * ajuste.MIN_POR_EJE:
        r = _intentar(planas, ancho, alto, geografica=False, motivos=motivos)
        if r:
            ax, ay = r
            crs, explicacion = (crs_forzado, "indicado con --crs") if crs_forzado else crs_mod.sistema_plano(textos)
            if crs is None:
                crs, explicacion = _elegir_sistema(ax, ay, textos, ancho, alto, pais, explicacion)
            if crs is None:
                motivos.append(
                    f"Hay una cuadrícula plana coherente, pero {explicacion}. "
                    "Indica el sistema con --crs (por ejemplo --crs EPSG:9377)."
                )
                return None
            motivos.append(f"Sistema de coordenadas: {crs} ({explicacion}).")
            return _resultado(ax, ay, crs, "cuadricula-plana", motivos)
    return None


# El centro de un mapa de Colombia cae aquí (con margen para San Andrés y los límites).
_CAJA_CO = (-82.5, -4.5, -66.0, 13.8)


def _elegir_sistema(ax, ay, textos, ancho, alto, pais, explicacion):
    """Cuadrícula plana sin sistema nombrado: prueba los posibles y se queda con el que
    pone los nombres de lugares del mapa donde están escritos. Si ninguno destaca con
    claridad, no elige: devuelve (None, explicación) y la herramienta pregunta."""
    candidatos, origen = crs_mod.candidatos_planos(textos, pais)
    if not candidatos:
        return None, explicacion
    from pyproj import Transformer

    gt = (float(ax.p[2]), float(ax.p[0]), float(ax.p[1]), float(ay.p[2]), float(ay.p[0]), float(ay.p[1]))
    cx, cy = ancho / 2, alto / 2
    obs = toponimos.observaciones(textos, pais)
    puntaje = []
    for c in candidatos:
        lon, lat = Transformer.from_crs(c, "EPSG:4326", always_xy=True).transform(
            gt[0] + cx * gt[1] + cy * gt[2], gt[3] + cx * gt[4] + cy * gt[5])
        if not (_CAJA_CO[0] <= lon <= _CAJA_CO[2] and _CAJA_CO[1] <= lat <= _CAJA_CO[3]):
            continue
        puntaje.append((toponimos.acuerdo(obs, gt, c, ancho, alto), c))
    puntaje.sort(reverse=True)
    if not puntaje:
        return None, f"{origen}, pero con ninguno el mapa cae en Colombia"
    mejor, crs = puntaje[0]
    segundo = puntaje[1][0] if len(puntaje) > 1 else 0
    if mejor >= 3 and mejor >= 2 * segundo + 1:
        return crs, (f"{origen}; con {crs} caen en su sitio {mejor} nombres de lugares del mapa "
                     f"y con el siguiente, {segundo}")
    return None, (f"{origen} y los nombres de lugares no deciden entre ellos "
                  f"({', '.join(f'{c}: {n}' for n, c in puntaje[:3])} coincidencias)")


_ESCALA_TXT = re.compile(r"\b1\s?[:;]\s?(\d{1,3}(?:[.\s'’]\d{3})+|\d{3,8})\b")


def escalas_mencionadas(textos: list[Texto]) -> list[int]:
    """Todos los denominadores «1:N» que aparecen en el mapa (de presentación, de trabajo, de la base…)."""
    out = set()
    for t in textos:
        for m in _ESCALA_TXT.finditer(t.texto):
            n = int(re.sub(r"\D", "", m.group(1)))
            if 500 <= n <= 50_000_000:
                out.add(n)
    return sorted(out)


def _escala_imposible(res: Resultado, textos: list[Texto], dpi: float | None) -> str | None:
    """Una ubicación por topónimos implica un tamaño de píxel en el terreno. Si el mapa
    imprime su escala, ese tamaño tiene que cuadrar con alguna de las escalas que menciona:
    en un PDF (dpi conocido) dentro de un factor 1,5; en una imagen, con una resolución de
    escaneo creíble (50 a 1200 dpi). Si no cuadra, la ubicación es casualidad."""
    escalas = escalas_mencionadas(textos)
    px_m = aptitud.tamano_pixel_m(res)
    if not escalas or not px_m:
        return None
    lista = ", ".join(_escala(n) for n in escalas[:4])
    implicita = px_m / (0.0254 / dpi) if dpi else None
    if dpi:
        if any(1 / 1.5 <= implicita / n <= 1.5 for n in escalas):
            return None
        return (f"Los nombres de lugares dan una ubicación a escala {_escala(implicita)}, pero el mapa dice {lista}: "
                "no concuerdan, así que la coincidencia de nombres es casualidad.")
    if any(50 <= n * 0.0254 / px_m <= 1200 for n in escalas):
        return None
    return (f"Los nombres de lugares dan {px_m:.0f} m por píxel, imposible para un mapa a {lista} "
            "escaneado o exportado a una resolución normal: la coincidencia de nombres es casualidad.")


def _escala(n: float) -> str:
    return "1:" + f"{n:,.0f}".replace(",", " ")


def datum_o_forzado(textos, crs_forzado, geografica: bool, datum: str | None = None):
    if datum:
        return datum, None
    # un --crs plano no sirve para una cuadrícula en grados
    if crs_forzado and _es_geografico(crs_forzado):
        return crs_forzado, None
    return crs_mod.datum_geografico(textos)


def _es_geografico(crs: str) -> bool:
    try:
        from pyproj import CRS

        return CRS.from_user_input(crs).is_geographic
    except Exception:  # noqa: BLE001 - un CRS ilegible no se usa
        return False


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
    else:
        nota = ajuste.armonizar_planos(ax, ay, ajuste.TOLERANCIA_RELATIVA * max(ancho, alto), etqs)
        if nota:
            motivos.append(f"Cuadrícula {nombre}: {nota}")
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
