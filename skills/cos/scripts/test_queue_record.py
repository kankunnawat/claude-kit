#!/usr/bin/env python3
"""Regression tests for daily record rewrites by queue_page.py."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_queue_page import NOW, SCRIPT, items


class QueueRecord(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.record = root / "record.md"
        self.page = root / "page.html"
        report = root / "items.json"
        report.write_text(json.dumps(items(0, log="new")), encoding="utf-8")
        banned = root / "banned.txt"
        banned.write_text("SecretCo\n", encoding="utf-8")
        self.command = [sys.executable, SCRIPT, "--items", report, "--record", self.record,
                        "--page", self.page, "--banned", banned, "--now", NOW]

    def test_heading_mentions_stay_in_the_header(self):
        header = b"# Daily\r\nSee ## CURRENT STATE below.\r\nCheck ## Log later.\r\nKeep this handoff.  \r\n\r\n\r\n"
        for headings in [
            b"## CURRENT STATE\r\nold state\r\n## Log\r\n",
            b"## CURRENT STATE \r\nold state\r\n## Log\t\r\n",
        ]:
            with self.subTest(headings=headings):
                self.record.write_bytes(header + headings + b"- prior\r\n- new\r\n")
                result = subprocess.run(self.command, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                record = self.record.read_bytes()
                self.assertTrue(record.startswith(header + b"## CURRENT STATE\n"), record)
                self.assertNotIn(b"old state", record)
                self.assertTrue(record.endswith(b"## Log\n\n- prior\n- new\n"), record)

    def test_bad_headings_leave_both_files_untouched(self):
        for old, error in [
            (b"See ## CURRENT STATE below.\n## Log\n", "missing ## CURRENT STATE"),
            (b"## CURRENT STATE\n## Log later\n", "missing ## Log"),
            (b"## Log\n- prior\n## CURRENT STATE\n", "## CURRENT STATE must come before ## Log"),
            (b"", "missing ## CURRENT STATE"),
        ]:
            with self.subTest(old=old):
                self.record.write_bytes(old)
                self.page.write_bytes(b"prior page")
                result = subprocess.run(self.command, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)
                self.assertEqual(self.record.read_bytes(), old)
                self.assertEqual(self.page.read_bytes(), b"prior page")


if __name__ == "__main__":
    unittest.main()
