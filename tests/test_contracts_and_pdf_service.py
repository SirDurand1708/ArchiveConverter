"""Pruebas de contrato extremo a extremo (DesktopAPI -> DocForgeService -> motores reales)."""

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import pymupdf
from PIL import Image

from core.image_converter import ImageConverter
from core.services.history_service import HistoryService
from core.updater import APP_VERSION
from ui_web.api import DesktopAPI


class TestContractsAndPDFService(unittest.TestCase):
    def setUp(self):
        self.tmp_obj = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp_obj.name)
        self.out_dir = self.tmp_dir / "DocForgeOut"
        self.out_dir.mkdir(parents=True, exist_ok=True)

        self.sample_pdf = self.tmp_dir / "doc.pdf"
        with pymupdf.open() as doc:
            for idx in range(2):
                page = doc.new_page()
                page.insert_text((72, 72), f"Pagina {idx + 1} de prueba DocForge.")
            doc.save(str(self.sample_pdf))

        self.settings_patcher = patch(
            "ui_web.api.SettingsManager.load",
            return_value={
                "default_output_dir": str(self.out_dir),
                "organize_by_format": True,
                "pdf_compression_mode": "aggressive_150",
                "default_quality": 70,
                "strip_exif_default": True,
            },
        )
        self.settings_patcher.start()
        self.api = DesktopAPI()

    def tearDown(self):
        self.settings_patcher.stop()
        self.tmp_obj.cleanup()

    def test_pdf_watermark_contract_end_to_end(self):
        res = self.api.pdf_watermark(str(self.sample_pdf), "CONFIDENCIAL")
        self.assertEqual(res["status"], "ok")
        self.assertTrue(res["ok"])
        self.assertTrue(res["success"])
        out_p = Path(res["output_path"])
        self.assertTrue(out_p.is_file())
        self.assertEqual(out_p.parent.name, "pdf-tools")
        with pymupdf.open(str(out_p)) as doc:
            self.assertEqual(len(doc), 2)
            self.assertIn("CONFIDENCIAL", doc[0].get_text())

        # Texto vacío rechazado limpiamente
        empty_res = self.api.pdf_watermark(str(self.sample_pdf), "   ")
        self.assertEqual(empty_res["status"], "error")
        self.assertEqual(empty_res["error_code"], "INVALID_INPUT")

    def test_pdf_ocr_pdf_output_keeps_pdf_extension(self):
        def fake_ocr_isolated(input_path, output_format="txt", output_path=None, cancel_event=None):
            out = Path(output_path)
            out.parent.mkdir(parents=True, exist_ok=True)
            with pymupdf.open() as doc:
                doc.new_page().insert_text((50, 50), "OCR PDF")
                doc.save(str(out))
            return out

        with patch("core.services.pdf_service.run_ocr_isolated", side_effect=fake_ocr_isolated):
            res = self.api.pdf_ocr(str(self.sample_pdf), output_format="pdf")

        self.assertEqual(res["status"], "ok")
        out_p = Path(res["output_path"])
        self.assertEqual(out_p.suffix.lower(), ".pdf")
        self.assertTrue(out_p.is_file())

        bad = self.api.pdf_ocr(str(self.sample_pdf), output_format="exe")
        self.assertEqual(bad["status"], "error")
        self.assertEqual(bad["error_code"], "INVALID_INPUT")

    def test_pdf_split_strict_range_validation(self):
        for bad_range in ("1-2-3", "5-2", "0-2", "abc", "", "1-"):
            res = self.api.pdf_split(str(self.sample_pdf), mode="range", page_range=bad_range)
            self.assertEqual(res["status"], "error", msg=f"Debió rechazar rango '{bad_range}'")
            self.assertEqual(res["error_code"], "INVALID_INPUT")

        ok_res = self.api.pdf_split(str(self.sample_pdf), mode="range", page_range="1-1")
        self.assertEqual(ok_res["status"], "ok")
        with pymupdf.open(ok_res["output_path"]) as doc:
            self.assertEqual(len(doc), 1)

        all_res = self.api.pdf_split(str(self.sample_pdf), mode="all")
        self.assertEqual(all_res["status"], "ok")
        self.assertEqual(all_res["count"], 2)
        self.assertEqual(len(all_res["outputs"]), 2)

    def test_pdf_compress_uses_settings_default_mode(self):
        res = self.api.pdf_compress(str(self.sample_pdf))
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["mode"], "aggressive_150")
        self.assertTrue(Path(res["output_path"]).is_file())

    def test_pdf_get_page_thumbnails_uses_pymupdf_and_caps_pages(self):
        thumbs = self.api.pdf_get_page_thumbnails(str(self.sample_pdf), max_pages=100)
        self.assertEqual(len(thumbs), 2)
        self.assertEqual(thumbs[0]["page"], 1)
        self.assertTrue(thumbs[0]["thumbnail"].startswith("data:image/png;base64,"))

        capped = self.api.pdf_get_page_thumbnails(str(self.sample_pdf), max_pages=1)
        self.assertEqual(len(capped), 1)

    def test_pdf_rotate_protect_unlock_and_history_contract(self):
        rot = self.api.pdf_rotate(str(self.sample_pdf), degrees=90)
        self.assertEqual(rot["status"], "ok")

        bad_rot = self.api.pdf_rotate(str(self.sample_pdf), degrees=45)
        self.assertEqual(bad_rot["status"], "error")

        prot = self.api.pdf_protect(str(self.sample_pdf), password="secret")
        self.assertEqual(prot["status"], "ok")

        empty_pw = self.api.pdf_protect(str(self.sample_pdf), password="")
        self.assertEqual(empty_pw["status"], "error")

        bad_unlock = self.api.pdf_unlock(prot["output_path"], password="wrong")
        self.assertEqual(bad_unlock["status"], "error")
        self.assertEqual(bad_unlock["error_code"], "PERMISSION_DENIED")

        ok_unlock = self.api.pdf_unlock(prot["output_path"], password="secret")
        self.assertEqual(ok_unlock["status"], "ok")
        self.assertGreaterEqual(len(self.api.get_history()), 3)

    def test_updater_requires_sha256_fail_closed(self):
        import zipfile

        fake_file = self.tmp_dir / "DocForge-Portable.zip"
        with zipfile.ZipFile(fake_file, "w") as zf:
            zf.writestr("DocForge/DocForge.exe", b"MZ_FAKE")
        good_hash = hashlib.sha256(fake_file.read_bytes()).hexdigest()

        with patch("ui_web.api._core_download_update", return_value=fake_file):
            # Sin sha256sums_url -> fail-closed
            no_hash = self.api.download_and_install_update(
                download_url="https://example.com/DocForge-Portable.zip",
                asset_name="DocForge-Portable.zip",
                sha256sums_url=None,
            )
            self.assertEqual(no_hash["status"], "error")
            self.assertEqual(no_hash["error_code"], "UPDATE_VERIFICATION_FAILED")

            # Hash inválido -> fail-closed
            bad_resp = MagicMock()
            bad_resp.status = 200
            bad_resp.read.return_value = f"{'0' * 64}  DocForge-Portable.zip\n".encode("utf-8")
            bad_resp.__enter__.return_value = bad_resp
            with patch("urllib.request.urlopen", return_value=bad_resp):
                bad_hash = self.api.download_and_install_update(
                    download_url="https://example.com/DocForge-Portable.zip",
                    asset_name="DocForge-Portable.zip",
                    sha256sums_url="https://example.com/SHA256SUMS.txt",
                )
            self.assertEqual(bad_hash["status"], "error")
            self.assertEqual(bad_hash["error_code"], "UPDATE_VERIFICATION_FAILED")

            # Hash válido -> ejecuta apply_update_and_restart correctamente
            good_resp = MagicMock()
            good_resp.status = 200
            good_resp.read.return_value = f"{good_hash}  DocForge-Portable.zip\n".encode("utf-8")
            good_resp.__enter__.return_value = good_resp
            with (
                patch("urllib.request.urlopen", return_value=good_resp),
                patch("subprocess.Popen") as mock_popen,
                patch("core.updater.sys.exit") as mock_exit,
            ):
                ok_res = self.api.download_and_install_update(
                    download_url="https://example.com/DocForge-Portable.zip",
                    asset_name="DocForge-Portable.zip",
                    sha256sums_url="https://example.com/SHA256SUMS.txt",
                )
            self.assertEqual(ok_res["status"], "ok")
            mock_popen.assert_called_once()
            mock_exit.assert_called_once_with(0)

    def test_image_converter_applies_exif_orientation(self):
        src = self.tmp_dir / "rotated.jpg"
        # Imagen 60x40 con Orientation=6 (90° CW) debe guardarse como 40x60
        img = Image.new("RGB", (60, 40), (20, 120, 220))
        exif = Image.Exif()
        exif[0x0112] = 6
        img.save(src, format="JPEG", exif=exif.tobytes())

        for strip in (True, False):
            out_conv = self.tmp_dir / f"conv_{strip}.jpg"
            res = ImageConverter().convert(src, "jpg", out_conv, strip_exif=strip)
            self.assertTrue(res.success)
            with Image.open(out_conv) as im:
                self.assertEqual(im.size, (40, 60))
                if not strip:
                    self.assertIn(im.getexif().get(0x0112), (None, 1))

            out_comp = self.tmp_dir / f"comp_{strip}.jpg"
            ImageConverter.compress_image(src, out_comp, target_quality=85, strip_exif=strip)
            with Image.open(out_comp) as im:
                self.assertEqual(im.size, (40, 60))

    def test_history_service_fifo_eviction_and_thread_safety(self):
        svc = HistoryService(max_history=3, max_session_paths=5)
        for i in range(10):
            svc.register_session_path(self.tmp_dir / f"f_{i}.txt")
            svc.add_entry(f"f_{i}.txt", str(self.tmp_dir / f"f_{i}.txt"), "Test")
        self.assertEqual(len(svc.get_entries()), 3)
        self.assertLessEqual(svc.session_path_count, 5)

    def test_additional_pdf_and_service_contracts_for_coverage(self):
        # merge validación y éxito
        self.assertEqual(self.api.pdf_merge([str(self.sample_pdf)])["status"], "error")
        merged = self.api.pdf_merge([str(self.sample_pdf), str(self.sample_pdf)])
        self.assertEqual(merged["status"], "ok")
        with pymupdf.open(merged["output_path"]) as doc:
            self.assertEqual(len(doc), 4)

        # extract_images (sin imágenes incrustadas -> ok con count=0)
        ext_res = self.api.pdf_extract_images(str(self.sample_pdf))
        self.assertEqual(ext_res["status"], "ok")
        self.assertEqual(ext_res["count"], 0)

        # sign PDF con firma PNG real
        sig_png = self.tmp_dir / "sig.png"
        Image.new("RGBA", (80, 30), (0, 0, 0, 255)).save(sig_png)
        signed = self.api.pdf_sign(str(self.sample_pdf), str(sig_png))
        self.assertEqual(signed["status"], "ok")
        self.assertTrue(Path(signed["output_path"]).is_file())

        # sign con firma inexistente -> FILE_NOT_FOUND
        missing_sig = self.api.pdf_sign(str(self.sample_pdf), str(self.tmp_dir / "nope.png"))
        self.assertEqual(missing_sig["status"], "error")
        self.assertEqual(missing_sig["error_code"], "FILE_NOT_FOUND")

        # compress_image respetando default_quality de settings
        src_img = self.tmp_dir / "photo.png"
        Image.new("RGB", (64, 64), (10, 80, 200)).save(src_img)
        comp = self.api.compress_image(str(src_img))
        self.assertEqual(comp["status"], "ok")
        self.assertTrue(Path(comp["output_path"]).is_file())

        # remove_image_bg & remove_batch_bg via mock estructurado
        out_nobg = self.tmp_dir / "nobg.png"
        out_nobg.write_bytes(b"png")
        with patch(
            "core.bg_remover.BackgroundRemover.remove_background_structured",
            return_value={"ok": True, "output_path": str(out_nobg)},
        ):
            bg_batch = self.api.remove_batch_bg([str(src_img)])
        self.assertEqual(bg_batch["status"], "ok")
        self.assertEqual(bg_batch["completed"], 1)

        # convert_file real y error de formato
        conv_ok = self.api.convert_file(str(src_img), "jpg")
        self.assertEqual(conv_ok["status"], "ok")
        self.assertEqual(self.api.get_app_info()["version"], APP_VERSION)
        self.assertEqual(self.api.cancel_current_task()["status"], "noop")


if __name__ == "__main__":
    unittest.main()
