"""Pruebas del servidor HTTP+JSON local (127.0.0.1) y del subcomando CLI 'main.py serve'."""

import json
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import pymupdf
from PIL import Image

from core.server import LocalAPIServer
from core.services.app_service import DocForgeService
from core.settings import SettingsManager


class TestLocalAPIServer(unittest.TestCase):
    def setUp(self):
        self.tmp_obj = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp_obj.name)
        self.cfg_path = self.tmp_dir / "settings.json"
        self.out_dir = self.tmp_dir / "DocForgeOut"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        SettingsManager.save({"default_output_dir": str(self.out_dir)}, path=self.cfg_path)

        self.service = DocForgeService(
            settings_loader=lambda: SettingsManager.load(path=self.cfg_path),
            settings_saver=lambda updates: SettingsManager.save(updates, path=self.cfg_path),
        )
        self.server = LocalAPIServer(service=self.service, host="127.0.0.1", port=0)
        self.handshake = self.server.start()
        self.base_url = f"http://127.0.0.1:{self.handshake['port']}"
        self.token = self.handshake["token"]

        self.sample_png = self.tmp_dir / "img.png"
        Image.new("RGBA", (32, 32), (0, 180, 255, 255)).save(self.sample_png)
        self.sample_pdf = self.tmp_dir / "doc.pdf"
        with pymupdf.open() as doc:
            doc.new_page().insert_text((50, 50), "DocForge HTTP test")
            doc.save(str(self.sample_pdf))

    def tearDown(self):
        self.server.stop(shutdown_workers=False)
        self.tmp_obj.cleanup()

    def _req(self, method: str, path: str, body=None, token=None, headers=None):
        hdrs = dict(headers or {})
        if token:
            hdrs["Authorization"] = f"Bearer {token}"
        raw = None
        if body is not None:
            if isinstance(body, bytes):
                raw = body
            else:
                raw = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(f"{self.base_url}{path}", data=raw, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = resp.read().decode("utf-8")
                return resp.status, dict(resp.headers), json.loads(data) if data else None
        except urllib.error.HTTPError as err:
            data = err.read().decode("utf-8")
            return err.code, dict(err.headers), json.loads(data) if data else None

    def test_rejects_non_loopback_host(self):
        with self.assertRaises(ValueError):
            LocalAPIServer(host="0.0.0.0")

    def test_health_auth_and_cors(self):
        code, _hdrs, data = self._req("GET", "/health")
        self.assertEqual(code, 200)
        self.assertTrue(data["ok"])

        # Sin token o token inválido -> 401
        self.assertEqual(self._req("GET", "/v1/info")[0], 401)
        self.assertEqual(self._req("GET", "/v1/info", token="wrong-token")[0], 401)

        # Token válido + origen Tauri permitido
        code, hdrs, info = self._req(
            "GET", "/v1/info", token=self.token, headers={"Origin": "tauri://localhost"}
        )
        self.assertEqual(code, 200)
        self.assertIn("version", info)
        self.assertEqual(hdrs.get("Access-Control-Allow-Origin"), "tauri://localhost")

        # Origen no permitido -> sin header CORS
        code, hdrs_bad, _ = self._req(
            "GET", "/v1/info", token=self.token, headers={"Origin": "https://evil.example"}
        )
        self.assertEqual(code, 200)
        self.assertIsNone(hdrs_bad.get("Access-Control-Allow-Origin"))

    def test_settings_files_convert_pdf_and_history_endpoints(self):
        code, _, settings = self._req("GET", "/v1/settings", token=self.token)
        self.assertEqual(code, 200)
        self.assertEqual(settings["default_output_dir"], str(self.out_dir))

        code, _, updated = self._req("PATCH", "/v1/settings", body={"max_threads": 2}, token=self.token)
        self.assertEqual(code, 200)
        self.assertEqual(updated["max_threads"], 2)

        code, _, preview = self._req("GET", "/v1/output-preview", token=self.token)
        self.assertEqual(code, 200)
        self.assertEqual(preview["base_dir"], str(self.out_dir))

        code, _, inspected = self._req(
            "POST", "/v1/files/inspect", body={"paths": [str(self.sample_png)]}, token=self.token
        )
        self.assertEqual(code, 200)
        self.assertEqual(inspected[0]["name"], "img.png")

        # Conversión real PNG -> JPG
        code, _, conv = self._req(
            "POST",
            "/v1/convert/file",
            body={"file_path": str(self.sample_png), "target_format": "jpg"},
            token=self.token,
        )
        self.assertEqual(code, 200)
        self.assertEqual(conv["status"], "ok")
        self.assertTrue(Path(conv["output_path"]).is_file())

        # Marca de agua real PDF
        code, _, wm = self._req(
            "POST",
            "/v1/pdf/watermark",
            body={"file_path": str(self.sample_pdf), "text": "HTTP-OK"},
            token=self.token,
        )
        self.assertEqual(code, 200)
        self.assertEqual(wm["status"], "ok")
        self.assertTrue(Path(wm["output_path"]).is_file())

        # Rango PDF inválido -> error controlado
        code, _, bad_split = self._req(
            "POST",
            "/v1/pdf/split",
            body={"file_path": str(self.sample_pdf), "mode": "range", "page_range": "1-2-3"},
            token=self.token,
        )
        self.assertEqual(code, 200)
        self.assertEqual(bad_split["status"], "error")

        # Historial y borrado
        code, _, hist = self._req("GET", "/v1/history", token=self.token)
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(hist), 2)
        self.assertEqual(self._req("DELETE", "/v1/history", token=self.token)[0], 200)
        self.assertEqual(self._req("GET", "/v1/history", token=self.token)[2], [])

    def test_rejects_bad_json_and_oversized_payload(self):
        code, _, _ = self._req("POST", "/v1/files/inspect", body=b"{not-json", token=self.token)
        self.assertEqual(code, 400)

        huge = b"{" + (b"a" * 1_100_000) + b"}"
        code, _, _ = self._req("POST", "/v1/files/inspect", body=huge, token=self.token)
        self.assertEqual(code, 413)

    def test_cli_serve_subcommand_handshake_and_shutdown(self):
        proc = subprocess.Popen(
            [sys.executable, "main.py", "serve", "--port", "0"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            line = proc.stdout.readline().strip()
            self.assertTrue(line, msg="El subcomando serve no imprimió handshake JSON")
            info = json.loads(line)
            url = f"http://{info['host']}:{info['port']}"
            with urllib.request.urlopen(f"{url}/health", timeout=5) as resp:
                self.assertEqual(resp.status, 200)

            shut_req = urllib.request.Request(
                f"{url}/v1/shutdown",
                data=b"{}",
                headers={
                    "Authorization": f"Bearer {info['token']}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(shut_req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)

            exit_code = proc.wait(timeout=5)
            self.assertEqual(exit_code, 0)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=2)


if __name__ == "__main__":
    unittest.main()
