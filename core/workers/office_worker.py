"""Worker aislado con único hilo STA persistente para automatización Microsoft Office COM."""

import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

from core.base import ConversionResult
from core.infra.process_supervisor import IsolatedWorkerSupervisor, WorkerError

_RECYCLE_INTERVAL = 20


def _close_com_sessions(session_pool: Dict[str, Any]) -> None:
    from core.com_watchdog import terminate_orphaned_pid

    for kind, sess in list(session_pool.items()):
        pid = sess.get("pid")
        app = sess.get("app")
        try:
            if app is not None:
                app.Quit()
        except Exception:
            pass
        if pid:
            terminate_orphaned_pid(pid)
        session_pool.pop(kind, None)


def _office_com_worker_loop(req_q: Any, res_q: Any) -> None:
    """
    Bucle top-level en subproceso propio: inicializa COM STA una única vez en este hilo
    y reutiliza las instancias Office dentro del MISMO hilo (elimina RPC_E_WRONG_THREAD).
    """
    from core.document_converter import DocumentConverter
    from core.office_converter import OfficeConverter

    com_initialized = False
    try:
        import pythoncom

        pythoncom.CoInitialize()
        com_initialized = True
    except Exception:
        pass

    doc_conv = DocumentConverter()
    office_conv = OfficeConverter()
    session_pool: Dict[str, Any] = {}
    processed_count = 0

    try:
        while True:
            task = req_q.get()
            if task is None:
                break

            in_str, out_str, target_fmt, options = task
            in_p = Path(in_str)
            out_p = Path(out_str)
            opts = dict(options or {})
            opts["com_session"] = session_pool

            if processed_count >= _RECYCLE_INTERVAL:
                _close_com_sessions(session_pool)
                processed_count = 0

            try:
                if in_p.suffix.lower() == ".docx":
                    conv_res = doc_conv.convert(in_p, target_fmt, output_path=out_p, **opts)
                else:
                    conv_res = office_conv.convert(in_p, target_fmt, output_path=out_p, **opts)

                processed_count += 1
                if not conv_res.success:
                    _close_com_sessions(session_pool)
                    processed_count = 0

                res_q.put(
                    {
                        "success": conv_res.success,
                        "output_path": str(conv_res.output_path) if conv_res.output_path else None,
                        "error_message": conv_res.error_message,
                        "elapsed_seconds": conv_res.elapsed_seconds,
                    }
                )
            except Exception as exc:
                _close_com_sessions(session_pool)
                processed_count = 0
                res_q.put(
                    {
                        "success": False,
                        "output_path": None,
                        "error_message": str(exc),
                        "elapsed_seconds": 0.0,
                    }
                )
    finally:
        _close_com_sessions(session_pool)
        if com_initialized:
            try:
                import pythoncom

                pythoncom.CoUninitialize()
            except Exception:
                pass


class OfficeComWorkerManager:
    """Supervisa el subproceso STA dedicado para Word, Excel y PowerPoint COM."""

    DEFAULT_TIMEOUT_SECONDS = 60.0
    DEFAULT_IDLE_TTL_SECONDS = 90.0

    _supervisor = IsolatedWorkerSupervisor(
        name="office-com",
        target=_office_com_worker_loop,
        timeout_seconds=DEFAULT_TIMEOUT_SECONDS,
        idle_ttl_seconds=DEFAULT_IDLE_TTL_SECONDS,
    )

    @classmethod
    def convert(
        cls,
        input_path: str | Path,
        target_format: str,
        output_path: str | Path,
        options: Optional[Dict[str, Any]] = None,
        timeout: Optional[float] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> ConversionResult:
        started = time.perf_counter()
        in_p = Path(input_path).resolve()
        out_p = Path(output_path).resolve()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        safe_opts = {k: v for k, v in (options or {}).items() if k not in {"com_session", "cancel_event"}}

        try:
            res = cls._supervisor.call(
                (str(in_p), str(out_p), str(target_format), safe_opts),
                timeout=timeout,
                cancel_event=cancel_event,
            )
            if not isinstance(res, dict):
                return ConversionResult(
                    success=False,
                    error_message="Respuesta inválida del worker Office COM.",
                    elapsed_seconds=round(time.perf_counter() - started, 2),
                )
            return ConversionResult(
                success=bool(res.get("success")),
                output_path=Path(res["output_path"]) if res.get("output_path") else None,
                error_message=res.get("error_message"),
                elapsed_seconds=float(res.get("elapsed_seconds") or round(time.perf_counter() - started, 2)),
            )
        except WorkerError as err:
            return ConversionResult(
                success=False,
                error_message=err.message,
                elapsed_seconds=round(time.perf_counter() - started, 2),
            )

    @classmethod
    def shutdown(cls) -> None:
        cls._supervisor.shutdown(graceful=True)


def convert_office_isolated(
    input_path: str | Path,
    target_format: str,
    output_path: str | Path,
    options: Optional[Dict[str, Any]] = None,
    timeout: float = OfficeComWorkerManager.DEFAULT_TIMEOUT_SECONDS,
    cancel_event: Optional[threading.Event] = None,
) -> ConversionResult:
    return OfficeComWorkerManager.convert(
        input_path=input_path,
        target_format=target_format,
        output_path=output_path,
        options=options,
        timeout=timeout,
        cancel_event=cancel_event,
    )


def shutdown_office_worker() -> None:
    OfficeComWorkerManager.shutdown()
