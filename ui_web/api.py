"""Adaptador IPC fino (DesktopAPI) entre PyWebView y DocForgeService."""

import json
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import webview

from core.services.app_service import TEMP_FOLDER, DocForgeService
from core.settings import SettingsManager
from core.updater import apply_update_and_restart as _core_apply_update
from core.updater import download_update as _core_download_update

_WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def sanitize_filename(filename: str, fallback: str = "archivo.bin") -> str:
    """Limpia un nombre de archivo para evitar path traversal y caracteres reservados."""
    base = Path((filename or "").replace("\\", "/")).name
    cleaned = "".join(c for c in base if c not in '<>:"/\\|?*' and ord(c) >= 32).strip(" .")
    if not cleaned:
        return fallback
    stem = Path(cleaned).stem.upper()
    if stem in _WINDOWS_RESERVED_NAMES:
        return f"safe_{cleaned}"
    return cleaned


def cleanup_temp_files() -> None:
    """Elimina residuos antiguos en TEMP_FOLDER de sesiones previas (>24h)."""
    if not TEMP_FOLDER.exists():
        return
    cutoff = time.time() - 86400
    for item in TEMP_FOLDER.iterdir():
        try:
            if item.stat().st_mtime < cutoff:
                if item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                else:
                    item.unlink(missing_ok=True)
        except OSError:
            pass


class DesktopAPI:
    """
    Fachada delgada de PyWebView sobre DocForgeService.
    IMPORTANTE: Todos los atributos internos llevan prefijo '_' para evitar
    recursión SyncRoot/STA cuando pywebview inspecciona js_api.
    """

    _ipc_lock = threading.Lock()
    _ipc_pending_files: List[str] = []
    _ipc_window: Optional[webview.Window] = None

    @classmethod
    def _dispatch_js_async(cls, win: webview.Window, script: str) -> None:
        def _run() -> None:
            try:
                if hasattr(win, "run_js"):
                    win.run_js(script)
                else:
                    win.evaluate_js(script)
            except Exception:
                pass

        threading.Thread(target=_run, daemon=True, name="DocForge-JS-Dispatch").start()

    @classmethod
    def enqueue_ipc_files(cls, files: List[str]) -> None:
        valid = [str(f).strip() for f in files if isinstance(f, str) and f.strip()]
        if not valid:
            return
        with cls._ipc_lock:
            cls._ipc_pending_files.extend(valid)
            win = cls._ipc_window
        if win is not None:
            cls._dispatch_js_async(win, "window.onExternalFilesReceived && window.onExternalFilesReceived()")

    def __init__(self, initial_file: Optional[str] = None) -> None:
        # Resolver SettingsManager desde el namespace de este módulo para compatibilidad con tests/mocks
        self._service = DocForgeService(
            settings_loader=lambda: SettingsManager.load(),
            settings_saver=lambda updates: SettingsManager.save(updates),
        )
        self._manager = self._service.manager
        self._router = self._service.router
        self._orchestrator = self._service.orchestrator
        self._thumbnails = self._service.thumbnails
        self._window: Optional[webview.Window] = None
        self._initial_file: Optional[str] = initial_file
        cleanup_temp_files()

    @staticmethod
    def create_temp_path(filename: str, prefix: str = "temp") -> Path:
        import uuid

        safe = sanitize_filename(filename)
        sub = TEMP_FOLDER / f"{prefix}_{uuid.uuid4().hex[:10]}"
        sub.mkdir(parents=True, exist_ok=True)
        return sub / safe

    def set_window(self, window: webview.Window) -> None:
        self._window = window
        with DesktopAPI._ipc_lock:
            DesktopAPI._ipc_window = window

    def _register_session_path(self, path: str | Path) -> None:
        self._service.register_session_path(path)

    def _is_path_allowed_to_open(self, target: Path) -> bool:
        return self._service.is_path_allowed(target)

    def _safe_evaluate_js(self, script: str) -> None:
        if self._window is None:
            return
        try:
            self._window.evaluate_js(script)
        except Exception:
            pass

    def _add_history(self, name: str, output_path: str, op_type: str, elapsed: float = 0.0) -> None:
        self._service.history.add_entry(name, output_path, op_type, elapsed=elapsed)

    # ================= Historial, IPC y Metadatos =================

    def get_history(self) -> List[Dict[str, Any]]:
        return self._service.get_history()

    def clear_history(self) -> bool:
        return self._service.clear_history()

    def consume_pending_files(self) -> List[str]:
        with DesktopAPI._ipc_lock:
            items = list(DesktopAPI._ipc_pending_files)
            DesktopAPI._ipc_pending_files.clear()
        return items

    def get_initial_file(self) -> Optional[Dict[str, Any]]:
        if self._initial_file and Path(self._initial_file).is_file():
            info = self._service.file_info(Path(self._initial_file))
            self._initial_file = None
            return info
        return None

    def cancel_current_task(self, job_id: Optional[str] = None) -> Dict[str, Any]:
        return self._service.cancel_current_task(job_id=job_id)

    def get_thumbnail(self, file_path: str) -> Optional[str]:
        return self._service.get_thumbnail(file_path)

    def load_file_from_path(self, path_str: str) -> Optional[Dict[str, Any]]:
        return self._service.load_file_from_path(path_str)

    def load_files_from_paths(self, path_list: List[str]) -> List[Dict[str, Any]]:
        return self._service.load_files_from_paths(path_list)

    def get_files_details(self, path_list: List[str]) -> List[Dict[str, Any]]:
        return self._service.load_files_from_paths(path_list)

    def get_common_target_formats(self, path_list: List[str]) -> List[str]:
        return self._service.get_common_target_formats(path_list)

    def expand_dropped_paths(self, path_list: List[str], recursive: Optional[bool] = None) -> List[str]:
        return self._service.expand_dropped_paths(path_list, recursive=recursive)

    # ================= Diálogos nativos (específicos de PyWebView) =================

    def select_file(self) -> Optional[Dict[str, Any]]:
        if not self._window:
            return None
        res = self._window.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=False)
        if res and len(res) > 0:
            return self._service.file_info(Path(res[0]), include_thumbnail=True)
        return None

    def select_batch_files(self, mode: str = "all") -> List[Dict[str, Any]]:
        if not self._window:
            return []
        ftypes: tuple[str, ...]
        if mode == "images":
            ftypes = (
                "Imágenes (*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.tiff;*.tif;*.gif;*.ico;*.heic;*.heif)",
                "Todos los archivos (*.*)",
            )
        elif mode == "files":
            ftypes = (
                "Documentos y Office (*.pdf;*.docx;*.xlsx;*.xls;*.pptx;*.ppt)",
                "Todos los archivos (*.*)",
            )
        else:
            ftypes = ("Todos los archivos (*.*)",)
        res = self._window.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=True, file_types=ftypes)
        if res:
            return self._service.load_files_from_paths(list(res))
        return []

    def select_image_file(self) -> Optional[Dict[str, Any]]:
        if not self._window:
            return None
        res = self._window.create_file_dialog(
            webview.OPEN_DIALOG,
            allow_multiple=False,
            file_types=("Imágenes (*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.tiff;*.tif;*.gif;*.ico;*.heic;*.heif)",),
        )
        if res and len(res) > 0:
            return self._service.file_info(Path(res[0]), include_thumbnail=True)
        return None

    def select_multiple_files(self) -> List[Dict[str, Any]]:
        if not self._window:
            return []
        res = self._window.create_file_dialog(
            webview.OPEN_DIALOG,
            allow_multiple=True,
            file_types=("Archivos PDF (*.pdf)",),
        )
        if res:
            return self._service.load_files_from_paths(list(res))
        return []

    def select_folder(self) -> Optional[str]:
        if not self._window:
            return None
        res = self._window.create_file_dialog(webview.FOLDER_DIALOG)
        if res and len(res) > 0:
            return str(Path(res[0]).resolve())
        return None

    # ================= Conversiones e Imágenes =================

    def convert_file(
        self,
        file_path: str,
        target_format: str,
        output_dir: Optional[str] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return self._service.convert_file(file_path, target_format, output_dir=output_dir, options=options)

    def convert_batch(
        self,
        file_paths: List[str],
        target_format: str,
        output_dir: Optional[str] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        def on_progress(curr: int, total: int, name: str) -> None:
            safe_name = json.dumps(name)
            self._safe_evaluate_js(
                f"window.onBatchProgressUpdate && window.onBatchProgressUpdate({curr}, {total}, {safe_name});"
            )

        return self._service.convert_batch(
            file_paths=file_paths,
            target_format=target_format,
            output_dir=output_dir,
            options=options,
            progress_cb=on_progress,
        )

    def compress_image(
        self,
        file_path: str,
        target_kb: Optional[int] = None,
        quality: Optional[int] = None,
        output_dir: Optional[str] = None,
        strip_exif: Optional[bool] = None,
        preserve_srgb: bool = True,
    ) -> Dict[str, Any]:
        return self._service.compress_image(
            file_path=file_path,
            target_kb=target_kb,
            quality=quality,
            output_dir=output_dir,
            strip_exif=strip_exif,
            preserve_srgb=preserve_srgb,
        )

    def get_app_info(self) -> Dict[str, Any]:
        return self._service.get_app_info()

    def check_ai_model_status(self) -> Dict[str, Any]:
        return self._service.check_ai_model_status()

    def remove_image_bg(self, file_path: str, output_dir: Optional[str] = None) -> Dict[str, Any]:
        return self._service.remove_image_bg(file_path, output_dir=output_dir)

    def remove_batch_bg(self, file_paths: List[str], output_dir: Optional[str] = None) -> Dict[str, Any]:
        return self._service.remove_batch_bg(file_paths, output_dir=output_dir)

    # ================= Herramientas PDF =================

    def pdf_merge(self, file_paths: List[str], output_dir: Optional[str] = None) -> Dict[str, Any]:
        return self._service.pdf_merge(file_paths, output_dir=output_dir)

    def pdf_split(self, file_path: str, mode: str, page_range: str = "") -> Dict[str, Any]:
        return self._service.pdf_split(file_path, mode=mode, page_range=page_range)

    def pdf_compress(self, file_path: str, mode: Optional[str] = None) -> Dict[str, Any]:
        return self._service.pdf_compress(file_path, mode=mode)

    def pdf_extract_images(self, file_path: str) -> Dict[str, Any]:
        return self._service.pdf_extract_images(file_path)

    def pdf_get_page_thumbnails(self, file_path: str, max_pages: int = 24) -> List[Dict[str, Any]]:
        return self._service.pdf_get_page_thumbnails(file_path, max_pages=max_pages)

    def pdf_rotate(self, file_path: str, degrees: int = 90) -> Dict[str, Any]:
        return self._service.pdf_rotate(file_path, degrees=degrees)

    def pdf_protect(self, file_path: str, password: str) -> Dict[str, Any]:
        return self._service.pdf_protect(file_path, password=password)

    def pdf_unlock(self, file_path: str, password: str) -> Dict[str, Any]:
        return self._service.pdf_unlock(file_path, password=password)

    def pdf_watermark(self, file_path: str, text: str) -> Dict[str, Any]:
        return self._service.pdf_watermark(file_path, text=text)

    def pdf_sign(
        self,
        file_path: str,
        signature_path: str,
        page_num: int = -1,
        position: str = "bottom-right",
    ) -> Dict[str, Any]:
        return self._service.pdf_sign(file_path, signature_path, page_num=page_num, position=position)

    def pdf_ocr(
        self,
        file_path: str,
        output_format: str = "txt",
        output_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self._service.pdf_ocr(file_path, output_format=output_format, output_dir=output_dir)

    # ================= Ajustes, Diagnóstico y Sistema =================

    def get_settings(self) -> Dict[str, Any]:
        return self._service.get_settings()

    def save_settings(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        return self._service.save_settings(updates)

    def choose_default_output_dir(self) -> Dict[str, Any]:
        selected = self.select_folder()
        if not selected:
            return {"status": "cancelled"}
        saved = self._service.save_settings({"default_output_dir": selected})
        return {
            "status": "ok",
            "settings": saved,
            "resolved_preview": self._service.get_resolved_output_preview(),
        }

    def get_resolved_output_preview(self) -> Dict[str, Any]:
        return self._service.get_resolved_output_preview()

    def paste_clipboard_image(self) -> Dict[str, Any]:
        """Captura una imagen o lista de archivos de imagen desde el portapapeles."""
        try:
            from PIL import Image, ImageGrab

            clip = ImageGrab.grabclipboard()
            if isinstance(clip, Image.Image):
                tmp_path = self.create_temp_path("portapapeles.png", prefix="clip")
                clip.save(tmp_path, format="PNG")
                return {"status": "ok", "files": [self._service.file_info(tmp_path, include_thumbnail=True)]}
            if isinstance(clip, list) and clip:
                details = self._service.load_files_from_paths([str(p) for p in clip])
                if details:
                    return {"status": "ok", "files": details}
            return {"status": "empty", "message": "No hay una imagen en el portapapeles."}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def export_diagnostic_report(self, output_dir: Optional[str] = None) -> Dict[str, Any]:
        return self._service.export_diagnostic_report(output_dir=output_dir)

    def open_file(self, file_path: str) -> Dict[str, Any]:
        target = Path(file_path)
        if not target.exists() or not self._is_path_allowed_to_open(target):
            return {"status": "error", "message": "Ruta no permitida o inexistente."}
        try:
            if os.name == "nt":
                os.startfile(str(target))
            return {"status": "ok"}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def open_folder(self, file_path: str) -> Dict[str, Any]:
        target = Path(file_path)
        folder = target if target.is_dir() else target.parent
        if not folder.exists() or not self._is_path_allowed_to_open(folder):
            return {"status": "error", "message": "Carpeta no permitida o inexistente."}
        try:
            if os.name == "nt":
                os.startfile(str(folder))
            return {"status": "ok"}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def check_for_updates(self) -> Dict[str, Any]:
        return self._service.check_for_updates()

    def download_and_install_update(
        self,
        download_url: str,
        asset_name: Optional[str] = None,
        sha256sums_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        last_emit = {"t": 0.0, "pct": -1.0}

        def on_progress(downloaded: int, total: int, percent: float) -> None:
            now = time.monotonic()
            if percent >= 100.0 or abs(percent - last_emit["pct"]) >= 1.0 or (now - last_emit["t"]) >= 0.15:
                last_emit["t"] = now
                last_emit["pct"] = percent
                self._safe_evaluate_js(
                    f"window.onUpdateDownloadProgress && window.onUpdateDownloadProgress({percent});"
                )

        return self._service.download_and_install_update(
            download_url=download_url,
            asset_name=asset_name,
            sha256sums_url=sha256sums_url,
            progress_cb=on_progress,
            download_fn=lambda *a, **kw: _core_download_update(*a, **kw),
            apply_fn=lambda *a, **kw: _core_apply_update(*a, **kw),
        )
