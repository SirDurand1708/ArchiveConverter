"""Adaptador IPC fino (DesktopAPI) entre el frontend PyWebView y los servicios de DocForge."""

import json
import os
import shutil
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import webview

from core import ConverterManager, PDFToolkit
from core.services.batch_orchestrator import BatchOrchestrator
from core.services.output_router import OutputRouter
from core.services.thumbnail_service import ThumbnailService
from core.settings import SettingsManager
from core.updater import apply_update_and_restart as _core_apply_update
from core.updater import download_update as _core_download_update

TEMP_FOLDER = Path(tempfile.gettempdir()) / "DocForge"
_MAX_HISTORY_ITEMS = 50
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
    """Fachada IPC de PyWebView que delega en OutputRouter, BatchOrchestrator y ThumbnailService."""

    _ipc_lock = threading.Lock()
    _ipc_pending_files: List[str] = []
    _ipc_window: Optional[webview.Window] = None

    @classmethod
    def enqueue_ipc_files(cls, files: List[str]) -> None:
        valid = [str(f).strip() for f in files if isinstance(f, str) and f.strip()]
        if not valid:
            return
        with cls._ipc_lock:
            cls._ipc_pending_files.extend(valid)
            win = cls._ipc_window
        if win is not None:
            try:
                win.evaluate_js("window.onExternalFilesReceived && window.onExternalFilesReceived()")
            except Exception:
                pass

    def __init__(self, initial_file: Optional[str] = None) -> None:
        self._manager = ConverterManager()
        self._router = OutputRouter()
        self._orchestrator = BatchOrchestrator(self._manager, router=self._router)
        self._thumbnails = ThumbnailService(max_size=128)
        self._window: Optional[webview.Window] = None
        self._initial_file: Optional[str] = initial_file
        self._history: List[Dict[str, Any]] = []
        self._session_paths: Set[str] = set()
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
        try:
            self._session_paths.add(str(Path(path).resolve()))
        except Exception:
            pass

    def _is_path_allowed_to_open(self, target: Path) -> bool:
        try:
            resolved = target.resolve()
        except Exception:
            return False

        if str(resolved) in self._session_paths:
            return True

        settings = SettingsManager.load()
        allowed_roots = [
            self._router.get_base_output_dir(settings).resolve(),
            TEMP_FOLDER.resolve(),
        ]
        for root in allowed_roots:
            try:
                resolved.relative_to(root)
                return True
            except ValueError:
                continue
        return False

    def _safe_evaluate_js(self, script: str) -> None:
        if self._window:
            try:
                self._window.evaluate_js(script)
            except Exception:
                pass

    def _add_history(self, name: str, output_path: str, op_type: str, elapsed: float = 0.0) -> None:
        self._register_session_path(output_path)
        entry = {
            "name": name,
            "path": output_path,
            "type": op_type,
            "elapsed": round(elapsed, 2),
            "timestamp": time.strftime("%H:%M:%S"),
        }
        self._history.insert(0, entry)
        if len(self._history) > _MAX_HISTORY_ITEMS:
            self._history = self._history[:_MAX_HISTORY_ITEMS]

    def get_history(self) -> List[Dict[str, Any]]:
        return list(self._history)

    def clear_history(self) -> bool:
        self._history.clear()
        return True

    def consume_pending_files(self) -> List[str]:
        with DesktopAPI._ipc_lock:
            items = list(DesktopAPI._ipc_pending_files)
            DesktopAPI._ipc_pending_files.clear()
        return items

    def get_initial_file(self) -> Optional[Dict[str, Any]]:
        if self._initial_file and Path(self._initial_file).is_file():
            info = self._file_info(Path(self._initial_file))
            self._initial_file = None
            return info
        return None

    def cancel_current_task(self, job_id: Optional[str] = None) -> Dict[str, Any]:
        cancelled = self._orchestrator.cancel(job_id)
        return {"status": "ok" if cancelled else "noop", "cancelled": cancelled}

    @staticmethod
    def _format_size(size_bytes: int) -> str:
        val = float(size_bytes)
        for unit in ["B", "KB", "MB", "GB"]:
            if val < 1024:
                return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
            val /= 1024
        return f"{val:.1f} TB"

    def _file_info(self, file_path: Path, include_thumbnail: bool = False) -> Dict[str, Any]:
        p = Path(file_path).resolve()
        self._register_session_path(p)
        ext = p.suffix.lower().lstrip(".")
        size = p.stat().st_size if p.is_file() else 0
        targets = self._manager.get_supported_target_formats(p) if p.is_file() else []

        pages = None
        if ext == "pdf" and p.is_file():
            try:
                import pymupdf

                with pymupdf.open(str(p)) as doc:
                    pages = len(doc)
            except Exception:
                pages = None

        thumb = self._thumbnails.get_thumbnail(str(p)) if include_thumbnail else None
        return {
            "path": str(p),
            "name": p.name,
            "ext": ext,
            "size": self._format_size(size),
            "size_bytes": size,
            "targets": targets,
            "pages": pages,
            "thumbnail": thumb,
        }

    def get_thumbnail(self, file_path: str) -> Optional[str]:
        return self._thumbnails.get_thumbnail(file_path)

    def load_file_from_path(self, path_str: str) -> Optional[Dict[str, Any]]:
        p = Path(path_str)
        if p.is_file():
            return self._file_info(p, include_thumbnail=True)
        return None

    def load_files_from_paths(self, path_list: List[str]) -> List[Dict[str, Any]]:
        # Para lotes grandes, omitir miniaturas síncronas (se cargan lazy con get_thumbnail)
        include_thumb = len(path_list) <= 5
        return [
            self._file_info(Path(p), include_thumbnail=include_thumb) for p in path_list if Path(p).is_file()
        ]

    def get_files_details(self, path_list: List[str]) -> List[Dict[str, Any]]:
        return self.load_files_from_paths(path_list)

    def get_common_target_formats(self, path_list: List[str]) -> List[str]:
        if not path_list:
            return []
        common: Optional[Set[str]] = None
        for p in path_list:
            fmts = set(self._manager.get_supported_target_formats(Path(p)))
            common = fmts if common is None else (common & fmts)
        return sorted(common) if common else []

    def expand_dropped_paths(self, path_list: List[str], recursive: Optional[bool] = None) -> List[str]:
        settings = SettingsManager.load()
        use_recursive = bool(settings.get("recursive_folder_scan", True)) if recursive is None else recursive
        expanded: List[str] = []
        for raw in path_list:
            p = Path(raw)
            if p.is_file() and not p.name.startswith("."):
                expanded.append(str(p.resolve()))
            elif p.is_dir():
                iterator = p.rglob("*") if use_recursive else p.glob("*")
                for child in iterator:
                    if child.is_file() and not child.name.startswith("."):
                        expanded.append(str(child.resolve()))
        return expanded

    # ================= Diálogos nativos =================

    def select_file(self) -> Optional[Dict[str, Any]]:
        if not self._window:
            return None
        res = self._window.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=False)
        if res and len(res) > 0:
            return self._file_info(Path(res[0]), include_thumbnail=True)
        return None

    def select_batch_files(self, mode: str = "all") -> List[Dict[str, Any]]:
        if not self._window:
            return []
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
            return self.load_files_from_paths(list(res))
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
            return self._file_info(Path(res[0]), include_thumbnail=True)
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
            return self.load_files_from_paths(list(res))
        return []

    def select_folder(self) -> Optional[str]:
        if not self._window:
            return None
        res = self._window.create_file_dialog(webview.FOLDER_DIALOG)
        if res and len(res) > 0:
            return str(Path(res[0]).resolve())
        return None

    # ================= Conversiones =================

    def convert_file(
        self,
        file_path: str,
        target_format: str,
        output_dir: Optional[str] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        settings = SettingsManager.load()
        if output_dir:
            settings["default_output_dir"] = output_dir
            settings["organize_by_format"] = False

        summary = self._orchestrator.run_batch(
            file_paths=[file_path],
            target_format=target_format,
            options=options,
            settings=settings,
        )
        item = summary["results"][0] if summary["results"] else {}
        if item.get("success") and item.get("output"):
            self._add_history(Path(file_path).name, item["output"], f"Conv -> {target_format.upper()}")
            return {"status": "ok", "output_path": item["output"], "outputs": item.get("outputs")}
        return {"status": "error", "message": item.get("error", "Error al convertir archivo")}

    def convert_batch(
        self,
        file_paths: List[str],
        target_format: str,
        output_dir: Optional[str] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        settings = SettingsManager.load()
        if output_dir:
            settings["default_output_dir"] = output_dir
            settings["organize_by_format"] = False

        def on_progress(curr: int, total: int, name: str) -> None:
            safe_name = json.dumps(name)
            self._safe_evaluate_js(
                f"window.onBatchProgressUpdate && window.onBatchProgressUpdate({curr}, {total}, {safe_name});"
            )

        summary = self._orchestrator.run_batch(
            file_paths=file_paths,
            target_format=target_format,
            options=options,
            settings=settings,
            progress_cb=on_progress,
        )
        for item in summary.get("results", []):
            if item.get("success") and item.get("output"):
                self._add_history(item["name"], item["output"], f"Lote -> {target_format.upper()}")

        return {
            "status": "ok",
            "job_id": summary["job_id"],
            "cancelled": summary["cancelled"],
            "total": summary["total"],
            "completed": summary["completed"],
            "failed": summary["failed"],
            "success_count": summary["completed"],
            "failed_count": summary["failed"],
            "output_dir": summary["output_dir"],
            "results": summary["results"],
        }

    def compress_image(
        self,
        file_path: str,
        target_kb: Optional[int] = None,
        quality: int = 80,
        output_dir: Optional[str] = None,
        strip_exif: bool = True,
        preserve_srgb: bool = True,
    ) -> Dict[str, Any]:
        from core.image_converter import ImageConverter

        in_p = Path(file_path)
        settings = SettingsManager.load()
        if output_dir:
            settings["default_output_dir"] = output_dir
            settings["organize_by_format"] = False
        ext = in_p.suffix.lower() or ".jpg"
        if ext in {".heic", ".heif", ".bmp", ".tiff", ".tif"}:
            ext = ".jpg"
        base_dir = self._router.get_base_output_dir(settings)
        target_dir = base_dir / ext.lstrip(".") if settings.get("organize_by_format", True) else base_dir
        dest = self._router.resolve_unique_path(
            target_dir,
            f"{in_p.stem}_comprimida",
            ext,
        )
        try:
            q_clamped = max(10, min(100, int(quality or 80)))
            out_p, orig_size, new_size = ImageConverter.compress_image(
                in_p,
                output_path=dest,
                max_size_kb=int(target_kb) if target_kb else None,
                target_quality=q_clamped,
                strip_exif=bool(strip_exif),
                preserve_srgb=bool(preserve_srgb),
            )
            self._add_history(in_p.name, str(out_p), "Compresión Imagen")
            return {
                "status": "ok",
                "output_path": str(out_p),
                "orig_size": orig_size,
                "new_size": new_size,
            }
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def get_app_info(self) -> Dict[str, Any]:
        from core.updater import APP_VERSION

        return {"version": APP_VERSION}

    def check_ai_model_status(self) -> Dict[str, Any]:
        from core.bg_remover import BackgroundRemover

        return BackgroundRemover.check_model_availability()

    def remove_image_bg(self, file_path: str, output_dir: Optional[str] = None) -> Dict[str, Any]:
        from core.bg_remover import BackgroundRemover

        in_p = Path(file_path)
        settings = SettingsManager.load()
        if output_dir:
            settings["default_output_dir"] = output_dir
        dest_dir = self._router.get_base_output_dir(settings) / "png"
        out_p = self._router.resolve_unique_path(dest_dir, f"{in_p.stem}_sin_fondo", ".png")
        try:
            res = BackgroundRemover.remove_background_structured(in_p, out_p)
            if res.get("ok"):
                out_str = str(res.get("output_path") or out_p)
                self._add_history(in_p.name, out_str, "Quitar Fondo IA")
                return {
                    **res,
                    "status": "ok",
                    "success": True,
                    "output_path": out_str,
                    "filename": Path(out_str).name,
                }
            msg = res.get("message") or "Error en remoción de fondo."
            return {**res, "status": "error", "success": False, "error_message": msg}
        except Exception as exc:
            err_code = getattr(exc, "error_code", "UNSUPPORTED_FORMAT")
            return {
                "status": "error",
                "ok": False,
                "success": False,
                "error_code": err_code,
                "message": str(exc),
                "error_message": str(exc),
            }

    def remove_batch_bg(self, file_paths: List[str], output_dir: Optional[str] = None) -> Dict[str, Any]:
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=1) as executor:
            results = list(executor.map(lambda p: self.remove_image_bg(p, output_dir=output_dir), file_paths))
        ok = sum(1 for r in results if r.get("status") == "ok")
        return {
            "status": "ok",
            "completed": ok,
            "success_count": ok,
            "failed_count": len(file_paths) - ok,
            "total": len(file_paths),
            "results": results,
        }

    # ================= Herramientas PDF (Enrutadas a <base>\pdf-tools\) =================

    def pdf_merge(self, file_paths: List[str], output_dir: Optional[str] = None) -> Dict[str, Any]:
        if len(file_paths) < 2:
            return {"status": "error", "message": "Selecciona al menos 2 archivos PDF."}
        settings = SettingsManager.load()
        if output_dir:
            settings["default_output_dir"] = output_dir
        out_p = self._router.resolve_pdf_tool_path(
            Path(file_paths[0]), "merge", "unido", ".pdf", settings=settings
        )
        try:
            res = PDFToolkit.merge(file_paths, output_path=out_p)
            self._add_history(out_p.name, str(res), "Unir PDFs")
            return {"status": "ok", "output_path": str(res)}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def pdf_split(self, file_path: str, mode: str, page_range: str = "") -> Dict[str, Any]:
        in_p = Path(file_path)
        settings = SettingsManager.load()
        try:
            if mode == "range" and page_range:
                parts = page_range.replace(" ", "").split("-")
                from_p, to_p = int(parts[0]), int(parts[1])
                out_p = self._router.resolve_pdf_tool_path(
                    in_p, "split", f"p{from_p}_{to_p}", ".pdf", settings=settings
                )
                res = PDFToolkit.split_range(in_p, from_p, to_p, output_path=out_p)
                self._add_history(in_p.name, str(res), f"Dividir ({from_p}-{to_p})")
                return {"status": "ok", "output_path": str(res)}

            out_dir = self._router.resolve_batch_subdir(
                f"{in_p.stem}_paginas", category="pdf-tools", settings=settings
            )
            files = PDFToolkit.split_all_pages(in_p, output_dir=out_dir)
            self._add_history(in_p.name, str(out_dir), f"Dividir ({len(files)} págs)")
            return {"status": "ok", "output_path": str(out_dir), "count": len(files)}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def pdf_compress(self, file_path: str, mode: str = "balanced") -> Dict[str, Any]:
        in_p = Path(file_path)
        settings = SettingsManager.load()
        out_p = self._router.resolve_pdf_tool_path(in_p, "compress", "comprimido", ".pdf", settings=settings)
        try:
            res = PDFToolkit.compress(in_p, output_path=out_p, mode=mode)
            self._add_history(in_p.name, str(res), "Comprimir PDF")
            return {"status": "ok", "output_path": str(res)}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def pdf_extract_images(self, file_path: str) -> Dict[str, Any]:
        in_p = Path(file_path)
        settings = SettingsManager.load()
        out_dir = self._router.resolve_batch_subdir(
            f"{in_p.stem}_imagenes", category="pdf-tools", settings=settings
        )
        try:
            imgs = PDFToolkit.extract_images(in_p, output_dir=out_dir)
            self._add_history(in_p.name, str(out_dir), f"Extraer Fotos ({len(imgs)})")
            return {"status": "ok", "output_path": str(out_dir), "count": len(imgs)}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def pdf_get_page_thumbnails(self, file_path: str, max_pages: int = 24) -> List[Dict[str, Any]]:
        """Renderiza miniaturas PNG en base64 para cada página del PDF (hasta max_pages)."""
        import base64

        import fitz

        thumbs: List[Dict[str, Any]] = []
        try:
            with fitz.open(str(file_path)) as doc:
                total = min(len(doc), max(1, int(max_pages)))
                for idx in range(total):
                    page = doc[idx]
                    pix = page.get_pixmap(matrix=fitz.Matrix(0.28, 0.28), alpha=False)
                    b64 = base64.b64encode(pix.tobytes("png")).decode("ascii")
                    thumbs.append({"page": idx + 1, "thumbnail": f"data:image/png;base64,{b64}"})
        except Exception:
            return []
        return thumbs

    def pdf_rotate(self, file_path: str, degrees: int = 90) -> Dict[str, Any]:
        in_p = Path(file_path)
        settings = SettingsManager.load()
        out_p = self._router.resolve_pdf_tool_path(
            in_p, "rotate", f"rotado_{degrees}", ".pdf", settings=settings
        )
        try:
            res = PDFToolkit.rotate_pages(in_p, degrees=degrees, output_path=out_p)
            self._add_history(in_p.name, str(res), f"Rotar {degrees}°")
            return {"status": "ok", "output_path": str(res)}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def pdf_protect(self, file_path: str, password: str) -> Dict[str, Any]:
        in_p = Path(file_path)
        settings = SettingsManager.load()
        out_p = self._router.resolve_pdf_tool_path(in_p, "protect", "protegido", ".pdf", settings=settings)
        try:
            res = PDFToolkit.protect(in_p, user_password=password, output_path=out_p)
            self._add_history(in_p.name, str(res), "Proteger PDF")
            return {"status": "ok", "output_path": str(res)}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def pdf_unlock(self, file_path: str, password: str) -> Dict[str, Any]:
        in_p = Path(file_path)
        settings = SettingsManager.load()
        out_p = self._router.resolve_pdf_tool_path(in_p, "unlock", "desbloqueado", ".pdf", settings=settings)
        try:
            res = PDFToolkit.unlock(in_p, password=password, output_path=out_p)
            self._add_history(in_p.name, str(res), "Desbloquear PDF")
            return {"status": "ok", "output_path": str(res)}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def pdf_watermark(self, file_path: str, text: str) -> Dict[str, Any]:
        in_p = Path(file_path)
        settings = SettingsManager.load()
        out_p = self._router.resolve_pdf_tool_path(in_p, "watermark", "marca_agua", ".pdf", settings=settings)
        try:
            res = PDFToolkit.add_watermark(in_p, text=text, output_path=out_p)
            self._add_history(in_p.name, str(res), "Marca de Agua")
            return {"status": "ok", "output_path": str(res)}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def pdf_sign(
        self,
        file_path: str,
        signature_path: str,
        page_num: int = -1,
        position: str = "bottom-right",
    ) -> Dict[str, Any]:
        in_p = Path(file_path)
        settings = SettingsManager.load()
        out_p = self._router.resolve_pdf_tool_path(in_p, "sign", "firmado", ".pdf", settings=settings)
        try:
            res = PDFToolkit.add_signature(
                in_p, signature_path=signature_path, output_path=out_p, page_num=page_num, position=position
            )
            self._add_history(in_p.name, str(res), "Firmar PDF")
            return {"status": "ok", "output_path": str(res)}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def pdf_ocr(
        self, file_path: str, output_format: str = "txt", output_dir: Optional[str] = None
    ) -> Dict[str, Any]:
        from core.ocr_engine import OCREngine

        in_p = Path(file_path)
        settings = SettingsManager.load()
        if output_dir:
            settings["default_output_dir"] = output_dir
        ext = ".docx" if output_format == "docx" else ".txt"
        out_p = self._router.resolve_pdf_tool_path(in_p, "ocr", "ocr", ext, settings=settings)
        try:
            res = OCREngine.process_pdf(in_p, output_path=out_p, output_format=output_format)
            self._add_history(in_p.name, str(res), f"OCR -> {output_format.upper()}")
            return {"status": "ok", "success": True, "output_path": str(res)}
        except Exception as exc:
            return {"status": "error", "success": False, "message": str(exc)}

    # ================= Ajustes, Diagnóstico y Sistema =================

    def get_settings(self) -> Dict[str, Any]:
        return SettingsManager.load()

    def save_settings(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        return SettingsManager.save(updates)

    def choose_default_output_dir(self) -> Dict[str, Any]:
        selected = self.select_folder()
        if not selected:
            return {"status": "cancelled"}
        saved = SettingsManager.save({"default_output_dir": selected})
        return {
            "status": "ok",
            "settings": saved,
            "resolved_preview": self.get_resolved_output_preview(),
        }

    def get_resolved_output_preview(self) -> Dict[str, Any]:
        settings = SettingsManager.load()
        base = self._router.get_base_output_dir(settings)
        org = bool(settings.get("organize_by_format", True))
        probe = base
        while not probe.exists() and probe != probe.parent:
            probe = probe.parent
        try:
            free_gb = round(shutil.disk_usage(str(probe)).free / (1024 ** 3), 1)
        except OSError:
            free_gb = None
        return {
            "base_dir": str(base),
            "sample_pdf": str((base / "pdf") if org else base),
            "sample_png": str((base / "png") if org else base),
            "pdf_tools": str(base / "pdf-tools"),
            "free_gb": free_gb,
        }

    def paste_clipboard_image(self) -> Dict[str, Any]:
        """Captura una imagen o lista de archivos de imagen desde el portapapeles."""
        try:
            from PIL import Image, ImageGrab

            clip = ImageGrab.grabclipboard()
            if isinstance(clip, Image.Image):
                tmp_path = self.create_temp_path("portapapeles.png", prefix="clip")
                clip.save(tmp_path, format="PNG")
                return {"status": "ok", "files": [self._file_info(tmp_path, include_thumbnail=True)]}
            if isinstance(clip, list) and clip:
                details = self.load_files_from_paths([str(p) for p in clip])
                if details:
                    return {"status": "ok", "files": details}
            return {"status": "empty", "message": "No hay una imagen en el portapapeles."}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def export_diagnostic_report(self, output_dir: Optional[str] = None) -> Dict[str, Any]:
        from core.diagnostics import export_diagnostic_report
        from core.updater import APP_VERSION

        out_path = Path(output_dir) / "DocForge_diagnostico.txt" if output_dir else None
        try:
            saved = export_diagnostic_report(output_path=out_path, app_version=APP_VERSION)
            self._register_session_path(saved)
            return {"status": "ok", "success": True, "output_path": str(saved)}
        except Exception as exc:
            return {"status": "error", "success": False, "message": str(exc)}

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
        from core.updater import APP_VERSION, check_for_updates

        info = check_for_updates(APP_VERSION)
        if info:
            return info
        return {"update_available": False, "current_version": APP_VERSION}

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

        downloaded = _core_download_update(
            download_url,
            filename=asset_name,
            temp_dir=TEMP_FOLDER / "updates",
            progress_callback=on_progress,
        )
        if not downloaded:
            return {"status": "error", "message": "No se pudo descargar la actualización."}
        ok = _core_apply_update(
            downloaded,
            expected_asset_name=asset_name,
            sha256sums_url=sha256sums_url,
        )
        return {"status": "ok" if ok else "error", "success": bool(ok)}
