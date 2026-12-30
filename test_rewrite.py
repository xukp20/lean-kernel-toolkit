import json
import unittest
from hashlib import sha256

from rewrite import apply_edits, reverse_edits


class RewriteTests(unittest.TestCase):
    def setUp(self):
        self.source = "风🍃x\r\n风x!".encode()
        self.left = dict(id="leaf", start=3, end=7, original="🍃", replacement="雨")
        self.right = dict(id="mark", start=13, end=14, original="x", replacement="λβ")
        self.edits = [self.right, self.left]

    def test_unsorted_byte_offsets_and_repeated_text(self):
        candidate, mapping = apply_edits(self.source, self.edits)
        self.assertEqual(candidate, "风雨x\r\n风λβ!".encode())
        self.assertEqual(mapping, {
            "input_sha256": sha256(self.source).hexdigest(),
            "candidate_sha256": sha256(candidate).hexdigest(),
            "edits": [
                dict(id="leaf", original_start=3, original_end=7, candidate_start=3, candidate_end=6),
                dict(id="mark", original_start=13, original_end=14, candidate_start=12, candidate_end=16),
            ],
        })
        saved = json.loads(json.dumps(mapping))
        self.assertEqual(reverse_edits(candidate, self.edits[::-1], saved), self.source)

    def test_adjacent_deletions_and_eof(self):
        edits = [dict(id=str(i), start=i, end=i+1, original=c, replacement="")
                 for i, c in enumerate("ab")]
        candidate, mapping = apply_edits(b"ab", edits)
        self.assertEqual(candidate, b"")
        self.assertEqual(reverse_edits(candidate, edits, mapping), b"ab")

    def test_empty_batch_preserves_bom_and_combining_mark(self):
        source = "\ufeffe\u0301\r\n".encode()
        candidate, mapping = apply_edits(source, [])
        self.assertEqual(candidate, source)
        self.assertEqual(reverse_edits(candidate, [], mapping), source)

    def test_stale_text_split_codepoints_and_invalid_spans(self):
        for changes in [
            dict(original="🌳"), dict(start=4, end=8), dict(start=3, end=6, original="风"),
            dict(start=-1), dict(end=3), dict(start=14, end=16, original="!!"),
            dict(start=True), dict(end=7.0), dict(replacement=5), dict(id=""),
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                apply_edits(self.source, [dict(self.left, **changes)])
        with self.assertRaises(ValueError):
            apply_edits(self.source + b"\xff", self.edits)

    def test_duplicate_id_and_overlap(self):
        with self.assertRaisesRegex(ValueError, "unique"):
            apply_edits(self.source, [self.left, dict(self.right, id="leaf")])
        larger = dict(self.left, id="block", start=0, original="风🍃")
        with self.assertRaisesRegex(ValueError, "overlap"):
            apply_edits(self.source, [self.left, larger])

    def test_drift_outside_edits(self):
        digest = sha256(self.source).hexdigest()
        candidate, mapping = apply_edits(self.source, self.edits, source_sha256=digest)
        with self.assertRaisesRegex(ValueError, "source digest"):
            apply_edits(self.source + b"?", self.edits, source_sha256=digest)
        with self.assertRaisesRegex(ValueError, "candidate digest"):
            reverse_edits(candidate[:-1] + b"?", self.edits, mapping)

    def test_changed_plan_or_map(self):
        candidate, mapping = apply_edits(self.source, self.edits)
        for change in [dict(original="🌳"), dict(replacement="花"), dict(id="other")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                reverse_edits(candidate, [dict(self.left, **change), self.right], mapping)
        rows = mapping["edits"]
        for invalid in [rows[::-1], rows[:1], [dict(rows[0], candidate_start=3.0), rows[1]],
                        [dict(rows[0], candidate_end=7), rows[1]]]:
            with self.subTest(rows=invalid), self.assertRaisesRegex(ValueError, "map"):
                reverse_edits(candidate, self.edits, dict(mapping, edits=invalid))

    def test_adjacent_originals_cannot_exchange_bytes(self):
        edits = [dict(id="a", start=0, end=1, original="a", replacement="A"),
                 dict(id="b", start=1, end=3, original="bc", replacement="B")]
        candidate, mapping = apply_edits(b"abc", edits)
        edits[0]["original"], edits[1]["original"] = "ab", "c"
        with self.assertRaisesRegex(ValueError, "length"):
            reverse_edits(candidate, edits, mapping)
