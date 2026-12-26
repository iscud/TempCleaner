import os
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import cleaner
from cleaner import DAY, Category, State


class CleanerTest(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.base = Path(holder.name)
        self.root = self.base / "Temp"
        self.root.mkdir()
        self.category = Category("t", "t", [str(self.root)])
        patcher = mock.patch.object(cleaner, "_timestamp", lambda i: i.st_mtime)
        patcher.start()
        self.addCleanup(patcher.stop)

    def make(self, name, days=10, data=b"x" * 100):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        self.age(path, days)
        return path

    def age(self, path, days):
        when = time.time() - days * DAY
        while path != self.root:
            os.utime(path, (when, when))
            path = path.parent

    def clean(self, path):
        return cleaner.clean_unit(self.category, str(path), DAY)

    def test_old_is_deleted_and_recent_is_kept(self):
        old, new = self.make("old.tmp"), self.make("new.tmp", days=0)
        units = {Path(u.path).name: u for u in cleaner.scan(self.category, DAY).units}
        self.assertIs(units["old.tmp"].state, State.SAFE)
        self.assertIs(units["new.tmp"].state, State.RECENT)
        result = self.clean(old)
        self.clean(new)
        self.assertEqual((result.deleted, result.freed), (1, 100))
        self.assertFalse(old.exists())
        self.assertTrue(new.exists())

    def test_one_recent_file_keeps_whole_folder(self):
        old = self.make("app/sub/old.dat")
        self.make("app/new.dat", days=0)
        self.assertIs(self.clean(self.root / "app").state, State.RECENT)
        self.assertTrue(old.exists())

    def test_nested_and_readonly_folder_is_removed(self):
        self.make("app/a/b/1.dat")
        os.chmod(self.make("app/a/2.dat"), stat.S_IREAD)
        result = self.clean(self.root / "app")
        self.assertEqual((result.deleted, result.failed), (2, 0))
        self.assertFalse((self.root / "app").exists())

    def test_open_file_keeps_whole_folder(self):
        locked, other = self.make("app/locked.dat"), self.make("app/other.dat")
        with open(locked, "rb"):
            self.assertIs(self.clean(self.root / "app").state, State.IN_USE)
        self.assertTrue(locked.exists() and other.exists())

    def test_junction_target_is_never_touched(self):
        outside = self.base / "Documents"
        outside.mkdir()
        (outside / "important.txt").write_text("keep")
        self.make("app/file.dat")
        for link in (self.root / "app" / "link", self.root / "direct"):
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)],
                           check=True, capture_output=True)
            self.addCleanup(os.rmdir, link)
        self.age(self.root / "app", 10)
        self.assertIs(self.clean(self.root / "app").state, State.PROTECTED)
        self.assertIs(self.clean(self.root / "direct").state, State.PROTECTED)
        self.assertTrue((outside / "important.txt").exists())

    def test_change_after_scan_is_noticed(self):
        path = self.make("app/file.dat")
        self.assertEqual(len(cleaner.scan(self.category, DAY).safe), 1)
        os.utime(path)
        self.assertIs(self.clean(self.root / "app").state, State.RECENT)

    def test_bad_temp_roots_are_rejected(self):
        self.assertTrue(cleaner.is_valid_temp_root(str(self.root)))
        for bad in ("", "C:\\", str(Path.home()), r"C:\Windows",
                    str(self.base / "missing-temp")):
            self.assertFalse(cleaner.is_valid_temp_root(bad), bad)

    def test_running_program_blocks_category(self):
        self.make("old.tmp")
        self.category.processes = ("browser.exe",)
        for running in ({"browser.exe"}, None):
            with mock.patch.object(cleaner, "running_processes", return_value=running):
                result = cleaner.scan(self.category, DAY)
            self.assertEqual((result.blocked_by, result.units), ("browser.exe", []))


class TimestampTest(unittest.TestCase):
    def test_creation_date_counts(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "extracted.dat")
            path.write_bytes(b"x")
            os.utime(path, (0, 0))
            self.assertIs(cleaner.inspect(str(path), DAY).state, State.RECENT)


if __name__ == "__main__":
    unittest.main()
