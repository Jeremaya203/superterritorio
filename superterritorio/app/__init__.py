"""Interfaz gráfica local: `superterritorio app` levanta un servidor en 127.0.0.1 y abre el navegador."""

from .servidor import crear_servidor, iniciar

__all__ = ["crear_servidor", "iniciar"]
