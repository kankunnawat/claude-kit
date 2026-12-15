#!/usr/bin/env python3
"""Regression tests for queue report history."""
import json
from pathlib import Path
import tempfile
import unittest

from queue_page import load_history
from test_queue_page import items


class QueueHistory(unittest.TestCase):
    def test_history_reads_only_the_current_folder(self):
        for name, decoy in (("[cos]", "c"), ("*", "c"), ("?", "c"), ("[cos]/daily", "c/daily")):
            with self.subTest(folder=name), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp) / name
                sibling = Path(tmp) / decoy
                for directory, hour in ((folder, "08"), (sibling, "09"), (folder / "child", "10")):
                    directory.mkdir(parents=True)
                    report = items(2, report="Morning report", stamp=f"2030-01-02 {hour}:00 Bangkok")
                    path = directory / "2030-01-02-morning-items.json"
                    path.write_text(json.dumps(report), encoding="utf-8")

                current = items(3)
                path = folder / "2030-01-02-evening-items.json"
                path.write_text(json.dumps(current), encoding="utf-8")
                history = load_history(path, current, days=14, banned=[])
                self.assertEqual([report["stamp"] for report in history], ["2030-01-02 08:00 Bangkok"])


if __name__ == "__main__":
    unittest.main()
