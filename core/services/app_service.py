"""Fachada única de aplicación (DocForgeService), 100% desacoplada de PyWebView y WinForms."""

import logging
import shutil
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

from core.contracts import ErrorCode, OperationResult
from core.manager import ConverterManager
from core.settings import SettingsManager
from core.updater import APP_VERSION
from core.updater import apply_update_and_restart as _core_apply_update
from core.updater import check_for_updates as _core_check_updates
from core.updater import download_update as _core_download_update

from .batch_orchestrator import BatchOrchestrator
from .history_service import HistoryService
from .output_router import OutputRouter
from .pdf_service import PDFService
from .thumbnail_service import ThumbnailService

_logger = logging.getLogger("DocForge")
TEMP_FOLDER = Path(tempfile.gettempdir()) / "DocForge"


class DocForgeService:
    """Capa de aplicación reutilizable desde PyWebView, servidor HTTP local (Tauri) o CLI."""

    def __init__(
        self,
        settings_loader: Callable[[], Dict[str, Any]] = SettingsManager.load,
        settings_saver: Callable[[Dict[str, Any]], Dict[str, Any]] = SettingsManager.save,
    ) -> None:
        self._settings_loader = settings_loader
        self._settings_saver = settings_saver
        self.manager = ConverterManager()
        self.router = OutputRouter()
        self.history = HistoryService(max_history=50, max_session_paths=500)
        self.orchestrator = BatchOrchestrator(self.manager, router=self.router)
        self.thumbnails = ThumbnailService(max_size=128)
        self.pdf = PDFService(self.router, self.history, settings_loader=self._settings_loader)

    def shutdown(self) -> None:
        from core.workers import shutdown_all_workers

        shutdown_all_workers()

    # ================= Sistema, Ajustes e Historial =================

    @staticmethod
    def get_app_info() -> Dict[str, Any]:
        return {"version": APP_VERSION}

    def get_settings(self) -> Dict[str, Any]:
        return self._settings_loader()

    def save_settings(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        return self._settings_saver(updates)

    def get_resolved_output_preview(self) -> Dict[str, Any]:
        settings = self._settings_loader()
        base = self.router.get_base_output_dir(settings)
        org = bool(settings.get("organize_by_format", True))
        probe = base
        while not probe.exists() and probe != probe.parent:
            probe = probe.parent
        try:
            free_gb: Optional[float] = round(shutil.disk_usage(str(probe)).free / (1024**3), 1)
        except OSError:
            free_gb = None
        return {
            "base_dir": str(base),
            "sample_pdf": str((base / "pdf") if org else base),
            "sample_png": str((base / "png") if org else base),
            "pdf_tools": str(base / "pdf-tools"),
            "free_gb": free_gb,
        }

    def get_history(self) -> List[Dict[str, Any]]:
        return self.history.get_entries()

    def clear_history(self) -> bool:
        self.history.clear()
        return True

    def register_session_path(self, path: str | Path) -> None:
        self.history.register_session_path(path)

    def is_path_allowed(self, target: Path) -> bool:
        settings = self._settings_loader()
        allowed_roots = [
            self.router.get_base_output_dir(settings),
            TEMP_FOLDER,
        ]
        return self.history.is_path_allowed(target, allowed_roots)

    def cancel_current_task(self, job_id: Optional[str] = None) -> Dict[str, Any]:
        cancelled_batch = self.orchestrator.cancel(job_id)
        cancelled_pdf = self.pdf.cancel_active()
        cancelled = cancelled_batch or cancelled_pdf
        return {"status": "ok" if cancelled else "noop", "cancelled": cancelled}

    # ================= Inspección de Archivos =================

    @staticmethod
    def _format_size(size_bytes: int) -> str:
        val = float(size_bytes)
        for unit in ["B", "KB", "MB", "GB"]:
            if val < 1024:
                return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
            val /= 1024
        return f"{val:.1f} TB"

    def file_info(self, file_path: Path, include_thumbnail: bool = False) -> Dict[str, Any]:
        p = Path(file_path).resolve()
        self.history.register_session_path(p)
        ext = p.suffix.lower().lstrip(".")
        size = p.stat().st_size if p.is_file() else 0
        targets = self.manager.get_supported_target_formats(p) if p.is_file() else []

        pages: Optional[int] = None
        if ext == "pdf" and p.is_file():
            try:
                import pymupdf

                with pymupdf.open(str(p)) as doc:
                    pages = len(doc)
            except Exception:
                pages = None

        thumb = self.thumbnails.get_thumbnail(str(p)) if include_thumbnail else None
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
        return self.thumbnails.get_thumbnail(file_path)

    def load_file_from_path(self, path_str: str) -> Optional[Dict[str, Any]]:
        p = Path(path_str)
        if p.is_file():
            return self.file_info(p, include_thumbnail=True)
        return None

    def load_files_from_paths(self, path_list: List[str]) -> List[Dict[str, Any]]:
        include_thumb = len(path_list) <= 5
        return [
            self.file_info(Path(p), include_thumbnail=include_thumb) for p in path_list if Path(p).is_file()
        ]

    def get_common_target_formats(self, path_list: List[str]) -> List[str]:
        if not path_list:
            return []
        common: Optional[Set[str]] = None
        for p in path_list:
            fmts = set(self.manager.get_supported_target_formats(Path(p)))
            common = fmts if common is None else (common & fmts)
        return sorted(common) if common else []

    def expand_dropped_paths(self, path_list: List[str], recursive: Optional[bool] = None) -> List[str]:
        settings = self._settings_loader()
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

    # ================= Conversiones =================

    def convert_file(
        self,
        file_path: str,
        target_format: str,
        output_dir: Optional[str] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        settings = dict(self._settings_loader())
        if output_dir:
            settings["default_output_dir"] = output_dir
            settings["organize_by_format"] = False

        summary = self.orchestrator.run_batch(
            file_paths=[file_path],
            target_format=target_format,
            options=options,
            settings=settings,
        )
        item = summary["results"][0] if summary["results"] else {}
        if item.get("success") and item.get("output"):
            self.history.add_entry(Path(file_path).name, item["output"], f"Conv -> {target_format.upper()}")
            return OperationResult.success(
                output_path=item["output"],
                outputs=item.get("outputs"),
            ).to_api_dict()
        return OperationResult.failure(
            ErrorCode.PROCESSING_ERROR,
            item.get("error", "Error al convertir archivo"),
        ).to_api_dict()

    def convert_batch(
        self,
        file_paths: List[str],
        target_format: str,
        output_dir: Optional[str] = None,
        options: Optional[Dict[str, Any]] = None,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> Dict[str, Any]:
        settings = dict(self._settings_loader())
        if output_dir:
            settings["default_output_dir"] = output_dir
            settings["organize_by_format"] = False

        summary = self.orchestrator.run_batch(
            file_paths=file_paths,
            target_format=target_format,
            options=options,
            settings=settings,
            progress_cb=progress_cb,
        )
        for item in summary.get("results", []):
            if item.get("success") and item.get("output"):
                self.history.add_entry(item["name"], item["output"], f"Lote -> {target_format.upper()}")

        return {
            "status": "ok",
            "ok": True,
            "success": True,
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

    # ================= Imágenes e IA =================

    def compress_image(
        self,
        file_path: str,
        target_kb: Optional[int] = None,
        quality: Optional[int] = None,
        output_dir: Optional[str] = None,
        strip_exif: Optional[bool] = None,
        preserve_srgb: bool = True,
    ) -> Dict[str, Any]:
        from core.image_converter import ImageConverter

        in_p = Path(file_path)
        settings = dict(self._settings_loader())
        if output_dir:
            settings["default_output_dir"] = output_dir
            settings["organize_by_format"] = False
        ext = in_p.suffix.lower() or ".jpg"
        if ext in {".heic", ".heif", ".bmp", ".tiff", ".tif"}:
            ext = ".jpg"
        base_dir = self.router.get_base_output_dir(settings)
        target_dir = base_dir / ext.lstrip(".") if settings.get("organize_by_format", True) else base_dir
        dest = self.router.resolve_unique_path(target_dir, f"{in_p.stem}_comprimida", ext)
        effective_quality = int(quality) if quality is not None else int(settings.get("default_quality", 80))
        effective_strip = (
            bool(strip_exif) if strip_exif is not None else bool(settings.get("strip_exif_default", True))
        )
        try:
            q_clamped = max(10, min(100, effective_quality))
            out_p, orig_size, new_size = ImageConverter.compress_image(
                in_p,
                output_path=dest,
                max_size_kb=int(target_kb) if target_kb else None,
                target_quality=q_clamped,
                strip_exif=effective_strip,
                preserve_srgb=bool(preserve_srgb),
            )
            self.history.add_entry(in_p.name, str(out_p), "Compresión Imagen")
            return OperationResult.success(
                output_path=str(out_p),
                orig_size=orig_size,
                new_size=new_size,
            ).to_api_dict()
        except Exception as exc:
            _logger.error("Error en compress_image: %s", exc)
            return OperationResult.failure(ErrorCode.PROCESSING_ERROR, str(exc)).to_api_dict()

    @staticmethod
    def check_ai_model_status() -> Dict[str, Any]:
        from core.bg_remover import BackgroundRemover

        return BackgroundRemover.check_model_availability()

    def remove_image_bg(self, file_path: str, output_dir: Optional[str] = None) -> Dict[str, Any]:
        from core.bg_remover import BackgroundRemover

        in_p = Path(file_path)
        settings = dict(self._settings_loader())
        if output_dir:
            settings["default_output_dir"] = output_dir
        dest_dir = self.router.get_base_output_dir(settings) / "png"
        out_p = self.router.resolve_unique_path(dest_dir, f"{in_p.stem}_sin_fondo", ".png")
        try:
            res = BackgroundRemover.remove_background_structured(in_p, out_p)
            if res.get("ok"):
                out_str = str(res.get("output_path") or out_p)
                self.history.add_entry(in_p.name, out_str, "Quitar Fondo IA")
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
            err_code = getattr(exc, "error_code", ErrorCode.UNSUPPORTED_FORMAT.value)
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
            "ok": True,
            "success": True,
            "completed": ok,
            "success_count": ok,
            "failed_count": len(file_paths) - ok,
            "total": len(file_paths),
            "results": results,
        }

    # ================= Herramientas PDF =================

    def pdf_merge(self, file_paths: List[str], output_dir: Optional[str] = None) -> Dict[str, Any]:
        return self.pdf.merge(file_paths, output_dir=output_dir).to_api_dict()

    def pdf_split(self, file_path: str, mode: str, page_range: str = "") -> Dict[str, Any]:
        return self.pdf.split(file_path, mode=mode, page_range=page_range).to_api_dict()

    def pdf_compress(self, file_path: str, mode: Optional[str] = None) -> Dict[str, Any]:
        return self.pdf.compress(file_path, mode=mode).to_api_dict()

    def pdf_extract_images(self, file_path: str) -> Dict[str, Any]:
        return self.pdf.extract_images(file_path).to_api_dict()

    def pdf_get_page_thumbnails(self, file_path: str, max_pages: int = 24) -> List[Dict[str, Any]]:
        return self.pdf.get_page_thumbnails(file_path, max_pages=max_pages)

    def pdf_rotate(self, file_path: str, degrees: int = 90) -> Dict[str, Any]:
        return self.pdf.rotate(file_path, degrees=degrees).to_api_dict()

    def pdf_protect(self, file_path: str, password: str) -> Dict[str, Any]:
        return self.pdf.protect(file_path, password=password).to_api_dict()

    def pdf_unlock(self, file_path: str, password: str) -> Dict[str, Any]:
        return self.pdf.unlock(file_path, password=password).to_api_dict()

    def pdf_watermark(self, file_path: str, text: str) -> Dict[str, Any]:
        return self.pdf.watermark(file_path, text=text).to_api_dict()

    def pdf_sign(
        self,
        file_path: str,
        signature_path: str,
        page_num: int = -1,
        position: str = "bottom-right",
    ) -> Dict[str, Any]:
        return self.pdf.sign(
            file_path, signature_path=signature_path, page_num=page_num, position=position
        ).to_api_dict()

    def pdf_ocr(
        self,
        file_path: str,
        output_format: str = "txt",
        output_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self.pdf.ocr(file_path, output_format=output_format, output_dir=output_dir).to_api_dict()

    # ================= Diagnóstico y Actualizaciones =================

    def export_diagnostic_report(self, output_dir: Optional[str] = None) -> Dict[str, Any]:
        from core.diagnostics import export_diagnostic_report

        out_path = Path(output_dir) / "DocForge_diagnostico.txt" if output_dir else None
        try:
            saved = export_diagnostic_report(output_path=out_path, app_version=APP_VERSION)
            self.history.register_session_path(saved)
            return OperationResult.success(output_path=str(saved)).to_api_dict()
        except Exception as exc:
            _logger.error("Error exportando diagnóstico: %s", exc)
            return OperationResult.failure(ErrorCode.PROCESSING_ERROR, str(exc)).to_api_dict()

    @staticmethod
    def check_for_updates() -> Dict[str, Any]:
        info = _core_check_updates(APP_VERSION)
        if info:
            return info
        return {"update_available": False, "current_version": APP_VERSION}

    @staticmethod
    def download_and_install_update(
        download_url: str,
        asset_name: Optional[str] = None,
        sha256sums_url: Optional[str] = None,
        progress_cb: Optional[Callable[[int, int, float], None]] = None,
        download_fn: Optional[Callable[..., Optional[Path]]] = None,
        apply_fn: Optional[Callable[..., Any]] = None,
    ) -> Dict[str, Any]:
        dl = download_fn or _core_download_update
        ap = apply_fn or _core_apply_update
        downloaded = dl(
            download_url,
            filename=asset_name,
            temp_dir=TEMP_FOLDER / "updates",
            progress_callback=progress_cb,
        )
        if not downloaded:
            return OperationResult.failure(
                ErrorCode.PROCESSING_ERROR, "No se pudo descargar la actualización."
            ).to_api_dict()
        try:
            ap(
                downloaded,
                expected_asset_name=asset_name,
                sha256sums_url=sha256sums_url,
                require_sha256=True,
            )
            return OperationResult.success(output_path=str(downloaded)).to_api_dict()
        except ValueError as exc:
            return OperationResult.failure(
                ErrorCode.UPDATE_VERIFICATION_FAILED,
                str(exc),
            ).to_api_dict()
        except Exception as exc:
            _logger.error("Error aplicando actualización: %s", exc)
            return OperationResult.failure(ErrorCode.PROCESSING_ERROR, str(exc)).to_api_dict()
