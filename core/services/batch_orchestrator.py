"""Orquestador de conversiones por lotes (100+ archivos) con colas por perfil y worker STA seguro."""

import logging
import os
import queue
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .output_router import OutputRouter

_logger = logging.getLogger("DocForge")

_AI_EXECUTION_LOCK = threading.Lock()
_COM_EXTS = {".docx", ".xlsx", ".xls", ".pptx", ".ppt"}
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif", ".gif", ".ico", ".heic", ".heif"}
_COM_RECYCLE_INTERVAL = 20
_COM_ITEM_TIMEOUT_SECONDS = 60.0
_PROGRESS_THROTTLE_SECONDS = 0.12


class _SingleThreadSTAQueue:
    """
    Worker de un único hilo STA persistente para ejecutores inyectados (tests/fakes)
    que garantiza que todas las llamadas COM ocurran en el mismo hilo sin deadlocks.
    """

    def __init__(self, runner_fn: Callable[..., Dict[str, Any]]) -> None:
        self._runner_fn = runner_fn
        self._req_q: "queue.Queue[Any]" = queue.Queue()
        self._res_q: "queue.Queue[Any]" = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._session_pool: Dict[str, Any] = {}
        self._processed = 0

    def _start(self) -> None:
        self._req_q = queue.Queue()
        self._res_q = queue.Queue()
        self._session_pool = {}
        self._processed = 0
        req_q = self._req_q
        res_q = self._res_q
        session_pool = self._session_pool

        def _loop() -> None:
            com_ok = False
            try:
                import pythoncom

                pythoncom.CoInitialize()
                com_ok = True
            except Exception:
                pass
            try:
                while True:
                    task = req_q.get()
                    if task is None:
                        break
                    task_id, args = task
                    try:
                        res = self._runner_fn(*args, com_session=session_pool)
                        res_q.put((task_id, "ok", res))
                    except Exception as exc:
                        res_q.put((task_id, "err", exc))
            finally:
                self._close_pool(session_pool)
                if com_ok:
                    try:
                        import pythoncom

                        pythoncom.CoUninitialize()
                    except Exception:
                        pass

        self._thread = threading.Thread(target=_loop, daemon=True, name="DocForge-STA-Queue")
        self._thread.start()

    @staticmethod
    def _close_pool(session_pool: Dict[str, Any]) -> None:
        from ..com_watchdog import terminate_orphaned_pid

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

    def run_item(self, args: tuple[Any, ...], timeout: float) -> tuple[str, Any]:
        if self._thread is None or not self._thread.is_alive():
            self._start()
        elif self._processed >= _COM_RECYCLE_INTERVAL:
            self.shutdown(wait=False)
            self._start()

        task_id = uuid.uuid4().hex
        self._req_q.put((task_id, args))
        deadline = time.monotonic() + timeout

        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                # Abandonar hilo colgado sin adquirir lock ni llamar Close desde otro hilo
                self._thread = None
                self._session_pool = {}
                self._processed = 0
                return ("timeout", None)
            try:
                resp_id, status, payload = self._res_q.get(timeout=min(0.05, remaining))
                if resp_id != task_id:
                    continue
                if status == "ok":
                    self._processed += 1
                else:
                    self.shutdown(wait=False)
                return (status, payload)
            except queue.Empty:
                if self._thread is None or not self._thread.is_alive():
                    return ("err", RuntimeError("El hilo STA terminó inesperadamente."))

    def shutdown(self, wait: bool = False) -> None:
        thread = self._thread
        if thread is not None and thread.is_alive():
            try:
                self._req_q.put_nowait(None)
            except Exception:
                pass
            if wait:
                thread.join(timeout=2.0)
        self._thread = None
        self._session_pool = {}
        self._processed = 0


class BatchOrchestrator:
    """Ejecuta lotes de archivos separando carga CPU/IO, sesiones COM aisladas y tareas IA/OCR."""

    def __init__(self, manager: Any, router: Optional[OutputRouter] = None) -> None:
        self.manager = manager
        self.router = router or OutputRouter()
        self._jobs_lock = threading.Lock()
        self._cancel_events: Dict[str, threading.Event] = {}
        self._active_job_id: Optional[str] = None

    @staticmethod
    def compute_cpu_workers(settings: Optional[Dict[str, Any]] = None) -> int:
        """Respeta settings['max_threads'] acotado al hardware disponible."""
        cpu_count = max(1, os.cpu_count() or 2)
        if isinstance(settings, dict):
            configured = settings.get("max_threads")
            if not isinstance(configured, bool) and isinstance(configured, int) and 1 <= configured <= 16:
                return min(configured, cpu_count, 8)
        return min(4, max(1, cpu_count // 2))

    def create_job(self) -> tuple[str, threading.Event]:
        job_id = uuid.uuid4().hex[:10]
        event = threading.Event()
        with self._jobs_lock:
            self._cancel_events[job_id] = event
            self._active_job_id = job_id
        return job_id, event

    def cancel(self, job_id: Optional[str] = None) -> bool:
        with self._jobs_lock:
            target_id = job_id or self._active_job_id
            if target_id and target_id in self._cancel_events:
                self._cancel_events[target_id].set()
                return True
        return False

    def _finish_job(self, job_id: str) -> None:
        with self._jobs_lock:
            self._cancel_events.pop(job_id, None)
            if self._active_job_id == job_id:
                self._active_job_id = None

    def _is_com_candidate(self, file_path: Path, target_format: str) -> bool:
        return file_path.suffix.lower() in _COM_EXTS and target_format.lower().lstrip(".") == "pdf"

    def _is_real_converter_manager(self) -> bool:
        from ..manager import ConverterManager

        return isinstance(self.manager, ConverterManager)

    @staticmethod
    def _merge_image_defaults(
        in_path: Path,
        options: Dict[str, Any],
        settings: Dict[str, Any],
    ) -> Dict[str, Any]:
        kwargs = dict(options)
        if in_path.suffix.lower() in _IMAGE_EXTS:
            if "quality" not in kwargs and "default_quality" in settings:
                kwargs["quality"] = settings["default_quality"]
            if "strip_exif" not in kwargs and "strip_exif_default" in settings:
                kwargs["strip_exif"] = settings["strip_exif_default"]
        return kwargs

    def _finalize_staged_result(
        self,
        in_path: Path,
        target_fmt: str,
        res: Any,
        staged_out: Path,
        settings: Dict[str, Any],
    ) -> Dict[str, Any]:
        if not res.success:
            return {
                "input": str(in_path),
                "name": in_path.name,
                "success": False,
                "error": res.error_message or "Error desconocido en conversión",
                "output": None,
            }

        base_dir = self.router.get_base_output_dir(settings)
        organize = settings.get("organize_by_format", True)
        final_dir = (base_dir / target_fmt) if organize else base_dir

        actual_out = Path(res.output_path) if res.output_path else staged_out
        if actual_out.is_dir():
            batch_dir = self.router.resolve_batch_subdir(in_path.stem, category=target_fmt, settings=settings)
            moved_files: List[str] = []
            for child in sorted(actual_out.iterdir()):
                if child.is_file():
                    dest = self.router.commit_staged_file(child, batch_dir, child.stem, child.suffix)
                    moved_files.append(str(dest))
            primary_out = moved_files[0] if moved_files else str(batch_dir)
            return {
                "input": str(in_path),
                "name": in_path.name,
                "success": True,
                "output": primary_out,
                "outputs": moved_files,
                "error": None,
            }

        final_path = self.router.commit_staged_file(actual_out, final_dir, in_path.stem, f".{target_fmt}")
        return {
            "input": str(in_path),
            "name": in_path.name,
            "success": True,
            "output": str(final_path),
            "error": None,
        }

    def _convert_single_to_destination(
        self,
        job_id: str,
        in_path: Path,
        target_fmt: str,
        options: Dict[str, Any],
        settings: Dict[str, Any],
        com_session: Optional[Any] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> Dict[str, Any]:
        """Convierte un archivo usando staging local fuera de OneDrive y lo mueve al destino final."""
        staged_out = self.router.create_staging_path(job_id, in_path.stem, f".{target_fmt}")
        kwargs = self._merge_image_defaults(in_path, options, settings)
        if com_session is not None:
            kwargs["com_session"] = com_session
        if cancel_event is not None:
            kwargs["cancel_event"] = cancel_event

        res = self.manager.convert_file(
            input_path=in_path,
            target_format=target_fmt,
            output_path=staged_out,
            **kwargs,
        )
        return self._finalize_staged_result(in_path, target_fmt, res, staged_out, settings)

    def run_batch(
        self,
        file_paths: List[str],
        target_format: str,
        options: Optional[Dict[str, Any]] = None,
        settings: Optional[Dict[str, Any]] = None,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> Dict[str, Any]:
        """Ejecuta un lote completo separando CPU/IO, COM aislado e IA/OCR."""
        fmt = self.router.validate_format(target_format)
        opts = dict(options or {})
        cfg = dict(settings or {})
        job_id, cancel_event = self.create_job()

        total = len(file_paths)
        results: List[Dict[str, Any]] = []
        results_lock = threading.Lock()
        completed_count = 0
        last_emit = 0.0

        _logger.info("Iniciando lote job_id=%s (total=%d, target=%s).", job_id, total, fmt)

        def emit_progress(current_name: str, force: bool = False) -> None:
            nonlocal last_emit
            if not progress_cb:
                return
            now = time.monotonic()
            if force or (now - last_emit) >= _PROGRESS_THROTTLE_SECONDS:
                last_emit = now
                try:
                    progress_cb(completed_count, total, current_name)
                except Exception:
                    pass

        def record_result(item_res: Dict[str, Any]) -> None:
            nonlocal completed_count
            with results_lock:
                results.append(item_res)
                completed_count += 1
                emit_progress(item_res.get("name", ""), force=(completed_count == total))

        com_items: List[Path] = []
        cpu_items: List[Path] = []
        for raw_p in file_paths:
            p = Path(raw_p)
            if self._is_com_candidate(p, fmt):
                com_items.append(p)
            else:
                cpu_items.append(p)

        try:
            # 1. Pool CPU/IO acotado respetando max_threads
            if cpu_items:
                max_workers = self.compute_cpu_workers(cfg)
                with ThreadPoolExecutor(max_workers=max_workers) as executor:
                    futures = {}
                    for p in cpu_items:
                        if cancel_event.is_set():
                            break
                        fut = executor.submit(
                            self._run_cpu_item_guarded,
                            job_id,
                            p,
                            fmt,
                            opts,
                            cfg,
                            cancel_event,
                        )
                        futures[fut] = p

                    for fut in as_completed(futures):
                        p = futures[fut]
                        try:
                            record_result(fut.result())
                        except Exception as exc:
                            _logger.error("Error inesperado en lote CPU (%s): %s", fmt, exc)
                            record_result(
                                {
                                    "input": str(p),
                                    "name": p.name,
                                    "success": False,
                                    "error": str(exc),
                                    "output": None,
                                }
                            )

            # 2. Cola COM aislada en subproceso STA (producción) o hilo STA único (fakes)
            if com_items and not cancel_event.is_set():
                self._run_com_queue(
                    job_id=job_id,
                    com_items=com_items,
                    target_fmt=fmt,
                    options=opts,
                    settings=cfg,
                    cancel_event=cancel_event,
                    record_result=record_result,
                )

            emit_progress("", force=True)
            successes = [r for r in results if r["success"]]
            failures = [r for r in results if not r["success"]]

            _logger.info(
                "Lote finalizado job_id=%s (ok=%d, failed=%d, cancelled=%s).",
                job_id,
                len(successes),
                len(failures),
                cancel_event.is_set(),
            )
            return {
                "job_id": job_id,
                "cancelled": cancel_event.is_set(),
                "total": total,
                "completed": len(successes),
                "failed": len(failures),
                "results": results,
                "output_dir": str(self.router.get_base_output_dir(cfg) / fmt)
                if cfg.get("organize_by_format", True)
                else str(self.router.get_base_output_dir(cfg)),
            }
        finally:
            self.router.cleanup_staging_job(job_id)
            self._finish_job(job_id)

    def _run_cpu_item_guarded(
        self,
        job_id: str,
        in_path: Path,
        target_fmt: str,
        options: Dict[str, Any],
        settings: Dict[str, Any],
        cancel_event: threading.Event,
    ) -> Dict[str, Any]:
        if cancel_event.is_set():
            return {
                "input": str(in_path),
                "name": in_path.name,
                "success": False,
                "error": "Cancelado por el usuario",
                "output": None,
            }
        if options.get("use_ai"):
            with _AI_EXECUTION_LOCK:
                return self._convert_single_to_destination(
                    job_id, in_path, target_fmt, options, settings, cancel_event=cancel_event
                )
        return self._convert_single_to_destination(
            job_id, in_path, target_fmt, options, settings, cancel_event=cancel_event
        )

    def _run_com_queue(
        self,
        job_id: str,
        com_items: List[Path],
        target_fmt: str,
        options: Dict[str, Any],
        settings: Dict[str, Any],
        cancel_event: threading.Event,
        record_result: Callable[[Dict[str, Any]], None],
    ) -> None:
        """Procesa documentos Office sin violar afinidad STA ni bloquear OFFICE_COM_LOCK."""
        item_timeout = float(_COM_ITEM_TIMEOUT_SECONDS)

        if self._is_real_converter_manager():
            from ..workers.office_worker import OfficeComWorkerManager

            for in_path in com_items:
                if cancel_event.is_set():
                    record_result(
                        {
                            "input": str(in_path),
                            "name": in_path.name,
                            "success": False,
                            "error": "Cancelado por el usuario",
                            "output": None,
                        }
                    )
                    continue

                staged_out = self.router.create_staging_path(job_id, in_path.stem, f".{target_fmt}")
                conv_res = OfficeComWorkerManager.convert(
                    input_path=in_path,
                    target_format=target_fmt,
                    output_path=staged_out,
                    options=options,
                    timeout=item_timeout,
                    cancel_event=cancel_event,
                )
                record_result(
                    self._finalize_staged_result(in_path, target_fmt, conv_res, staged_out, settings)
                )
            return

        # Camino para ejecutores inyectados (tests unitarios): único hilo STA persistente
        sta_worker = _SingleThreadSTAQueue(self._convert_single_to_destination)
        try:
            for in_path in com_items:
                if cancel_event.is_set():
                    record_result(
                        {
                            "input": str(in_path),
                            "name": in_path.name,
                            "success": False,
                            "error": "Cancelado por el usuario",
                            "output": None,
                        }
                    )
                    continue

                status, payload = sta_worker.run_item(
                    args=(job_id, in_path, target_fmt, options, settings),
                    timeout=item_timeout,
                )
                if status == "timeout":
                    _logger.warning("Timeout COM (%ss) procesando ítem en cola STA.", int(item_timeout))
                    record_result(
                        {
                            "input": str(in_path),
                            "name": in_path.name,
                            "success": False,
                            "error": f"Timeout COM ({int(item_timeout)}s) al procesar '{in_path.name}'",
                            "output": None,
                        }
                    )
                elif status == "err":
                    record_result(
                        {
                            "input": str(in_path),
                            "name": in_path.name,
                            "success": False,
                            "error": str(payload),
                            "output": None,
                        }
                    )
                else:
                    record_result(
                        payload
                        or {
                            "input": str(in_path),
                            "name": in_path.name,
                            "success": False,
                            "error": "Sin respuesta del worker COM",
                            "output": None,
                        }
                    )
        finally:
            sta_worker.shutdown(wait=False)
