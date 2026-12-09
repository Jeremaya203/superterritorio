# Receta de PyInstaller: un ejecutable de un solo archivo para Windows, macOS o Linux.
#   pyinstaller empaquetado/superterritorio.spec
# Se construye en el sistema de destino (PyInstaller no compila cruzado); el flujo
# .github/workflows/ejecutables.yml lo hace para cada sistema.
from PyInstaller.utils.hooks import collect_all, collect_data_files

datos, binarios, ocultos = [], [], []
for paquete in ("superterritorio", "rapidocr", "pyproj", "pypdfium2", "pypdfium2_raw", "onnxruntime"):
    d, b, h = collect_all(paquete)
    datos += d
    binarios += b
    ocultos += h

# los modelos por defecto de RapidOCR no se usan: superterritorio trae los suyos
datos = [(src, dst) for src, dst in datos if not (dst.startswith("rapidocr/models") and src.endswith(".onnx"))]
# tampoco el motor de PyTorch de RapidOCR (se usa ONNX Runtime)
ocultos = [m for m in ocultos if ".pytorch" not in m and ".paddle" not in m and ".openvino" not in m]

a = Analysis(
    ["lanzador.py"],
    datas=datos,
    binaries=binarios,
    hiddenimports=ocultos,
    excludes=["torch", "paddle", "openvino", "tkinter", "matplotlib", "rasterio", "pytest", "IPython"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="superterritorio",
    console=True,  # la ventana muestra la dirección local y se cierra para apagar la app
    upx=False,
    icon=None,
)
