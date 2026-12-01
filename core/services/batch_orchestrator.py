"""Orquestador de conversiones por lotes (100+ archivos) con colas por perfil, timeout COM y throttling."""

import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .output_router import OutputRouter

_AI_EXECUTION_LOCK = threading.Lock()
_COM_EXTS = {".docx", ".xlsx", ".xls", ".pptx", ".ppt"}
_COM_RECYCLE_INTERVAL = 20
_COM_ITEM_TIMEOUT_SECONDS = 60.0
_PROGRESS_THROTTLE_SECONDS = 0.12


class BatchOrchestrator:
    """Ejecuta lotes de archivos separando carga CPU/IO, sesiones COM de Office y tareas IA/OCR."""

    def __init__(self, manager: Any, router: Optional[OutputRouter] = None) -> None:
        self.manager = manager
        self.router = router or OutputRouter()
        self._jobs_lock = threading.Lock()
        self._cancel_events: Dict[str, threading.Event] = {}
        self._active_job_id: Optional[str] = None

    @staticmethod
    def compute_cpu_workers() -> int:
        """Límite conservador de workers CPU/IO para no saturar la máquina del usuario."""
        return min(4, max(1, (os.cpu_count() or 2) // 2))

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

    def _convert_single_to_destination(
        self,
        job_id: str,
        in_path: Path,
        target_fmt: str,
        options: Dict[str, Any],
        settings: Dict[str, Any],
        com_session: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Convierte un archivo usando staging local fuera de OneDrive y lo mueve al destino final."""
        base_dir = self.router.get_base_output_dir(settings)
        organize = settings.get("organize_by_format", True)
        final_dir = (base_dir / target_fmt) if organize else base_dir

        staged_out = self.router.create_staging_path(job_id, in_path.stem, f".{target_fmt}")
        kwargs = dict(options)
        if com_session is not None:
            kwargs["com_session"] = com_session

        res = self.manager.convert_file(
            input_path=in_path,
            target_format=target_fmt,
            output_path=staged_out,
            **kwargs,
        )

        if not res.success:
            return {
                "input": str(in_path),
                "name": in_path.name,
                "success": False,
                "error": res.error_message or "Error desconocido en conversión",
                "output": None,
            }

        # Soporte para salidas multi-archivo (ej. PDF -> PNG/JPG multipágina)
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

    def run_batch(
        self,
        file_paths: List[str],
        target_format: str,
        options: Optional[Dict[str, Any]] = None,
        settings: Optional[Dict[str, Any]] = None,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> Dict[str, Any]:
        """Ejecuta un lote completo separando CPU/IO, COM Session Worker e IA/OCR."""
        fmt = self.router.validate_format(target_format)
        opts = dict(options or {})
        cfg = dict(settings or {})
        job_id, cancel_event = self.create_job()

        total = len(file_paths)
        results: List[Dict[str, Any]] = []
        results_lock = threading.Lock()
        completed_count = 0
        last_emit = 0.0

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
            # 1. Pool CPU/IO acotado
            if cpu_items:
                max_workers = self.compute_cpu_workers()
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
                            record_result(
                                {
                                    "input": str(p),
                                    "name": p.name,
                                    "success": False,
                                    "error": str(exc),
                                    "output": None,
                                }
                            )

            # 2. COM Session Worker dedicado con timeout duro de 60s y reciclaje cada 20 ítems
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
                return self._convert_single_to_destination(job_id, in_path, target_fmt, options, settings)
        return self._convert_single_to_destination(job_id, in_path, target_fmt, options, settings)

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
        """Procesa documentos Office en sesión COM reutilizada con timeout por archivo y reciclaje."""
        from ..com_watchdog import OFFICE_COM_LOCK, terminate_orphaned_pid

        session_pool: Dict[str, Any] = {}
        processed_in_session = 0

        def close_sessions() -> None:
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

        try:
            for idx, in_path in enumerate(com_items):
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

                if processed_in_session >= _COM_RECYCLE_INTERVAL:
                    close_sessions()
                    processed_in_session = 0

                item_box: Dict[str, Any] = {}
                err_box: Dict[str, Exception] = {}

                def worker_call(path=in_path) -> None:
                    with OFFICE_COM_LOCK:
                        try:
                            import pythoncom

                            pythoncom.CoInitialize()
                        except Exception:
                            pass
                        try:
                            item_box["res"] = self._convert_single_to_destination(
                                job_id,
                                path,
                                target_fmt,
                                options,
                                settings,
                                com_session=session_pool,
                            )
                        except Exception as exc:
                            err_box["err"] = exc
                        finally:
                            try:
                                import pythoncom

                                pythoncom.CoUninitialize()
                            except Exception:
                                pass

                t = threading.Thread(target=worker_call, daemon=True)
                t.start()
                t.join(timeout=_COM_ITEM_TIMEOUT_SECONDS)

                if t.is_alive():
                    close_sessions()
                    processed_in_session = 0
                    record_result(
                        {
                            "input": str(in_path),
                            "name": in_path.name,
                            "success": False,
                            "error": f"Timeout COM ({int(_COM_ITEM_TIMEOUT_SECONDS)}s) al procesar '{in_path.name}'",
                            "output": None,
                        }
                    )
                elif "err" in err_box:
                    close_sessions()
                    processed_in_session = 0
                    record_result(
                        {
                            "input": str(in_path),
                            "name": in_path.name,
                            "success": False,
                            "error": str(err_box["err"]),
                            "output": None,
                        }
                    )
                else:
                    processed_in_session += 1
                    res = item_box.get("res")
                    if res and not res.get("success"):
                        # Reciclar si falló una conversión COM para evitar estado sucio
                        close_sessions()
                        processed_in_session = 0
                    record_result(
                        res
                        or {
                            "input": str(in_path),
                            "name": in_path.name,
                            "success": False,
                            "error": "Sin respuesta del worker COM",
                            "output": None,
                        }
                    )
        finally:
            close_sessions()
