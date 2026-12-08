"""Unit tests for savemanager.core. Run with: python -m pytest  (or unittest)."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from savemanager import core


class SaveManagerTests(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.save = self.tmp / "slot1.sav"
        self.save.write_bytes(b"HERO" + bytes([0, 0, 0, 100]) + b"gold=50")
        self.store = self.tmp / "backups"

    def tearDown(self):
        self._tmp.cleanup()

    def test_backup_creates_file_and_manifest(self):
        rec = core.backup(self.save, self.store, label="slot1")
        self.assertTrue(rec.path.is_file())
        self.assertEqual(rec.size_bytes, self.save.stat().st_size)
        self.assertTrue(core.verify(rec.path))

    def test_backup_rejects_missing_source(self):
        with self.assertRaises(core.SaveManagerError):
            core.backup(self.tmp / "nope.sav", self.store)

    def test_backup_rejects_bad_label(self):
        with self.assertRaises(core.SaveManagerError):
            core.backup(self.save, self.store, label="bad/label")

    def test_list_newest_first(self):
        core.backup(self.save, self.store, label="a")
        core.backup(self.save, self.store, label="b")
        records = core.list_backups(self.store)
        self.assertEqual(len(records), 2)
        self.assertGreaterEqual(records[0].created_utc, records[1].created_utc)

    def test_verify_detects_tampering(self):
        rec = core.backup(self.save, self.store, label="slot1")
        rec.path.write_bytes(b"tampered")
        self.assertFalse(core.verify(rec.path))

    def test_restore_roundtrip_and_refuses_bad_hash(self):
        rec = core.backup(self.save, self.store, label="slot1")
        target = self.tmp / "restored.sav"
        core.restore(rec.path, target)
        self.assertEqual(target.read_bytes(), self.save.read_bytes())
        rec.path.write_bytes(b"corrupt")
        with self.assertRaises(core.SaveManagerError):
            core.restore(rec.path, target)

    def test_prune_keeps_newest(self):
        for tag in ("a", "b", "c"):
            core.backup(self.save, self.store, label=tag)
        removed = core.prune(self.store, keep=1)
        self.assertEqual(len(removed), 2)
        self.assertEqual(len(core.list_backups(self.store)), 1)

    def test_diff_reports_changed_span(self):
        other = self.tmp / "slot1b.sav"
        other.write_bytes(b"HERO" + bytes([0, 0, 0, 200]) + b"gold=50")
        spans = core.diff_files(self.save, other)
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0]["offset"], 7)
        self.assertEqual(spans[0]["length"], 1)

    def test_diff_identical_is_empty(self):
        copy = self.tmp / "copy.sav"
        copy.write_bytes(self.save.read_bytes())
        self.assertEqual(core.diff_files(self.save, copy), [])


if __name__ == "__main__":
    unittest.main()
