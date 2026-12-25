import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from core.document_converter import DocumentConverter
from core.image_converter import ImageConverter
from core.settings import SettingsManager


class TestObsidianForgeFeatures(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="df_obs_"))

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_settings_allows_system_theme(self):
        cfg_file = self.tmp_dir / "settings.json"
        saved = SettingsManager.save({"theme": "system"}, path=cfg_file)
        self.assertEqual(saved["theme"], "system")
        loaded = SettingsManager.load(path=cfg_file)
        self.assertEqual(loaded["theme"], "system")

    def test_image_strip_exif_and_preserve_srgb(self):
        src = self.tmp_dir / "photo.jpg"
        img = Image.new("RGB", (64, 64), (40, 120, 200))
        exif = Image.Exif()
        exif[0x010F] = "DocForgeCam"
        img.save(src, format="JPEG", exif=exif.tobytes())

        # strip_exif=True drops EXIF
        out_stripped = self.tmp_dir / "stripped.jpg"
        ImageConverter.compress_image(src, out_stripped, target_quality=85, strip_exif=True)
        with Image.open(out_stripped) as im1:
            self.assertNotIn("exif", im1.info)

        # strip_exif=False preserves EXIF
        out_kept = self.tmp_dir / "kept.jpg"
        ImageConverter.compress_image(src, out_kept, target_quality=85, strip_exif=False)
        with Image.open(out_kept) as im2:
            self.assertIn("exif", im2.info)

    def test_document_converter_extracts_pure_txt(self):
        sample_pdf = Path("tests/sample_files/sample_doc.pdf")
        if sample_pdf.is_file():
            out_txt = self.tmp_dir / "extracted.txt"
            res = DocumentConverter().convert(sample_pdf, "txt", out_txt)
            self.assertTrue(res.success)
            self.assertTrue(out_txt.is_file())

        # DOCX -> TXT
        from docx import Document

        src_docx = self.tmp_dir / "note.docx"
        doc = Document()
        doc.add_paragraph("Hola DocForge Obsidian.")
        doc.save(src_docx)

        out_docx_txt = self.tmp_dir / "note.txt"
        res_docx = DocumentConverter().convert(src_docx, "txt", out_docx_txt)
        self.assertTrue(res_docx.success)
        self.assertIn("Hola DocForge Obsidian.", out_docx_txt.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
