"""Gestión thread-safe del historial de sesión y allowlist FIFO acotada de rutas."""

import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, List, Sequence


class HistoryService:
    """Mantiene historial acotado y rutas autorizadas con evicción FIFO bajo threading.Lock."""

    def __init__(self, max_history: int = 50, max_session_paths: int = 500) -> None:
        self._max_history = max(1, int(max_history))
        self._max_session_paths = max(1, int(max_session_paths))
        self._lock = threading.Lock()
        self._history: List[Dict[str, Any]] = []
        self._session_paths: OrderedDict[str, None] = OrderedDict()

    def register_session_path(self, path: str | Path) -> None:
        try:
            resolved = str(Path(path).resolve())
        except Exception:
            return
        with self._lock:
            if resolved in self._session_paths:
                self._session_paths.move_to_end(resolved)
                return
            self._session_paths[resolved] = None
            while len(self._session_paths) > self._max_session_paths:
                self._session_paths.popitem(last=False)

    def is_path_allowed(self, target: Path, allowed_roots: Sequence[Path]) -> bool:
        try:
            resolved = target.resolve()
        except Exception:
            return False

        with self._lock:
            if str(resolved) in self._session_paths:
                return True

        for root in allowed_roots:
            try:
                resolved.relative_to(root.resolve())
                return True
            except ValueError:
                continue
        return False

    def add_entry(self, name: str, output_path: str, op_type: str, elapsed: float = 0.0) -> None:
        self.register_session_path(output_path)
        entry: Dict[str, Any] = {
            "name": name,
            "path": output_path,
            "type": op_type,
            "elapsed": round(float(elapsed), 2),
            "timestamp": time.strftime("%H:%M:%S"),
        }
        with self._lock:
            self._history.insert(0, entry)
            if len(self._history) > self._max_history:
                self._history = self._history[: self._max_history]

    def get_entries(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(item) for item in self._history]

    def clear(self) -> None:
        with self._lock:
            self._history.clear()

    @property
    def session_path_count(self) -> int:
        with self._lock:
            return len(self._session_paths)
