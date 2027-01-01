import gc
import logging
import threading
from pathlib import Path
from typing import Any, Dict, Optional, Set

from .base import BaseConverter

_logger = logging.getLogger("DocForge")
_MAX_RENDER_DIM = 4096


class DocumentConverter(BaseConverter):
    """
    Handles document conversions:
    - PDF -> DOCX (True structural reconstruction using pdf2docx, not flat images)
    - DOCX -> PDF (High fidelity conversion using direct Word COM automation + LibreOffice fallback)
    - PDF -> PNG / JPG (Renders pages to images via PyMuPDF)
    """

    INPUTS: Set[str] = {".pdf", ".docx"}
    OUTPUTS: Set[str] = {".pdf", ".docx", ".png", ".jpg", ".txt"}

    @property
    def supported_inputs(self) -> Set[str]:
        return self.INPUTS

    @property
    def supported_outputs(self) -> Set[str]:
        return self.OUTPUTS

    def _docx_via_com(
        self,
        input_path: Path,
        output_path: Path,
        com_session: Optional[Dict[str, Any]] = None,
    ) -> Path:
        import pythoncom
        import win32com.client

        from .com_watchdog import (
            OFFICE_COM_LOCK,
            resolve_com_pid,
            snapshot_pids,
            terminate_orphaned_pid,
        )

        with OFFICE_COM_LOCK:
            com_initialized = False
            try:
                pythoncom.CoInitialize()
                com_initialized = True
            except Exception:
                pass

            reused_entry = com_session.get("word") if com_session is not None else None
            word = reused_entry["app"] if reused_entry else None
            doc = None
            com_pid: Optional[int] = reused_entry["pid"] if reused_entry else None
            com_failed = False
            before_pids = set() if reused_entry else snapshot_pids("WINWORD.EXE")
            try:
                wdFormatPDF = 17
                msoAutomationSecurityForceDisable = 3

                if word is None:
                    word = win32com.client.DispatchEx("Word.Application")
                    com_pid = resolve_com_pid(word, "WINWORD.EXE", before_pids)
                    word.Visible = False
                    word.DisplayAlerts = 0
                    try:
                        word.AutomationSecurity = msoAutomationSecurityForceDisable
                    except Exception:
                        pass
                    if com_session is not None:
                        com_session["word"] = {"app": word, "pid": com_pid}

                doc = word.Documents.Open(
                    str(input_path.resolve()),
                    ConfirmConversions=False,
                    ReadOnly=True,
                )
                doc.SaveAs2(str(output_path.resolve()), FileFormat=wdFormatPDF)
                return output_path
            except Exception:
                com_failed = True
                raise
            finally:
                if doc is not None:
                    try:
                        doc.Close(SaveChanges=False)
                    except Exception:
                        pass
                    doc = None
                gc.collect()
                if word is not None and (com_session is None or com_failed):
                    try:
                        word.Quit()
                    except Exception:
                        com_failed = True

                fh_enabled = False
                try:
                    import faulthandler

                    fh_enabled = faulthandler.is_enabled()
                    if fh_enabled:
                        faulthandler.disable()
                except Exception:
                    pass

                try:
                    if com_session is None or com_failed:
                        word = None
                        if com_session is not None:
                            com_session.pop("word", None)
                    gc.collect()
                    if com_initialized:
                        try:
                            pythoncom.CoUninitialize()
                        except Exception:
                            pass
                finally:
                    if fh_enabled:
                        try:
                            faulthandler.enable()
                        except Exception:
                            pass

                if com_failed and com_pid:
                    terminate_orphaned_pid(com_pid)

    @staticmethod
    def _pdf_to_docx_in_process(input_path: Path, output_path: Path) -> Path:
        """Ejecuta la reconstrucción estructural PDF -> DOCX dentro del proceso actual."""
        from pdf2docx import Converter

        cv = Converter(str(input_path))
        try:
            cv.convert(str(output_path), start=0, end=None)
        finally:
            cv.close()
        return output_path

    def _do_convert(
        self,
        input_path: Path,
        output_path: Path,
        target_ext: str,
        dpi: int = 150,
        com_session: Optional[Dict[str, Any]] = None,
        use_isolated_worker: bool = True,
        cancel_event: Optional[threading.Event] = None,
        **kwargs,
    ) -> Path:
        in_ext = input_path.suffix.lower()
        out_ext = target_ext.lower()

        # 1. PDF -> DOCX (Semantic/Structural conversion, aislado por defecto en subproceso)
        if in_ext == ".pdf" and out_ext == ".docx":
            if use_isolated_worker:
                from .workers.pdf_heavy_worker import run_pdf_to_docx_isolated

                return run_pdf_to_docx_isolated(
                    input_path=input_path,
                    output_path=output_path,
                    cancel_event=cancel_event,
                )
            return self._pdf_to_docx_in_process(input_path, output_path)

        # 2. DOCX -> PDF
        if in_ext == ".docx" and out_ext == ".pdf":
            try:
                return self._docx_via_com(input_path, output_path, com_session=com_session)
            except Exception as docx_err:
                import shutil
                import subprocess

                candidates = [
                    shutil.which("soffice"),
                    r"C:\Program Files\LibreOffice\program\soffice.exe",
                    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
                ]
                soffice = next((c for c in candidates if c and Path(c).exists()), None)
                if soffice:
                    cmd = [
                        soffice,
                        "--headless",
                        "--convert-to",
                        "pdf",
                        "--outdir",
                        str(output_path.parent),
                        str(input_path),
                    ]
                    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
                    if res.returncode == 0:
                        expected = output_path.parent / f"{input_path.stem}.pdf"
                        if expected.exists() and expected != output_path:
                            shutil.move(str(expected), str(output_path))
                        return output_path
                raise RuntimeError(
                    f"No se pudo convertir DOCX a PDF ({docx_err}). "
                    "Se requiere Microsoft Word o LibreOffice instalado."
                )

        # 3. PDF -> PNG or JPG (Render pages con tope seguro de DPI/píxeles y liberación de pixmaps)
        if in_ext == ".pdf" and out_ext in {".png", ".jpg"}:
            import pymupdf

            clamped_dpi = max(72, min(300, int(dpi)))
            doc = pymupdf.open(str(input_path))
            try:
                total_pages = len(doc)
                if total_pages == 0:
                    raise ValueError("El archivo PDF no contiene páginas para renderizar.")

                def _render_page_safe(page_obj: Any, target_file: Path) -> None:
                    zoom = float(clamped_dpi) / 72.0
                    rect = page_obj.rect
                    max_side_pts = max(float(rect.width), float(rect.height), 1.0)
                    if max_side_pts * zoom > _MAX_RENDER_DIM:
                        zoom = _MAX_RENDER_DIM / max_side_pts
                    pix = page_obj.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
                    try:
                        pix.save(str(target_file))
                    finally:
                        pix = None

                if total_pages == 1:
                    if cancel_event is not None and cancel_event.is_set():
                        raise InterruptedError("Conversión cancelada por el usuario.")
                    _render_page_safe(doc[0], output_path)
                    return output_path

                # Multi-page export: si output_path está en staging de DocForge, devolver carpeta
                in_staging = "staging" in {p.lower() for p in output_path.parts}
                if in_staging:
                    pages_dir = output_path.parent / f"{output_path.stem}_pages"
                    pages_dir.mkdir(parents=True, exist_ok=True)
                    for page_num in range(total_pages):
                        if cancel_event is not None and cancel_event.is_set():
                            raise InterruptedError("Conversión cancelada por el usuario.")
                        page_file = pages_dir / f"{input_path.stem}_page_{page_num + 1}{out_ext}"
                        _render_page_safe(doc[page_num], page_file)
                    return pages_dir

                base_dir = output_path.parent
                stem = output_path.stem
                first_page_path = None
                for page_num in range(total_pages):
                    if cancel_event is not None and cancel_event.is_set():
                        raise InterruptedError("Conversión cancelada por el usuario.")
                    page_file = base_dir / f"{stem}_page_{page_num + 1}{out_ext}"
                    _render_page_safe(doc[page_num], page_file)
                    if first_page_path is None:
                        first_page_path = page_file
                return first_page_path or output_path
            except Exception as err:
                _logger.error("Error renderizando PDF a %s: %s", out_ext, err)
                raise
            finally:
                doc.close()

        # 4. PDF or DOCX -> TXT (Pure text extraction)
        if out_ext == ".txt":
            if in_ext == ".pdf":
                import pymupdf

                with pymupdf.open(str(input_path)) as doc:
                    text = "\n\n".join(
                        pg.get_text("text").strip() for pg in doc if pg.get_text("text").strip()
                    )
                output_path.write_text(text, encoding="utf-8")
                return output_path
            if in_ext == ".docx":
                from docx import Document

                d = Document(str(input_path))
                text = "\n\n".join(p.text.strip() for p in d.paragraphs if p.text.strip())
                output_path.write_text(text, encoding="utf-8")
                return output_path

        raise NotImplementedError(f"No hay implementación para {in_ext} -> {out_ext}")
