"""Prueba real del plugin dentro de QGIS, sin interfaz gráfica.

Con el Python del sistema (el que trae QGIS), desde la raíz del repositorio:

    QT_QPA_PLATFORM=offscreen python3 qgis_plugin/pruebas/probar_en_qgis.py [--captura docs/plugin-qgis.png]

Carga el plugin con un `iface` mínimo, comprueba el aviso de instalación, ubica
la hoja Oakland West (u07) con el CLI de `.venv/bin/superterritorio` y verifica
CRS y extensión de la capa resultante; luego comprueba una abstención (o02).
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
    comprobar(Path(capa.source()).parent == salida and (salida / "u07.jgw").exists(), "imagen junto a su world file")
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

    if a.captura:
        panel.nota.hide()
        plugin.dock.setFloating(True)
        plugin.dock.resize(QSize(400, 720))
        QgsApplication.processEvents()
        a.captura.parent.mkdir(parents=True, exist_ok=True)
        comprobar(plugin.dock.grab().save(str(a.captura)), f"captura guardada en {a.captura}")

    print("3. Abstención (o02, pantallazo de ciudad)")
    o02 = RAIZ / "datos/prueba" / next(m for m in manifiesto if m["id"] == "o02")["archivo"]
    capas_antes = len(QgsProject.instance().mapLayers())
    panel.sel_archivo.setFilePath(str(o02))
    panel.ubicar()
    esperar(panel)
    comprobar(panel.ultimo.estado == "abstencion", f"se abstiene: {panel.ultimo.motivos[:1]}")
    comprobar("Qué probar" in panel.texto.text(), "explica por qué y qué probar")
    comprobar(len(QgsProject.instance().mapLayers()) == capas_antes, "no agrega capas")

    print("4. Cancelar")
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
