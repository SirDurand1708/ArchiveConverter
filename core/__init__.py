"""DocForge Core Package."""

from .base import BaseConverter, ConversionResult
from .bg_remover import BackgroundRemovalError, BackgroundRemovalValueError, BackgroundRemover
from .diagnostics import export_diagnostic_report, init_logging, shutdown_logging
from .document_converter import DocumentConverter
from .image_converter import ImageConverter
from .manager import ConverterManager
from .ocr_engine import OCREngine
from .office_converter import OfficeConverter
from .pdf_tools import PDFToolkit
from .settings import SettingsManager
from .single_instance import SingleInstanceManager
from .updater import (
    APP_VERSION,
    apply_update_and_restart,
    check_for_updates,
    download_update,
    is_installed_mode,
    verify_release_sha256,
)

__all__ = [
    "BaseConverter",
    "ConversionResult",
    "ImageConverter",
    "DocumentConverter",
    "OfficeConverter",
    "ConverterManager",
    "PDFToolkit",
    "BackgroundRemover",
    "BackgroundRemovalError",
    "BackgroundRemovalValueError",
    "SettingsManager",
    "SingleInstanceManager",
    "OCREngine",
    "init_logging",
    "export_diagnostic_report",
    "shutdown_logging",
    "APP_VERSION",
    "check_for_updates",
    "download_update",
    "apply_update_and_restart",
    "verify_release_sha256",
    "is_installed_mode",
]
