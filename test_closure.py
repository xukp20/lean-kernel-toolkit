import json
import unittest
from pathlib import Path

from closure import compare, snapshot


class ClosureTests(unittest.TestCase):
    def setUp(self):
        folder = Path(__file__).parent / "examples"
        self.a, self.b = [json.loads((folder / name).read_text())
                          for name in ("before.json", "after.json")]

    def test_shared_dependency(self):
        self.assertEqual(compare(self.a, self.b), {
            "fixed_count": 2, "before_count": 4, "after_count": 4,
            "removed": ["old"], "added": ["new"], "retained_count": 3,
        })

    def test_both_edges_removed(self):
        self.b["deps"]["right"] = ["statement"]
        self.assertEqual(compare(self.a, self.b)["removed"], ["old", "shared"])

    def test_changed_fixed_edges(self):
        self.b["deps"]["base"] = ["statement"]
        with self.assertRaises(ValueError):
            compare(self.a, self.b)

    def test_incomplete_graph(self):
        del self.b["deps"]["shared"]
        with self.assertRaises(ValueError):
            snapshot(self.b)

    def test_cycle(self):
        self.assertEqual(snapshot({"roots": ["x"], "deps": {"x": ["x"]}}),
                         (set(), {"x"}))
