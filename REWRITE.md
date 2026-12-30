# Reversible source edits

Use `rewrite.py` offline with Python 3.10+ and the standard library. It reads UTF-8 files as bytes. It preserves every byte outside the selected spans, including a BOM and CRLF line endings. It never executes the file or checks Lean syntax, proofs, permissions or equivalence. Keep the tool, plan and map separate from the source handed to a checker.

## Try two edits

Run the following in the tool directory with fresh output names. The first edit grows by one byte. Both coordinates still refer to the original.

```sh
python3 -B - <<'PY'
from hashlib import sha256
import json

source = "-- 雪\r\ndef seed := 7\r\n".encode()
plan = {
    "source_sha256": sha256(source).hexdigest(),
    "edits": [
        {"id": "weather", "start": 3, "end": 6, "original": "雪", "replacement": "🌨"},
        {"id": "value", "start": 20, "end": 21, "original": "7", "replacement": "11"},
    ],
}
with open("sample.lean", "xb") as out:
    out.write(source)
with open("plan.json", "x", encoding="utf-8") as out:
    json.dump(plan, out)
PY
python3 -B rewrite.py apply sample.lean plan.json review
python3 -B rewrite.py reverse review/candidate.lean plan.json review/source-map.json restored.lean
cmp sample.lean restored.lean
python3 -B -m unittest -v test_rewrite
```

The candidate contains `def seed := 11`. The map moves the value span from `[20, 21)` to `[21, 23)`. Apply checks the round trip before creating the output directory. Reverse needs the saved plan and map alongside the candidate. Both commands refuse existing output paths. Keep the plan private if it contains private text.

## Integration

```python
from rewrite import apply_edits, reverse_edits

candidate, source_map = apply_edits(source, plan["edits"], source_sha256=plan["source_sha256"])
rows = source_map["edits"]
assert reverse_edits(candidate, plan["edits"], source_map) == source
```

- Pass source and candidate as bytes. Supply the original SHA-256 hex digest from the reviewed snapshot when replaying a plan. The CLI requires it. Omitting it in Python checks only the chosen spans against the requested text on input.
- Each edit needs a unique nonempty string `id`, integer `start` and `end`, and strings `original` and `replacement`. Use zero-based, half-open UTF-8 byte ranges. For known character offsets in decoded text, compute `len(text[:i].encode("utf-8"))` without converting newlines. Select each repeated occurrence explicitly. There is no fuzzy matching or Unicode normalization.
- Spans must be nonempty, in bounds, disjoint and match the exact original bytes. Adjacent spans are allowed. Use an empty replacement to delete. To insert next to existing text, include that text in both sides as an anchor. An empty edit list preserves the file.
- The returned JSON object contains `input_sha256`, `candidate_sha256` and `edits`. Each row gives `id`, `original_start`, `original_end`, `candidate_start`, `candidate_end` in original source order. A deletion has equal candidate endpoints. Use these ranges to inspect changes. A diagnostic near an edit alone cannot establish its cause.
- Reverse recomputes the coordinates from the plan, checks the map, replacement bytes and both file digests, and returns the restored bytes. Retain trusted inputs separately. These checks catch inconsistent files and do not authenticate their origin. Invalid edits raise `ValueError`. The CLI exits with an error on failed checks.
