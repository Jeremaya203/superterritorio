"""Ejecución del CLI en segundo plano, como QgsTask, sin congelar la interfaz."""

from __future__ import annotations

import os
import subprocess  # nosec B404
import time

from qgis.core import QgsTask

from . import nucleo


class TareaUbicar(QgsTask):
    """Corre `superterritorio ubicar … --json` y guarda el Resultado.

    `al_terminar(tarea)` se llama en el hilo principal cuando acaba (bien, mal o
    cancelada); `tarea.resultado` queda en None si se canceló.
    """

    def __init__(self, comando: list[str], al_terminar=None):
        super().__init__("superterritorio: ubicar mapa", QgsTask.Flag.CanCancel)
        self.comando = comando
        self.al_terminar = al_terminar
        self.resultado: nucleo.Resultado | None = None
        self.cancelada = False
        self.inicio = time.monotonic()

    def run(self) -> bool:  # hilo de trabajo: nada de widgets aquí
        opciones = {}
        if os.name == "nt":
            opciones["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            # Lista de argumentos sin shell; el ejecutable lo elige la persona (ver .bandit).
            proc = subprocess.Popen(  # nosec B603
                self.comando, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                stdin=subprocess.DEVNULL, env=nucleo.entorno_limpio(), **opciones)
        except OSError as e:
            self.resultado = nucleo.Resultado("error", motivos=[f"No se pudo ejecutar {self.comando[0]}: {e}"])
            return False
        while True:
            try:
                out, err = proc.communicate(timeout=0.25)
                break
            except subprocess.TimeoutExpired:
                if self.isCanceled():
                    proc.kill()
                    proc.communicate()
                    self.cancelada = True
                    return False
        self.resultado = nucleo.interpretar_salida(
            out.decode("utf-8", "replace"), proc.returncode, err.decode("utf-8", "replace"))
        return self.resultado.estado != "error"

    def finished(self, ok: bool) -> None:  # hilo principal
        if self.isCanceled():
            self.cancelada = True
        if self.al_terminar is not None:
            self.al_terminar(self)
