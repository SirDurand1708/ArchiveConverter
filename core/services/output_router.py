"""Enrutamiento determinista de salidas en DocForge, resolución nativa de Documentos y staging seguro."""

import os
import re
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, Optional, Set

# Formatos de salida permitidos para prevenir path traversal vía target_format
ALLOWED_OUTPUT_FORMATS: Set[str] = {
    "pdf",
    "png",
    "jpg",
    "jpeg",
    "webp",
    "bmp",
    "tiff",
    "gif",
    "ico",
    "docx",
    "txt",
}

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_MAX_FINAL_PATH_LEN = 220
_MAX_STAGING_PATH_LEN = 180


def _resolve_windows_documents_dir() -> Path:
    """Resuelve la carpeta real de Documentos del usuario vía SHGetKnownFolderPath (soporta OneDrive)."""
    if os.name != "nt":
        return Path.home() / "Documents"

    import ctypes.wintypes

    # FOLDERID_Documents: {FDD39AD0-238F-46AF-ADB4-6C85480369C7}
    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", ctypes.c_ulong),
            ("Data2", ctypes.c_ushort),
            ("Data3", ctypes.c_ushort),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    folder_id = GUID(
        0xFDD39AD0,
        0x238F,
        0x46AF,
        (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7),
    )
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    ole32 = ctypes.WinDLL("ole32")
    shell32.SHGetKnownFolderPath.argtypes = [
        ctypes.POINTER(GUID),
        ctypes.wintypes.DWORD,
        ctypes.wintypes.HANDLE,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    shell32.SHGetKnownFolderPath.restype = ctypes.c_long
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    ole32.CoTaskMemFree.restype = None

    ptr = ctypes.c_void_p()
    try:
        hr = shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None, ctypes.byref(ptr))
        if hr == 0 and ptr.value:
            return Path(ctypes.wstring_at(ptr.value))
    except Exception:
        pass
    finally:
        if ptr.value:
            try:
                ole32.CoTaskMemFree(ptr)
            except Exception:
                pass

    return Path.home() / "Documents"


def _sanitize_segment(name: str, fallback: str = "archivo") -> str:
    cleaned = _INVALID_FILENAME_CHARS.sub("_", (name or "").strip()).strip(". ")
    return cleaned or fallback


def _get_staging_root() -> Path:
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        return Path(local_app) / "DocForge" / "staging"
    return Path.home() / ".docforge" / "staging"


class OutputRouter:
    """Gestiona rutas de salida, staging local fuera de OneDrive, límites MAX_PATH y colisiones."""

    def __init__(self, documents_resolver=None) -> None:
        self._documents_resolver = documents_resolver or _resolve_windows_documents_dir
        self._path_lock = threading.Lock()

    def get_base_output_dir(self, settings: Optional[Dict[str, Any]] = None) -> Path:
        """Retorna <Documentos>\\DocForge si default_output_dir es None, o la ruta personalizada directa."""
        cfg = settings or {}
        custom = cfg.get("default_output_dir")
        if isinstance(custom, str) and custom.strip():
            return Path(custom.strip()).expanduser()
        return self._documents_resolver() / "DocForge"

    @staticmethod
    def validate_format(target_format: str) -> str:
        """Valida target_format contra lista blanca cerrada para evitar path traversal."""
        fmt = (target_format or "").strip().lower().lstrip(".")
        if not fmt or "/" in fmt or "\\" in fmt or ".." in fmt or fmt not in ALLOWED_OUTPUT_FORMATS:
            raise ValueError(f"Formato de salida no permitido o inválido: '{target_format}'")
        return fmt

    def _fit_stem_to_max_path(self, target_dir: Path, stem: str, ext_with_dot: str, max_len: int) -> str:
        clean_stem = _sanitize_segment(stem)
        # Reservar espacio para sufijo de colisión " (999)"
        overhead = len(str(target_dir)) + 1 + len(ext_with_dot) + 7
        allowed_stem_len = max(8, max_len - overhead)
        if len(clean_stem) > allowed_stem_len:
            return clean_stem[:allowed_stem_len].rstrip(". ")
        return clean_stem

    def resolve_unique_path(self, target_dir: Path, stem: str, ext_with_dot: str) -> Path:
        """Resuelve una ruta única en target_dir añadiendo ' (n)' si ya existe."""
        target_dir.mkdir(parents=True, exist_ok=True)
        ext = ext_with_dot if ext_with_dot.startswith(".") else f".{ext_with_dot}"
        fitted_stem = self._fit_stem_to_max_path(target_dir, stem, ext, _MAX_FINAL_PATH_LEN)

        with self._path_lock:
            return self._next_available_path_locked(target_dir, fitted_stem, ext)

    @staticmethod
    def _next_available_path_locked(target_dir: Path, fitted_stem: str, ext: str) -> Path:
        candidate = target_dir / f"{fitted_stem}{ext}"
        if not candidate.exists():
            return candidate
        idx = 1
        while True:
            candidate = target_dir / f"{fitted_stem} ({idx}){ext}"
            if not candidate.exists():
                return candidate
            idx += 1

    def resolve_conversion_path(
        self,
        input_path: Path,
        target_format: str,
        settings: Optional[Dict[str, Any]] = None,
    ) -> Path:
        """Resuelve ruta de salida para conversiones directas (<base>\\<formato>\\ o <base>\\)."""
        cfg = settings or {}
        fmt = self.validate_format(target_format)
        base_dir = self.get_base_output_dir(cfg)
        organize = cfg.get("organize_by_format", True)
        target_dir = (base_dir / fmt) if organize else base_dir
        return self.resolve_unique_path(target_dir, input_path.stem, f".{fmt}")

    def resolve_pdf_tool_path(
        self,
        input_path: Path,
        tool_name: str,
        suffix: str,
        ext: str = ".pdf",
        settings: Optional[Dict[str, Any]] = None,
    ) -> Path:
        """Resuelve ruta de salida para herramientas PDF (<base>\\pdf-tools\\)."""
        base_dir = self.get_base_output_dir(settings)
        target_dir = base_dir / "pdf-tools"
        stem = f"{input_path.stem}_{_sanitize_segment(suffix, tool_name)}"
        return self.resolve_unique_path(target_dir, stem, ext)

    def resolve_batch_subdir(
        self,
        stem: str,
        category: str = "pdf-tools",
        settings: Optional[Dict[str, Any]] = None,
    ) -> Path:
        """Crea y retorna una subcarpeta única para salidas multi-archivo (ej. split, extract_images)."""
        base_dir = self.get_base_output_dir(settings)
        parent_dir = base_dir / _sanitize_segment(category, "pdf-tools")
        parent_dir.mkdir(parents=True, exist_ok=True)
        clean_stem = self._fit_stem_to_max_path(parent_dir, stem, "", _MAX_FINAL_PATH_LEN - 30)

        with self._path_lock:
            candidate = parent_dir / clean_stem
            if not candidate.exists():
                candidate.mkdir(parents=True, exist_ok=True)
                return candidate
            idx = 1
            while True:
                candidate = parent_dir / f"{clean_stem} ({idx})"
                if not candidate.exists():
                    candidate.mkdir(parents=True, exist_ok=True)
                    return candidate
                idx += 1

    def create_staging_path(self, job_id: str, stem: str, ext_with_dot: str) -> Path:
        """Crea una ruta corta en %LOCALAPPDATA%\\DocForge\\staging\\<job_id>\\ fuera de OneDrive."""
        stage_dir = _get_staging_root() / _sanitize_segment(job_id, "job")
        stage_dir.mkdir(parents=True, exist_ok=True)
        ext = ext_with_dot if ext_with_dot.startswith(".") else f".{ext_with_dot}"
        short_stem = self._fit_stem_to_max_path(
            stage_dir, f"{stem}_{uuid.uuid4().hex[:6]}", ext, _MAX_STAGING_PATH_LEN
        )
        return stage_dir / f"{short_stem}{ext}"

    def commit_staged_file(
        self, staged_path: Path, final_target_dir: Path, stem: str, ext_with_dot: str
    ) -> Path:
        """Mueve un archivo terminado desde staging al destino final bajo lock para evitar colisiones concurrentes."""
        if not staged_path.is_file():
            raise FileNotFoundError(f"Archivo de staging no encontrado: {staged_path}")

        final_target_dir.mkdir(parents=True, exist_ok=True)
        ext = ext_with_dot if ext_with_dot.startswith(".") else f".{ext_with_dot}"
        fitted_stem = self._fit_stem_to_max_path(final_target_dir, stem, ext, _MAX_FINAL_PATH_LEN)

        last_err: Optional[Exception] = None
        for attempt in range(3):
            try:
                with self._path_lock:
                    dest_path = self._next_available_path_locked(final_target_dir, fitted_stem, ext)
                    try:
                        os.replace(str(staged_path), str(dest_path))
                    except PermissionError:
                        raise
                    except OSError:
                        shutil.move(str(staged_path), str(dest_path))
                    return dest_path
            except PermissionError as exc:
                last_err = exc
                time.sleep(0.1 * (attempt + 1))

        raise PermissionError(
            f"No se pudo mover '{staged_path.name}' a '{final_target_dir}' por bloqueo de archivo: {last_err}"
        )

    @staticmethod
    def cleanup_staging_job(job_id: str) -> None:
        """Limpia la carpeta temporal de staging de un trabajo terminado."""
        stage_dir = _get_staging_root() / _sanitize_segment(job_id, "job")
        if stage_dir.exists():
            shutil.rmtree(stage_dir, ignore_errors=True)
