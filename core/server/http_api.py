"""Servidor HTTP+JSON local sobre loopback (127.0.0.1) listo para Tauri u otros frontends."""

import hmac
import json
import logging
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Optional, Set

from core.contracts import ErrorCode, OperationResult
from core.services.app_service import DocForgeService
from core.updater import APP_VERSION

_logger = logging.getLogger("DocForge")
_ALLOWED_LOOPBACK_HOSTS = {"127.0.0.1", "localhost"}
_DEFAULT_ALLOWED_ORIGINS = {
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
}
MAX_BODY_BYTES = 1_048_576  # 1 MiB


class _DocForgeHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_cls: type[BaseHTTPRequestHandler],
        owner: "LocalAPIServer",
    ):
        self.owner = owner
        super().__init__(server_address, handler_cls)


class LocalAPIServer:
    """Expone DocForgeService sobre HTTP local con autenticación Bearer y CORS estricto."""

    def __init__(
        self,
        service: Optional[DocForgeService] = None,
        host: str = "127.0.0.1",
        port: int = 0,
        token: Optional[str] = None,
        allowed_origins: Optional[Set[str]] = None,
    ) -> None:
        normalized_host = (host or "").strip().lower()
        if normalized_host not in _ALLOWED_LOOPBACK_HOSTS:
            raise ValueError(
                f"Host no permitido '{host}'. Por seguridad el servidor solo admite loopback (127.0.0.1/localhost)."
            )
        self.host = normalized_host
        self.port = int(port)
        self.token = token or secrets.token_urlsafe(32)
        self.service = service or DocForgeService()
        self._custom_origins = set(allowed_origins or set())
        self._httpd: Optional[_DocForgeHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._stopped = threading.Event()

    def _allowed_origins(self) -> Set[str]:
        origins = set(_DEFAULT_ALLOWED_ORIGINS) | self._custom_origins
        if self._httpd is not None:
            actual_port = self._httpd.server_port
            origins.add(f"http://127.0.0.1:{actual_port}")
            origins.add(f"http://localhost:{actual_port}")
        return origins

    def _is_authorized(self, auth_header: Optional[str]) -> bool:
        if not auth_header or not auth_header.startswith("Bearer "):
            return False
        provided = auth_header[7:].strip()
        return hmac.compare_digest(provided, self.token)

    def _build_handler(self) -> type[BaseHTTPRequestHandler]:
        owner = self

        class _Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                _logger.debug("LocalAPI: " + format, *args)

            def _apply_cors(self) -> None:
                origin = self.headers.get("Origin")
                if origin and origin in owner._allowed_origins():
                    self.send_header("Access-Control-Allow-Origin", origin)
                    self.send_header("Vary", "Origin")
                    self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
                    self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")

            def _send_json(self, status_code: int, payload: Any) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status_code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self._apply_cors()
                self.end_headers()
                self.wfile.write(body)

            def _read_json_body(
                self,
            ) -> tuple[Optional[Dict[str, Any]], Optional[tuple[int, Dict[str, Any]]]]:
                raw_len = self.headers.get("Content-Length", "0")
                try:
                    content_len = int(raw_len)
                except ValueError:
                    return None, (
                        400,
                        OperationResult.failure(
                            ErrorCode.INVALID_INPUT, "Content-Length inválido."
                        ).to_api_dict(),
                    )
                if content_len < 0:
                    return None, (
                        400,
                        OperationResult.failure(
                            ErrorCode.INVALID_INPUT, "Content-Length negativo."
                        ).to_api_dict(),
                    )
                if content_len > MAX_BODY_BYTES:
                    return None, (
                        413,
                        OperationResult.failure(
                            ErrorCode.INVALID_INPUT,
                            f"El cuerpo excede el límite máximo de {MAX_BODY_BYTES} bytes.",
                        ).to_api_dict(),
                    )
                if content_len == 0:
                    return {}, None
                raw = self.rfile.read(content_len)
                try:
                    data = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return None, (
                        400,
                        OperationResult.failure(ErrorCode.INVALID_INPUT, "JSON malformado.").to_api_dict(),
                    )
                if not isinstance(data, dict):
                    return None, (
                        400,
                        OperationResult.failure(
                            ErrorCode.INVALID_INPUT, "Se esperaba un objeto JSON."
                        ).to_api_dict(),
                    )
                return data, None

            def _require_auth(self) -> bool:
                if owner._is_authorized(self.headers.get("Authorization")):
                    return True
                self._send_json(
                    401,
                    OperationResult.failure(
                        ErrorCode.PERMISSION_DENIED, "Token Bearer inválido o ausente."
                    ).to_api_dict(),
                )
                return False

            def _dispatch(self, method: str) -> None:
                path = self.path.split("?", 1)[0].rstrip("/") or "/"

                if method == "OPTIONS":
                    self.send_response(204)
                    self._apply_cors()
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return

                if method == "GET" and path == "/health":
                    self._send_json(200, {"ok": True, "service": "docforge", "version": APP_VERSION})
                    return

                if not self._require_auth():
                    return

                svc = owner.service
                try:
                    get_routes: Dict[str, Callable[[], Any]] = {
                        "/v1/info": svc.get_app_info,
                        "/v1/settings": svc.get_settings,
                        "/v1/output-preview": svc.get_resolved_output_preview,
                        "/v1/history": svc.get_history,
                        "/v1/ai/status": svc.check_ai_model_status,
                        "/v1/updates/check": svc.check_for_updates,
                    }
                    if method == "GET" and path in get_routes:
                        self._send_json(200, get_routes[path]())
                        return

                    if method == "DELETE" and path == "/v1/history":
                        self._send_json(200, {"ok": svc.clear_history()})
                        return

                    if method in ("POST", "PATCH"):
                        body, err = self._read_json_body()
                        if err is not None:
                            code, err_payload = err
                            self._send_json(code, err_payload)
                            return
                        data = body or {}

                        if method == "PATCH" and path == "/v1/settings":
                            self._send_json(200, svc.save_settings(data))
                            return

                        if method == "POST":
                            result = owner._handle_post(path, data)
                            if result is None:
                                self._send_json(
                                    404,
                                    OperationResult.failure(
                                        ErrorCode.INVALID_INPUT, f"Ruta no encontrada: {path}"
                                    ).to_api_dict(),
                                )
                                return
                            status_code, payload = result
                            self._send_json(status_code, payload)
                            return

                    self._send_json(
                        404,
                        OperationResult.failure(
                            ErrorCode.INVALID_INPUT, f"Ruta no encontrada: {method} {path}"
                        ).to_api_dict(),
                    )
                except Exception as exc:
                    _logger.error("Error interno en LocalAPIServer (%s %s): %s", method, path, exc)
                    self._send_json(
                        500,
                        OperationResult.failure(ErrorCode.INTERNAL_ERROR, str(exc)).to_api_dict(),
                    )

            def do_GET(self) -> None:
                self._dispatch("GET")

            def do_POST(self) -> None:
                self._dispatch("POST")

            def do_PATCH(self) -> None:
                self._dispatch("PATCH")

            def do_DELETE(self) -> None:
                self._dispatch("DELETE")

            def do_OPTIONS(self) -> None:
                self._dispatch("OPTIONS")

        return _Handler

    def _handle_post(self, path: str, data: Dict[str, Any]) -> Optional[tuple[int, Any]]:
        svc = self.service
        handlers: Dict[str, Callable[[Dict[str, Any]], Any]] = {
            "/v1/files/inspect": lambda d: svc.load_files_from_paths(list(d.get("paths") or [])),
            "/v1/files/expand": lambda d: {
                "paths": svc.expand_dropped_paths(list(d.get("paths") or []), recursive=d.get("recursive"))
            },
            "/v1/files/common-targets": lambda d: {
                "targets": svc.get_common_target_formats(list(d.get("paths") or []))
            },
            "/v1/files/thumbnail": lambda d: {"thumbnail": svc.get_thumbnail(str(d.get("path") or ""))},
            "/v1/convert/file": lambda d: svc.convert_file(
                file_path=str(d.get("file_path") or ""),
                target_format=str(d.get("target_format") or ""),
                output_dir=d.get("output_dir"),
                options=d.get("options"),
            ),
            "/v1/convert/batch": lambda d: svc.convert_batch(
                file_paths=list(d.get("file_paths") or []),
                target_format=str(d.get("target_format") or ""),
                output_dir=d.get("output_dir"),
                options=d.get("options"),
            ),
            "/v1/jobs/cancel": lambda d: svc.cancel_current_task(job_id=d.get("job_id")),
            "/v1/image/compress": lambda d: svc.compress_image(
                file_path=str(d.get("file_path") or ""),
                target_kb=d.get("target_kb"),
                quality=d.get("quality"),
                output_dir=d.get("output_dir"),
                strip_exif=d.get("strip_exif"),
                preserve_srgb=bool(d.get("preserve_srgb", True)),
            ),
            "/v1/image/remove-bg": lambda d: svc.remove_image_bg(
                file_path=str(d.get("file_path") or ""),
                output_dir=d.get("output_dir"),
            ),
            "/v1/image/remove-bg-batch": lambda d: svc.remove_batch_bg(
                file_paths=list(d.get("file_paths") or []),
                output_dir=d.get("output_dir"),
            ),
            "/v1/pdf/merge": lambda d: svc.pdf_merge(
                file_paths=list(d.get("file_paths") or []),
                output_dir=d.get("output_dir"),
            ),
            "/v1/pdf/split": lambda d: svc.pdf_split(
                file_path=str(d.get("file_path") or ""),
                mode=str(d.get("mode") or "all"),
                page_range=str(d.get("page_range") or ""),
            ),
            "/v1/pdf/compress": lambda d: svc.pdf_compress(
                file_path=str(d.get("file_path") or ""),
                mode=d.get("mode"),
            ),
            "/v1/pdf/extract-images": lambda d: svc.pdf_extract_images(
                file_path=str(d.get("file_path") or ""),
            ),
            "/v1/pdf/thumbnails": lambda d: {
                "thumbnails": svc.pdf_get_page_thumbnails(
                    file_path=str(d.get("file_path") or ""),
                    max_pages=int(d.get("max_pages", 24)),
                )
            },
            "/v1/pdf/rotate": lambda d: svc.pdf_rotate(
                file_path=str(d.get("file_path") or ""),
                degrees=int(d.get("degrees", 90)),
            ),
            "/v1/pdf/protect": lambda d: svc.pdf_protect(
                file_path=str(d.get("file_path") or ""),
                password=str(d.get("password") or ""),
            ),
            "/v1/pdf/unlock": lambda d: svc.pdf_unlock(
                file_path=str(d.get("file_path") or ""),
                password=str(d.get("password") or ""),
            ),
            "/v1/pdf/watermark": lambda d: svc.pdf_watermark(
                file_path=str(d.get("file_path") or ""),
                text=str(d.get("text") or ""),
            ),
            "/v1/pdf/sign": lambda d: svc.pdf_sign(
                file_path=str(d.get("file_path") or ""),
                signature_path=str(d.get("signature_path") or ""),
                page_num=int(d.get("page_num", -1)),
                position=str(d.get("position") or "bottom-right"),
            ),
            "/v1/pdf/ocr": lambda d: svc.pdf_ocr(
                file_path=str(d.get("file_path") or ""),
                output_format=str(d.get("output_format") or "txt"),
                output_dir=d.get("output_dir"),
            ),
            "/v1/diagnostics/export": lambda d: svc.export_diagnostic_report(output_dir=d.get("output_dir")),
            "/v1/updates/install": lambda d: svc.download_and_install_update(
                download_url=str(d.get("download_url") or ""),
                asset_name=d.get("asset_name"),
                sha256sums_url=d.get("sha256sums_url"),
            ),
        }

        if path == "/v1/shutdown":
            threading.Thread(target=self.stop, daemon=True, name="DocForge-HTTP-Shutdown").start()
            return (200, {"ok": True, "status": "shutting_down"})

        fn = handlers.get(path)
        if fn is None:
            return None
        return (200, fn(data))

    def start(self) -> Dict[str, Any]:
        if self._httpd is not None:
            return self.handshake_info()
        self._stopped.clear()
        handler_cls = self._build_handler()
        self._httpd = _DocForgeHTTPServer((self.host, self.port), handler_cls, owner=self)
        self.port = self._httpd.server_port
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            kwargs={"poll_interval": 0.2},
            daemon=True,
            name="DocForge-HTTP-Server",
        )
        self._thread.start()
        _logger.info("LocalAPIServer escuchando en http://%s:%d", self.host, self.port)
        return self.handshake_info()

    def handshake_info(self) -> Dict[str, Any]:
        return {
            "host": self.host,
            "port": self.port,
            "token": self.token,
            "pid": os.getpid(),
            "version": APP_VERSION,
        }

    def wait(self, timeout: Optional[float] = None) -> bool:
        return self._stopped.wait(timeout=timeout)

    def stop(self, shutdown_workers: bool = True) -> None:
        httpd = self._httpd
        thread = self._thread
        self._httpd = None
        self._thread = None
        if httpd is not None:
            try:
                httpd.shutdown()
            except Exception:
                pass
            try:
                httpd.server_close()
            except Exception:
                pass
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)
        if shutdown_workers:
            self.service.shutdown()
        self._stopped.set()
