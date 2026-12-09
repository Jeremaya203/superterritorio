"""Panel acoplable: elegir un mapa, ubicarlo y ver qué pasó."""

from __future__ import annotations

import html
import os
import sys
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
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from . import barrido, capas, nucleo
from .tarea import TareaInstalar, TareaUbicar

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
QLabel#indicado {{ color: palette(text); }}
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
        self.instalacion: TareaInstalar | None = None
        self.entorno = nucleo.carpeta_entorno(QgsApplication.qgisSettingsDirPath())
        self.ejecutable: str | None = None
        self.ultimo: nucleo.Resultado | None = None
        self.ultima_imagen: Path | None = None
        self.ultimo_mapa: Path | None = None
        self.capa_resultado: QgsRasterLayer | None = None
        self.capa_puntos = None
        self.barrido: barrido.HerramientaBarrido | None = None
        self.ayuda = nucleo.Ayuda()  # lo que la persona indicó para el mapa actual
        self._reubicando = False
        self._reloj = QTimer(self)
        self._reloj.setInterval(1000)
        self._reloj.timeout.connect(self._tic)
        self._construir()
        self.buscar_ejecutable()
        QgsProject.instance().layersWillBeRemoved.connect(self._capas_que_se_van)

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
        t = QLabel("<b>Falta instalar la herramienta superterritorio.</b> Es la que lee el mapa; "
                   "corre aparte para que sus dependencias (OCR, ONNX Runtime) no choquen con "
                   "el Python de QGIS. Se instala una sola vez:")
        t.setWordWrap(True)
        va.addWidget(t)
        self.boton_instalar = QPushButton("Instalar la herramienta", objectName="ubicar")
        self.boton_instalar.clicked.connect(lambda: self.instalar())
        va.addWidget(self.boton_instalar)
        nota = QLabel("Descarga unos 150 MB de paquetes de Python (de GitHub y PyPI) y ocupa unos 500 MB "
                      "en una carpeta de tu perfil de QGIS. Tarda unos minutos y no pide permisos "
                      "de administrador.")
        nota.setWordWrap(True)
        nota.setStyleSheet("color: palette(mid);")
        va.addWidget(nota)
        self.estado_instalacion = QLabel()
        self.estado_instalacion.setWordWrap(True)
        self.estado_instalacion.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.estado_instalacion.setOpenExternalLinks(False)
        self.estado_instalacion.linkActivated.connect(lambda u: QDesktopServices.openUrl(QUrl(u)))
        self.estado_instalacion.hide()
        va.addWidget(self.estado_instalacion)
        self.barra_instalacion = QProgressBar()
        self.barra_instalacion.setTextVisible(False)
        self.barra_instalacion.setRange(0, 0)
        self.barra_instalacion.hide()
        va.addWidget(self.barra_instalacion)

        self.otras = QgsCollapsibleGroupBox("Otras formas de instalarla")
        vo = QVBoxLayout(self.otras)
        t1 = QLabel("Con pipx, en una terminal:")
        t1.setWordWrap(True)
        vo.addWidget(t1)
        fila = QHBoxLayout()
        self.cmd_instalar = QLineEdit(nucleo.COMANDO_INSTALAR)
        self.cmd_instalar.setReadOnly(True)
        copiar = QPushButton("Copiar")
        copiar.clicked.connect(lambda: QApplication.clipboard().setText(nucleo.COMANDO_INSTALAR))
        fila.addWidget(self.cmd_instalar, 1)
        fila.addWidget(copiar)
        vo.addLayout(fila)
        t3 = QLabel(f"O descarga el ejecutable de Windows, macOS o Linux de "
                    f"<a href='{nucleo.DESCARGAS}'>la última versión</a> e indícalo abajo.")
        t3.setWordWrap(True)
        t3.setOpenExternalLinks(True)
        vo.addWidget(t3)
        t2 = QLabel("¿Ya la tienes en otro lugar? Indica el ejecutable:")
        t2.setWordWrap(True)
        vo.addWidget(t2)
        self.sel_ejecutable_aviso = QgsFileWidget()
        self.sel_ejecutable_aviso.fileChanged.connect(self._ejecutable_elegido)
        vo.addWidget(self.sel_ejecutable_aviso)
        reintentar = QPushButton("Volver a buscar")
        reintentar.clicked.connect(self.buscar_ejecutable)
        vo.addWidget(reintentar, 0, Qt.AlignmentFlag.AlignRight)
        self.otras.setCollapsed(True)
        va.addWidget(self.otras)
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
        reinstalar = QPushButton("Reinstalar la herramienta")
        reinstalar.setToolTip("Vuelve a crear el entorno con la versión que acompaña a este complemento")
        reinstalar.clicked.connect(lambda: self.instalar())
        f.addRow(reinstalar)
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
        self.b_barrido = QPushButton("Comparar")
        self.b_barrido.setCheckable(True)
        self.b_barrido.setToolTip(
            "Barrido: arrastra sobre el mapa para destapar lo que hay debajo de la imagen ubicada")
        self.b_barrido.toggled.connect(self.alternar_barrido)
        fb.addWidget(self.b_reporte)
        fb.addWidget(self.b_barrido)
        fb.addWidget(self.b_georef)
        vt.addLayout(fb)
        self.nota = QLabel()
        self.nota.setWordWrap(True)
        self.nota.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.nota.hide()
        vt.addWidget(self.nota)
        self.indicado = QLabel(objectName="indicado")
        self.indicado.setWordWrap(True)
        self.indicado.hide()
        vt.addWidget(self.indicado)
        self._construir_afinar(vt)
        self.tarjeta.hide()
        v.addWidget(self.tarjeta)
        v.addStretch(1)

        pie = QLabel(f'<a href="{nucleo.REPOSITORIO}">Cómo funciona</a> · abierto y local · Provident.ia')
        pie.setOpenExternalLinks(True)
        pie.setStyleSheet("color: palette(mid);")
        v.addWidget(pie)

    def _construir_afinar(self, contenedor) -> None:
        """«Ayúdame a afinar»: solo los datos que la herramienta no pudo leer, y los puntos a descartar."""
        self.afinar = QgsCollapsibleGroupBox("Ayúdame a afinar")
        va = QVBoxLayout(self.afinar)
        self.afinar_bajada = QLabel()
        self.afinar_bajada.setWordWrap(True)
        va.addWidget(self.afinar_bajada)
        self.afinar_form = QFormLayout()
        self.afinar_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)  # panel angosto
        va.addLayout(self.afinar_form)

        self.af_escala = QSpinBox()
        self.af_escala.setRange(0, nucleo.ESCALA_MAX)
        self.af_escala.setSpecialValueText("no la sé")
        self.af_escala.setPrefix("1:")
        self.af_escala.setSingleStep(1000)
        self.af_escala.setGroupSeparatorShown(True)
        self.af_escala.setToolTip("La puedes leer en la leyenda o el margen del mapa.")
        self.af_datum = QComboBox()
        self.af_datum.addItem("No lo sé (se asume WGS 84)", "")
        for clave, nombre in nucleo.DATUMS:
            self.af_datum.addItem(nombre, clave)
        self.af_datum.addItem("Otro (código EPSG)", "otro")
        self.af_datum.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.af_datum.setMinimumContentsLength(12)
        self.af_datum_epsg = QLineEdit()
        self.af_datum_epsg.setPlaceholderText("EPSG:4686")
        self.af_datum_epsg.hide()
        self.af_datum.currentIndexChanged.connect(
            lambda _: self.af_datum_epsg.setVisible(self.af_datum.currentData() == "otro"))
        datum = QWidget()
        hd = QVBoxLayout(datum)
        hd.setContentsMargins(0, 0, 0, 0)
        hd.addWidget(self.af_datum)
        hd.addWidget(self.af_datum_epsg)
        self.af_crs = QLineEdit()
        self.af_crs.setPlaceholderText("EPSG:9377")
        self.af_crs.setToolTip("Por ejemplo EPSG:9377 (origen nacional CTM12) o EPSG:32618 (UTM 18 N).")
        self.af_pais = QLineEdit()
        self.af_pais.setMaxLength(2)
        self.af_pais.setPlaceholderText("CO")
        self.af_pais.setToolTip("Código ISO del país, para buscar los nombres de lugares en su nomenclátor.")
        self._campos_afinar = {"escala": self.af_escala, "datum": datum, "crs": self.af_crs, "pais": self.af_pais}
        for clave, campo in self._campos_afinar.items():
            self.afinar_form.addRow(nucleo.PREGUNTAS[clave], campo)

        self.af_puntos_titulo = QLabel("Puntos de control: desmarca los que estén mal leídos.")
        self.af_puntos_titulo.setWordWrap(True)
        va.addWidget(self.af_puntos_titulo)
        self.af_puntos = QListWidget()
        self.af_puntos.setMaximumHeight(140)
        va.addWidget(self.af_puntos)
        fila = QHBoxLayout()
        self.b_volver = QPushButton("Volver a ubicar")
        self.b_volver.setToolTip("Vuelve a correr superterritorio con estos datos.")
        self.b_volver.clicked.connect(self.volver_a_ubicar)
        fila.addWidget(self.b_volver)
        fila.addStretch(1)
        va.addLayout(fila)
        self.afinar_estado = QLabel()
        self.afinar_estado.setWordWrap(True)
        self.afinar_estado.hide()
        va.addWidget(self.afinar_estado)
        self.afinar.hide()
        contenedor.addWidget(self.afinar)

    def _mostrar_afinar(self, res: nucleo.Resultado) -> None:
        self.indicado.setText(f"<b>Indicado por ti:</b> {html.escape(nucleo.texto_indicado(res))}")
        self.indicado.setVisible(bool(res.indicado))
        preguntas = res.preguntas
        for clave, campo in self._campos_afinar.items():
            self._fila_visible(campo, clave in preguntas)
        self.af_escala.setValue(0)
        self.af_datum.setCurrentIndex(0)
        self.af_datum_epsg.clear()
        self.af_crs.clear()
        self.af_pais.clear()
        self.af_puntos.clear()
        for p in res.puntos:
            eje = f"eje {p.eje}" if p.eje else "lugar"
            estado = "" if p.usado else " · descartado por la herramienta"
            item = QListWidgetItem(f"{p.texto}  ({eje}{estado})")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            item.setData(Qt.ItemDataRole.UserRole, (p.texto, p.columna, p.fila))
            self.af_puntos.addItem(item)
        hay_puntos = bool(res.puntos)
        self.af_puntos_titulo.setVisible(hay_puntos)
        self.af_puntos.setVisible(hay_puntos)
        if preguntas:
            self.afinar_bajada.setText(
                "Esto no lo pude leer en el mapa. Si lo sabes, indícalo y lo vuelvo a ubicar "
                "(se vuelve a leer el mapa: tarda lo mismo que la primera vez).")
        else:
            self.afinar_bajada.setText("Si un punto está mal leído, desmárcalo y vuelve a ubicar.")
        self.afinar.setVisible(bool(preguntas) or hay_puntos)
        # abierto si hay algo que preguntar; plegado si solo están los puntos
        self.afinar.setCollapsed(not preguntas)

    def _fila_visible(self, campo, visible: bool) -> None:
        if hasattr(self.afinar_form, "setRowVisible"):  # Qt ≥ 6.4
            self.afinar_form.setRowVisible(campo, visible)
            return
        campo.setVisible(visible)
        etiqueta = self.afinar_form.labelForField(campo)
        if etiqueta is not None:
            etiqueta.setVisible(visible)

    def ayuda_elegida(self) -> nucleo.Ayuda:
        """Lo indicado ahora en el bloque, solo en los campos visibles, más los puntos desmarcados."""
        preguntas = self.ultimo.preguntas if self.ultimo else []
        datum = self.af_datum.currentData() or ""
        if datum == "otro":
            datum = self.af_datum_epsg.text().strip()
        excluir = []
        for i in range(self.af_puntos.count()):
            item = self.af_puntos.item(i)
            if item.checkState() != Qt.CheckState.Checked:
                excluir.append(tuple(item.data(Qt.ItemDataRole.UserRole)))
        return nucleo.Ayuda(
            escala=self.af_escala.value() if "escala" in preguntas else 0,
            datum=datum if "datum" in preguntas else "",
            crs=self.af_crs.text().strip() if "crs" in preguntas else "",
            pais=self.af_pais.text().strip().upper() if "pais" in preguntas else "",
            excluir=excluir)

    def volver_a_ubicar(self) -> TareaUbicar | None:
        if self.tarea is not None or self.ultimo_mapa is None:
            return None
        nueva = self.ayuda_elegida()
        if nueva.escala and nueva.escala < nucleo.ESCALA_MIN:
            return self._aviso_afinar(f"La escala va como el número después de «1:», desde {nucleo.ESCALA_MIN}.")
        if nueva.pais and (len(nueva.pais) != 2 or not nueva.pais.isalpha()):
            return self._aviso_afinar("El país va como código de dos letras (por ejemplo CO).")
        if nueva.vacia():
            return self._aviso_afinar("Indica al menos un dato o desmarca un punto.")
        self.ayuda = nucleo.combinar(self.ayuda, nueva)
        return self._lanzar(self.ultimo_mapa, self._salida, reubicar=True)

    def _aviso_afinar(self, texto: str) -> None:
        self.afinar_estado.setText(texto)
        self.afinar_estado.show()
        return None

    # --- Ejecutable -------------------------------------------------------------
    def buscar_ejecutable(self) -> str | None:
        guardado = self.ajustes.value(CLAVE + "ejecutable", "", type=str)
        self.ejecutable = nucleo.localizar_ejecutable(guardado or None, entorno=self.entorno)
        self.aviso.setVisible(self.ejecutable is None or self.instalacion is not None)
        self.boton.setEnabled(self.ejecutable is not None and self.tarea is None and self.instalacion is None)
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
    # --- Instalación automática ---------------------------------------------------
    def instalar(self, confirmar: bool = True) -> TareaInstalar | None:
        """Crea el entorno propio e instala la herramienta con pip, en segundo plano."""
        if self.instalacion is not None or self.tarea is not None:
            return None
        python = nucleo.python_de_qgis(sys.executable, sys.prefix, sys.base_prefix)
        if python is None:
            self.aviso.show()
            return self._fin_instalacion_error(
                "No encontré el Python de QGIS para crear el entorno. Usa una de las otras formas.")
        if confirmar:
            r = QMessageBox.question(
                self, "Instalar superterritorio",
                f"Se creará un entorno de Python en\n{self.entorno}\n\ny se instalará ahí "
                f"superterritorio {nucleo.VERSION_CLI} con pip, desde {nucleo.REPOSITORIO} "
                "y PyPI (descarga unos 150 MB; ocupa unos 500 MB). ¿Continuar?")
            if r != QMessageBox.StandardButton.Yes:
                return None
        self.entorno.parent.mkdir(parents=True, exist_ok=True)
        registro = self.entorno.parent / "instalacion.log"
        tarea = TareaInstalar(nucleo.pasos_instalacion(python, self.entorno), str(registro),
                              self._instalacion_terminada)
        tarea.progressChanged.connect(lambda _: self._etapa_instalacion())
        self.instalacion = tarea
        self.aviso.show()
        self.boton_instalar.setEnabled(False)
        self.boton.setEnabled(False)
        self.barra_instalacion.show()
        self.estado_instalacion.setText("Preparando la instalación…")
        self.estado_instalacion.show()
        QgsApplication.taskManager().addTask(tarea)
        return tarea

    def _etapa_instalacion(self) -> None:
        if self.instalacion is not None and self.instalacion.etapa:
            self.estado_instalacion.setText(self.instalacion.etapa + "…")

    def _instalacion_terminada(self, tarea: TareaInstalar, ok: bool) -> None:
        self.instalacion = None
        self.barra_instalacion.hide()
        self.boton_instalar.setEnabled(True)
        if ok and tarea.ejecutable:
            self.ajustes.remove(CLAVE + "ejecutable")  # que mande el entorno recién creado
            self.buscar_ejecutable()
            self.estado_instalacion.setText(
                f"Listo: superterritorio {tarea.version or ''} instalado. Ya puedes ubicar mapas.")
            if self.iface is not None:
                self.iface.messageBar().pushMessage(
                    "superterritorio", "La herramienta quedó instalada.", Qgis.MessageLevel.Success, 6)
            return
        if tarea.isCanceled():
            self._fin_instalacion_error("Instalación cancelada.")
        else:
            self._fin_instalacion_error(tarea.error or "La instalación no terminó.",
                                        Path(tarea.registro))
        self.buscar_ejecutable()

    def _fin_instalacion_error(self, texto: str, registro: Path | None = None) -> None:
        enlace = (f" <a href='{QUrl.fromLocalFile(str(registro)).toString()}'>Ver el registro</a>."
                  if registro is not None else "")
        self.estado_instalacion.setText(f"<span style='color:#dc2626'>{html.escape(texto)}</span>{enlace}")
        self.estado_instalacion.show()
        self.otras.setCollapsed(False)
        return None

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
        self.ayuda = nucleo.Ayuda()  # un mapa nuevo empieza sin ayuda
        return self._lanzar(mapa, salida)

    def _lanzar(self, mapa: Path, salida: Path, reubicar: bool = False) -> TareaUbicar:
        self._reubicando = reubicar
        self.ultimo_mapa, self._salida = mapa, salida
        comando = nucleo.construir_comando(self.ejecutable, mapa, salida, self._opciones, self.ayuda)
        self.ultimo_comando = comando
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
        self.cerrar_barrido()  # el barrido era de la capa anterior
        if self._reubicando:  # el resultado nuevo reemplaza las capas del anterior
            proyecto = QgsProject.instance()
            for capa in (self.capa_resultado, self.capa_puntos):
                try:
                    if capa is not None and proyecto.mapLayer(capa.id()) is not None:
                        proyecto.removeMapLayer(capa.id())
                except RuntimeError:  # la persona ya la quitó: el objeto C++ no existe
                    pass
            self.capa_resultado = self.capa_puntos = None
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
        self.b_barrido.setVisible(botones and estado == "ubicado" and self.iface is not None)
        self.nota.hide()
        self.afinar_estado.hide()
        if botones and self.ultimo is not None:
            self._mostrar_afinar(self.ultimo)
        else:
            self.afinar.hide()
            self.indicado.hide()
        self.tarjeta.show()

    def _mostrar_ubicado(self, res: nucleo.Resultado) -> None:
        filas = "".join(f"<tr><td style='padding-right:8px'>{html.escape(k)}</td><td><b>{html.escape(v)}</b></td></tr>"
                        for k, v in nucleo.resumen(res))
        avisos = "".join(f"<li>{html.escape(m)}</li>" for m in res.motivos)
        cuerpo = ("<b>Ubicado de nuevo</b> con lo que indicaste." if self._reubicando else
                  "<b>Ubicado.</b> Lo agregué al proyecto y acerqué la vista.") + f"<table>{filas}</table>"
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

    # --- Barrido (comparar antes y después) -------------------------------------
    def alternar_barrido(self, activo: bool) -> None:
        if not activo:
            self.cerrar_barrido()
            return
        lienzo = self.iface.mapCanvas() if self.iface is not None else None
        capa = self.capa_resultado
        try:
            presente = capa is not None and QgsProject.instance().mapLayer(capa.id()) is not None
        except RuntimeError:  # la persona ya quitó la capa: el objeto C++ no existe
            presente = False
        if lienzo is None or not presente:
            self._soltar_boton_barrido()
            self.nota.setText("La imagen ubicada ya no está en el proyecto: no hay nada que comparar.")
            self.nota.show()
            return
        self._quitar_barrido()  # sin soltar el botón que se acaba de pulsar
        self.barrido = barrido.HerramientaBarrido(lienzo, capa)
        self.barrido.deactivated.connect(self._barrido_apagado)
        self._herramienta_previa = lienzo.mapTool()
        lienzo.setMapTool(self.barrido)
        self.nota.setText("Arrastra sobre el mapa: de lado a lado o de arriba abajo, la imagen ubicada se "
                          "destapa y deja ver lo que hay debajo. Pulsa «Comparar» otra vez para terminar.")
        self.nota.show()

    def cerrar_barrido(self) -> None:
        self._quitar_barrido()
        self._soltar_boton_barrido()

    def _quitar_barrido(self) -> None:
        herramienta, self.barrido = self.barrido, None
        if herramienta is not None:
            try:
                lienzo = herramienta.canvas()
                if lienzo.mapTool() is herramienta:
                    lienzo.unsetMapTool(herramienta)
                    self._devolver_herramienta(lienzo)
                herramienta.limpiar()
            except RuntimeError:  # QGIS ya destruyó el lienzo o la herramienta
                pass

    def _devolver_herramienta(self, lienzo) -> None:
        """Deja el lienzo con la herramienta que tenía antes del barrido (desplazar, casi siempre)."""
        previa, self._herramienta_previa = getattr(self, "_herramienta_previa", None), None
        if previa is None:
            return
        try:
            lienzo.setMapTool(previa)
        except RuntimeError:  # la herramienta anterior ya no existe
            pass

    def _barrido_apagado(self) -> None:
        """La persona eligió otra herramienta del lienzo: el barrido se apaga solo."""
        if self.barrido is not None:
            self.barrido.limpiar()
            self.barrido = None
        self._herramienta_previa = None  # la persona ya eligió otra herramienta
        self._soltar_boton_barrido()

    def _soltar_boton_barrido(self) -> None:
        if self.b_barrido.isChecked():
            self.b_barrido.blockSignals(True)
            self.b_barrido.setChecked(False)
            self.b_barrido.blockSignals(False)

    def _capas_que_se_van(self, ids) -> None:
        if self.barrido is not None and self.barrido.id_capa in ids:
            self.cerrar_barrido()


class PanelDock(QgsDockWidget):
    def __init__(self, iface=None, parent=None):
        super().__init__("superterritorio", parent)
        self.setObjectName("SuperterritorioPanel")
        self.panel = PanelUbicar(iface, self)
        self.setWidget(self.panel)
