"""Empaqueta el plugin de QGIS en dist/superterritorio_qgis-<versión>.zip.

    python herramientas/empaquetar_plugin.py [carpeta_destino]

El ZIP lleva la carpeta `superterritorio_qgis/` en la raíz, como lo espera
«Complementos › Instalar desde ZIP» y el repositorio oficial de QGIS.
"""

from __future__ import annotations

import configparser
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PLUGIN = RAIZ / "qgis_plugin" / "superterritorio_qgis"
EXCLUIR_DIRS = {"__pycache__", ".pytest_cache"}
EXCLUIR_EXT = {".pyc", ".pyo"}


def version() -> str:
    meta = configparser.ConfigParser()
    meta.read(PLUGIN / "metadata.txt", encoding="utf-8")
    return meta["general"]["version"]


def empaquetar(destino: Path | str = RAIZ / "dist") -> Path:
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    zipf = destino / f"{PLUGIN.name}-{version()}.zip"
    with zipfile.ZipFile(zipf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(PLUGIN.rglob("*")):
            rel = f.relative_to(PLUGIN)
            if f.is_dir() or EXCLUIR_DIRS & set(rel.parts) or f.suffix in EXCLUIR_EXT:
                continue
            z.write(f, Path(PLUGIN.name) / rel)
    return zipf


if __name__ == "__main__":
    print(empaquetar(sys.argv[1] if len(sys.argv) > 1 else RAIZ / "dist"))
