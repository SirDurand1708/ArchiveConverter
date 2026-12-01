import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.services.output_router import OutputRouter


class TestOutputRouter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.docs_dir = Path(self.tmp.name) / "Documents"
        self.docs_dir.mkdir(parents=True, exist_ok=True)
        self.router = OutputRouter(documents_resolver=lambda: self.docs_dir)

    def tearDown(self):
        self.tmp.cleanup()

    def test_default_base_dir_resolves_to_documents_docforge(self):
        base = self.router.get_base_output_dir({"default_output_dir": None})
        self.assertEqual(base, self.docs_dir / "DocForge")

    def test_custom_base_dir_does_not_nest_docforge(self):
        custom = Path(self.tmp.name) / "Salidas"
        base = self.router.get_base_output_dir({"default_output_dir": str(custom)})
        self.assertEqual(base, custom)

    def test_conversion_routing_organize_by_format_true_and_false(self):
        in_file = Path(self.tmp.name) / "reporte.docx"
        out_org = self.router.resolve_conversion_path(
            in_file, "pdf", {"default_output_dir": None, "organize_by_format": True}
        )
        self.assertEqual(out_org, self.docs_dir / "DocForge" / "pdf" / "reporte.pdf")

        out_flat = self.router.resolve_conversion_path(
            in_file, "pdf", {"default_output_dir": None, "organize_by_format": False}
        )
        self.assertEqual(out_flat, self.docs_dir / "DocForge" / "reporte.pdf")

    def test_pdf_tool_routing_and_batch_subdir(self):
        in_file = Path(self.tmp.name) / "contrato.pdf"
        out_p = self.router.resolve_pdf_tool_path(in_file, "compress", "comprimido", ".pdf")
        self.assertEqual(out_p, self.docs_dir / "DocForge" / "pdf-tools" / "contrato_comprimido.pdf")

        sub1 = self.router.resolve_batch_subdir("contrato_paginas", category="pdf-tools")
        sub2 = self.router.resolve_batch_subdir("contrato_paginas", category="pdf-tools")
        self.assertNotEqual(sub1, sub2)
        self.assertTrue(sub1.is_dir())
        self.assertTrue(sub2.is_dir())

    def test_collision_deduplication_and_max_path_truncation(self):
        long_stem = "a" * 260
        in_file = Path(self.tmp.name) / f"{long_stem}.png"
        p1 = self.router.resolve_conversion_path(in_file, "jpg", {"organize_by_format": True})
        self.assertLessEqual(len(str(p1)), 220)
        p1.write_bytes(b"1")

        p2 = self.router.resolve_conversion_path(in_file, "jpg", {"organize_by_format": True})
        self.assertNotEqual(p1, p2)
        self.assertIn(" (1)", p2.name)

    def test_target_format_whitelist_blocks_traversal(self):
        with self.assertRaises(ValueError):
            self.router.validate_format("../../windows")
        with self.assertRaises(ValueError):
            self.router.validate_format("exe")

    def test_commit_staged_file_retries_on_permission_error(self):
        staged = self.router.create_staging_path("job1", "doc", ".pdf")
        staged.write_bytes(b"pdf-bytes")
        final_dir = self.docs_dir / "DocForge" / "pdf"

        calls = {"n": 0}
        real_replace = __import__("os").replace

        def flaky_replace(src, dst):
            calls["n"] += 1
            if calls["n"] < 2:
                raise PermissionError("OneDrive lock")
            return real_replace(src, dst)

        with patch("core.services.output_router.os.replace", side_effect=flaky_replace):
            dest = self.router.commit_staged_file(staged, final_dir, "doc", ".pdf")
        self.assertTrue(dest.is_file())
        self.assertEqual(calls["n"], 2)


if __name__ == "__main__":
    unittest.main()
