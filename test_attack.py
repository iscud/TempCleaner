import os
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import cleaner
import safedelete
from cleaner import DAY, Category


def junction(link, target):
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                   check=True, capture_output=True)


class SwapAttackTest(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.base = Path(holder.name).resolve()
        self.root = self.base / "Temp"
        self.protected = self.base / "Protected"
        self.secret = self.protected / "abc" / "settings.dat"
        self.secret.parent.mkdir(parents=True)
        self.secret.write_text("important")
        self.bait = self.root / "abc" / "settings.dat"
        self.bait.parent.mkdir(parents=True)
        self.bait.write_text("junk")
        self.category = Category("t", "t", [str(self.root)])
        patcher = mock.patch.object(cleaner, "_timestamp", lambda i: time.time() - 9 * DAY)
        patcher.start()
        self.addCleanup(patcher.stop)

    def attack(self, folder, target):
        real_inspect = cleaner.inspect

        def inspect_then_swap(*args, **kwargs):
            unit = real_inspect(*args, **kwargs)
            folder.rename(self.base / "moved")
            junction(folder, target)
            self.addCleanup(os.rmdir, folder)
            return unit

        with mock.patch.object(cleaner, "inspect", inspect_then_swap):
            return cleaner.clean_unit(self.category, str(self.root / "abc"), DAY)

    def test_folder_swapped_after_the_check(self):
        result = self.attack(self.root / "abc", self.protected / "abc")
        self.assertTrue(self.secret.exists())
        self.assertEqual((result.deleted, result.freed), (0, 0))
        self.assertTrue(result.failed)

    def test_whole_temp_folder_swapped_after_the_check(self):
        result = self.attack(self.root, self.protected)
        self.assertTrue(self.secret.exists())
        self.assertEqual(result.deleted, 0)

    def test_without_attack_it_is_deleted(self):
        result = cleaner.clean_unit(self.category, str(self.root / "abc"), DAY)
        self.assertEqual((result.deleted, result.failed), (1, 0))
        self.assertFalse(self.bait.parent.exists())

    def test_read_only_and_long_paths_are_deleted(self):
        folder = self.root / "deep"
        long_folder = "\\\\?\\" + str(folder / ("a" * 120) / ("b" * 120))
        os.makedirs(long_folder)
        file = os.path.join(long_folder, "file.dat")
        Path(file).write_text("x")
        os.chmod(file, stat.S_IREAD)
        result = cleaner.clean_unit(self.category, str(folder), DAY)
        self.assertEqual((result.deleted, result.failed), (1, 0))
        self.assertFalse(folder.exists())

    def test_linked_root_is_refused(self):
        link = self.base / "LinkTemp"
        junction(link, self.root)
        self.addCleanup(os.rmdir, link)
        self.assertTrue(cleaner.is_allowed_root(str(self.root)))
        self.assertFalse(cleaner.is_allowed_root(str(link)))
        self.assertFalse(cleaner.is_allowed_root(str(link / "abc")))

    def test_admin_only_cleans_the_profile_and_windows_temp(self):
        with (mock.patch.object(cleaner, "is_admin", return_value=True),
              mock.patch.object(safedelete, "profile_dir", return_value=str(self.root))):
            self.assertTrue(cleaner.is_allowed_root(str(self.root / "abc")))
            self.assertFalse(cleaner.is_allowed_root(str(self.protected)))
            self.assertFalse(cleaner.is_allowed_root(safedelete.windows_dir()))
            self.assertTrue(cleaner.is_allowed_root(
                os.path.join(safedelete.windows_dir(), "Temp")))


if __name__ == "__main__":
    unittest.main()
