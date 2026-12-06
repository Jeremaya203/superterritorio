"""Barrido (swipe): arrastrar sobre el lienzo para destapar lo que hay debajo de la imagen ubicada.

Solo cambia lo que se ve: no escribe archivos ni modifica capas. Funciona así: se dibuja aparte
el mapa *sin* la capa ubicada y, encima del lienzo, se pinta ese dibujo solo del lado de la línea
de barrido. Del otro lado se sigue viendo el lienzo normal, con la capa.
"""

from __future__ import annotations

from qgis.core import QgsMapRendererParallelJob, QgsMapSettings
from qgis.gui import QgsMapCanvasItem, QgsMapTool
from qgis.PyQt.QtCore import QPointF, QRectF, Qt
from qgis.PyQt.QtGui import QColor, QCursor, QPen

NARANJA = "#F97316"
UMBRAL_PX = 4  # cuánto hay que arrastrar antes de decidir si el barrido es horizontal o vertical

VERTICAL = "vertical"      # línea vertical: se arrastra de lado a lado
HORIZONTAL = "horizontal"  # línea horizontal: se arrastra de arriba abajo


def orientacion_del_arrastre(dx: float, dy: float, umbral: float = UMBRAL_PX) -> str | None:
    """La dirección dominante del arrastre, o None si todavía es muy corto para decidir."""
    if max(abs(dx), abs(dy)) < umbral:
        return None
    return VERTICAL if abs(dx) >= abs(dy) else HORIZONTAL


def zona_sin_capa(orientacion: str, posicion: float, ancho: float, alto: float) -> tuple[float, float, float, float]:
    """Rectángulo (x, y, ancho, alto) donde se destapa lo de abajo: a la derecha o debajo de la línea."""
    if orientacion == VERTICAL:
        x = min(max(posicion, 0.0), ancho)
        return x, 0.0, ancho - x, alto
    y = min(max(posicion, 0.0), alto)
    return 0.0, y, ancho, alto - y


class CortinaBarrido(QgsMapCanvasItem):
    """Lo que se pinta encima del lienzo: el mapa sin la capa, recortado por la línea de barrido."""

    def __init__(self, lienzo, id_capa: str):
        super().__init__(lienzo)
        self.lienzo = lienzo
        self.id_capa = id_capa
        self.imagen = None
        self.trabajo: QgsMapRendererParallelJob | None = None
        self.orientacion: str | None = None
        self.posicion = 0.0  # en píxeles, relativa a la esquina del ítem

    def dibujar(self) -> None:
        """Vuelve a dibujar en segundo plano el mapa sin la capa (al cambiar la vista o el estilo)."""
        self.cancelar()
        ajustes = QgsMapSettings(self.lienzo.mapSettings())
        ajustes.setLayers([c for c in ajustes.layers() if c is not None and c.id() != self.id_capa])
        trabajo = QgsMapRendererParallelJob(ajustes)
        trabajo.finished.connect(lambda: self._listo(trabajo, ajustes.visibleExtent()))
        self.trabajo = trabajo
        trabajo.start()

    def _listo(self, trabajo, extension) -> None:
        if trabajo is not self.trabajo:  # un dibujo viejo, ya reemplazado
            return
        self.trabajo = None
        self.imagen = trabajo.renderedImage()
        self.setRect(extension)
        self.update()

    def cancelar(self) -> None:
        if self.trabajo is not None:
            trabajo, self.trabajo = self.trabajo, None
            trabajo.cancelWithoutBlocking()

    def mover(self, punto_en_lienzo) -> None:
        """Pone la línea donde está el cursor (coordenadas del widget del lienzo)."""
        local = self.lienzo.mapToScene(punto_en_lienzo) - self.pos()
        self.posicion = local.x() if self.orientacion == VERTICAL else local.y()
        self.update()

    def paint(self, painter, *args) -> None:  # noqa: D401 — firma de QgsMapCanvasItem
        if self.imagen is None or self.orientacion is None:
            return
        caja = self.boundingRect()
        x, y, an, al = zona_sin_capa(self.orientacion, self.posicion, caja.width(), caja.height())
        painter.save()
        painter.setClipRect(QRectF(x, y, an, al))
        painter.drawImage(QRectF(0, 0, caja.width(), caja.height()), self.imagen)
        painter.restore()
        painter.setPen(QPen(QColor(NARANJA), 2))
        if self.orientacion == VERTICAL:
            painter.drawLine(QPointF(x, 0), QPointF(x, caja.height()))
        else:
            painter.drawLine(QPointF(0, y), QPointF(caja.width(), y))


class HerramientaBarrido(QgsMapTool):
    """Herramienta del lienzo: clic y arrastre para barrer la capa ubicada."""

    def __init__(self, lienzo, capa):
        super().__init__(lienzo)
        self.id_capa = capa.id()
        self.cortina: CortinaBarrido | None = None
        self._inicio = None
        self.setCursor(QCursor(Qt.CursorShape.SplitHCursor))

    def activate(self) -> None:
        super().activate()
        self.cortina = CortinaBarrido(self.canvas(), self.id_capa)
        self.canvas().mapCanvasRefreshed.connect(self.cortina.dibujar)
        self.cortina.dibujar()

    def deactivate(self) -> None:
        self.limpiar()
        super().deactivate()

    def limpiar(self) -> None:
        """Quita la cortina del lienzo. Se puede llamar más de una vez."""
        cortina, self.cortina = self.cortina, None
        if cortina is None:
            return
        try:
            self.canvas().mapCanvasRefreshed.disconnect(cortina.dibujar)
        except (TypeError, RuntimeError):
            pass
        cortina.cancelar()
        escena = self.canvas().scene()
        if escena is not None:
            escena.removeItem(cortina)

    def canvasPressEvent(self, e) -> None:  # noqa: N802
        if e.button() != Qt.MouseButton.LeftButton or self.cortina is None:
            return
        self._inicio = e.pos()
        self.cortina.orientacion = None

    def canvasMoveEvent(self, e) -> None:  # noqa: N802
        if self._inicio is None or self.cortina is None:
            return
        if self.cortina.orientacion is None:
            d = e.pos() - self._inicio
            self.cortina.orientacion = orientacion_del_arrastre(d.x(), d.y())
            if self.cortina.orientacion is None:
                return
            forma = Qt.CursorShape.SplitHCursor if self.cortina.orientacion == VERTICAL else Qt.CursorShape.SplitVCursor
            self.canvas().setCursor(QCursor(forma))
        self.cortina.mover(e.pos())

    def canvasReleaseEvent(self, e) -> None:  # noqa: N802
        self._inicio = None  # la línea se queda donde se soltó, para mirar con calma
