import gc
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional, Set

from .base import BaseConverter
from .com_watchdog import (
    OFFICE_COM_LOCK,
)
from .com_watchdog import (
    resolve_com_pid as _resolve_com_pid,
)
from .com_watchdog import (
    snapshot_pids as _snapshot_pids,
)
from .com_watchdog import (
    terminate_orphaned_pid as _terminate_orphaned_pid,
)


class OfficeConverter(BaseConverter):
    """
    Convierte archivos de Microsoft Office (Excel y PowerPoint) a PDF:
    - Excel (.xlsx, .xls) -> PDF con auto-ajuste inteligente de columnas y orientación.
    - PowerPoint (.pptx, .ppt) -> PDF con diapositivas en alta fidelidad vectorial.

    Implementa una arquitectura híbrida de 3 niveles:
    1. Microsoft Office COM Automation (para fidelidad nativa).
    2. Fallback a LibreOffice headless si está disponible.
    3. Fallback puro en Python (OpenPyXL + ReportLab) para Excel que garantiza
       que la conversión SIEMPRE funcione, incluso sin impresoras o sin Office instalado.
    """

    INPUTS: Set[str] = {".xlsx", ".xls", ".pptx", ".ppt"}
    OUTPUTS: Set[str] = {".pdf"}

    @property
    def supported_inputs(self) -> Set[str]:
        return self.INPUTS

    @property
    def supported_outputs(self) -> Set[str]:
        return self.OUTPUTS

    def _do_convert(
        self,
        input_path: Path,
        output_path: Path,
        target_ext: str,
        auto_fit: bool = True,
        orientation: str = "auto",
        com_session: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> Path:
        in_ext = input_path.suffix.lower()

        if in_ext in {".xlsx", ".xls"}:
            return self._convert_excel_to_pdf(
                input_path, output_path, auto_fit, orientation, com_session=com_session
            )
        elif in_ext in {".pptx", ".ppt"}:
            return self._convert_powerpoint_to_pdf(input_path, output_path, com_session=com_session)

        raise NotImplementedError(f"Conversión no soportada para {in_ext} -> {target_ext}")

    # ================= Excel a PDF =================

    def _convert_excel_to_pdf(
        self,
        input_path: Path,
        output_path: Path,
        auto_fit: bool = True,
        orientation: str = "auto",
        com_session: Optional[Dict[str, Any]] = None,
    ) -> Path:
        # Intento 1: Office COM (si tiene Excel y controladores de impresora configurados)
        try:
            return self._excel_via_com(
                input_path, output_path, auto_fit, orientation, com_session=com_session
            )
        except Exception:
            # Intento 2: LibreOffice (si está instalado)
            libreoffice = self._find_libreoffice()
            if libreoffice:
                try:
                    return self._convert_via_libreoffice(libreoffice, input_path, output_path)
                except Exception:
                    pass

            # Intento 3: Motor puro en Python (OpenPyXL + ReportLab) con auto-ajuste garantizado
            return self._excel_via_reportlab(input_path, output_path, auto_fit, orientation)

    def _excel_via_com(
        self,
        input_path: Path,
        output_path: Path,
        auto_fit: bool,
        orientation: str,
        com_session: Optional[Dict[str, Any]] = None,
    ) -> Path:
        import pythoncom
        import win32com.client

        with OFFICE_COM_LOCK:
            com_initialized = False
            try:
                pythoncom.CoInitialize()
                com_initialized = True
            except Exception:
                pass

            reused_entry = com_session.get("excel") if com_session is not None else None
            excel = reused_entry["app"] if reused_entry else None
            wb = None
            com_pid: Optional[int] = reused_entry["pid"] if reused_entry else None
            com_failed = False
            before_pids = set() if reused_entry else _snapshot_pids("EXCEL.EXE")
            try:
                xlTypePDF = 0
                xlPortrait = 1
                xlLandscape = 2

                if excel is None:
                    excel = win32com.client.DispatchEx("Excel.Application")
                    com_pid = _resolve_com_pid(excel, "EXCEL.EXE", before_pids)
                    excel.Visible = False
                    excel.DisplayAlerts = False
                    excel.ScreenUpdating = False
                    if com_session is not None:
                        com_session["excel"] = {"app": excel, "pid": com_pid}

                wb = excel.Workbooks.Open(str(input_path.resolve()), ReadOnly=True)

                for ws in wb.Worksheets:
                    used_cols = 0
                    try:
                        used_cols = ws.UsedRange.Columns.Count
                    except Exception:
                        pass

                    # Orientación inteligente
                    if orientation == "auto":
                        if used_cols > 6:
                            ws.PageSetup.Orientation = xlLandscape
                        else:
                            ws.PageSetup.Orientation = xlPortrait
                    elif orientation == "landscape":
                        ws.PageSetup.Orientation = xlLandscape
                    elif orientation == "portrait":
                        ws.PageSetup.Orientation = xlPortrait

                    # Auto-ajuste de columnas al ancho de la hoja
                    if auto_fit:
                        ws.PageSetup.Zoom = False
                        ws.PageSetup.FitToPagesWide = 1
                        ws.PageSetup.FitToPagesTall = False

                wb.ExportAsFixedFormat(xlTypePDF, str(output_path.resolve()))
                return output_path
            except Exception:
                com_failed = True
                raise
            finally:
                if "ws" in locals():
                    del ws
                if wb is not None:
                    try:
                        wb.Close(SaveChanges=False)
                    except Exception:
                        pass
                    wb = None
                gc.collect()
                if excel is not None and (com_session is None or com_failed):
                    try:
                        excel.Quit()
                    except Exception:
                        com_failed = True

                # Deshabilitar faulthandler durante la liberación del stub COM desconectado
                # para evitar falsas alarmas VEH de RPC_E_DISCONNECTED (0x80010108) en Python/Windows.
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
                        excel = None
                        if com_session is not None:
                            com_session.pop("excel", None)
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

                # Si falló la exportación o Quit() falló, liquidar proceso EXCEL.EXE huérfano
                if com_failed and com_pid:
                    _terminate_orphaned_pid(com_pid)

    def _excel_via_reportlab(
        self, input_path: Path, output_path: Path, auto_fit: bool = True, orientation: str = "auto"
    ) -> Path:
        """
        Motor alternativo 100% autónomo y offline para convertir Excel a PDF.
        Garantiza que todas las columnas encajen en el ancho de la hoja sin cortarse.
        """
        import html

        import openpyxl
        from reportlab.lib import colors, pagesizes
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

        wb = openpyxl.load_workbook(str(input_path), data_only=True)
        try:
            overall_max_cols = 0
            all_sheets_data = []

            for sheet in wb.worksheets:
                rows = []
                for row in sheet.iter_rows(values_only=True):
                    if any(cell is not None for cell in row):
                        rows.append([str(c) if c is not None else "" for c in row])
                if rows:
                    max_c = max(len(r) for r in rows)
                    overall_max_cols = max(overall_max_cols, max_c)
                    all_sheets_data.append((sheet.title, rows, max_c))
        finally:
            wb.close()

        if not all_sheets_data:
            raise ValueError("El archivo Excel no contiene datos para convertir.")

        elements = []
        styles = getSampleStyleSheet()

        # Estilo para celdas con ajuste de línea
        cell_style = ParagraphStyle(
            "CellText",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#0F172A"),
        )
        header_style = ParagraphStyle(
            "HeaderCellText",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=11,
            textColor=colors.white,
        )
        sheet_title_style = ParagraphStyle(
            "SheetTitle",
            parent=styles["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=13,
            leading=16,
            textColor=colors.HexColor("#1E293B"),
            spaceAfter=8,
        )

        # Determinar orientación de página
        if orientation == "landscape" or (orientation == "auto" and overall_max_cols > 6):
            page_size = pagesizes.landscape(pagesizes.A4)
        else:
            page_size = pagesizes.portrait(pagesizes.A4)

        margin = 28
        usable_width = page_size[0] - (margin * 2)

        for sheet_title, raw_rows, num_cols in all_sheets_data:
            if len(all_sheets_data) > 1:
                elements.append(Paragraph(f"Hoja: {html.escape(sheet_title)}", sheet_title_style))

            # Calcular anchos proporcionales de columnas basados en longitud de texto
            col_max_lengths = [3] * num_cols
            for row in raw_rows:
                for c_idx, val in enumerate(row):
                    if c_idx < num_cols:
                        col_max_lengths[c_idx] = max(col_max_lengths[c_idx], min(len(val), 40))

            total_weight = sum(col_max_lengths) or 1
            if auto_fit:
                col_widths = [(weight / total_weight) * usable_width for weight in col_max_lengths]
            else:
                col_widths = [usable_width / num_cols] * num_cols

            # Empaquetar celdas como Paragraphs para salto de línea automático
            table_data = []
            for r_idx, row in enumerate(raw_rows):
                formatted_row = []
                # Rellenar columnas faltantes si las hay
                row_vals = list(row) + [""] * (num_cols - len(row))
                for c_idx, val in enumerate(row_vals[:num_cols]):
                    st = header_style if r_idx == 0 else cell_style
                    formatted_row.append(Paragraph(html.escape(val), st))
                table_data.append(formatted_row)

            t = Table(table_data, colWidths=col_widths, repeatRows=1)
            t.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                        ("LEFTPADDING", (0, 0), (-1, -1), 4),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ]
                )
            )
            elements.append(t)
            elements.append(Spacer(1, 15))

        doc = SimpleDocTemplate(
            str(output_path),
            pagesize=page_size,
            leftMargin=margin,
            rightMargin=margin,
            topMargin=margin,
            bottomMargin=margin,
        )
        doc.build(elements)
        return output_path

    # ================= PowerPoint a PDF =================

    def _convert_powerpoint_to_pdf(
        self,
        input_path: Path,
        output_path: Path,
        com_session: Optional[Dict[str, Any]] = None,
    ) -> Path:
        """Convierte presentaciones PPT / PPTX a PDF con fidelidad vectorial nativa."""
        try:
            return self._powerpoint_via_com(input_path, output_path, com_session=com_session)
        except Exception as com_err:
            libreoffice = self._find_libreoffice()
            if libreoffice:
                return self._convert_via_libreoffice(libreoffice, input_path, output_path)
            raise RuntimeError(
                f"No se pudo convertir la presentación: {com_err}. "
                "Asegúrate de tener Microsoft PowerPoint o LibreOffice instalado."
            )

    def _powerpoint_via_com(
        self,
        input_path: Path,
        output_path: Path,
        com_session: Optional[Dict[str, Any]] = None,
    ) -> Path:
        import pythoncom
        import win32com.client

        with OFFICE_COM_LOCK:
            com_initialized = False
            try:
                pythoncom.CoInitialize()
                com_initialized = True
            except Exception:
                pass

            reused_entry = com_session.get("ppt") if com_session is not None else None
            ppt = reused_entry["app"] if reused_entry else None
            pres = None
            com_pid: Optional[int] = reused_entry["pid"] if reused_entry else None
            com_failed = False
            before_pids = set() if reused_entry else _snapshot_pids("POWERPNT.EXE")
            try:
                ppSaveAsPDF = 32

                if ppt is None:
                    ppt = win32com.client.DispatchEx("PowerPoint.Application")
                    com_pid = _resolve_com_pid(ppt, "POWERPNT.EXE", before_pids)
                    if com_session is not None:
                        com_session["ppt"] = {"app": ppt, "pid": com_pid}
                pres = ppt.Presentations.Open(str(input_path.resolve()), WithWindow=False, ReadOnly=True)
                pres.SaveAs(str(output_path.resolve()), ppSaveAsPDF)
                return output_path
            except Exception:
                com_failed = True
                raise
            finally:
                if pres is not None:
                    try:
                        pres.Close()
                    except Exception:
                        pass
                    pres = None
                gc.collect()
                if ppt is not None and (com_session is None or com_failed):
                    try:
                        ppt.Quit()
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
                        ppt = None
                        if com_session is not None:
                            com_session.pop("ppt", None)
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

                # Si falló la exportación o Quit() falló, liquidar proceso POWERPNT.EXE huérfano
                if com_failed and com_pid:
                    _terminate_orphaned_pid(com_pid)

    # ================= Fallback LibreOffice =================

    def _find_libreoffice(self) -> Optional[str]:
        soffice = shutil.which("soffice")
        if soffice:
            return soffice

        candidates = [
            r"C:\Program Files\LibreOffice\program\soffice.exe",
            r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "LibreOffice" / "program" / "soffice.exe",
        ]
        for c in candidates:
            p = Path(str(c))
            if p.exists():
                return str(p)
        return None

    def _convert_via_libreoffice(self, soffice_path: str, input_path: Path, output_path: Path) -> Path:
        out_dir = output_path.parent
        cmd = [soffice_path, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(input_path)]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        if res.returncode != 0:
            raise RuntimeError(f"Error de LibreOffice: {res.stderr.decode('utf-8', errors='ignore')}")

        expected = out_dir / f"{input_path.stem}.pdf"
        if expected.exists() and expected != output_path:
            shutil.move(str(expected), str(output_path))

        return output_path
