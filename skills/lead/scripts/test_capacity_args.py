#!/usr/bin/env python3
"""Check omitted, empty and missing capacity arguments."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

CAPACITY = Path(__file__).with_name("capacity.sh")


class CapacityArgsTest(unittest.TestCase):
    def capacity(self, *args):
        with tempfile.TemporaryDirectory() as home:
            return subprocess.run(
                ["bash", CAPACITY, *args],
                env={
                    "HOME": home,
                    "PATH": os.environ["PATH"],
                    "CAPACITY_READINGS": "10 1.5 10 60 60",
                },
                capture_output=True,
                text=True,
            )

    def test_empty_and_missing_values(self):
        for flag in ("--machine-json", "--max-load"):
            for args in ((flag, ""), (flag,)):
                with self.subTest(args=args):
                    result = self.capacity(*args)
                    self.assertEqual(result.returncode, 2, result)
                    self.assertEqual(result.stdout, "")
                    self.assertIn(flag, result.stderr)
                    self.assertNotIn("slots=", result.stderr)

    def test_default_and_zero_ceiling(self):
        for args, slots in (((), 4), (("--max-load", "0"), 0)):
            with self.subTest(args=args):
                result = self.capacity(*args)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, "")
                self.assertTrue(result.stdout.startswith(f"slots={slots} "), result.stdout)


if __name__ == "__main__":
    unittest.main()
