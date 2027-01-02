import json
import sys
import threading
from pathlib import Path
from typing import Any, List, Optional

import webview
from webview.dom import DOMEventHandler

from .api import DesktopAPI


def get_ui_root() -> Path:
    """Retorna el directorio raíz de ui_web tanto en desarrollo como en PyInstaller."""
    if hasattr(sys, "_MEIPASS"):
        p = Path(sys._MEIPASS) / "ui_web"
        if p.is_dir():
            return p.resolve()
        return Path(sys._MEIPASS).resolve()
    return Path(__file__).resolve().parent


def get_html_path() -> Path:
    """Obtiene la ruta absoluta a index.html tanto en desarrollo como en ejecutable PyInstaller."""
    return (get_ui_root() / "index.html").resolve()


def run_modern_gui(initial_file: Optional[str] = None, smoke_test: bool = False) -> None:
    """Lanza la aplicación de escritorio moderna DocForge con WebView2 y http_server=True."""
    html_file = get_html_path()
    ui_root = get_ui_root()
    if smoke_test:
        required_assets = [
            html_file,
            ui_root / "styles" / "tokens.css",
            ui_root / "js" / "main.js",
            ui_root / "js" / "svg_catalog.js",
            ui_root / "js" / "tooltip.js",
        ]
        missing = [str(p) for p in required_assets if not p.is_file()]
        if missing:
            raise FileNotFoundError(f"Faltan assets de ui_web: {missing}")
        DesktopAPI(initial_file=initial_file)
        return

    api = DesktopAPI(initial_file=initial_file)
    loaded_event = threading.Event()

    window = webview.create_window(
        title="DocForge",
        url=str(html_file),
        js_api=api,
        width=1120,
        height=740,
        min_size=(940, 620),
        background_color="#161618",
    )
    if window is None:
        raise RuntimeError("No se pudo crear la ventana de DocForge.")
    api.set_window(window)

    def _dispatch_drop_js(raw_paths: List[str]) -> None:
        payload = json.dumps({"paths": raw_paths})
        script = f"window.dispatchEvent(new CustomEvent('docforge:files-dropped', {{ detail: {payload} }}));"
        try:
            if hasattr(window, "run_js"):
                window.run_js(script)
            else:
                window.evaluate_js(script)
        except Exception:
            pass

    def _on_drop(e: Any) -> None:
        try:
            dt = e.get("dataTransfer") if isinstance(e, dict) else None
            files = dt.get("files", []) if isinstance(dt, dict) else []
            raw_paths: List[str] = []
            for f in files:
                if isinstance(f, dict):
                    full_path = f.get("pywebviewFullPath") or f.get("path")
                    if full_path:
                        raw_paths.append(str(full_path))
            if raw_paths:
                threading.Thread(target=_dispatch_drop_js, args=(raw_paths,), daemon=True).start()
        except Exception:
            pass

    def _on_loaded() -> None:
        # Solo señalizar evento; nunca invocar window.dom/evaluate_js en el hilo UI de WinForms.
        loaded_event.set()

    def _bind_dnd_background(win: webview.Window) -> None:
        if not loaded_event.wait(timeout=15):
            return
        try:
            win.dom.document.events.drop += DOMEventHandler(  # type: ignore[arg-type]
                _on_drop, prevent_default=True, stop_propagation=True
            )
        except Exception:
            pass

    def _on_closed() -> None:
        try:
            from core.workers import shutdown_all_workers

            shutdown_all_workers()
        except Exception:
            pass

    try:
        window.events.loaded += _on_loaded
        window.events.closed += _on_closed
    except Exception:
        pass

    webview.start(_bind_dnd_background, window, http_server=True)  # type: ignore[arg-type]


if __name__ == "__main__":
    run_modern_gui()
