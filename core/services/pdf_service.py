"""Servicio de herramientas PDF con staging local (anti-OneDrive), cancelación y contratos tipados."""

import base64
import logging
import threading
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from core.contracts import ErrorCode, OperationResult
from core.pdf_tools import PDFToolkit
from core.settings import SettingsManager
from core.workers.ocr_worker import run_ocr_isolated

from .history_service import HistoryService
from .output_router import OutputRouter

_logger = logging.getLogger("DocForge")
_THUMB_SEMAPHORE = threading.Semaphore(2)
_OCR_EXT_MAP = {"txt": ".txt", "docx": ".docx", "pdf": ".pdf"}
_ALLOWED_ROTATIONS = {90, 180, 270, -90, -180, -270}


def _parse_page_range(page_range: str) -> tuple[int, int]:
    cleaned = (page_range or "").replace(" ", "")
    parts = cleaned.split("-")
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        raise ValueError("Rango inválido. Usa el formato 'inicio-fin' (ej: 1-3).")
    from_p, to_p = int(parts[0]), int(parts[1])
    if from_p < 1 or to_p < 1 or from_p > to_p:
        raise ValueError(f"Rango de páginas inválido: {from_p}-{to_p}.")
    return from_p, to_p


class PDFService:
    """Centraliza las operaciones PDF con staging seguro, validación estricta y cancelación."""

    def __init__(
        self,
        router: OutputRouter,
        history: HistoryService,
        settings_loader: Callable[[], Dict[str, Any]] = SettingsManager.load,
    ) -> None:
        self._router = router
        self._history = history
        self._settings_loader = settings_loader
        self._cancel_lock = threading.Lock()
        self._active_cancel: Optional[threading.Event] = None

    def _begin_op(self) -> tuple[str, threading.Event]:
        job_id = f"pdf_{uuid.uuid4().hex[:8]}"
        ev = threading.Event()
        with self._cancel_lock:
            self._active_cancel = ev
        return job_id, ev

    def _end_op(self, job_id: str, ev: threading.Event) -> None:
        self._router.cleanup_staging_job(job_id)
        with self._cancel_lock:
            if self._active_cancel is ev:
                self._active_cancel = None

    def cancel_active(self) -> bool:
        with self._cancel_lock:
            if self._active_cancel is not None:
                self._active_cancel.set()
                return True
        return False

    def _settings_with_dir(self, output_dir: Optional[str]) -> Dict[str, Any]:
        settings = dict(self._settings_loader())
        if output_dir:
            settings["default_output_dir"] = output_dir
        return settings

    @staticmethod
    def _map_exception(exc: Exception, op_name: str) -> OperationResult:
        if isinstance(exc, InterruptedError):
            return OperationResult.failure(ErrorCode.CANCELLED, str(exc))
        if isinstance(exc, FileNotFoundError):
            return OperationResult.failure(ErrorCode.FILE_NOT_FOUND, str(exc))
        if isinstance(exc, PermissionError):
            return OperationResult.failure(ErrorCode.PERMISSION_DENIED, str(exc))
        if isinstance(exc, ValueError):
            return OperationResult.failure(ErrorCode.INVALID_INPUT, str(exc))
        _logger.error("Error en operación PDF '%s': %s", op_name, exc)
        return OperationResult.failure(ErrorCode.PROCESSING_ERROR, str(exc))

    def merge(self, file_paths: List[str], output_dir: Optional[str] = None) -> OperationResult:
        if len(file_paths) < 2:
            return OperationResult.failure(ErrorCode.INVALID_INPUT, "Selecciona al menos 2 archivos PDF.")
        settings = self._settings_with_dir(output_dir)
        job_id, ev = self._begin_op()
        try:
            first = Path(file_paths[0])
            staged = self._router.create_staging_path(job_id, f"{first.stem}_unido", ".pdf")
            PDFToolkit.merge(file_paths, output_path=staged, cancel_event=ev)
            target_dir = self._router.get_base_output_dir(settings) / "pdf-tools"
            final_p = self._router.commit_staged_file(staged, target_dir, f"{first.stem}_unido", ".pdf")
            self._history.add_entry(final_p.name, str(final_p), "Unir PDFs")
            return OperationResult.success(output_path=str(final_p))
        except Exception as exc:
            return self._map_exception(exc, "merge")
        finally:
            self._end_op(job_id, ev)

    def split(self, file_path: str, mode: str, page_range: str = "") -> OperationResult:
        in_p = Path(file_path)
        settings = dict(self._settings_loader())
        job_id, ev = self._begin_op()
        try:
            if mode == "range":
                from_p, to_p = _parse_page_range(page_range)
                stem = f"{in_p.stem}_p{from_p}_{to_p}"
                staged = self._router.create_staging_path(job_id, stem, ".pdf")
                PDFToolkit.split_range(in_p, from_p, to_p, output_path=staged, cancel_event=ev)
                target_dir = self._router.get_base_output_dir(settings) / "pdf-tools"
                final_p = self._router.commit_staged_file(staged, target_dir, stem, ".pdf")
                self._history.add_entry(in_p.name, str(final_p), f"Dividir ({from_p}-{to_p})")
                return OperationResult.success(output_path=str(final_p))

            stage_dir = self._router.create_staging_path(job_id, f"{in_p.stem}_split", ".dir")
            stage_dir.mkdir(parents=True, exist_ok=True)
            staged_files = PDFToolkit.split_all_pages(in_p, output_dir=stage_dir, cancel_event=ev)
            out_dir = self._router.resolve_batch_subdir(
                f"{in_p.stem}_paginas", category="pdf-tools", settings=settings
            )
            moved = [
                str(self._router.commit_staged_file(fp, out_dir, fp.stem, fp.suffix)) for fp in staged_files
            ]
            self._history.add_entry(in_p.name, str(out_dir), f"Dividir ({len(moved)} págs)")
            return OperationResult.success(output_path=str(out_dir), outputs=moved, count=len(moved))
        except Exception as exc:
            return self._map_exception(exc, "split")
        finally:
            self._end_op(job_id, ev)

    def compress(self, file_path: str, mode: Optional[str] = None) -> OperationResult:
        in_p = Path(file_path)
        settings = dict(self._settings_loader())
        effective_mode = mode or str(settings.get("pdf_compression_mode", "balanced"))
        job_id, ev = self._begin_op()
        try:
            stem = f"{in_p.stem}_comprimido"
            staged = self._router.create_staging_path(job_id, stem, ".pdf")
            PDFToolkit.compress(in_p, output_path=staged, mode=effective_mode, cancel_event=ev)
            target_dir = self._router.get_base_output_dir(settings) / "pdf-tools"
            final_p = self._router.commit_staged_file(staged, target_dir, stem, ".pdf")
            self._history.add_entry(in_p.name, str(final_p), "Comprimir PDF")
            return OperationResult.success(output_path=str(final_p), mode=effective_mode)
        except Exception as exc:
            return self._map_exception(exc, "compress")
        finally:
            self._end_op(job_id, ev)

    def extract_images(self, file_path: str) -> OperationResult:
        in_p = Path(file_path)
        settings = dict(self._settings_loader())
        job_id, ev = self._begin_op()
        try:
            stage_dir = self._router.create_staging_path(job_id, f"{in_p.stem}_imgs", ".dir")
            stage_dir.mkdir(parents=True, exist_ok=True)
            staged_imgs = PDFToolkit.extract_images(in_p, output_dir=stage_dir, cancel_event=ev)
            out_dir = self._router.resolve_batch_subdir(
                f"{in_p.stem}_imagenes", category="pdf-tools", settings=settings
            )
            moved = [
                str(self._router.commit_staged_file(fp, out_dir, fp.stem, fp.suffix)) for fp in staged_imgs
            ]
            self._history.add_entry(in_p.name, str(out_dir), f"Extraer Fotos ({len(moved)})")
            return OperationResult.success(output_path=str(out_dir), outputs=moved, count=len(moved))
        except Exception as exc:
            return self._map_exception(exc, "extract_images")
        finally:
            self._end_op(job_id, ev)

    def get_page_thumbnails(self, file_path: str, max_pages: int = 24) -> List[Dict[str, Any]]:
        """Renderiza miniaturas PNG en base64 usando pymupdf con tope y liberación explícita de memoria."""
        import pymupdf

        thumbs: List[Dict[str, Any]] = []
        limit = max(1, min(50, int(max_pages)))
        with _THUMB_SEMAPHORE:
            try:
                with pymupdf.open(str(file_path)) as doc:
                    total = min(len(doc), limit)
                    for idx in range(total):
                        pix = None
                        try:
                            page = doc[idx]
                            pix = page.get_pixmap(matrix=pymupdf.Matrix(0.28, 0.28), alpha=False)
                            b64 = base64.b64encode(pix.tobytes("png")).decode("ascii")
                            thumbs.append({"page": idx + 1, "thumbnail": f"data:image/png;base64,{b64}"})
                        finally:
                            pix = None
            except Exception as exc:
                _logger.warning("No se pudieron generar miniaturas de PDF: %s", exc)
                return []
        return thumbs

    def rotate(self, file_path: str, degrees: int = 90) -> OperationResult:
        try:
            deg = int(degrees)
        except (TypeError, ValueError):
            return OperationResult.failure(ErrorCode.INVALID_INPUT, "Grados de rotación inválidos.")
        if deg not in _ALLOWED_ROTATIONS:
            return OperationResult.failure(
                ErrorCode.INVALID_INPUT, "Los grados de rotación deben ser 90, 180 o 270."
            )

        in_p = Path(file_path)
        settings = dict(self._settings_loader())
        job_id, ev = self._begin_op()
        try:
            stem = f"{in_p.stem}_rotado_{deg}"
            staged = self._router.create_staging_path(job_id, stem, ".pdf")
            PDFToolkit.rotate_pages(in_p, degrees=deg, output_path=staged, cancel_event=ev)
            target_dir = self._router.get_base_output_dir(settings) / "pdf-tools"
            final_p = self._router.commit_staged_file(staged, target_dir, stem, ".pdf")
            self._history.add_entry(in_p.name, str(final_p), f"Rotar {deg}°")
            return OperationResult.success(output_path=str(final_p))
        except Exception as exc:
            return self._map_exception(exc, "rotate")
        finally:
            self._end_op(job_id, ev)

    def protect(self, file_path: str, password: str) -> OperationResult:
        if not password:
            return OperationResult.failure(ErrorCode.INVALID_INPUT, "La contraseña no puede estar vacía.")
        in_p = Path(file_path)
        settings = dict(self._settings_loader())
        job_id, ev = self._begin_op()
        try:
            stem = f"{in_p.stem}_protegido"
            staged = self._router.create_staging_path(job_id, stem, ".pdf")
            PDFToolkit.protect(in_p, user_password=password, output_path=staged)
            target_dir = self._router.get_base_output_dir(settings) / "pdf-tools"
            final_p = self._router.commit_staged_file(staged, target_dir, stem, ".pdf")
            self._history.add_entry(in_p.name, str(final_p), "Proteger PDF")
            return OperationResult.success(output_path=str(final_p))
        except Exception as exc:
            return self._map_exception(exc, "protect")
        finally:
            self._end_op(job_id, ev)

    def unlock(self, file_path: str, password: str) -> OperationResult:
        in_p = Path(file_path)
        settings = dict(self._settings_loader())
        job_id, ev = self._begin_op()
        try:
            stem = f"{in_p.stem}_desbloqueado"
            staged = self._router.create_staging_path(job_id, stem, ".pdf")
            PDFToolkit.unlock(in_p, password=password, output_path=staged)
            target_dir = self._router.get_base_output_dir(settings) / "pdf-tools"
            final_p = self._router.commit_staged_file(staged, target_dir, stem, ".pdf")
            self._history.add_entry(in_p.name, str(final_p), "Desbloquear PDF")
            return OperationResult.success(output_path=str(final_p))
        except Exception as exc:
            return self._map_exception(exc, "unlock")
        finally:
            self._end_op(job_id, ev)

    def watermark(self, file_path: str, text: str) -> OperationResult:
        if not (text or "").strip():
            return OperationResult.failure(
                ErrorCode.INVALID_INPUT, "El texto de la marca de agua no puede estar vacío."
            )
        in_p = Path(file_path)
        settings = dict(self._settings_loader())
        job_id, ev = self._begin_op()
        try:
            stem = f"{in_p.stem}_marca_agua"
            staged = self._router.create_staging_path(job_id, stem, ".pdf")
            PDFToolkit.add_watermark(in_p, watermark_text=text, output_path=staged, cancel_event=ev)
            target_dir = self._router.get_base_output_dir(settings) / "pdf-tools"
            final_p = self._router.commit_staged_file(staged, target_dir, stem, ".pdf")
            self._history.add_entry(in_p.name, str(final_p), "Marca de Agua")
            return OperationResult.success(output_path=str(final_p))
        except Exception as exc:
            return self._map_exception(exc, "watermark")
        finally:
            self._end_op(job_id, ev)

    def sign(
        self,
        file_path: str,
        signature_path: str,
        page_num: int = -1,
        position: str = "bottom-right",
    ) -> OperationResult:
        in_p = Path(file_path)
        settings = dict(self._settings_loader())
        job_id, ev = self._begin_op()
        try:
            stem = f"{in_p.stem}_firmado"
            staged = self._router.create_staging_path(job_id, stem, ".pdf")
            PDFToolkit.add_signature(
                in_p,
                signature_path=signature_path,
                output_path=staged,
                page_num=page_num,
                position=position,
            )
            target_dir = self._router.get_base_output_dir(settings) / "pdf-tools"
            final_p = self._router.commit_staged_file(staged, target_dir, stem, ".pdf")
            self._history.add_entry(in_p.name, str(final_p), "Firmar PDF")
            return OperationResult.success(output_path=str(final_p))
        except Exception as exc:
            return self._map_exception(exc, "sign")
        finally:
            self._end_op(job_id, ev)

    def ocr(
        self,
        file_path: str,
        output_format: str = "txt",
        output_dir: Optional[str] = None,
    ) -> OperationResult:
        fmt = (output_format or "txt").strip().lower().lstrip(".")
        ext = _OCR_EXT_MAP.get(fmt)
        if not ext:
            return OperationResult.failure(
                ErrorCode.INVALID_INPUT,
                f"Formato OCR no soportado: '{output_format}'. Usa: txt, docx o pdf.",
            )

        in_p = Path(file_path)
        settings = self._settings_with_dir(output_dir)
        job_id, ev = self._begin_op()
        try:
            stem = f"{in_p.stem}_ocr"
            staged = self._router.create_staging_path(job_id, stem, ext)
            run_ocr_isolated(in_p, output_format=fmt, output_path=staged, cancel_event=ev)
            target_dir = self._router.get_base_output_dir(settings) / "pdf-tools"
            final_p = self._router.commit_staged_file(staged, target_dir, stem, ext)
            self._history.add_entry(in_p.name, str(final_p), f"OCR -> {fmt.upper()}")
            return OperationResult.success(output_path=str(final_p))
        except Exception as exc:
            return self._map_exception(exc, "ocr")
        finally:
            self._end_op(job_id, ev)
