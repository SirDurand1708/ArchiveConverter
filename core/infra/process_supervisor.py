"""Supervisor reutilizable de subprocesos spawn con Windows Job Object, timeout y TTL de inactividad."""

import atexit
import ctypes
import logging
import multiprocessing
import queue
import sys
import threading
import time
from typing import Any, Callable, Optional, Tuple

_logger = logging.getLogger("DocForge")


class WorkerError(RuntimeError):
    """Error tipado producido por un subproceso worker aislado."""

    def __init__(self, error_code: str, message: str):
        super().__init__(message)
        self.error_code = error_code
        self.message = message


def create_kill_on_close_job() -> Optional[int]:
    """Crea un Windows Job Object con JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE."""
    if sys.platform != "win32":
        return None
    try:
        kernel32 = ctypes.windll.kernel32

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes.c_uint64),
                ("WriteOperationCount", ctypes.c_uint64),
                ("OtherOperationCount", ctypes.c_uint64),
                ("ReadTransferCount", ctypes.c_uint64),
                ("WriteTransferCount", ctypes.c_uint64),
                ("OtherTransferCount", ctypes.c_uint64),
            ]

        class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", ctypes.c_uint32),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", ctypes.c_uint32),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", ctypes.c_uint32),
                ("SchedulingClass", ctypes.c_uint32),
            ]

        class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
                ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return None

        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        ok = kernel32.SetInformationJobObject(
            job,
            9,  # JobObjectExtendedLimitInformation
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not ok:
            kernel32.CloseHandle(job)
            return None
        return int(job)
    except Exception:
        return None


def assign_pid_to_job(job_handle: Optional[int], pid: Optional[int]) -> None:
    """Asocia un proceso hijo al Job Object para evitar procesos huérfanos en Windows."""
    if sys.platform != "win32" or not job_handle or not pid:
        return
    try:
        kernel32 = ctypes.windll.kernel32
        process_set_quota = 0x0100
        process_terminate = 0x0001
        proc_handle = kernel32.OpenProcess(process_set_quota | process_terminate, False, int(pid))
        if proc_handle:
            try:
                kernel32.AssignProcessToJobObject(ctypes.c_void_p(job_handle), proc_handle)
            finally:
                kernel32.CloseHandle(proc_handle)
    except Exception:
        pass


def close_job_handle(job_handle: Optional[int]) -> None:
    """Cierra un handle de Windows Job Object, liquidando cualquier proceso hijo asociado."""
    if sys.platform != "win32" or not job_handle:
        return
    try:
        ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(job_handle))
    except Exception:
        pass


class IsolatedWorkerSupervisor:
    """Supervisa un único subproceso worker persistente con reinicio automático, timeout y TTL."""

    def __init__(
        self,
        name: str,
        target: Callable[..., None],
        init_args: Tuple[Any, ...] = (),
        timeout_seconds: float = 120.0,
        idle_ttl_seconds: float = 60.0,
        poll_interval: float = 0.25,
    ) -> None:
        self.name = name
        self._target = target
        self._init_args = init_args
        self.timeout_seconds = float(timeout_seconds)
        self.idle_ttl_seconds = float(idle_ttl_seconds)
        self._poll_interval = float(poll_interval)

        self._state_lock = threading.Lock()
        self._call_semaphore = threading.Semaphore(1)
        self._job_handle: Optional[int] = None
        self._proc: Any = None
        self._req_queue: Any = None
        self._res_queue: Any = None
        self._active_init_args: Optional[Tuple[Any, ...]] = None
        self._ttl_timer: Optional[threading.Timer] = None
        self._in_flight = False
        self._atexit_registered = False

    def is_running(self) -> bool:
        with self._state_lock:
            return self._proc is not None and self._proc.is_alive()

    def _cancel_ttl_locked(self) -> None:
        if self._ttl_timer is not None:
            self._ttl_timer.cancel()
            self._ttl_timer = None

    def _schedule_ttl_locked(self) -> None:
        self._cancel_ttl_locked()
        if self._proc is None or self._in_flight or self.idle_ttl_seconds <= 0:
            return
        timer = threading.Timer(self.idle_ttl_seconds, self._on_ttl_expired)
        timer.daemon = True
        timer.start()
        self._ttl_timer = timer

    def _on_ttl_expired(self) -> None:
        with self._state_lock:
            if self._in_flight:
                return
            if self._proc is not None:
                _logger.info(
                    "Worker '%s' cerrado por TTL de inactividad (%.1fs).", self.name, self.idle_ttl_seconds
                )
            self._terminate_locked(graceful=True)

    def _terminate_locked(self, graceful: bool = True, close_job: bool = False) -> None:
        self._cancel_ttl_locked()
        proc = self._proc
        req_q = self._req_queue
        res_q = self._res_queue
        self._proc = None
        self._req_queue = None
        self._res_queue = None
        self._active_init_args = None

        if proc is not None:
            try:
                if graceful and req_q is not None and proc.is_alive():
                    req_q.put_nowait(None)
                    proc.join(timeout=2.0)
            except Exception:
                pass
            try:
                if proc.is_alive():
                    proc.kill()
                    proc.join(timeout=2.0)
            except Exception:
                pass

        for q_obj in (req_q, res_q):
            if q_obj is not None:
                try:
                    q_obj.close()
                except Exception:
                    pass

        if close_job and self._job_handle is not None:
            close_job_handle(self._job_handle)
            self._job_handle = None

    def _ensure_worker_locked(self, init_args: Tuple[Any, ...]) -> Tuple[Any, Any, Any]:
        if not self._atexit_registered:
            atexit.register(self.shutdown)
            self._atexit_registered = True

        if self._job_handle is None:
            self._job_handle = create_kill_on_close_job()

        if self._proc is not None and self._proc.is_alive() and self._active_init_args == init_args:
            return self._proc, self._req_queue, self._res_queue

        self._terminate_locked(graceful=False, close_job=True)
        self._job_handle = create_kill_on_close_job()

        ctx = multiprocessing.get_context("spawn")
        req_q = ctx.Queue()
        res_q = ctx.Queue()
        proc = ctx.Process(
            target=self._target,
            args=(req_q, res_q, *init_args),
            daemon=True,
        )
        proc.start()
        assign_pid_to_job(self._job_handle, proc.pid)

        self._proc = proc
        self._req_queue = req_q
        self._res_queue = res_q
        self._active_init_args = init_args
        _logger.info("Worker aislado '%s' iniciado (pid=%s).", self.name, proc.pid)
        return proc, req_q, res_q

    def call(
        self,
        payload: Any,
        *,
        init_args: Optional[Tuple[Any, ...]] = None,
        timeout: Optional[float] = None,
        wait_if_busy: bool = True,
        cancel_event: Optional[threading.Event] = None,
    ) -> Any:
        """Envía una tarea síncrona al subproceso aislado y maneja cancelación, timeout y crash."""
        if cancel_event is not None and cancel_event.is_set():
            raise WorkerError("CANCELLED", f"Operación cancelada antes de iniciar worker '{self.name}'.")

        acquired = self._call_semaphore.acquire(blocking=wait_if_busy)
        if not acquired:
            raise WorkerError("BUSY", f"El worker '{self.name}' está ocupado procesando otra tarea.")

        effective_timeout = self.timeout_seconds if timeout is None else float(timeout)
        effective_init = self._init_args if init_args is None else init_args

        try:
            with self._state_lock:
                self._cancel_ttl_locked()
                self._in_flight = True
                proc, req_q, res_q = self._ensure_worker_locked(effective_init)

            req_q.put(payload)
            deadline = time.monotonic() + effective_timeout

            while True:
                if cancel_event is not None and cancel_event.is_set():
                    _logger.info("Worker '%s' cancelado por el usuario; terminando subproceso.", self.name)
                    with self._state_lock:
                        self._terminate_locked(graceful=False, close_job=True)
                    raise WorkerError("CANCELLED", f"Operación cancelada en worker '{self.name}'.")

                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    _logger.warning(
                        "Worker '%s' excedió el timeout de %.1fs; liquidando Job Object.",
                        self.name,
                        effective_timeout,
                    )
                    with self._state_lock:
                        self._terminate_locked(graceful=False, close_job=True)
                    raise WorkerError(
                        "WORKER_TIMEOUT",
                        f"El worker '{self.name}' superó el tiempo límite de {int(max(1, effective_timeout))}s.",
                    )

                try:
                    return res_q.get(timeout=min(self._poll_interval, remaining))
                except queue.Empty:
                    if not proc.is_alive():
                        with self._state_lock:
                            exit_code = proc.exitcode
                            self._terminate_locked(graceful=False, close_job=True)
                        _logger.error(
                            "Worker '%s' terminó inesperadamente (exitcode=%s).",
                            self.name,
                            exit_code,
                        )
                        raise WorkerError(
                            "WORKER_CRASHED",
                            f"El subproceso '{self.name}' terminó inesperadamente (exitcode={exit_code}).",
                        )
                except (EOFError, BrokenPipeError, OSError) as err:
                    with self._state_lock:
                        self._terminate_locked(graceful=False, close_job=True)
                    _logger.error("Error de canal IPC con worker '%s': %s", self.name, err)
                    raise WorkerError(
                        "WORKER_CRASHED",
                        f"Se perdió la comunicación con el worker '{self.name}': {err}",
                    ) from err
        finally:
            with self._state_lock:
                self._in_flight = False
                self._schedule_ttl_locked()
            self._call_semaphore.release()

    def shutdown(self, graceful: bool = True) -> None:
        """Detiene el worker y cierra su Job Object."""
        with self._state_lock:
            self._terminate_locked(graceful=graceful, close_job=True)
