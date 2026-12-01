import json
import tempfile
import unittest
from pathlib import Path

from core.settings import DEFAULT_SETTINGS, SettingsManager


class TestSettingsMigration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_migrates_legacy_archiveconverter_settings_preserving_original(self):
        legacy_path = self.base / "ArchiveConverter" / "settings.json"
        new_path = self.base / "DocForge" / "settings.json"
        legacy_path.parent.mkdir(parents=True, exist_ok=True)
        legacy_path.write_text(
            json.dumps({"theme": "light", "default_output_dir": "D:\\Salidas"}),
            encoding="utf-8",
        )

        loaded = SettingsManager.load(path=new_path, legacy_path=legacy_path)
        self.assertEqual(loaded["theme"], "light")
        self.assertEqual(loaded["default_output_dir"], "D:\\Salidas")
        self.assertTrue(loaded["organize_by_format"])
        self.assertTrue(new_path.is_file())
        # El archivo previo se conserva intacto para rollback
        self.assertTrue(legacy_path.is_file())

    def test_corrupt_legacy_settings_falls_back_to_defaults(self):
        legacy_path = self.base / "ArchiveConverter" / "settings.json"
        new_path = self.base / "DocForge" / "settings.json"
        legacy_path.parent.mkdir(parents=True, exist_ok=True)
        legacy_path.write_text("{corrupt json", encoding="utf-8")

        loaded = SettingsManager.load(path=new_path, legacy_path=legacy_path)
        self.assertEqual(loaded, DEFAULT_SETTINGS)


if __name__ == "__main__":
    unittest.main()
