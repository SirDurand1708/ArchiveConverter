import unittest
from pathlib import Path
from unittest.mock import patch

from ui_web.api import TEMP_FOLDER, DesktopAPI, cleanup_temp_files


class TestDesktopAPI(unittest.TestCase):
    def setUp(self):
        self.sample_dir = Path(__file__).parent / "sample_files"
        self.sample_dir.mkdir(parents=True, exist_ok=True)
        self.sample_img = self.sample_dir / "sample.png"
        if not self.sample_img.exists():
            from PIL import Image

            img = Image.new("RGBA", (100, 100), color=(255, 0, 0, 255))
            img.save(self.sample_img)

    def test_initial_file_none(self):
        api = DesktopAPI()
        self.assertIsNone(api.get_initial_file())

    def test_initial_file_valid(self):
        api = DesktopAPI(initial_file=str(self.sample_img))
        info = api.get_initial_file()
        self.assertIsNotNone(info)
        self.assertEqual(info["name"], "sample.png")
        self.assertIn("webp", info["targets"])

    def test_temp_cleanup_respects_recent_files(self):
        TEMP_FOLDER.mkdir(parents=True, exist_ok=True)
        test_file = TEMP_FOLDER / "test_temp_file.txt"
        test_file.write_text("temporary data")
        cleanup_temp_files()
        self.assertTrue(test_file.exists())
        test_file.unlink(missing_ok=True)

    def test_load_dropped_base64_removed(self):
        api = DesktopAPI()
        self.assertFalse(hasattr(api, "load_dropped_base64"))

    def test_open_file_blocks_unregistered_paths(self):
        api = DesktopAPI()
        res = api.open_file("C:\\Windows\\System32\\drivers\\etc\\hosts")
        self.assertEqual(res["status"], "error")

    def test_pdf_split_range_validation(self):
        api = DesktopAPI()
        sample_pdf = self.sample_dir / "sample_doc.pdf"
        res = api.pdf_split(str(sample_pdf), mode="range", page_range="abc-def")
        self.assertEqual(res["status"], "error")

    def test_session_history_management(self):
        api = DesktopAPI()
        self.assertEqual(len(api.get_history()), 0)
        api._add_history("test.docx", "C:/path/test.docx", "Conversión (DOCX)", 1.25)
        history = api.get_history()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["name"], "test.docx")
        api.clear_history()
        self.assertEqual(len(api.get_history()), 0)

    def test_lazy_thumbnail_and_batch_metadata(self):
        api = DesktopAPI()
        thumb = api.get_thumbnail(str(self.sample_img))
        self.assertIsNotNone(thumb)
        self.assertTrue(thumb.startswith("data:image/"))

        # Lotes de >5 archivos omiten miniatura síncrona
        details = api.load_files_from_paths([str(self.sample_img)] * 6)
        self.assertEqual(len(details), 6)
        self.assertIsNone(details[0]["thumbnail"])

        # Miniatura PDF y limpieza de caché
        pdf_path = self.sample_dir / "sample_doc.pdf"
        if pdf_path.exists():
            pdf_thumb = api.get_thumbnail(str(pdf_path))
            self.assertIsNotNone(pdf_thumb)
            self.assertTrue(pdf_thumb.startswith("data:image/png;base64,"))
        self.assertIsNone(api.get_thumbnail(str(self.sample_dir / "missing.png")))
        api._thumbnails.clear_cache()

    def test_resolved_output_preview_uses_settings(self):
        api = DesktopAPI()
        with patch(
            "ui_web.api.SettingsManager.load",
            return_value={"default_output_dir": None, "organize_by_format": True},
        ):
            preview = api.get_resolved_output_preview()
        self.assertTrue(preview["base_dir"].endswith("DocForge"))
        self.assertTrue(preview["pdf_tools"].endswith("pdf-tools"))


if __name__ == "__main__":
    unittest.main()
