"""Generación diferida de miniaturas con caché LRU acotada y control de concurrencia."""

import base64
import io
import threading
from functools import lru_cache
from pathlib import Path
from typing import Optional

_THUMBNAIL_SEMAPHORE = threading.Semaphore(2)
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".gif", ".heic", ".heif"}


@lru_cache(maxsize=64)
def _render_thumbnail_cached(file_path_str: str, mtime_ns: int, max_size: int) -> Optional[str]:
    """Genera una miniatura Data URL Base64 (máx. max_size px) de forma segura."""
    _ = mtime_ns  # Parte de la clave LRU para invalidar si el archivo cambia en disco
    path = Path(file_path_str)
    if not path.is_file():
        return None

    ext = path.suffix.lower()
    with _THUMBNAIL_SEMAPHORE:
        if ext in _IMAGE_EXTS:
            try:
                from PIL import Image

                if ext in {".heic", ".heif"}:
                    try:
                        import pillow_heif

                        pillow_heif.register_heif_opener()
                    except ImportError:
                        return None

                with Image.open(path) as img:
                    work_img: Image.Image = img
                    work_img.thumbnail((max_size, max_size))
                    if work_img.mode in ("RGBA", "P", "LA"):
                        work_img = work_img.convert("RGB")
                    buf = io.BytesIO()
                    work_img.save(buf, format="JPEG", quality=75)
                    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
                    return f"data:image/jpeg;base64,{b64}"
            except Exception:
                return None

        if ext == ".pdf":
            try:
                import pymupdf

                with pymupdf.open(str(path)) as doc:
                    if len(doc) == 0:
                        return None
                    page = doc[0]
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(0.35, 0.35), alpha=False)
                    png_bytes = pix.tobytes("png")
                    b64 = base64.b64encode(png_bytes).decode("ascii")
                    return f"data:image/png;base64,{b64}"
            except Exception:
                return None

    return None


class ThumbnailService:
    """Servicio de miniaturas bajo demanda con caché LRU de 64 entradas."""

    def __init__(self, max_size: int = 128) -> None:
        self.max_size = max_size

    def get_thumbnail(self, file_path: str) -> Optional[str]:
        """Retorna Data URL Base64 para imágenes o primera página de PDF, o None si no aplica."""
        try:
            p = Path(file_path)
            if not p.is_file():
                return None
            stat = p.stat()
            return _render_thumbnail_cached(str(p.resolve()), stat.st_mtime_ns, self.max_size)
        except Exception:
            return None

    @staticmethod
    def clear_cache() -> None:
        _render_thumbnail_cached.cache_clear()
