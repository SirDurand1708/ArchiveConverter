import io
import logging
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from PIL import Image

_logger = logging.getLogger("DocForge")

pymupdf: Any
try:
    import pymupdf
except ImportError:
    pymupdf = None


def _check_cancelled(cancel_event: Optional[threading.Event], operation: str) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError(f"{operation} cancelada por el usuario.")


def _require_pymupdf():
    if pymupdf is None:
        raise ImportError("El módulo 'pymupdf' no está disponible. Ejecuta: pip install pymupdf")


def create_isolated_temp_file(
    prefix: str = "pdf_tmp", ext: str = ".pdf", directory: Optional[Path] = None
) -> Path:
    """
    Genera una ruta temporal única basada en UUID corto y marca de tiempo de alta precisión
    para garantizar aislamiento total en ejecuciones concurrentes.
    """
    base_dir = Path(directory) if directory else Path(tempfile.gettempdir()) / "DocForge" / "temp"
    base_dir.mkdir(parents=True, exist_ok=True)
    uid = uuid.uuid4().hex[:8]
    ts = time.time_ns()
    return base_dir / f"{prefix}_{ts}_{uid}{ext}"


def _safe_save_pdf(doc, target_path: Path, **kwargs) -> Path:
    """
    Guarda un documento PDF utilizando un archivo temporal aislado con UUID corto
    y reemplazo atómico para evitar colisiones de escritura y corrupción de archivos en hilos concurrentes.
    """
    target_path = Path(target_path).resolve()
    target_path.parent.mkdir(parents=True, exist_ok=True)
    uid = uuid.uuid4().hex[:8]
    temp_target = target_path.parent / f".tmp_{target_path.stem}_{uid}.tmp"
    try:
        doc.save(str(temp_target), **kwargs)
        # Si el documento de origen coincide con target_path, cerramos el doc antes del reemplazo en Windows
        is_same_file = False
        if hasattr(doc, "name") and doc.name:
            try:
                is_same_file = Path(doc.name).resolve() == target_path
            except Exception:
                is_same_file = False
        if is_same_file:
            doc.close()
        temp_target.replace(target_path)
    finally:
        if temp_target.exists():
            try:
                temp_target.unlink(missing_ok=True)
            except Exception:
                pass
    return target_path


class PDFToolkit:
    """
    Herramientas avanzadas de manipulación de archivos PDF.
    - Unir (Merge) múltiples PDFs
    - Dividir (Split) PDF en páginas individuales o por rangos
    - Comprimir (Compress) reduciendo peso y limpiando objetos basura
    - Extraer imágenes incrustadas dentro del PDF
    - Rotar páginas (90, 180, 270 grados)
    - Proteger con contraseña (Cifrado AES-256) o desbloquear
    """

    @staticmethod
    def merge(
        pdf_paths: Sequence[str | Path],
        output_path: str | Path,
        cancel_event: Optional[threading.Event] = None,
    ) -> Path:
        """Une múltiples archivos PDF en uno solo en el orden especificado."""
        _require_pymupdf()
        out_p = Path(output_path).resolve()
        out_p.parent.mkdir(parents=True, exist_ok=True)

        merged = pymupdf.open()
        try:
            for p in pdf_paths:
                _check_cancelled(cancel_event, "Unión de PDF")
                file_p = Path(p).resolve()
                if not file_p.exists():
                    raise FileNotFoundError(f"Archivo no encontrado: {file_p}")
                with pymupdf.open(str(file_p)) as doc:
                    if doc.is_encrypted:
                        raise PermissionError(
                            f"El archivo '{file_p.name}' está protegido con contraseña. Desbloquéalo primero."
                        )
                    merged.insert_pdf(doc)

            _check_cancelled(cancel_event, "Unión de PDF")
            _safe_save_pdf(merged, out_p)
            return out_p
        finally:
            merged.close()

    @staticmethod
    def split_all_pages(
        input_path: str | Path,
        output_dir: Optional[str | Path] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> List[Path]:
        """Divide un PDF guardando cada página como un archivo PDF individual."""
        _require_pymupdf()
        in_p = Path(input_path).resolve()
        out_d = Path(output_dir).resolve() if output_dir else in_p.parent
        out_d.mkdir(parents=True, exist_ok=True)

        generated_files: List[Path] = []
        with pymupdf.open(str(in_p)) as doc:
            if doc.is_encrypted:
                raise PermissionError(
                    f"El archivo '{in_p.name}' está protegido con contraseña. Desbloquéalo primero."
                )
            total_pages = len(doc)
            for page_num in range(total_pages):
                _check_cancelled(cancel_event, "División de PDF")
                new_doc = pymupdf.open()
                try:
                    new_doc.insert_pdf(doc, from_page=page_num, to_page=page_num)
                    page_path = out_d / f"{in_p.stem}_pagina_{page_num + 1}.pdf"
                    _safe_save_pdf(new_doc, page_path)
                    generated_files.append(page_path)
                finally:
                    new_doc.close()

        return generated_files

    @staticmethod
    def split_range(
        input_path: str | Path,
        from_page: int,
        to_page: int,
        output_path: Optional[str | Path] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> Path:
        """
        Extrae un rango específico de páginas (índices 1-based, ej: página 1 a 3).
        """
        _require_pymupdf()
        _check_cancelled(cancel_event, "División de PDF")
        in_p = Path(input_path).resolve()
        out_p = (
            Path(output_path).resolve()
            if output_path
            else in_p.with_stem(f"{in_p.stem}_pag_{from_page}-{to_page}")
        )
        out_p.parent.mkdir(parents=True, exist_ok=True)

        with pymupdf.open(str(in_p)) as doc:
            if doc.is_encrypted:
                raise PermissionError(
                    f"El archivo '{in_p.name}' está protegido con contraseña. Desbloquéalo primero."
                )
            total = len(doc)
            if from_page < 1 or to_page > total or from_page > to_page:
                raise ValueError(
                    f"Rango inválido: {from_page}-{to_page}. El documento tiene {total} páginas."
                )

            new_doc = pymupdf.open()
            try:
                # pymupdf es 0-indexed
                new_doc.insert_pdf(doc, from_page=from_page - 1, to_page=to_page - 1)
                _check_cancelled(cancel_event, "División de PDF")
                _safe_save_pdf(new_doc, out_p)
                return out_p
            finally:
                new_doc.close()

    @staticmethod
    def _downsample_pdf_images(
        doc: "pymupdf.Document",
        target_dpi: int,
        cancel_event: Optional[threading.Event] = None,
    ) -> None:
        """
        Re-muestrea imágenes embebidas que superen target_dpi preservando canales especiales
        (1-bit CCITT/JBIG2, Indexed, CMYK) y SMask, y reemplazando solo si reduce bytes.
        """
        # 1. Calcular el DPI efectivo máximo por xref en todas sus apariciones
        xref_max_dpi: Dict[int, float] = {}
        xref_page_ref: Dict[int, "pymupdf.Page"] = {}
        xref_smask: Dict[int, int] = {}

        for page_idx in range(len(doc)):
            page = doc[page_idx]
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("Compresión de PDF cancelada por el usuario.")
            for info in page.get_images(full=True):
                xref = info[0]
                smask = info[1]
                pix_w, pix_h = info[2], info[3]
                bpc = info[4]
                cs_name = str(info[5] or "")
                if bpc == 1 or "CMYK" in cs_name.upper() or "INDEXED" in cs_name.upper():
                    continue
                if pix_w <= 0 or pix_h <= 0:
                    continue

                rects = page.get_image_rects(xref)
                eff_dpi = float(target_dpi)
                if rects:
                    max_rect_dpi = 0.0
                    for r in rects:
                        w_in = max(r.width / 72.0, 0.01)
                        h_in = max(r.height / 72.0, 0.01)
                        max_rect_dpi = max(max_rect_dpi, pix_w / w_in, pix_h / h_in)
                    eff_dpi = max_rect_dpi

                if xref not in xref_max_dpi or eff_dpi > xref_max_dpi[xref]:
                    xref_max_dpi[xref] = eff_dpi
                    xref_page_ref[xref] = page
                    if smask and smask > 0:
                        xref_smask[xref] = smask

        jpeg_quality = 80 if target_dpi >= 150 else 72

        for xref, eff_dpi in xref_max_dpi.items():
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("Compresión de PDF cancelada por el usuario.")
            if eff_dpi <= target_dpi * 1.05:
                continue

            base = doc.extract_image(xref)
            if not base or not base.get("image"):
                continue
            orig_bytes = base["image"]
            scale = float(target_dpi) / float(eff_dpi)
            if scale >= 0.98:
                continue

            try:
                with Image.open(io.BytesIO(orig_bytes)) as pil_img:
                    new_w = max(1, int(round(pil_img.width * scale)))
                    new_h = max(1, int(round(pil_img.height * scale)))
                    if new_w >= pil_img.width and new_h >= pil_img.height:
                        continue
                    work_img: Image.Image = (
                        pil_img if pil_img.mode in ("RGB", "L") else pil_img.convert("RGB")
                    )
                    resized = work_img.resize((new_w, new_h), Image.Resampling.LANCZOS)
                    buf = io.BytesIO()
                    resized.save(buf, format="JPEG", quality=jpeg_quality, optimize=True)
                    new_bytes = buf.getvalue()
            except Exception:
                continue

            if len(new_bytes) >= len(orig_bytes):
                continue

            page_ref = xref_page_ref[xref]
            # Si tiene SMask, re-muestrear proporcionalmente para conservar transparencia
            smask_xref = xref_smask.get(xref)
            if smask_xref:
                try:
                    smask_base = doc.extract_image(smask_xref)
                    if smask_base and smask_base.get("image"):
                        with Image.open(io.BytesIO(smask_base["image"])) as sm_img:
                            sm_resized = sm_img.convert("L").resize((new_w, new_h), Image.Resampling.LANCZOS)
                            sm_buf = io.BytesIO()
                            sm_resized.save(sm_buf, format="PNG", optimize=True)
                            page_ref.replace_image(smask_xref, stream=sm_buf.getvalue())
                except Exception:
                    continue

            try:
                page_ref.replace_image(xref, stream=new_bytes)
            except Exception:
                continue

    @staticmethod
    def compress(
        input_path: str | Path,
        output_path: Optional[str | Path] = None,
        mode: str = "balanced",
        cancel_event: Optional[threading.Event] = None,
    ) -> Path:
        """
        Optimiza y reduce el tamaño de un PDF aplicando deflación de streams,
        eliminación de objetos no utilizados y downsampling opcional (150/96 DPI).
        """
        _require_pymupdf()
        in_p = Path(input_path).resolve()
        out_p = Path(output_path).resolve() if output_path else in_p.with_stem(f"{in_p.stem}_comprimido")
        out_p.parent.mkdir(parents=True, exist_ok=True)

        _check_cancelled(cancel_event, "Compresión de PDF")

        with pymupdf.open(str(in_p)) as doc:
            if doc.is_encrypted:
                raise PermissionError(
                    f"El archivo '{in_p.name}' está protegido con contraseña. Desbloquéalo primero."
                )

            if mode == "aggressive_150":
                PDFToolkit._downsample_pdf_images(doc, target_dpi=150, cancel_event=cancel_event)
            elif mode == "aggressive_96":
                PDFToolkit._downsample_pdf_images(doc, target_dpi=96, cancel_event=cancel_event)

            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("Compresión de PDF cancelada por el usuario.")

            _safe_save_pdf(
                doc,
                out_p,
                garbage=4,  # Nivel máximo de eliminación de objetos huérfanos/inutilizados
                deflate=True,  # Comprime flujos de datos sin pérdida
                clean=True,  # Sanitiza y optimiza contenido de página
            )
        return out_p

    @staticmethod
    def extract_images(
        input_path: str | Path,
        output_dir: Optional[str | Path] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> List[Path]:
        """
        Extrae todas las imágenes incrustadas dentro del PDF a una carpeta.
        """
        _require_pymupdf()
        in_p = Path(input_path).resolve()
        out_d = Path(output_dir).resolve() if output_dir else in_p.parent / f"{in_p.stem}_imagenes"
        out_d.mkdir(parents=True, exist_ok=True)

        extracted_paths: List[Path] = []
        with pymupdf.open(str(in_p)) as doc:
            if doc.is_encrypted:
                raise PermissionError(
                    f"El archivo '{in_p.name}' está protegido con contraseña. Desbloquéalo primero."
                )
            for page_idx, page in enumerate(doc):
                _check_cancelled(cancel_event, "Extracción de imágenes")
                image_list = page.get_images(full=True)
                for img_idx, img in enumerate(image_list):
                    _check_cancelled(cancel_event, "Extracción de imágenes")
                    xref = img[0]
                    base_image = doc.extract_image(xref)
                    image_bytes = base_image["image"]
                    raw_ext = base_image.get("ext", "png")
                    image_ext = "".join(c for c in raw_ext if c.isalnum()) or "png"

                    img_file = out_d / f"img_pag_{page_idx + 1}_{img_idx + 1}.{image_ext}"
                    uid = uuid.uuid4().hex[:8]
                    temp_img = out_d / f".tmp_img_{uid}_{page_idx + 1}_{img_idx + 1}.tmp"
                    try:
                        temp_img.write_bytes(image_bytes)
                        temp_img.replace(img_file)
                    finally:
                        if temp_img.exists():
                            try:
                                temp_img.unlink(missing_ok=True)
                            except Exception:
                                pass
                    extracted_paths.append(img_file)

        return extracted_paths

    @staticmethod
    def rotate_pages(
        input_path: str | Path,
        degrees: int = 90,
        output_path: Optional[str | Path] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> Path:
        """
        Rota todas las páginas del PDF por los grados indicados (90, 180, 270).
        """
        _require_pymupdf()
        if degrees % 90 != 0:
            raise ValueError("Los grados de rotación deben ser múltiplos de 90 (ej: 90, 180, 270).")

        in_p = Path(input_path).resolve()
        out_p = Path(output_path).resolve() if output_path else in_p.with_stem(f"{in_p.stem}_rotado")
        out_p.parent.mkdir(parents=True, exist_ok=True)

        with pymupdf.open(str(in_p)) as doc:
            if doc.is_encrypted:
                raise PermissionError(
                    f"El archivo '{in_p.name}' está protegido con contraseña. Desbloquéalo primero."
                )
            for page in doc:
                _check_cancelled(cancel_event, "Rotación de PDF")
                page.set_rotation((page.rotation + degrees) % 360)
            _safe_save_pdf(doc, out_p)
        return out_p

    @staticmethod
    def protect(
        input_path: str | Path,
        user_password: str,
        owner_password: Optional[str] = None,
        output_path: Optional[str | Path] = None,
    ) -> Path:
        """
        Protege un PDF con contraseña mediante cifrado AES-256.
        """
        _require_pymupdf()
        in_p = Path(input_path).resolve()
        out_p = Path(output_path).resolve() if output_path else in_p.with_stem(f"{in_p.stem}_protegido")
        out_p.parent.mkdir(parents=True, exist_ok=True)

        with pymupdf.open(str(in_p)) as doc:
            _safe_save_pdf(
                doc,
                out_p,
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                user_pw=user_password,
                owner_pw=owner_password or user_password,
            )
        return out_p

    @staticmethod
    def unlock(input_path: str | Path, password: str, output_path: Optional[str | Path] = None) -> Path:
        """
        Elimina la contraseña de un PDF protegido si se proporciona la clave correcta.
        """
        _require_pymupdf()
        in_p = Path(input_path).resolve()
        out_p = Path(output_path).resolve() if output_path else in_p.with_stem(f"{in_p.stem}_desbloqueado")
        out_p.parent.mkdir(parents=True, exist_ok=True)

        with pymupdf.open(str(in_p)) as doc:
            if doc.is_encrypted:
                auth_ok = doc.authenticate(password)
                if not auth_ok:
                    raise PermissionError("Contraseña incorrecta para el archivo PDF.")
            # Guardar sin encriptación
            _safe_save_pdf(doc, out_p)
        return out_p

    @staticmethod
    def add_watermark(
        input_path: str | Path,
        watermark_text: str,
        output_path: Optional[str | Path] = None,
        font_size: int = 38,
        rotate: int = 45,
        opacity: float = 0.25,
        cancel_event: Optional[threading.Event] = None,
    ) -> Path:
        """
        Añade una marca de agua de texto en diagonal en todas las páginas del PDF.
        """
        _require_pymupdf()
        in_p = Path(input_path).resolve()
        out_p = Path(output_path).resolve() if output_path else in_p.with_stem(f"{in_p.stem}_marca_agua")
        out_p.parent.mkdir(parents=True, exist_ok=True)

        with pymupdf.open(str(in_p)) as doc:
            if doc.is_encrypted:
                raise PermissionError(
                    f"El archivo '{in_p.name}' está protegido con contraseña. Desbloquéalo primero."
                )
            for page in doc:
                _check_cancelled(cancel_event, "Marca de agua")
                rect = page.rect
                p = pymupdf.Point(rect.width * 0.15, rect.height * 0.65)
                page.insert_text(
                    p,
                    watermark_text,
                    fontsize=font_size,
                    color=(0.55, 0.55, 0.55),
                    fill_opacity=opacity,
                    morph=(p, pymupdf.Matrix(rotate)),
                )
            _safe_save_pdf(doc, out_p)
        return out_p

    @staticmethod
    def add_signature(
        input_path: str | Path,
        signature_path: str | Path,
        page_num: int = -1,
        position: str = "bottom-right",
        width: int = 150,
        height: int = 65,
        output_path: Optional[str | Path] = None,
    ) -> Path:
        """
        Estampa una imagen de firma o sello sobre una página específica del PDF.
        - page_num: número de página (1-based, o -1 para la última página).
        - position: 'bottom-right', 'bottom-left', 'center'.
        """
        _require_pymupdf()
        in_p = Path(input_path).resolve()
        sig_p = Path(signature_path).resolve()
        if not sig_p.exists():
            raise FileNotFoundError(f"Archivo de firma no encontrado: {sig_p}")

        out_p = Path(output_path).resolve() if output_path else in_p.with_stem(f"{in_p.stem}_firmado")
        out_p.parent.mkdir(parents=True, exist_ok=True)

        with pymupdf.open(str(in_p)) as doc:
            if doc.is_encrypted:
                raise PermissionError(
                    f"El archivo '{in_p.name}' está protegido con contraseña. Desbloquéalo primero."
                )
            total = len(doc)
            target_idx = (total - 1) if page_num == -1 else (page_num - 1)
            if target_idx < 0 or target_idx >= total:
                raise ValueError(f"Página inválida: {page_num}. El documento tiene {total} páginas.")

            page = doc[target_idx]
            rect = page.rect

            margin = 35
            if position == "bottom-right":
                x0 = rect.width - width - margin
                y0 = rect.height - height - margin
            elif position == "bottom-left":
                x0 = margin
                y0 = rect.height - height - margin
            else:  # center
                x0 = (rect.width - width) / 2
                y0 = (rect.height - height) / 2

            sig_rect = pymupdf.Rect(x0, y0, x0 + width, y0 + height)
            page.insert_image(sig_rect, filename=str(sig_p), overlay=True)
            _safe_save_pdf(doc, out_p)

        return out_p
