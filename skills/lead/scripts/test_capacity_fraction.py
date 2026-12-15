#!/usr/bin/env python3
"""Check remote slot counts on either side of a load threshold."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

CAPACITY = Path(__file__).with_name("capacity.sh")


class RemoteCapacityTest(unittest.TestCase):
    def check_slots(self, percent, expected, *flags):
        with tempfile.TemporaryDirectory() as home:
            reading = Path(home) / "machine.json"
            reading.write_text(json.dumps({
                "cpuCount": 8,
                "cpuUsedPercent": percent,
                "memoryAvailableGb": 8,
                "memoryTotalGb": 16,
                "diskFreeGb": 100,
                "pressure": {"cpu": "none", "memory": "none"},
            }))
            output = subprocess.check_output(
                ["bash", CAPACITY, "--machine-json", reading, *flags],
                env={"HOME": home, "PATH": os.environ["PATH"]},
                text=True,
            )
            self.assertEqual(output.split()[0], f"slots={expected}")

    def test_exact_fit(self):
        self.check_slots(25, 3)

    def test_tiny_load_prevents_a_fourth_start(self):
        self.check_slots(0.00001, 3)

    def test_just_over_two_cores(self):
        self.check_slots(25.01, 2)

    def test_just_below_ceiling(self):
        self.check_slots(49.99, 2, "--max-load", "4")

    def test_at_ceiling(self):
        self.check_slots(50, 0, "--max-load", "4")


if __name__ == "__main__":
    unittest.main()
