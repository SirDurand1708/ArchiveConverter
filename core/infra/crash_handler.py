"""Manejador global de fallos y dumps de crashes nativos/Python para DocForge."""

import faulthandler
import logging
import os
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import IO, Any, Callable, Optional

from core.diagnostics import sanitize_log_text

_logger = logging.getLogger("DocForge")
_LOCK = threading.Lock()
_INSTALLED = False
_CRASH_FILE: Optional[IO[str]] = None
_CRASH_PATH: Optional[Path] = None
_ORIG_SYS_EXCEPTHOOK: Optional[Callable[..., Any]] = None
_ORIG_THREADING_EXCEPTHOOK: Optional[Callable[..., Any]] = None


def get_crash_log_path() -> Path:
    """Retorna la ruta del archivo de registro de crashes (%LOCALAPPDATA%\\DocForge\\logs\\crash.log)."""
    local_appdata = os.environ.get("LOCALAPPDATA")
    base = Path(local_appdata) if local_appdata else (Path.home() / ".local" / "share")
    return base / "DocForge" / "logs" / "crash.log"


def _write_crash_entry(kind: str, formatted_tb: str) -> None:
    sanitized = sanitize_log_text(formatted_tb)
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    entry = f"\n[{ts}] [{kind}]\n{sanitized}\n"

    _logger.error("Excepción no controlada (%s): %s", kind, sanitized.strip())
    with _LOCK:
        if _CRASH_FILE is not None and not _CRASH_FILE.closed:
            try:
                _CRASH_FILE.write(entry)
                _CRASH_FILE.flush()
            except OSError:
                pass


def _handle_sys_exception(exc_type: type[BaseException], exc_value: BaseException, exc_tb: Any) -> None:
    if issubclass(exc_type, KeyboardInterrupt):
        if _ORIG_SYS_EXCEPTHOOK is not None:
            _ORIG_SYS_EXCEPTHOOK(exc_type, exc_value, exc_tb)
        return
    tb_text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    _write_crash_entry("MAIN_THREAD", tb_text)
    if _ORIG_SYS_EXCEPTHOOK is not None:
        _ORIG_SYS_EXCEPTHOOK(exc_type, exc_value, exc_tb)


def _handle_threading_exception(args: Any) -> None:
    exc_type = getattr(args, "exc_type", Exception)
    exc_value = getattr(args, "exc_value", None)
    exc_tb = getattr(args, "exc_traceback", None)
    thread_obj = getattr(args, "thread", None)
    thread_name = getattr(thread_obj, "name", "unknown")
    if issubclass(exc_type, SystemExit):
        return
    tb_text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    _write_crash_entry(f"THREAD:{thread_name}", tb_text)
    if _ORIG_THREADING_EXCEPTHOOK is not None:
        _ORIG_THREADING_EXCEPTHOOK(args)


def install_global_crash_handlers(crash_log_path: Optional[Path] = None) -> Path:
    """Instala faulthandler, sys.excepthook y threading.excepthook de forma idempotente."""
    global _INSTALLED, _CRASH_FILE, _CRASH_PATH, _ORIG_SYS_EXCEPTHOOK, _ORIG_THREADING_EXCEPTHOOK

    target = Path(crash_log_path) if crash_log_path else get_crash_log_path()
    with _LOCK:
        if _INSTALLED:
            return _CRASH_PATH or target

        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            _CRASH_FILE = open(target, "a", encoding="utf-8")
            _CRASH_PATH = target
        except OSError:
            _CRASH_FILE = None
            _CRASH_PATH = target

        if _CRASH_FILE is not None:
            try:
                _CRASH_FILE.fileno()
                faulthandler.enable(file=_CRASH_FILE, all_threads=True)
            except (OSError, ValueError, AttributeError):
                pass

        _ORIG_SYS_EXCEPTHOOK = sys.excepthook
        sys.excepthook = _handle_sys_exception

        if hasattr(threading, "excepthook"):
            _ORIG_THREADING_EXCEPTHOOK = threading.excepthook
            threading.excepthook = _handle_threading_exception

        _INSTALLED = True
        return _CRASH_PATH


def uninstall_global_crash_handlers() -> None:
    """Restaura los hooks originales y cierra el archivo de crashes (uso en tests y apagado)."""
    global _INSTALLED, _CRASH_FILE, _CRASH_PATH, _ORIG_SYS_EXCEPTHOOK, _ORIG_THREADING_EXCEPTHOOK

    with _LOCK:
        if not _INSTALLED:
            return

        if _ORIG_SYS_EXCEPTHOOK is not None:
            sys.excepthook = _ORIG_SYS_EXCEPTHOOK
            _ORIG_SYS_EXCEPTHOOK = None

        if _ORIG_THREADING_EXCEPTHOOK is not None and hasattr(threading, "excepthook"):
            threading.excepthook = _ORIG_THREADING_EXCEPTHOOK
            _ORIG_THREADING_EXCEPTHOOK = None

        try:
            faulthandler.disable()
        except Exception:
            pass

        if _CRASH_FILE is not None:
            try:
                _CRASH_FILE.flush()
                _CRASH_FILE.close()
            except OSError:
                pass
            _CRASH_FILE = None

        _CRASH_PATH = None
        _INSTALLED = False
