"""Worker aislado en subproceso spawn para conversiones pesadas PDF -> DOCX (pdf2docx)."""

import threading
from pathlib import Path
from typing import Any, Optional

from core.infra.process_supervisor import IsolatedWorkerSupervisor, WorkerError


def _pdf_heavy_worker_loop(req_q: Any, res_q: Any) -> None:
    """Bucle top-level del subproceso pdf2docx (picklable para spawn en Windows)."""
    from core.document_converter import DocumentConverter

    while True:
        task = req_q.get()
        if task is None:
            break
        in_str, out_str = task
        try:
            res_path = DocumentConverter._pdf_to_docx_in_process(Path(in_str), Path(out_str))
            res_q.put({"ok": True, "output_path": str(res_path), "error": None})
        except Exception as exc:
            res_q.put({"ok": False, "output_path": None, "error": str(exc)})


class PDFHeavyWorkerManager:
    """Gestiona el ciclo de vida del worker aislado para reconstrucción PDF -> DOCX."""

    DEFAULT_TIMEOUT_SECONDS = 180.0
    DEFAULT_IDLE_TTL_SECONDS = 60.0

    _supervisor = IsolatedWorkerSupervisor(
        name="pdf-heavy",
        target=_pdf_heavy_worker_loop,
        timeout_seconds=DEFAULT_TIMEOUT_SECONDS,
        idle_ttl_seconds=DEFAULT_IDLE_TTL_SECONDS,
    )

    @classmethod
    def convert_pdf_to_docx(
        cls,
        input_path: str | Path,
        output_path: str | Path,
        timeout: Optional[float] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> Path:
        in_p = Path(input_path).resolve()
        out_p = Path(output_path).resolve()
        out_p.parent.mkdir(parents=True, exist_ok=True)

        res = cls._supervisor.call(
            (str(in_p), str(out_p)),
            timeout=timeout,
            cancel_event=cancel_event,
        )
        if not isinstance(res, dict) or not res.get("ok"):
            msg = res.get("error") if isinstance(res, dict) else "Respuesta inválida del worker pdf-heavy."
            raise RuntimeError(msg or "Error al convertir PDF a DOCX.")
        return Path(res["output_path"])

    @classmethod
    def shutdown(cls) -> None:
        cls._supervisor.shutdown(graceful=True)


def run_pdf_to_docx_isolated(
    input_path: str | Path,
    output_path: str | Path,
    timeout: float = PDFHeavyWorkerManager.DEFAULT_TIMEOUT_SECONDS,
    cancel_event: Optional[threading.Event] = None,
) -> Path:
    """Ejecuta PDF -> DOCX aislado con timeout, cancelación y protección contra crashes."""
    try:
        return PDFHeavyWorkerManager.convert_pdf_to_docx(
            input_path=input_path,
            output_path=output_path,
            timeout=timeout,
            cancel_event=cancel_event,
        )
    except WorkerError as err:
        if err.error_code == "CANCELLED":
            raise InterruptedError(err.message) from err
        raise RuntimeError(err.message) from err


def shutdown_pdf_heavy_worker() -> None:
    PDFHeavyWorkerManager.shutdown()
