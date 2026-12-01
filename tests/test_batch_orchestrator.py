import tempfile
import unittest
from pathlib import Path

from core.base import ConversionResult
from core.services.batch_orchestrator import BatchOrchestrator
from core.services.output_router import OutputRouter


class _FakeManager:
    def __init__(self, fail_names=None):
        self.fail_names = set(fail_names or [])

    def convert_file(self, input_path, target_format, output_path=None, **kwargs):
        in_p = Path(input_path)
        if in_p.name in self.fail_names:
            return ConversionResult(success=False, error_message="Fallo simulado", elapsed_seconds=0.01)
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_bytes(b"converted")
        return ConversionResult(success=True, output_path=out_p, elapsed_seconds=0.01)


class TestBatchOrchestrator(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.docs_dir = Path(self.tmp.name) / "Documents"
        self.src_dir = Path(self.tmp.name) / "src"
        self.docs_dir.mkdir(parents=True, exist_ok=True)
        self.src_dir.mkdir(parents=True, exist_ok=True)
        self.router = OutputRouter(documents_resolver=lambda: self.docs_dir)

    def tearDown(self):
        self.tmp.cleanup()

    def test_batch_120_files_without_collisions(self):
        files = []
        for i in range(120):
            # Crear 2 subcarpetas con nombres repetidos para validar deduplicación
            sub = self.src_dir / f"folder_{i % 2}"
            sub.mkdir(exist_ok=True)
            f = sub / f"img_{i % 60}.png"
            f.write_bytes(b"png")
            files.append(str(f))

        orch = BatchOrchestrator(_FakeManager(), router=self.router)
        progress_calls = []

        summary = orch.run_batch(
            file_paths=files,
            target_format="jpg",
            settings={"default_output_dir": None, "organize_by_format": True},
            progress_cb=lambda c, t, n: progress_calls.append((c, t, n)),
        )

        self.assertEqual(summary["total"], 120)
        self.assertEqual(summary["completed"], 120)
        self.assertEqual(summary["failed"], 0)
        out_files = list((self.docs_dir / "DocForge" / "jpg").glob("*.jpg"))
        self.assertEqual(len(out_files), 120)
        self.assertGreaterEqual(len(progress_calls), 1)
        self.assertEqual(progress_calls[-1][0], 120)

    def test_cooperative_cancellation_stops_remaining_items(self):
        files = []
        for i in range(10):
            f = self.src_dir / f"doc_{i}.docx"
            f.write_bytes(b"docx")
            files.append(str(f))

        orch = BatchOrchestrator(_FakeManager(), router=self.router)

        def cancel_after_first(curr, total, name):
            if curr >= 1:
                orch.cancel()

        # Simular conversión directa sin COM real usando extensión .png para pool rápido
        pngs = []
        for i in range(25):
            f = self.src_dir / f"p_{i}.png"
            f.write_bytes(b"png")
            pngs.append(str(f))

        summary = orch.run_batch(
            file_paths=pngs,
            target_format="webp",
            settings={"default_output_dir": None},
            progress_cb=cancel_after_first,
        )
        self.assertTrue(summary["cancelled"])
        self.assertLessEqual(summary["completed"], 25)

    def test_partial_failure_does_not_abort_batch(self):
        f1 = self.src_dir / "ok.png"
        f2 = self.src_dir / "bad.png"
        f1.write_bytes(b"1")
        f2.write_bytes(b"2")

        orch = BatchOrchestrator(_FakeManager(fail_names={"bad.png"}), router=self.router)
        summary = orch.run_batch([str(f1), str(f2)], "jpg")
        self.assertEqual(summary["completed"], 1)
        self.assertEqual(summary["failed"], 1)

    def test_com_queue_and_multipage_directory_output(self):
        class _ComAndDirManager:
            def convert_file(self, input_path, target_format, output_path=None, **kwargs):
                in_p = Path(input_path)
                out_p = Path(output_path)
                if in_p.suffix.lower() == ".pdf" and target_format == "png":
                    pages_dir = out_p.parent / f"{out_p.stem}_pages"
                    pages_dir.mkdir(parents=True, exist_ok=True)
                    (pages_dir / f"{in_p.stem}_page_1.png").write_bytes(b"p1")
                    (pages_dir / f"{in_p.stem}_page_2.png").write_bytes(b"p2")
                    return ConversionResult(success=True, output_path=pages_dir, elapsed_seconds=0.01)
                if in_p.name == "fail.docx":
                    return ConversionResult(success=False, error_message="COM fail", elapsed_seconds=0.01)
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_bytes(b"pdf")
                return ConversionResult(success=True, output_path=out_p, elapsed_seconds=0.01)

        d1 = self.src_dir / "ok.docx"
        d2 = self.src_dir / "fail.docx"
        p1 = self.src_dir / "multi.pdf"
        d1.write_bytes(b"d1")
        d2.write_bytes(b"d2")
        p1.write_bytes(b"p1")

        orch = BatchOrchestrator(_ComAndDirManager(), router=self.router)
        summary = orch.run_batch([str(d1), str(d2)], "pdf", settings={"default_output_dir": None})
        self.assertEqual(summary["completed"], 1)
        self.assertEqual(summary["failed"], 1)

        summary_png = orch.run_batch([str(p1)], "png", settings={"default_output_dir": None})
        self.assertEqual(summary_png["completed"], 1)
        self.assertEqual(len(summary_png["results"][0]["outputs"]), 2)

    def test_com_queue_timeout_marks_item_failed_and_continues(self):
        import time as _time
        from unittest.mock import patch

        class _SlowComManager:
            def convert_file(self, input_path, target_format, output_path=None, **kwargs):
                in_p = Path(input_path)
                if in_p.name == "hang.docx":
                    _time.sleep(0.08)
                out_p = Path(output_path)
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_bytes(b"pdf")
                return ConversionResult(success=True, output_path=out_p, elapsed_seconds=0.01)

        f_hang = self.src_dir / "hang.docx"
        f_ok = self.src_dir / "ok.docx"
        f_hang.write_bytes(b"1")
        f_ok.write_bytes(b"2")

        orch = BatchOrchestrator(_SlowComManager(), router=self.router)
        with patch("core.services.batch_orchestrator._COM_ITEM_TIMEOUT_SECONDS", 0.05):
            summary = orch.run_batch([str(f_hang), str(f_ok)], "pdf", settings={"default_output_dir": None})
        self.assertEqual(summary["total"], 2)
        self.assertEqual(summary["failed"], 1)
        self.assertEqual(summary["completed"], 1)


if __name__ == "__main__":
    unittest.main()
