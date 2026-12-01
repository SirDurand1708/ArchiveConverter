"""Utilidades compartidas de exclusión mutua y watchdog de PIDs para Office COM."""

import os
import subprocess
import threading
from typing import Any, Optional, Set

# Bloqueo global de exclusión mutua para automatización COM de Microsoft Office (STA).
OFFICE_COM_LOCK = threading.RLock()


def snapshot_pids(process_name: str) -> Set[int]:
    """Captura los PIDs activos de un ejecutable (ej: EXCEL.EXE) antes de lanzar COM."""
    pids: Set[int] = set()
    try:
        import psutil

        target = process_name.lower()
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                name = (proc.info.get("name") or "").lower()
                if name == target:
                    pids.add(int(proc.info["pid"]))
            except Exception:
                continue
    except Exception:
        pass
    return pids


def resolve_com_pid(app_obj: Any, process_name: str, before_pids: Set[int]) -> Optional[int]:
    """Obtiene el PID exacto de la instancia COM recién creada vía HWND o delta de psutil."""
    try:
        import win32process

        hwnd = getattr(app_obj, "Hwnd", None) or getattr(app_obj, "HWND", None)
        if hwnd:
            _, pid = win32process.GetWindowThreadProcessId(int(hwnd))
            if pid and pid > 0:
                return int(pid)
    except Exception:
        pass

    try:
        after_pids = snapshot_pids(process_name)
        new_pids = after_pids - before_pids
        if new_pids:
            return next(iter(new_pids))
    except Exception:
        pass
    return None


def terminate_orphaned_pid(pid: Optional[int]) -> None:
    """Liquida de inmediato un proceso COM huérfano cuando ocurre fallo, timeout o bloqueo tras Quit()."""
    if not pid or pid <= 0:
        return
    try:
        import psutil

        if psutil.pid_exists(pid):
            proc = psutil.Process(pid)
            if proc.is_running():
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except psutil.TimeoutExpired:
                    proc.kill()
        return
    except Exception:
        pass

    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/F", "/PID", str(pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
        except Exception:
            pass
