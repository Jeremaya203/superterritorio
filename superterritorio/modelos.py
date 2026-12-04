"""Tipos compartidos entre las etapas del proceso."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Eje = Literal["X", "Y"]
Clase = Literal["geografica", "plana", "minutos"]


@dataclass(frozen=True)
class Texto:
    """Un fragmento de texto leído por el OCR, con su caja en píxeles de la imagen."""

    texto: str
    caja: tuple[tuple[float, float], ...]  # cuatro esquinas (columna, fila)
    confianza: float

    @property
    def centro(self) -> tuple[float, float]:
        xs = [p[0] for p in self.caja]
        ys = [p[1] for p in self.caja]
        return (sum(xs) / len(xs), sum(ys) / len(ys))

    @property
    def ancho(self) -> float:
        xs = [p[0] for p in self.caja]
        return max(xs) - min(xs)

    @property
    def alto(self) -> float:
        ys = [p[1] for p in self.caja]
        return max(ys) - min(ys)


@dataclass
class Etiqueta:
    """Una etiqueta de coordenada interpretada a partir de un texto.

    `valor` está en grados decimales (clase geografica), en metros u otra unidad
    plana (clase plana) o en grados parciales sin la parte entera (clase minutos).
    `eje` es None cuando el texto no dice si es latitud/norte o longitud/este.
    `con_signo` indica si el texto fija el signo (letra N/S/E/W/O o un «-»).
    """

    texto: Texto
    valor: float
    clase: Clase
    eje: Eje | None = None
    con_signo: bool = False
    fuerte: bool = True  # False: decimal suelto («85.3»), que igual puede ser una cota o una distancia
    posicion: tuple[float, float] | None = None  # afinada con la marca o línea de la cuadrícula

    @property
    def punto(self) -> tuple[float, float]:
        return self.posicion or self.texto.centro


@dataclass
class PuntoControl:
    """Una restricción usada (o descartada) en el ajuste."""

    columna: float
    fila: float
    eje: Eje | None
    valor_mapa: float | tuple[float, float]
    origen: str  # texto que lo produjo
    usado: bool = True
    residuo: float | None = None  # en metros
    motivo: str = ""


@dataclass
class Resultado:
    """Lo que la herramienta concluye sobre una imagen."""

    estado: Literal["ubicado", "abstencion"]
    metodo: str | None = None  # "cuadricula-geografica", "cuadricula-plana", "toponimos"
    crs: str | None = None  # p. ej. "EPSG:4326"
    geotransform: tuple[float, float, float, float, float, float] | None = None
    puntos: list[PuntoControl] = field(default_factory=list)
    error_medio_m: float | None = None  # RMS de residuos, en metros aproximados
    motivos: list[str] = field(default_factory=list)  # por qué se abstuvo o advertencias
    ancho: int = 0
    alto: int = 0
    textos_leidos: int = 0
    segundos: float = 0.0
    # Para qué sirve (ver aptitud.py)
    escala: int | None = None  # denominador de la escala impresa en el mapa
    pixel_m: float | None = None  # lado de un píxel en el terreno
    error_px: float | None = None  # error medio de los puntos de control, en píxeles
    tolerancia_nmas_m: float | None = None
    aptitud: str | None = None  # "visualizar", "superponer" o "verificar"
    aptitud_texto: str = ""
    # Ayuda humana: lo que indicó la persona y lo que la herramienta no pudo resolver sola
    indicado: list[str] = field(default_factory=list)  # p. ej. "escala 1:250 000 (indicada por ti)"
    preguntas: list[str] = field(default_factory=list)  # "escala", "datum", "crs", "pais"
