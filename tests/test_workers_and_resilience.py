"""Pruebas reales de subprocesos aislados, crash handlers, archivos hostiles y afinidad STA."""

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path

from core.base import ConversionResult
from core.diagnostics import init_logging, shutdown_logging
from core.infra.crash_handler import install_global_crash_handlers, uninstall_global_crash_handlers
from core.infra.process_supervisor import IsolatedWorkerSupervisor, WorkerError
from core.pdf_tools import PDFToolkit
from core.services.batch_orchestrator import BatchOrchestrator
from core.services.output_router import OutputRouter


def _echo_or_misbehave_worker(req_q, res_q):
    """Worker top-level picklable para pruebas reales de timeout, crash y recuperación."""
    while True:
        task = req_q.get()
        if task is None:
            break
        cmd = task.get("cmd")
        if cmd == "echo":
            res_q.put({"ok": True, "val": task.get("val"), "pid": os.getpid()})
        elif cmd == "sleep":
            time.sleep(float(task.get("seconds", 2.0)))
            res_q.put({"ok": True})
        elif cmd == "crash":
            os._exit(139)


class TestWorkersAndResilience(unittest.TestCase):
    def setUp(self):
        self.tmp_obj = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp_obj.name)

    def tearDown(self):
        uninstall_global_crash_handlers()
        shutdown_logging()
        self.tmp_obj.cleanup()

    def test_supervisor_timeout_crash_cancel_ttl_and_recovery(self):
        sup = IsolatedWorkerSupervisor(
            name="test-worker",
            target=_echo_or_misbehave_worker,
            timeout_seconds=1.5,
            idle_ttl_seconds=0.6,
            poll_interval=0.05,
        )
        try:
            first = sup.call({"cmd": "echo", "val": 42})
            self.assertTrue(first["ok"])
            self.assertEqual(first["val"], 42)
            pid1 = first["pid"]

            # Crash abrupto del subproceso -> no mata pytest, y se recupera luego
            with self.assertRaises(WorkerError) as ctx_crash:
                sup.call({"cmd": "crash"})
            self.assertEqual(ctx_crash.exception.error_code, "WORKER_CRASHED")

            recovered = sup.call({"cmd": "echo", "val": 99})
            self.assertEqual(recovered["val"], 99)
            self.assertNotEqual(recovered["pid"], pid1)

            # Timeout duro -> liquida worker y se recupera
            with self.assertRaises(WorkerError) as ctx_to:
                sup.call({"cmd": "sleep", "seconds": 5.0}, timeout=0.4)
            self.assertEqual(ctx_to.exception.error_code, "WORKER_TIMEOUT")

            after_to = sup.call({"cmd": "echo", "val": 7})
            self.assertEqual(after_to["val"], 7)

            # Cancelación cooperativa -> liquida worker
            cancel_ev = threading.Event()
            timer = threading.Timer(0.15, cancel_ev.set)
            timer.start()
            try:
                with self.assertRaises(WorkerError) as ctx_cancel:
                    sup.call({"cmd": "sleep", "seconds": 5.0}, timeout=5.0, cancel_event=cancel_ev)
            finally:
                timer.cancel()
            self.assertEqual(ctx_cancel.exception.error_code, "CANCELLED")

            # TTL de inactividad cierra el worker automáticamente
            sup.call({"cmd": "echo", "val": 1})
            self.assertTrue(sup.is_running())
            time.sleep(1.0)
            self.assertFalse(sup.is_running())
        finally:
            sup.shutdown(graceful=False)

    def test_global_crash_handler_logs_thread_exception(self):
        log_path = self.tmp_dir / "logs" / "app.log"
        crash_path = self.tmp_dir / "logs" / "crash.log"
        init_logging(is_primary=True, log_path=log_path)
        install_global_crash_handlers(crash_log_path=crash_path)

        def boom():
            raise RuntimeError("Fallo simulado en C:\\Users\\alice\\Documents\\secreto.pdf")

        t = threading.Thread(target=boom, name="TestBoomThread")
        t.start()
        t.join(timeout=2.0)

        uninstall_global_crash_handlers()
        shutdown_logging()

        crash_text = crash_path.read_text(encoding="utf-8")
        self.assertIn("TestBoomThread", crash_text)
        self.assertIn("RuntimeError", crash_text)
        self.assertNotIn("secreto", crash_text)
        self.assertIn("<FILE.pdf>", crash_text)

    def test_hostile_files_handled_gracefully(self):
        bad_pdf = self.tmp_dir / "corrupt.pdf"
        bad_pdf.write_bytes(b"%PDF-1.4\nnot-really-a-pdf-truncated")
        with self.assertRaises(Exception):
            PDFToolkit.compress(bad_pdf, output_path=self.tmp_dir / "out.pdf")

        # Nombre Unicode y ruta larga en OutputRouter
        router = OutputRouter(documents_resolver=lambda: self.tmp_dir / "Docs")
        long_stem = "informe_ñandú_áéíóú_" * 15
        dest = router.resolve_conversion_path(self.tmp_dir / f"{long_stem}.png", "jpg")
        self.assertLessEqual(len(str(dest)), 225)
        self.assertEqual(dest.suffix, ".jpg")

    def test_batch_orchestrator_respects_max_threads_and_single_sta_thread(self):
        seen_threads = []

        class _ThreadTrackingManager:
            def convert_file(self, input_path, target_format, output_path=None, **kwargs):
                seen_threads.append(threading.get_ident())
                out_p = Path(output_path)
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_bytes(b"pdf")
                return ConversionResult(success=True, output_path=out_p, elapsed_seconds=0.01)

        self.assertEqual(BatchOrchestrator.compute_cpu_workers({"max_threads": 1}), 1)
        self.assertLessEqual(BatchOrchestrator.compute_cpu_workers({"max_threads": 2}), 2)

        files = []
        for idx in range(3):
            p = self.tmp_dir / f"sheet_{idx}.xlsx"
            p.write_bytes(b"xlsx")
            files.append(str(p))

        router = OutputRouter(documents_resolver=lambda: self.tmp_dir / "Docs")
        orch = BatchOrchestrator(_ThreadTrackingManager(), router=router)
        summary = orch.run_batch(files, "pdf", settings={"default_output_dir": None})
        self.assertEqual(summary["completed"], 3)
        # Los 3 ítems Office deben ejecutarse en el MISMO hilo STA
        self.assertEqual(len(set(seen_threads)), 1)


if __name__ == "__main__":
    unittest.main()
