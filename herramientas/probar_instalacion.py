"""Ejecuta los mismos pasos que el botón «Instalar» del plugin, fuera de QGIS.

    python herramientas/probar_instalacion.py <paquete> [carpeta_entorno]

<paquete> es lo que se le pasa a pip: la URL del tarball de una etiqueta, un
tarball local o «.» (este repositorio). Sirve para comprobar en Windows, macOS y
Linux (en GitHub Actions) que el entorno se crea, que pip instala todo y que el
ejecutable queda donde el plugin lo busca. Imprime la ruta del ejecutable.
"""

from __future__ import annotations

import subprocess  # nosec B404
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "qgis_plugin"))

from superterritorio_qgis import nucleo  # noqa: E402


def main() -> int:
    paquete = sys.argv[1]
    entorno = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(tempfile.mkdtemp()) / "entorno"
    python = nucleo.python_de_qgis(sys.executable, sys.prefix, sys.base_prefix)
    if python is None:
        print("No se encontró el intérprete de Python", file=sys.stderr)
        return 1
    for i, (etiqueta, comando) in enumerate(nucleo.pasos_instalacion(python, entorno, paquete)):
        print(f"== {etiqueta}: {' '.join(comando)}", flush=True)
        proc = subprocess.run(comando, env=nucleo.entorno_limpio(), stdout=subprocess.PIPE,  # nosec B603
                              stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        print(proc.stdout[-3000:], flush=True)
        if proc.returncode != 0:
            print("FALLÓ:", nucleo.diagnostico_instalacion(proc.stdout, i), file=sys.stderr)
            return 1
    exe = nucleo.localizar_ejecutable(None, path="", home=entorno, entorno=entorno)
    if exe is None:
        print("El plugin no encontraría el ejecutable instalado", file=sys.stderr)
        return 1
    print(exe)
    return 0


if __name__ == "__main__":
    sys.exit(main())
