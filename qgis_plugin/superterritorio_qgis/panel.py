"""Panel acoplable: elegir un mapa, ubicarlo y ver qué pasó."""

from __future__ import annotations

import html
import os
import time
from pathlib import Path

from qgis.core import Qgis, QgsApplication, QgsMapLayerProxyModel, QgsProject, QgsRasterLayer, QgsSettings
from qgis.gui import QgsCollapsibleGroupBox, QgsDockWidget, QgsFileWidget, QgsMapLayerComboBox
from qgis.PyQt.QtCore import Qt, QTimer, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QIcon
from qgis.PyQt.QtWidgets import (
    QAction,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from . import capas, nucleo
from .tarea import TareaUbicar

CARPETA = Path(__file__).resolve().parent
ICONO = str(CARPETA / "icon.svg")
CLAVE = "superterritorio/"

NARANJA = "#F97316"
CAMPO = "#2E1065"
LAMINA = "#140828"
TEXTO_CLARO = "#F6F2FB"

ESTILO = f"""
QFrame#encabezado {{ background: {LAMINA}; border-bottom: 2px solid {NARANJA}; }}
QLabel#titulo {{ color: {TEXTO_CLARO}; font-weight: 600; font-size: 13pt; }}
QLabel#lema {{ color: #CBBFE0; }}
QPushButton#ubicar {{ background: {NARANJA}; color: {LAMINA}; font-weight: 600;
                      border: none; border-radius: 4px; padding: 6px 14px; }}
QPushButton#ubicar:hover {{ background: #FB923C; }}
QPushButton#ubicar:disabled {{ background: #FDBA8C; color: #6B5A7E; }}
QFrame#tarjeta {{ border: 1px solid palette(mid); border-left: 3px solid {NARANJA}; border-radius: 4px; }}
QFrame#tarjeta[estado="abstencion"] {{ border-left: 3px solid {CAMPO}; }}
QFrame#tarjeta[estado="error"] {{ border-left: 3px solid #dc2626; }}
QFrame#aviso {{ border: 1px solid {NARANJA}; border-radius: 4px; }}
QProgressBar {{ max-height: 6px; border: none; background: palette(midlight); }}
QProgressBar::chunk {{ background: {NARANJA}; }}
"""

FILTRO = "Mapas (*.png *.jpg *.jpeg *.tif *.tiff *.gif *.pdf);;Todos los archivos (*)"


def _filtro_raster():
    if hasattr(Qgis, "LayerFilter"):  # QGIS ≥ 3.34
        return Qgis.LayerFilter.RasterLayer
    return QgsMapLayerProxyModel.Filter.RasterLayer


class PanelUbicar(QWidget):
    """El contenido del panel; `iface` puede ser None (pruebas sin interfaz)."""

    def __init__(self, iface=None, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.ajustes = QgsSettings()
        self.tarea: TareaUbicar | None = None
        self.ejecutable: str | None = None
        self.ultimo: nucleo.Resultado | None = None
        self.ultima_imagen: Path | None = None
        self.ultimo_mapa: Path | None = None
        self.capa_resultado: QgsRasterLayer | None = None
        self.capa_puntos = None
        self._reloj = QTimer(self)
        self._reloj.setInterval(1000)
        self._reloj.timeout.connect(self._tic)
        self._construir()
        self.buscar_ejecutable()

    # --- Construcción -----------------------------------------------------------
    def _construir(self) -> None:
        self.setStyleSheet(ESTILO)
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        cab = QFrame(objectName="encabezado")
        hc = QHBoxLayout(cab)
        hc.setContentsMargins(10, 8, 10, 8)
        icono = QLabel()
        icono.setPixmap(QIcon(ICONO).pixmap(30, 30))
        hc.addWidget(icono)
        textos = QVBoxLayout()
        textos.setSpacing(0)
        textos.addWidget(QLabel("superterritorio", objectName="titulo"))
        textos.addWidget(QLabel("Pega un mapa, te lo devuelvo en su lugar.", objectName="lema"))
        hc.addLayout(textos, 1)
        raiz.addWidget(cab)

        desplazable = QScrollArea()
        desplazable.setWidgetResizable(True)
        desplazable.setFrameShape(QFrame.Shape.NoFrame)
        desplazable.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        cuerpo = QWidget()
        v = QVBoxLayout(cuerpo)
        v.setContentsMargins(10, 10, 10, 10)
        v.setSpacing(8)
        desplazable.setWidget(cuerpo)
        raiz.addWidget(desplazable, 1)

        # Aviso de instalación (solo si no se encuentra el CLI)
        self.aviso = QFrame(objectName="aviso")
        va = QVBoxLayout(self.aviso)
        t = QLabel("<b>Falta la herramienta superterritorio.</b> El plugin la ejecuta aparte para que "
                   "sus dependencias (OCR, ONNX Runtime) no choquen con el Python de QGIS. "
                   "Instálala una vez en una terminal:")
        t.setWordWrap(True)
        va.addWidget(t)
        fila = QHBoxLayout()
        self.cmd_instalar = QLineEdit(nucleo.COMANDO_INSTALAR)
        self.cmd_instalar.setReadOnly(True)
        copiar = QPushButton("Copiar")
        copiar.clicked.connect(lambda: QApplication.clipboard().setText(nucleo.COMANDO_INSTALAR))
        fila.addWidget(self.cmd_instalar, 1)
        fila.addWidget(copiar)
        va.addLayout(fila)
        t2 = QLabel("¿Ya la tienes en otro lugar? Indica el ejecutable:")
        t2.setWordWrap(True)
        va.addWidget(t2)
        self.sel_ejecutable_aviso = QgsFileWidget()
        self.sel_ejecutable_aviso.fileChanged.connect(self._ejecutable_elegido)
        va.addWidget(self.sel_ejecutable_aviso)
        reintentar = QPushButton("Volver a buscar")
        reintentar.clicked.connect(self.buscar_ejecutable)
        va.addWidget(reintentar, 0, Qt.AlignmentFlag.AlignRight)
        v.addWidget(self.aviso)

        # Fuente
        v.addWidget(QLabel("<b>Mapa</b>"))
        self.op_capa = QRadioButton("Capa ráster del proyecto")
        self.op_archivo = QRadioButton("Archivo (imagen o PDF)")
        grupo = QButtonGroup(self)
        grupo.addButton(self.op_capa)
        grupo.addButton(self.op_archivo)
        self.combo_capa = QgsMapLayerComboBox()
        self.combo_capa.setFilters(_filtro_raster())
        self.combo_capa.setAllowEmptyLayer(True)
        self.sel_archivo = QgsFileWidget()
        self.sel_archivo.setFilter(FILTRO)
        self.sel_archivo.fileChanged.connect(lambda _: self.op_archivo.setChecked(True))
        self.combo_capa.layerChanged.connect(lambda c: c and self.op_capa.setChecked(True))
        v.addWidget(self.op_capa)
        v.addWidget(self.combo_capa)
        v.addWidget(self.op_archivo)
        v.addWidget(self.sel_archivo)
        (self.op_capa if self.combo_capa.currentLayer() else self.op_archivo).setChecked(True)

        # Opciones, plegadas
        self.opciones = QgsCollapsibleGroupBox("Opciones")
        f = QFormLayout(self.opciones)
        self.pais = QLineEdit(self.ajustes.value(CLAVE + "pais", "", type=str))
        self.pais.setMaxLength(2)
        self.pais.setPlaceholderText("CO")
        self.pais.setToolTip("Código ISO del país para buscar topónimos. Vacío: ciudades del mundo.")
        f.addRow("País (topónimos)", self.pais)
        self.crs = QLineEdit()
        self.crs.setPlaceholderText("Lo deduce del mapa")
        self.crs.setToolTip("Solo si el mapa no dice su sistema de coordenadas, p. ej. EPSG:9377.")
        f.addRow("CRS", self.crs)
        self.sin_toponimos = QCheckBox("Solo cuadrícula (sin topónimos)")
        f.addRow(self.sin_toponimos)
        self.pagina = QSpinBox()
        self.pagina.setRange(1, 9999)
        self.dpi = QSpinBox()
        self.dpi.setRange(72, 1200)
        self.dpi.setSingleStep(50)
        self.dpi.setValue(200)
        filapdf = QHBoxLayout()
        filapdf.addWidget(self.pagina)
        filapdf.addWidget(QLabel("dpi"))
        filapdf.addWidget(self.dpi)
        f.addRow("Página del PDF", filapdf)
        self.con_puntos = QCheckBox("Agregar capa de puntos de control")
        self.con_puntos.setChecked(self.ajustes.value(CLAVE + "puntos", True, type=bool))
        f.addRow(self.con_puntos)
        self.sel_salida = QgsFileWidget()
        self.sel_salida.setStorageMode(QgsFileWidget.StorageMode.GetDirectory)
        self.sel_salida.setFilePath(self.ajustes.value(CLAVE + "salida", "", type=str))
        self.sel_salida.lineEdit().setPlaceholderText("Junto al mapa, en «superterritorio/»")
        f.addRow("Carpeta de salida", self.sel_salida)
        self.sel_ejecutable = QgsFileWidget()
        self.sel_ejecutable.fileChanged.connect(self._ejecutable_elegido)
        f.addRow("Ejecutable", self.sel_ejecutable)
        self.opciones.setCollapsed(True)
        v.addWidget(self.opciones)

        # Acción
        fila = QHBoxLayout()
        self.boton = QPushButton("Ubicar mapa", objectName="ubicar")
        self.boton.clicked.connect(self.ubicar)
        self.cancelar = QPushButton("Cancelar")
        self.cancelar.clicked.connect(self._cancelar)
        self.cancelar.hide()
        fila.addWidget(self.boton, 1)
        fila.addWidget(self.cancelar)
        v.addLayout(fila)
        self.etapa = QLabel()
        self.etapa.setWordWrap(True)
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        v.addWidget(self.etapa)
        v.addWidget(self.barra)
        self.etapa.hide()
        self.barra.hide()

        # Resultado
        self.tarjeta = QFrame(objectName="tarjeta")
        vt = QVBoxLayout(self.tarjeta)
        self.texto = QLabel()
        self.texto.setWordWrap(True)
        self.texto.setTextFormat(Qt.TextFormat.RichText)
        self.texto.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        vt.addWidget(self.texto)
        fb = QHBoxLayout()
        self.b_reporte = QPushButton("Abrir reporte")
        self.b_reporte.clicked.connect(self.abrir_reporte)
        self.b_georef = QPushButton("Georreferenciador")
        self.b_georef.setToolTip("Revisar o ajustar los puntos a mano en el Georreferenciador de QGIS")
        self.b_georef.clicked.connect(self.abrir_georreferenciador)
        fb.addWidget(self.b_reporte)
        fb.addWidget(self.b_georef)
        vt.addLayout(fb)
        self.nota = QLabel()
        self.nota.setWordWrap(True)
        self.nota.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.nota.hide()
        vt.addWidget(self.nota)
        self.tarjeta.hide()
        v.addWidget(self.tarjeta)
        v.addStretch(1)

        pie = QLabel(f'<a href="{nucleo.REPOSITORIO}">Cómo funciona</a> · abierto y local · Provident.ia')
        pie.setOpenExternalLinks(True)
        pie.setStyleSheet("color: palette(mid);")
        v.addWidget(pie)

    # --- Ejecutable -------------------------------------------------------------
    def buscar_ejecutable(self) -> str | None:
        guardado = self.ajustes.value(CLAVE + "ejecutable", "", type=str)
        self.ejecutable = nucleo.localizar_ejecutable(guardado or None)
        self.aviso.setVisible(self.ejecutable is None)
        self.boton.setEnabled(self.ejecutable is not None and self.tarea is None)
        if self.ejecutable:
            self.sel_ejecutable.blockSignals(True)
            self.sel_ejecutable.setFilePath(self.ejecutable)
            self.sel_ejecutable.blockSignals(False)
        return self.ejecutable

    def usar_ejecutable(self, ruta: str) -> None:
        self.ajustes.setValue(CLAVE + "ejecutable", ruta)
        self.buscar_ejecutable()

    def _ejecutable_elegido(self, ruta: str) -> None:
        if ruta and nucleo.es_ejecutable(ruta):
            self.usar_ejecutable(ruta)
        elif ruta:
            self._mostrar_error([f"{ruta} no es un ejecutable."])

    # --- Flujo ------------------------------------------------------------------
    def mapa_elegido(self) -> Path | None:
        if self.op_capa.isChecked():
            capa = self.combo_capa.currentLayer()
            if capa is None:
                return None
            ruta = nucleo.ruta_de_capa(capa.source())
            return Path(ruta) if ruta and os.path.isfile(ruta) else None
        ruta = self.sel_archivo.filePath().strip()
        return Path(ruta) if ruta else None

    def opciones_elegidas(self) -> nucleo.Opciones:
        return nucleo.Opciones(pais=self.pais.text(), crs=self.crs.text(),
                               sin_toponimos=self.sin_toponimos.isChecked(),
                               pagina=self.pagina.value(), dpi=self.dpi.value())

    def ubicar(self) -> TareaUbicar | None:
        if self.tarea is not None:
            return None
        if not self.ejecutable and not self.buscar_ejecutable():
            return None
        mapa = self.mapa_elegido()
        if mapa is None:
            self._mostrar_error(["Elige una capa ráster que venga de un archivo, o un archivo de imagen o PDF."])
            return None
        if not mapa.is_file():
            self._mostrar_error([f"No encuentro el archivo {mapa}."])
            return None
        if not nucleo.admitido(mapa):
            self._mostrar_error([f"{mapa.suffix or 'Ese formato'} no está admitido: usa PNG, JPEG, TIFF, GIF o PDF."])
            return None
        salida = Path(self.sel_salida.filePath().strip() or nucleo.carpeta_salida_por_defecto(mapa))
        try:
            salida.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self._mostrar_error([f"No puedo escribir en {salida}: {e}. Elige otra carpeta en Opciones."])
            return None
        self.ajustes.setValue(CLAVE + "pais", self.pais.text().strip().upper())
        self.ajustes.setValue(CLAVE + "puntos", self.con_puntos.isChecked())

        self._opciones = self.opciones_elegidas()
        self.ultimo_mapa, self._salida = mapa, salida
        comando = nucleo.construir_comando(self.ejecutable, mapa, salida, self._opciones)
        self.tarea = TareaUbicar(comando, self._terminada)
        self._en_curso(True)
        QgsApplication.taskManager().addTask(self.tarea)
        return self.tarea

    def _en_curso(self, si: bool) -> None:
        self.boton.setEnabled(not si and self.ejecutable is not None)
        self.cancelar.setVisible(si)
        self.etapa.setVisible(si)
        self.barra.setVisible(si)
        if si:
            self.tarjeta.hide()
            self.barra.setRange(0, 0)  # no hay avance medible dentro del OCR: barra indeterminada
            self._t0 = time.monotonic()
            self._tic()
            self._reloj.start()
        else:
            self._reloj.stop()

    def _tic(self) -> None:
        s = int(time.monotonic() - self._t0)
        self.etapa.setText(f"<b>1 de 2 · Leyendo el mapa</b> ({s} s)<br>OCR del texto y ajuste de la cuadrícula "
                           "o de los topónimos. Un pantallazo tarda segundos; una hoja escaneada grande, "
                           "hasta un minuto.")

    def _cancelar(self) -> None:
        if self.tarea is not None:
            self.etapa.setText("Cancelando…")
            self.tarea.cancel()

    def _terminada(self, tarea: TareaUbicar) -> None:
        self.tarea = None
        if tarea.cancelada or tarea.resultado is None:
            self._en_curso(False)
            self._mostrar("error", "<b>Cancelado.</b> No se agregó nada al proyecto.")
            return
        res = tarea.resultado
        self.ultimo = res
        if res.ubicado:
            self._reloj.stop()
            self.etapa.setText("<b>2 de 2 · Cargando la imagen ubicada en el proyecto</b>")
            self.barra.setRange(0, 1)
            self.barra.setValue(1)
            QApplication.processEvents()
            try:
                self._cargar(res)
            except Exception as e:  # noqa: BLE001 — se muestra al usuario
                self._en_curso(False)
                self._mostrar_error([f"Se ubicó, pero no se pudo cargar en QGIS: {e}"] + res.archivos)
                return
            self._en_curso(False)
            self._mostrar_ubicado(res)
        elif res.estado == "abstencion":
            self._en_curso(False)
            self._mostrar_abstencion(res)
        else:
            self._en_curso(False)
            self._mostrar_error(res.motivos)

    def _cargar(self, res: nucleo.Resultado) -> None:
        self.ultima_imagen = nucleo.preparar_imagen(res, self.ultimo_mapa, self._salida)
        self.capa_resultado, self.capa_puntos = capas.agregar(res, self.ultima_imagen, self.con_puntos.isChecked())
        lienzo = self.iface.mapCanvas() if self.iface is not None else None
        capas.acercar(lienzo, self.capa_resultado)

    # --- Resultado ----------------------------------------------------------------
    def _mostrar(self, estado: str, cuerpo: str, botones: bool = False) -> None:
        self.tarjeta.setProperty("estado", estado)
        self.tarjeta.style().unpolish(self.tarjeta)
        self.tarjeta.style().polish(self.tarjeta)
        self.texto.setText(cuerpo)
        self.b_reporte.setVisible(botones and bool(self.ultimo and self.ultimo.archivo(".html")))
        self.b_georef.setVisible(botones and estado == "ubicado")
        self.nota.hide()
        self.tarjeta.show()

    def _mostrar_ubicado(self, res: nucleo.Resultado) -> None:
        filas = "".join(f"<tr><td style='padding-right:8px'>{html.escape(k)}</td><td><b>{html.escape(v)}</b></td></tr>"
                        for k, v in nucleo.resumen(res))
        avisos = "".join(f"<li>{html.escape(m)}</li>" for m in res.motivos)
        cuerpo = f"<b>Ubicado.</b> Lo agregué al proyecto y acerqué la vista.<table>{filas}</table>"
        if res.aptitud_texto:
            cuerpo += f"<p><b>Para qué sirve:</b> {html.escape(res.aptitud_texto)}</p>"
        if avisos:
            cuerpo += f"<p style='margin-bottom:0'>Advertencias y notas:</p><ul style='margin-top:0'>{avisos}</ul>"
        self._mostrar("ubicado", cuerpo, botones=True)

    def _mostrar_abstencion(self, res: nucleo.Resultado) -> None:
        motivos = "".join(f"<li>{html.escape(m)}</li>" for m in res.motivos)
        pruebas = "".join(f"<li>{html.escape(s)}</li>"
                          for s in nucleo.sugerencias(res, self._opciones, self.ultimo_mapa))
        cuerpo = ("<b>No lo ubiqué.</b> La evidencia no alcanza y prefiero no inventar una ubicación."
                  f"<p style='margin-bottom:0'>Por qué:</p><ul style='margin-top:0'>{motivos}</ul>"
                  f"<p style='margin-bottom:0'>Qué probar:</p><ul style='margin-top:0'>{pruebas}</ul>")
        self._mostrar("abstencion", cuerpo, botones=True)

    def _mostrar_error(self, motivos: list[str]) -> None:
        cuerpo = "<b>Algo falló.</b><ul>" + "".join(f"<li>{html.escape(m)}</li>" for m in motivos) + "</ul>"
        self._mostrar("error", cuerpo)

    def abrir_reporte(self) -> None:
        if self.ultimo and self.ultimo.archivo(".html"):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.ultimo.archivo(".html")))

    def abrir_georreferenciador(self) -> None:
        """QGIS no expone una API para cargar puntos en el Georreferenciador: se abre y se indica la ruta."""
        puntos = self.ultimo.archivo(".points") if self.ultimo else None
        if not puntos:
            return
        QApplication.clipboard().setText(puntos)
        accion = None
        if self.iface is not None:
            accion = self.iface.mainWindow().findChild(QAction, "mActionShowGeoreferencer")
        if accion is not None:
            accion.trigger()
        original = self.ultimo.entrada or str(self.ultimo_mapa)
        self.nota.setText(
            ("Abrí el Georreferenciador. " if accion is not None else
             "Abre el Georreferenciador (menú Capa o Ráster). ")
            + f"Ahí: 1) Abrir ráster: {original}  2) Cargar puntos de control: {puntos} "
            "(la ruta ya está en el portapapeles).")
        self.nota.show()


class PanelDock(QgsDockWidget):
    def __init__(self, iface=None, parent=None):
        super().__init__("superterritorio", parent)
        self.setObjectName("SuperterritorioPanel")
        self.panel = PanelUbicar(iface, self)
        self.setWidget(self.panel)
