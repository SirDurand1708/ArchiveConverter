"""Infraestructura transversal: crash handlers y supervisión de procesos aislados."""

from .crash_handler import (
    get_crash_log_path,
    install_global_crash_handlers,
    uninstall_global_crash_handlers,
)
from .process_supervisor import (
    IsolatedWorkerSupervisor,
    WorkerError,
    assign_pid_to_job,
    create_kill_on_close_job,
)

__all__ = [
    "get_crash_log_path",
    "install_global_crash_handlers",
    "uninstall_global_crash_handlers",
    "IsolatedWorkerSupervisor",
    "WorkerError",
    "create_kill_on_close_job",
    "assign_pid_to_job",
]
