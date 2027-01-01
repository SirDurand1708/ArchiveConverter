"""Subprocesos worker aislados (spawn + Windows Job Object) para cargas nativas y COM."""

from .ocr_worker import OCRWorkerManager, run_ocr_isolated, shutdown_ocr_worker
from .office_worker import (
    OfficeComWorkerManager,
    convert_office_isolated,
    shutdown_office_worker,
)
from .pdf_heavy_worker import (
    PDFHeavyWorkerManager,
    run_pdf_to_docx_isolated,
    shutdown_pdf_heavy_worker,
)


def shutdown_all_workers() -> None:
    """Detiene de forma segura todos los subprocesos worker activos de DocForge."""
    shutdown_office_worker()
    shutdown_ocr_worker()
    shutdown_pdf_heavy_worker()
    try:
        from core.bg_remover import BackgroundRemover

        BackgroundRemover.shutdown_worker()
    except Exception:
        pass


__all__ = [
    "OfficeComWorkerManager",
    "convert_office_isolated",
    "shutdown_office_worker",
    "OCRWorkerManager",
    "run_ocr_isolated",
    "shutdown_ocr_worker",
    "PDFHeavyWorkerManager",
    "run_pdf_to_docx_isolated",
    "shutdown_pdf_heavy_worker",
    "shutdown_all_workers",
]
