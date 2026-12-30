"""Original synthetic NDJSON fixtures for structural comparison only."""
import json
import unittest

from proof_changes import compare_proofs


def sample(*, swap=False, shift=False, binder="x", kind="thm", share=True):
    rows = [{"meta": {"format": {"version": "3.1.0"},
                      "lean": {"version": "fixture"}, "exporter": {"name": "fixture"}}}]
    names = ["A", "B", "Pair", "Join", "Goal", binder]
    if shift:
        names.reverse()
    ids = {name: i for i, name in enumerate(names, 1)}
    for name, i in ids.items():
        rows.append({"in": i, "str": {"pre": 0, "str": name}})
    if shift:
        rows.append({"il": 1, "succ": 0})
    level = 1 + int(shift)
    rows.append({"il": level, "max": [0, 0]})
    index = 0

    def expr(tag, data):
        nonlocal index
        rows.append({"ie": index, tag: data})
        index += 1
        return index - 1

    if shift:
        expr("strVal", "extra")
    prop = expr("sort", 0)
    for name in ("A", "B", "Pair", "Join"):
        rows.append({"axiom": {"name": ids[name], "type": prop, "levelParams": []}})
    a, b, pair, join = [expr("const", {"name": ids[n], "us": [level]})
                        for n in ("A", "B", "Pair", "Join")]
    if swap:
        a, b = b, a
    first = expr("app", {"fn": join, "arg": a})
    both = expr("app", {"fn": first, "arg": b})
    domain = pair if share else expr("const", {"name": ids["Pair"], "us": [level]})
    proof = expr("lam", {"name": ids[binder], "type": domain, "body": both, "binderInfo": "default"})
    rows.append({kind: {"name": ids["Goal"], "type": pair, "levelParams": [], "value": proof}})
    return rows


def compare(a, b, **options):
    return compare_proofs(map(json.dumps, a), map(json.dumps, b), roots=["Goal"], **options)


class ProofChangeTests(unittest.TestCase):
    def test_argument_order_changes_with_same_edges(self):
        delta = compare(sample(), sample(swap=True, shift=True), fixed=["Pair"])
        self.assertEqual(delta["retained_count"], 4)
        self.assertEqual(delta["added"], [])
        self.assertEqual(delta["removed"], [])
        self.assertEqual(delta["changed_edges"], [])
        self.assertEqual(delta["changed_signatures"], [])
        self.assertEqual(delta["same_edges_changed_proofs"], ["Goal"])

    def test_numbering_binder_spelling_and_sharing(self):
        right = sample(shift=True, binder="different", share=False)
        self.assertEqual(compare(sample(), right), compare(sample(), sample()))

    def test_combined_edges_can_hide_changed_type_references(self):
        right = sample()
        right[-1]["thm"]["type"] = 0  # Pair still occurs in the lambda domain.
        delta = compare(sample(), right)
        self.assertEqual(delta["removed"], [])
        self.assertEqual(delta["changed_edges"], ["Goal"])
        self.assertEqual(delta["changed_signatures"], ["Goal"])
        self.assertEqual(delta["same_edges_changed_proofs"], [])

    def test_changed_signature_blocks_body_only_label(self):
        right = sample(swap=True)
        right[-1]["thm"]["levelParams"] = [6]
        delta = compare(sample(), right)
        self.assertEqual(delta["changed_signatures"], ["Goal"])
        self.assertEqual(delta["same_edges_changed_proofs"], [])

    def test_universe_is_part_of_the_body(self):
        right = sample()
        next(row["const"] for row in right if "const" in row)["us"] = [0]
        self.assertEqual(compare(sample(), right)["same_edges_changed_proofs"], ["Goal"])

    def test_same_indices_different_literal(self):
        def with_literal(text):
            rows = sample()
            last = rows.pop()
            value = last["thm"]["value"]
            rows.append({"ie": value + 1, "strVal": text})
            rows.append({"ie": value + 2, "app": {"fn": value, "arg": value + 1}})
            last["thm"]["value"] = value + 2
            return rows + [last]

        delta = compare(with_literal("春"), with_literal("秋"))
        self.assertEqual(delta["same_edges_changed_proofs"], ["Goal"])

    def test_inductive_group_and_projection(self):
        def projected(field):
            rows = sample()
            decl = next(row for row in rows if "axiom" in row)
            rows[rows.index(decl)] = {"inductive": {"types": [decl["axiom"]],
                                                   "ctors": [], "recs": []}}
            last = rows.pop()
            value = last["thm"]["value"]
            rows.append({"ie": value + 1, "proj": {"typeName": 1, "idx": field, "struct": value}})
            last["thm"]["value"] = value + 1
            return rows + [last]

        delta = compare(projected(0), projected(1))
        self.assertEqual(delta["same_edges_changed_proofs"], ["Goal"])

    def test_ordinary_values_are_separate(self):
        delta = compare(sample(kind="def"), sample(swap=True, kind="def"))
        self.assertEqual(delta["same_edges_changed_values"], ["Goal"])
        self.assertEqual(delta["same_edges_changed_proofs"], [])

    def test_fixed_body_drift(self):
        with self.assertRaisesRegex(ValueError, "fixed"):
            compare(sample(), sample(swap=True), fixed=["Goal"])

    def test_missing_or_invalid_body(self):
        for index in (None, -1, 999, True):
            right = sample()
            if index is None:
                del right[-1]["thm"]["value"]
            else:
                right[-1]["thm"]["value"] = index
            with self.subTest(index=index), self.assertRaises(ValueError):
                compare(sample(), right)

    def test_incompatible_metadata(self):
        right = sample()
        right[0]["meta"]["lean"]["version"] = "other"
        with self.assertRaisesRegex(ValueError, "metadata"):
            compare(sample(), right)

    def test_unresolved_reference_and_duplicate_declaration(self):
        right = sample()
        right.remove(next(row for row in right if "axiom" in row))
        with self.assertRaises(ValueError):
            compare(sample(), right)
        with self.assertRaises(ValueError):
            compare(sample(), sample() + sample()[-1:])
