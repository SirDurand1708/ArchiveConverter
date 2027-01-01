"""Servidor HTTP+JSON local (127.0.0.1) para desacoplar el backend de la capa de escritorio."""

from .http_api import LocalAPIServer

__all__ = ["LocalAPIServer"]
