import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, Optional

DEFAULT_SETTINGS: Dict[str, Any] = {
    "theme": "dark",
    "default_output_dir": None,
    "organize_by_format": True,
    "pdf_compression_mode": "balanced",
    "recursive_folder_scan": True,
    "open_folder_after": False,
    "max_threads": 4,
    "hw_acceleration": True,
    "default_quality": 80,
    "strip_exif_default": True,
    "language": "es",
}

_ALLOWED_THEMES = {"dark", "light", "system"}
_ALLOWED_PDF_MODES = {"balanced", "aggressive_150", "aggressive_96"}


class SettingsManager:
    """Gestiona preferencias de usuario persistentes en %APPDATA%\\DocForge\\settings.json."""

    _lock = threading.Lock()

    @staticmethod
    def get_legacy_settings_path() -> Path:
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else (Path.home() / ".config")
        return base / "ArchiveConverter" / "settings.json"

    @staticmethod
    def get_settings_path() -> Path:
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else (Path.home() / ".config")
        return base / "DocForge" / "settings.json"

    @classmethod
    def _sanitize(cls, raw: Dict[str, Any]) -> Dict[str, Any]:
        merged = dict(DEFAULT_SETTINGS)
        if not isinstance(raw, dict):
            return merged

        theme = raw.get("theme")
        if theme in _ALLOWED_THEMES:
            merged["theme"] = theme

        out_dir = raw.get("default_output_dir")
        if out_dir is None or (isinstance(out_dir, str) and out_dir.strip()):
            merged["default_output_dir"] = out_dir.strip() if isinstance(out_dir, str) else None

        if isinstance(raw.get("organize_by_format"), bool):
            merged["organize_by_format"] = raw["organize_by_format"]

        pdf_mode = raw.get("pdf_compression_mode")
        if pdf_mode in _ALLOWED_PDF_MODES:
            merged["pdf_compression_mode"] = pdf_mode

        if isinstance(raw.get("recursive_folder_scan"), bool):
            merged["recursive_folder_scan"] = raw["recursive_folder_scan"]

        if isinstance(raw.get("open_folder_after"), bool):
            merged["open_folder_after"] = raw["open_folder_after"]

        max_threads = raw.get("max_threads")
        if not isinstance(max_threads, bool) and isinstance(max_threads, int) and 1 <= max_threads <= 16:
            merged["max_threads"] = max_threads

        if isinstance(raw.get("hw_acceleration"), bool):
            merged["hw_acceleration"] = raw["hw_acceleration"]

        dq = raw.get("default_quality")
        if not isinstance(dq, bool) and isinstance(dq, int) and 10 <= dq <= 100:
            merged["default_quality"] = dq

        if isinstance(raw.get("strip_exif_default"), bool):
            merged["strip_exif_default"] = raw["strip_exif_default"]

        if raw.get("language") in {"es", "en"}:
            merged["language"] = raw["language"]

        return merged

    @classmethod
    def _write_atomic(cls, target: Path, sanitized: Dict[str, Any]) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path: Optional[Path] = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(target.parent),
                prefix=".tmp_settings_",
                suffix=".json",
                delete=False,
            ) as tmp_f:
                tmp_path = Path(tmp_f.name)
                json.dump(sanitized, tmp_f, indent=2, ensure_ascii=False)
                tmp_f.flush()
                os.fsync(tmp_f.fileno())
            os.replace(str(tmp_path), str(target))
        finally:
            if tmp_path is not None and tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    @classmethod
    def load(cls, path: Optional[Path] = None, legacy_path: Optional[Path] = None) -> Dict[str, Any]:
        target = Path(path) if path else cls.get_settings_path()
        legacy = Path(legacy_path) if legacy_path else cls.get_legacy_settings_path()
        with cls._lock:
            if not target.is_file():
                # Migración no destructiva desde ArchiveConverter si existe
                if (path is None or legacy_path is not None) and legacy.is_file():
                    try:
                        data = json.loads(legacy.read_text(encoding="utf-8"))
                        sanitized = cls._sanitize(data)
                        cls._write_atomic(target, sanitized)
                        return sanitized
                    except Exception:
                        return dict(DEFAULT_SETTINGS)
                return dict(DEFAULT_SETTINGS)
            try:
                data = json.loads(target.read_text(encoding="utf-8"))
                return cls._sanitize(data)
            except Exception:
                return dict(DEFAULT_SETTINGS)

    @classmethod
    def save(cls, partial_updates: Dict[str, Any], path: Optional[Path] = None) -> Dict[str, Any]:
        target = Path(path) if path else cls.get_settings_path()
        with cls._lock:
            current = dict(DEFAULT_SETTINGS)
            if target.is_file():
                try:
                    current = cls._sanitize(json.loads(target.read_text(encoding="utf-8")))
                except Exception:
                    current = dict(DEFAULT_SETTINGS)

            if isinstance(partial_updates, dict):
                current.update(partial_updates)
            sanitized = cls._sanitize(current)
            cls._write_atomic(target, sanitized)
            return sanitized
