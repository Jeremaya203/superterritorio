"""Prueba real del plugin dentro de QGIS, sin interfaz gráfica.

Con el Python del sistema (el que trae QGIS), desde la raíz del repositorio:

    QT_QPA_PLATFORM=offscreen python3 qgis_plugin/pruebas/probar_en_qgis.py [--captura docs/plugin-qgis.png]

Carga el plugin con un `iface` mínimo, comprueba el aviso de instalación, ubica
la hoja Oakland West (u07) con el CLI de `.venv/bin/superterritorio` y verifica
CRS y extensión de la capa resultante; vuelve a ubicar s05 con la escala indicada
y un punto descartado («Ayúdame a afinar»); luego comprueba una abstención (o02).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Perfil y ajustes de QGIS desechables: la prueba no toca los del usuario.
_PERFIL = tempfile.mkdtemp(prefix="st-qgis-perfil-")
os.environ["XDG_CONFIG_HOME"] = _PERFIL
os.environ["XDG_DATA_HOME"] = _PERFIL  # sin perfil explícito, QGIS escribe en $XDG_DATA_HOME/profiles

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "qgis_plugin"))

from qgis.core import QgsApplication, QgsProject, QgsRectangle  # noqa: E402
from qgis.gui import QgsMapCanvas  # noqa: E402
from qgis.PyQt.QtCore import QSize  # noqa: E402
from qgis.PyQt.QtWidgets import QMainWindow  # noqa: E402


class IfaceMinimo:
    """Lo poco de QgisInterface que usa el plugin."""

    def __init__(self):
        self.ventana = QMainWindow()
        self.lienzo = QgsMapCanvas(self.ventana)
        self.lienzo.resize(800, 600)
        self.ventana.setCentralWidget(self.lienzo)
        self.docks = []

    def mainWindow(self):  # noqa: N802
        return self.ventana

    def mapCanvas(self):  # noqa: N802
        return self.lienzo

    def addDockWidget(self, area, dock):  # noqa: N802
        self.docks.append(dock)
        self.ventana.addDockWidget(area, dock)

    def removeDockWidget(self, dock):  # noqa: N802
        self.ventana.removeDockWidget(dock)

    def addRasterToolBarIcon(self, accion): pass  # noqa: E704, N802
    def removeRasterToolBarIcon(self, accion): pass  # noqa: E704, N802
    def addPluginToRasterMenu(self, menu, accion): pass  # noqa: E704, N802
    def removePluginRasterMenu(self, menu, accion): pass  # noqa: E704, N802


def esperar(panel, limite: float = 600) -> None:
    t0 = time.monotonic()
    while panel.tarea is not None:
        QgsApplication.processEvents()
        time.sleep(0.05)
        if time.monotonic() - t0 > limite:
            raise TimeoutError("La tarea no terminó a tiempo")
    QgsApplication.processEvents()


def esperar_que(condicion, limite: float = 60) -> None:
    t0 = time.monotonic()
    while not condicion():
        QgsApplication.processEvents()
        time.sleep(0.02)
        if time.monotonic() - t0 > limite:
            raise TimeoutError("La condición no se cumplió a tiempo")


def fraccion_de_color(imagen, x0: int, x1: int, y0: int, y1: int, color) -> float:
    """Qué parte de los píxeles del rectángulo tiene exactamente ese color."""
    total = iguales = 0
    for x in range(x0, x1, 3):
        for y in range(y0, y1, 3):
            total += 1
            iguales += imagen.pixelColor(x, y).rgb() == color.rgb()
    return iguales / max(total, 1)


def probar_barrido(iface, panel) -> None:
    """El barrido destapa lo de abajo solo de un lado de la línea, y al apagarlo no deja rastro."""
    from qgis.gui import QgsMapMouseEvent, QgsMapToolPan
    from qgis.PyQt.QtCore import QEvent, QPoint, Qt
    from qgis.PyQt.QtGui import QColor
    from superterritorio_qgis import barrido as b
    from superterritorio_qgis import capas

    comprobar(b.orientacion_del_arrastre(2, 1) is None and b.orientacion_del_arrastre(30, 5) == b.VERTICAL
              and b.orientacion_del_arrastre(3, -20) == b.HORIZONTAL, "decide la dirección del arrastre")
    comprobar(b.zona_sin_capa(b.VERTICAL, 300, 800, 600) == (300, 0, 500, 600)
              and b.zona_sin_capa(b.HORIZONTAL, 900, 800, 600) == (0, 600, 800, 0)
              and b.zona_sin_capa(b.VERTICAL, -5, 800, 600) == (0, 0, 800, 600), "recorta la zona destapada")
    comprobar(panel.b_barrido.isVisibleTo(panel), "ofrece «Comparar» junto al resultado")

    lienzo = iface.lienzo
    fondo = QColor("#ff00ff")  # «lo de abajo»: un color que no aparece en el mapa
    lienzo.setCanvasColor(fondo)
    iface.ventana.resize(1000, 700)
    iface.ventana.show()
    t0 = time.monotonic()
    while time.monotonic() - t0 < 1.0:  # que el lienzo tome su tamaño final antes de dibujar
        QgsApplication.processEvents()
        time.sleep(0.02)
    # En QGIS el árbol de capas le pasa las capas al lienzo; este iface mínimo no lo hace.
    lienzo.setDestinationCrs(panel.capa_resultado.crs())
    lienzo.setLayers([c for c in (panel.capa_puntos, panel.capa_resultado) if c is not None])
    listo = []
    lienzo.mapCanvasRefreshed.connect(lambda: listo.append(1))
    capas.acercar(lienzo, panel.capa_resultado)  # acerca y redibuja
    esperar_que(lambda: listo)
    lienzo.waitWhileRendering()
    QgsApplication.processEvents()
    an, al = lienzo.width(), lienzo.height()
    izq = (int(an * 0.30), int(an * 0.45))
    der = (int(an * 0.55), int(an * 0.70))
    filas = (int(al * 0.40), int(al * 0.60))
    antes = lienzo.grab().toImage()
    if os.environ.get("ST_CAPTURAS"):
        antes.save(os.path.join(os.environ["ST_CAPTURAS"], "barrido-antes.png"))
    comprobar(fraccion_de_color(antes, *der, *filas, fondo) < 0.05, "sin barrido, la imagen tapa el centro")
    items_antes = len(lienzo.scene().items())

    panel.b_barrido.setChecked(True)
    h = panel.barrido
    comprobar(h is not None and lienzo.mapTool() is h, "«Comparar» activa la herramienta de barrido")
    esperar_que(lambda: h.cortina is not None and h.cortina.imagen is not None)

    def evento(tipo, x):
        return QgsMapMouseEvent(lienzo, tipo, QPoint(int(x), al // 2), Qt.MouseButton.LeftButton)

    h.canvasPressEvent(evento(QEvent.Type.MouseButtonPress, an * 0.8))
    for x in (an * 0.78, an * 0.7, an * 0.6, an * 0.5):
        h.canvasMoveEvent(evento(QEvent.Type.MouseMove, x))
    h.canvasReleaseEvent(evento(QEvent.Type.MouseButtonRelease, an * 0.5))
    comprobar(h.cortina.orientacion == b.VERTICAL and abs(h.cortina.posicion - an * 0.5) <= 1,
              f"arrastre horizontal: línea vertical en x={h.cortina.posicion:.0f} de {an}")
    QgsApplication.processEvents()
    durante = lienzo.grab().toImage()
    if os.environ.get("ST_CAPTURAS"):
        durante.save(os.path.join(os.environ["ST_CAPTURAS"], "barrido-durante.png"))
    fi = fraccion_de_color(durante, *izq, *filas, fondo)
    fd = fraccion_de_color(durante, *der, *filas, fondo)
    comprobar(fi < 0.05 and fd > 0.95, f"a la izquierda la imagen ({fi:.0%} fondo), a la derecha lo de abajo ({fd:.0%})")

    panel.b_barrido.setChecked(False)
    QgsApplication.processEvents()
    despues = lienzo.grab().toImage()
    comprobar(panel.barrido is None and lienzo.mapTool() is not h, "al soltar «Comparar» se apaga")
    comprobar(len(lienzo.scene().items()) == items_antes, "no deja nada pintado en el lienzo")
    comprobar(fraccion_de_color(despues, *der, *filas, fondo) < 0.05, "la imagen vuelve a verse completa")

    panel.b_barrido.setChecked(True)
    otra = QgsMapToolPan(lienzo)
    lienzo.setMapTool(otra)
    comprobar(panel.barrido is None and not panel.b_barrido.isChecked()
              and len(lienzo.scene().items()) == items_antes, "elegir otra herramienta lo apaga solo")
    lienzo.unsetMapTool(otra)
    iface.ventana.hide()


def comprobar(cond: bool, mensaje: str) -> None:
    print(("  ok  " if cond else "  FALLA ") + mensaje)
    if not cond:
        raise SystemExit(1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--captura", type=Path, help="guardar una captura del panel (PNG)")
    ap.add_argument("--ejecutable", default=str(RAIZ / ".venv" / "bin" / "superterritorio"))
    a = ap.parse_args()

    app = QgsApplication([], True, _PERFIL)
    app.initQgis()
    manifiesto = json.loads((RAIZ / "datos/prueba/manifiesto.json").read_text(encoding="utf-8"))
    u07 = next(m for m in manifiesto if m["id"] == "u07")
    mapa = RAIZ / "datos/prueba" / u07["archivo"]
    salida = Path(tempfile.mkdtemp(prefix="st-qgis-salida-"))

    import superterritorio_qgis
    from superterritorio_qgis import capas
    iface = IfaceMinimo()
    plugin = superterritorio_qgis.classFactory(iface)
    plugin.initGui()
    plugin.accion.setChecked(True)
    comprobar(plugin.dock is not None and plugin.dock.isVisibleTo(iface.ventana), "el panel se abre desde la acción")
    panel = plugin.dock.panel

    print("1. Sin ejecutable")
    path_original = os.environ.get("PATH", "")
    os.environ["PATH"] = "/nonexistent"
    hogar = os.environ.get("HOME")
    os.environ["HOME"] = salida.as_posix()
    panel.buscar_ejecutable()
    comprobar(panel.ejecutable is None and panel.aviso.isVisibleTo(panel), "muestra el aviso de instalación")
    comprobar(not panel.boton.isEnabled(), "el botón Ubicar queda deshabilitado")
    os.environ["PATH"] = path_original
    if hogar is not None:
        os.environ["HOME"] = hogar

    print("2. Ubicar u07 (Oakland West, USGS 1959)")
    panel.usar_ejecutable(a.ejecutable)
    comprobar(panel.ejecutable == a.ejecutable and not panel.aviso.isVisibleTo(panel), "toma el ejecutable indicado")
    panel.op_archivo.setChecked(True)
    panel.sel_archivo.setFilePath(str(mapa))
    panel.sel_salida.setFilePath(str(salida))
    t0 = time.monotonic()
    tarea = panel.ubicar()
    comprobar(tarea is not None and panel.cancelar.isVisibleTo(panel), "lanza la tarea y ofrece cancelar")
    comprobar(panel.barra.maximum() == 0, "barra indeterminada mientras corre el OCR")
    esperar(panel)
    print(f"     ({time.monotonic() - t0:.1f} s)")
    res = panel.ultimo
    comprobar(res is not None and res.ubicado, f"ubicado ({res and res.estado}: {res and res.motivos})")
    capa = panel.capa_resultado
    comprobar(capa is not None and capa.isValid(), "la capa ráster es válida")
    comprobar(capa.id() in QgsProject.instance().mapLayers(), "la capa está en el proyecto")
    comprobar(capa.crs().authid() == "EPSG:4267", f"CRS EPSG:4267 (NAD27): {capa.crs().authid()}")
    ext = capa.extent()
    print(f"     extensión: {ext.xMinimum():.4f}, {ext.yMinimum():.4f} — {ext.xMaximum():.4f}, {ext.yMaximum():.4f}")
    b = u07["bbox_hoja"]
    hoja = QgsRectangle(b["minX"], b["minY"], b["maxX"], b["maxY"])
    comprobar(ext.contains(hoja), "la extensión contiene la hoja (−122.375…−122.25, 37.75…37.875)")
    comprobar(ext.width() < 0.25 and ext.height() < 0.25, "y no es desmesurada (márgenes incluidos)")
    c = ext.center()
    comprobar(abs(c.x() + 122.31) < 0.03 and abs(c.y() - 37.81) < 0.03, f"centro ≈ (−122.3, 37.8): {c.x():.3f}, {c.y():.3f}")
    comprobar(Path(capa.source()) == salida / "u07-georreferenciado.tif", "la capa es el GeoTIFF (georreferencia dentro del archivo)")
    pts = panel.capa_puntos
    usados = sum(1 for f in pts.getFeatures() if f["usado"] == 1)
    comprobar(pts is not None and pts.featureCount() == len(res.puntos) and usados >= 6,
              f"capa de puntos: {pts.featureCount()} puntos, {usados} usados")
    comprobar(pts.crs().authid() == "EPSG:4267", "puntos en el mismo CRS")
    comprobar(iface.lienzo.extent().intersects(ext), "el lienzo se acercó a la capa")
    comprobar(panel.tarjeta.isVisibleTo(panel) and "Ubicado" in panel.texto.text(), "la tarjeta dice «Ubicado»")
    comprobar(panel.b_reporte.isVisibleTo(panel) and Path(res.archivo(".html")).exists(), "hay reporte HTML")
    panel.abrir_georreferenciador()
    comprobar(res.archivo(".points") in panel.nota.text(), "indica la ruta del .points para el Georreferenciador")

    print("2b. Comparar antes y después (barrido)")
    probar_barrido(iface, panel)

    if a.captura:
        panel.nota.hide()
        plugin.dock.setFloating(True)
        plugin.dock.resize(QSize(400, 720))
        QgsApplication.processEvents()
        a.captura.parent.mkdir(parents=True, exist_ok=True)
        comprobar(plugin.dock.grab().save(str(a.captura)), f"captura guardada en {a.captura}")

    print("3. Ayúdame a afinar (s05: cuadrícula plana sin escala legible)")
    s05 = RAIZ / "datos/prueba" / next(m for m in manifiesto if m["id"] == "s05")["archivo"]
    panel.sel_archivo.setFilePath(str(s05))
    panel.ubicar()
    esperar(panel)
    res = panel.ultimo
    comprobar(res.ubicado and "escala" in res.preguntas, f"ubicado y pregunta la escala: {res.preguntas}")
    comprobar(panel.afinar.isVisibleTo(panel) and not panel.afinar.isCollapsed(), "muestra «Ayúdame a afinar»")
    comprobar(panel.af_escala.isVisibleTo(panel) and not panel.af_crs.isVisibleTo(panel),
              "solo los campos que se preguntan")
    comprobar(panel.af_puntos.count() == len(res.puntos), "lista los puntos de control para descartar")
    capas_antes = len(QgsProject.instance().mapLayers())
    panel.af_escala.setValue(25000)
    from qgis.PyQt.QtCore import Qt
    usado = next(i for i, p in enumerate(res.puntos) if p.usado)
    panel.af_puntos.item(usado).setCheckState(Qt.CheckState.Unchecked)
    tarea = panel.volver_a_ubicar()
    comprobar(tarea is not None and "--escala" in panel.ultimo_comando
              and panel.ultimo_comando[panel.ultimo_comando.index("--escala") + 1] == "25000"
              and any(x.startswith("--excluir=") for x in panel.ultimo_comando),
              "vuelve a correr el CLI con --escala 25000 y --excluir")
    esperar(panel)
    res2 = panel.ultimo
    comprobar(res2.ubicado and res2.escala == 25000 and "escala" not in res2.preguntas,
              f"ubicado con la escala indicada: 1:{res2.escala}")
    comprobar(len(res2.puntos) == len(res.puntos) - 1, "el punto desmarcado ya no está")
    comprobar(panel.indicado.isVisibleTo(panel) and "1:25 000" in panel.indicado.text()
              and "descartado" in panel.indicado.text(), f"muestra lo indicado: {panel.indicado.text()}")
    comprobar(len(QgsProject.instance().mapLayers()) == capas_antes, "reemplaza las capas, no las duplica")
    panel.af_puntos.clear()
    comprobar(panel.volver_a_ubicar() is None and "al menos" in panel.afinar_estado.text(),
              "sin datos nuevos no vuelve a correr")

    print("4. Abstención (o02, pantallazo de ciudad)")
    o02 = RAIZ / "datos/prueba" / next(m for m in manifiesto if m["id"] == "o02")["archivo"]
    capas_antes = len(QgsProject.instance().mapLayers())
    panel.sel_archivo.setFilePath(str(o02))
    panel.ubicar()
    esperar(panel)
    comprobar(panel.ultimo.estado == "abstencion", f"se abstiene: {panel.ultimo.motivos[:1]}")
    comprobar("Qué probar" in panel.texto.text(), "explica por qué y qué probar")
    comprobar(len(QgsProject.instance().mapLayers()) == capas_antes, "no agrega capas")

    print("5. Cancelar")
    panel.sel_archivo.setFilePath(str(mapa))
    panel.ubicar()
    for _ in range(20):
        QgsApplication.processEvents()
        time.sleep(0.05)
    panel._cancelar()
    esperar(panel, 30)
    comprobar("Cancelado" in panel.texto.text() and panel.boton.isEnabled(), "cancela y libera el botón")

    plugin.unload()
    QgsProject.instance().clear()
    print("Todo bien.")
    app.exitQgis()
    shutil.rmtree(_PERFIL, ignore_errors=True)
    shutil.rmtree(salida, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
