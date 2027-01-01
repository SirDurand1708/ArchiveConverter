"""Worker aislado en subproceso spawn para RapidOCR (ONNX) con TTL de liberación de RAM."""

import threading
from pathlib import Path
from typing import Any, Optional

from core.infra.process_supervisor import IsolatedWorkerSupervisor, WorkerError


def _ocr_worker_loop(req_q: Any, res_q: Any) -> None:
    """Bucle top-level del subproceso OCR (picklable para spawn en Windows)."""
    from core.ocr_engine import OCREngine

    while True:
        task = req_q.get()
        if task is None:
            break
        in_str, out_fmt, out_str = task
        try:
            res_path = OCREngine.process_pdf(
                input_path=Path(in_str),
                output_format=out_fmt,
                output_path=Path(out_str) if out_str else None,
            )
            res_q.put({"ok": True, "output_path": str(res_path), "error": None})
        except Exception as exc:
            res_q.put({"ok": False, "output_path": None, "error": str(exc)})


class OCRWorkerManager:
    """Gestiona el ciclo de vida del subproceso aislado de OCR."""

    DEFAULT_TIMEOUT_SECONDS = 180.0
    DEFAULT_IDLE_TTL_SECONDS = 60.0

    _supervisor = IsolatedWorkerSupervisor(
        name="ocr",
        target=_ocr_worker_loop,
        timeout_seconds=DEFAULT_TIMEOUT_SECONDS,
        idle_ttl_seconds=DEFAULT_IDLE_TTL_SECONDS,
    )

    @classmethod
    def process_pdf(
        cls,
        input_path: str | Path,
        output_format: str = "txt",
        output_path: Optional[str | Path] = None,
        timeout: Optional[float] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> Path:
        in_p = Path(input_path).resolve()
        out_p = str(Path(output_path).resolve()) if output_path else None
        res = cls._supervisor.call(
            (str(in_p), str(output_format), out_p),
            timeout=timeout,
            cancel_event=cancel_event,
        )
        if not isinstance(res, dict) or not res.get("ok"):
            msg = res.get("error") if isinstance(res, dict) else "Respuesta inválida del worker OCR."
            raise RuntimeError(msg or "Error ejecutando OCR.")
        return Path(res["output_path"])

    @classmethod
    def shutdown(cls) -> None:
        cls._supervisor.shutdown(graceful=True)


def run_ocr_isolated(
    input_path: str | Path,
    output_format: str = "txt",
    output_path: Optional[str | Path] = None,
    timeout: float = OCRWorkerManager.DEFAULT_TIMEOUT_SECONDS,
    cancel_event: Optional[threading.Event] = None,
) -> Path:
    """Ejecuta OCR en subproceso aislado con timeout, cancelación y TTL de memoria."""
    try:
        return OCRWorkerManager.process_pdf(
            input_path=input_path,
            output_format=output_format,
            output_path=output_path,
            timeout=timeout,
            cancel_event=cancel_event,
        )
    except WorkerError as err:
        if err.error_code == "CANCELLED":
            raise InterruptedError(err.message) from err
        raise RuntimeError(err.message) from err


def shutdown_ocr_worker() -> None:
    OCRWorkerManager.shutdown()
