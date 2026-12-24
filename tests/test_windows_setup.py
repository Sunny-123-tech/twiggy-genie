"""Portable interpreter-selection tests plus an actual .bat test on Windows."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import windows_setup as ws


class WindowsStartup(unittest.TestCase):
    def test_supported_minor_versions(self):
        for version in ((3, 11, 0), (3, 12, 11), (3, 13, 9)):
            self.assertTrue(ws.compatible(version))
        for version in ((3, 9, 10), (3, 10, 5), (3, 14, 0)):
            self.assertFalse(ws.compatible(version))

    def test_version_probe_rejects_314_before_package_setup(self):
        with patch.object(ws.sys, "version_info", (3, 14, 0)), patch.object(ws, "run") as launch:
            self.assertEqual(ws.main(), 1)
            launch.assert_not_called()

    def test_existing_incompatible_environment_is_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            original=root/".venv"
            self.assertEqual(ws.select_env(root), original)
            original.mkdir()
            note=original/"local.txt"
            note.write_text("keep")
            self.assertEqual(ws.select_env(root), root/".venv-twiggy")
            self.assertEqual(note.read_text(), "keep")
            with patch.object(ws, "valid_env", return_value=True):
                self.assertEqual(ws.select_env(root), original)

    def test_discovery_only_mode_does_not_install_or_launch(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(ws, "ROOT", Path(directory)), \
                patch.object(ws.sys, "argv", ["setup","--check"]), patch.object(ws, "run") as launch, \
                patch("builtins.print"):
            self.assertEqual(ws.main(), 0)
            launch.assert_not_called()
            self.assertEqual(list(Path(directory).iterdir()), [])

    @unittest.skipUnless(os.name == "nt", "Requires Windows cmd.exe")
    def test_batch_checks_launcher_on_windows(self):
        result = subprocess.run(
            ["cmd.exe", "/d", "/c", "START_WINDOWS.bat", "--check"], cwd=ws.ROOT,
            capture_output=True, text=True, timeout=45,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"Using Python 3\.(11|12|13)\.")
        if sys.version_info[:2] == (3, 11) and not (ws.ROOT/".venv").exists():
            self.assertIn("Using Python 3.11.", result.stdout)
