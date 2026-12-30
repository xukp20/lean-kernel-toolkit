"""Compare complete declaration graphs exported by an external collector."""
import argparse
import json
from pathlib import Path


def reachable(graph, roots):
    seen = set()
    pending = list(roots)
    while pending:
        node = pending.pop()
        if node not in seen:
            seen.add(node)
            pending.extend(graph[node])
    return seen


def snapshot(data):
    graph = data["deps"]
    if not isinstance(graph, dict):
        raise ValueError("deps must map declaration names to lists")
    roots, fixed = data["roots"], data.get("fixed", [])
    for names in [roots, fixed, *graph.values()]:
        if not isinstance(names, list) or not all(isinstance(n, str) and n for n in names):
            raise ValueError("expected a list of declaration names")
        missing = set(names) - graph.keys()
        if missing:
            raise ValueError(f"missing declarations: {sorted(missing)}")
    if not roots:
        raise ValueError("supply at least one root")
    base = reachable(graph, fixed)
    return base, reachable(graph, roots) - base


def compare(before, after):
    fixed, left = snapshot(before)
    other, right = snapshot(after)
    if fixed != other or set(before.get("fixed", [])) != set(after.get("fixed", [])):
        raise ValueError("different fixed dependencies")
    for name in fixed:
        if set(before["deps"][name]) != set(after["deps"][name]):
            raise ValueError(f"changed fixed edges: {name}")
    return {
        "fixed_count": len(fixed),
        "before_count": len(left),
        "after_count": len(right),
        "removed": sorted(left - right),
        "added": sorted(right - left),
        "retained_count": len(left & right),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    try:
        result = compare(*(json.loads(p.read_text(encoding="utf-8"))
                           for p in (args.before, args.after)))
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))
