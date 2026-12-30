"""Apply or reverse checked UTF-8 byte edits offline."""
import argparse
from hashlib import sha256
import json
from pathlib import Path


def _layout(edits):
    """Derive both coordinate systems from the original edits alone."""
    if not isinstance(edits, list):
        raise ValueError("expected a list of edits")
    seen = set()
    for edit in edits:
        if not isinstance(edit, dict) or not {"id", "start", "end", "original", "replacement"} <= edit.keys():
            raise ValueError("incomplete edit")
        name = edit["id"]
        if not isinstance(name, str) or not name or name in seen:
            raise ValueError("edit IDs must be unique nonempty strings")
        seen.add(name)
        start, end = edit["start"], edit["end"]
        if type(start) is not int or type(end) is not int or not 0 <= start < end:
            raise ValueError(f"invalid byte span for {name}")
        if not all(isinstance(edit[key], str) for key in ("original", "replacement")):
            raise ValueError(f"expected text for {name}")
        if len(edit["original"].encode()) != end - start:
            raise ValueError(f"original length mismatch for {name}")

    rows = []
    old_end = new_end = 0
    for edit in sorted(edits, key=lambda item: item["start"]):
        start, end = edit["start"], edit["end"]
        if start < old_end:
            raise ValueError(f"overlapping edit {edit['id']}")
        new_start = new_end + (start - old_end)
        new_end = new_start + len(edit["replacement"].encode())
        rows.append({"id": edit["id"], "original_start": start, "original_end": end,
                     "candidate_start": new_start, "candidate_end": new_end})
        old_end = end
    return rows


def _splice(data, edits, rows, reverse=False):
    data.decode("utf-8")
    by_id = {edit["id"]: edit for edit in edits}
    side = "candidate" if reverse else "original"
    before, after = ("replacement", "original") if reverse else ("original", "replacement")
    result = bytearray()
    cursor = 0
    for row in rows:
        edit = by_id[row["id"]]
        start, end = row[side + "_start"], row[side + "_end"]
        # In valid UTF-8, matching a nonempty encoded string also checks both boundaries.
        if end > len(data) or data[start:end] != edit[before].encode():
            raise ValueError(f"{side} span mismatch for {row['id']}")
        result.extend(data[cursor:start])
        result.extend(edit[after].encode())
        cursor = end
    result.extend(data[cursor:])
    return bytes(result)


def apply_edits(source, edits, *, source_sha256=None):
    """Return candidate bytes and a JSON-ready map for one source snapshot."""
    digest = sha256(source).hexdigest()
    if source_sha256 is not None and source_sha256 != digest:
        raise ValueError("source digest mismatch")
    rows = _layout(edits)
    candidate = _splice(source, edits, rows)
    return candidate, {"input_sha256": digest, "candidate_sha256": sha256(candidate).hexdigest(),
                       "edits": rows}


def reverse_edits(candidate, edits, source_map):
    """Restore bytes only when the candidate, edit geometry and original agree."""
    if not isinstance(source_map, dict) or sha256(candidate).hexdigest() != source_map.get("candidate_sha256"):
        raise ValueError("candidate digest mismatch")
    rows = _layout(edits)
    saved = source_map.get("edits")
    if saved != rows or any(type(row[k]) is not int for row in saved for k in row if k != "id"):
        raise ValueError("edit map mismatch")
    original = _splice(candidate, edits, rows, reverse=True)
    if sha256(original).hexdigest() != source_map.get("input_sha256"):
        raise ValueError("restored source digest mismatch")
    original.decode("utf-8")
    return original


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    apply = commands.add_parser("apply", help="create a new directory with candidate and map")
    apply.add_argument("source", type=Path)
    apply.add_argument("plan", type=Path)
    apply.add_argument("directory", type=Path)
    reverse = commands.add_parser("reverse", help="restore the original to a new file")
    reverse.add_argument("candidate", type=Path)
    reverse.add_argument("plan", type=Path)
    reverse.add_argument("source_map", type=Path)
    reverse.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        edits, digest = plan["edits"], plan["source_sha256"]
        if not isinstance(digest, str):
            raise ValueError("expected source_sha256 string")
        if args.action == "apply":
            source = args.source.read_bytes()
            candidate, mapping = apply_edits(source, edits, source_sha256=digest)
            if reverse_edits(candidate, edits, mapping) != source:
                raise ValueError("round trip failed")
            args.directory.mkdir()
            with (args.directory / "candidate.lean").open("xb") as out:
                out.write(candidate)
            with (args.directory / "source-map.json").open("x", encoding="utf-8") as out:
                json.dump(mapping, out, indent=2)
                out.write("\n")
        else:
            mapping = json.loads(args.source_map.read_text(encoding="utf-8"))
            original = reverse_edits(args.candidate.read_bytes(), edits, mapping)
            if mapping["input_sha256"] != digest:
                raise ValueError("source digest mismatch")
            with args.output.open("xb") as out:
                out.write(original)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
