"""Modelos tipados y contrato unificado de respuesta para servicios e IPC de DocForge."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class ErrorCode(str, Enum):
    """Códigos de error estandarizados entre motores, servicios, adaptador IPC y servidor HTTP."""

    OK = "OK"
    INVALID_INPUT = "INVALID_INPUT"
    FILE_NOT_FOUND = "FILE_NOT_FOUND"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    UNSUPPORTED_FORMAT = "UNSUPPORTED_FORMAT"
    CANCELLED = "CANCELLED"
    TIMEOUT = "TIMEOUT"
    WORKER_CRASHED = "WORKER_CRASHED"
    MODEL_MISSING = "MODEL_MISSING"
    MODEL_CORRUPT = "MODEL_CORRUPT"
    UPDATE_VERIFICATION_FAILED = "UPDATE_VERIFICATION_FAILED"
    PROCESSING_ERROR = "PROCESSING_ERROR"
    INTERNAL_ERROR = "INTERNAL_ERROR"


_CORE_KEYS = {"status", "ok", "success", "error_code", "message", "output_path", "outputs"}


@dataclass(frozen=True)
class OperationResult:
    """Resultado inmutable y unificado de cualquier operación de DocForge."""

    ok: bool
    output_path: Optional[str] = None
    outputs: Optional[List[str]] = None
    error_code: Optional[str] = None
    message: Optional[str] = None
    meta: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def success(
        cls,
        output_path: Optional[str] = None,
        outputs: Optional[List[str]] = None,
        message: Optional[str] = None,
        **meta: Any,
    ) -> "OperationResult":
        """Construye un resultado exitoso."""
        return cls(
            ok=True,
            output_path=output_path,
            outputs=outputs,
            error_code=ErrorCode.OK.value,
            message=message,
            meta=dict(meta),
        )

    @classmethod
    def failure(
        cls,
        error_code: ErrorCode | str,
        message: str,
        **meta: Any,
    ) -> "OperationResult":
        """Construye un resultado fallido con código estandarizado."""
        code = error_code.value if isinstance(error_code, ErrorCode) else str(error_code)
        return cls(
            ok=False,
            output_path=None,
            outputs=None,
            error_code=code,
            message=message,
            meta=dict(meta),
        )

    def to_api_dict(self) -> Dict[str, Any]:
        """Serializa el resultado garantizando compatibilidad con PyWebView y API HTTP."""
        payload: Dict[str, Any] = {
            "status": "ok" if self.ok else "error",
            "ok": self.ok,
            "success": self.ok,
            "error_code": self.error_code
            or (ErrorCode.OK.value if self.ok else ErrorCode.PROCESSING_ERROR.value),
        }
        if self.message is not None:
            payload["message"] = self.message
        if self.output_path is not None:
            payload["output_path"] = self.output_path
        if self.outputs is not None:
            payload["outputs"] = self.outputs

        for key, value in self.meta.items():
            if key not in _CORE_KEYS:
                payload[key] = value
        return payload
