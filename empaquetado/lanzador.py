"""Punto de entrada del ejecutable.

Sin argumentos (doble clic) abre la aplicación en el navegador; con argumentos se
comporta como la línea de órdenes: `superterritorio ubicar mapa.pdf`.
"""

import multiprocessing
import sys

from superterritorio.cli import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main(sys.argv[1:] or ["app"]))
