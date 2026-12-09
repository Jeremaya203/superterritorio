"""Registro del plugin en QGIS: acción en el menú Ráster y en la barra, y el panel."""

from __future__ import annotations

from qgis.core import QgsProject
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction

from .panel import ICONO, PanelDock

MENU = "&superterritorio"


class SuperterritorioPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.accion: QAction | None = None
        self.dock: PanelDock | None = None

    def initGui(self) -> None:  # noqa: N802
        self.accion = QAction(QIcon(ICONO), "Ubicar mapa (superterritorio)", self.iface.mainWindow())
        self.accion.setToolTip("Georreferenciar automáticamente la imagen de un mapa")
        self.accion.setCheckable(True)
        self.accion.toggled.connect(self._mostrar)
        self.iface.addRasterToolBarIcon(self.accion)
        self.iface.addPluginToRasterMenu(MENU, self.accion)

    def _asegurar_dock(self) -> PanelDock:
        if self.dock is None:
            self.dock = PanelDock(self.iface, self.iface.mainWindow())
            self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
            self.dock.visibilityChanged.connect(self._sincronizar)
        return self.dock

    def _mostrar(self, visible: bool) -> None:
        if visible or self.dock is not None:
            self._asegurar_dock().setVisible(visible)
            if visible:
                self.dock.raise_()

    def _sincronizar(self, visible: bool) -> None:
        if self.accion is not None and self.accion.isChecked() != visible:
            self.accion.blockSignals(True)
            self.accion.setChecked(visible)
            self.accion.blockSignals(False)

    def unload(self) -> None:
        if self.dock is not None:
            self.dock.panel.cerrar_barrido()
            try:
                QgsProject.instance().layersWillBeRemoved.disconnect(self.dock.panel._capas_que_se_van)
            except (TypeError, RuntimeError):
                pass
            for tarea in (self.dock.panel.tarea, self.dock.panel.instalacion):
                if tarea is not None:
                    tarea.al_terminar = None  # el panel desaparece: que la tarea no lo toque al terminar
                    tarea.cancel()
            self.iface.removeDockWidget(self.dock)
            self.dock.deleteLater()
            self.dock = None
        if self.accion is not None:
            self.iface.removePluginRasterMenu(MENU, self.accion)
            self.iface.removeRasterToolBarIcon(self.accion)
            self.accion.deleteLater()
            self.accion = None
