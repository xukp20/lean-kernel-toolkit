"""Find changed theorem bodies with stable types and direct references.

Pass two complete, uncompressed lean4export NDJSON streams from the same
environment to compare_proofs. Use with closure.py. This is a structural
review aid. It neither checks proofs nor measures their cost.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import NamedTuple

import closure


class _Decl(NamedTuple):
    signature: tuple
    type_refs: set
    value_refs: set
    body: str | None


def _digest(*parts):
    return sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()


def _at(table, index):
    if type(index) is not int or not 0 <= index < len(table):
        raise ValueError(f"unresolved export index {index!r}")
    return table[index]


def _primitive(row, key, table):
    index = row.pop(key)
    if type(index) is not int or index != len(table):
        raise ValueError(f"unexpected {key} index {index!r}")
    item, = row.items()
    return item


def _read(stream, roots, fixed):
    lines = iter(stream)
    meta = json.loads(next(lines, "{}"))["meta"]
    if (meta["format"]["version"] != "3.1.0" or not meta["lean"]["version"]
            or not meta["exporter"]["name"]):
        raise ValueError("unsupported export metadata")
    names, levels = [()], [_digest("zero")]
    exprs, children, constants = [], [], {}
    declarations = {}

    def refs(indices):
        # Walk shared nodes once per declaration, without unfolding the term tree.
        seen, pending, found = set(), list(indices), set()
        while pending:
            i = pending.pop()
            if i not in seen:
                pending.extend(_at(children, i))
                seen.add(i)
                if i in constants:
                    found.add(constants[i])
        return found

    def declare(kind, d, group=()):
        name = _at(names, d["name"])
        if not name or name in declarations:
            raise ValueError(f"invalid or repeated declaration {name}")
        params = tuple(_at(names, p) for p in d["levelParams"])
        types = [d["type"]] + [rule["rhs"] for rule in d.get("rules", [])]
        signature = (kind, params, tuple(_at(exprs, i) for i in types))
        values = [d["value"]] if kind in ("thm", "def", "opaque") else []
        body = _at(exprs, values[0]) if values else None
        declarations[name] = _Decl(signature, refs(types).union(group), refs(values), body)

    for line in lines:
        row = json.loads(line)
        if "in" in row:
            tag, data = _primitive(row, "in", names)
            field = {"str": "str", "num": "i"}[tag]
            part = data[field]
            if type(part) is not (str if tag == "str" else int):
                raise ValueError("invalid name component")
            names.append(_at(names, data["pre"]) + (part,))
        elif "il" in row:
            tag, data = _primitive(row, "il", levels)
            if tag == "param":
                value = _at(names, data)
            elif tag == "succ":
                value = _at(levels, data)
            elif tag in ("max", "imax"):
                a, b = data
                value = (_at(levels, a), _at(levels, b))
            else:
                raise ValueError(f"unsupported universe {tag}")
            levels.append(_digest(tag, value))
        elif "ie" in row:
            tag, data = _primitive(row, "ie", exprs)
            indices = ()
            if tag in ("bvar", "natVal", "strVal"):
                payload = data
            elif tag == "sort":
                payload = _at(levels, data)
            elif tag == "const":
                name = constants[len(exprs)] = _at(names, data["name"])
                payload = (name, [_at(levels, u) for u in data["us"]])
            elif tag == "proj":
                name = constants[len(exprs)] = _at(names, data["typeName"])
                payload, indices = (name, data["idx"]), (data["struct"],)
            elif tag == "app":
                payload, indices = None, (data["fn"], data["arg"])
            elif tag in ("lam", "forallE", "letE"):
                # Bound occurrences use de Bruijn indices. Ignore binder spelling.
                _at(names, data["name"])
                if tag == "letE":
                    payload, indices = data["nondep"], (data["type"], data["value"], data["body"])
                else:
                    payload, indices = data["binderInfo"], (data["type"], data["body"])
            else:
                raise ValueError(f"unsupported expression {tag}")
            exprs.append(_digest(tag, payload, [_at(exprs, i) for i in indices]))
            children.append(indices)
        else:
            (kind, data), = row.items()
            if kind == "inductive":
                group = [(k, d) for k in ("types", "ctors", "recs") for d in data[k]]
                linked = {_at(names, d["name"]) for _, d in group}
                for k, d in group:
                    declare(k, d, linked)
            elif kind in ("axiom", "quot", "thm", "def", "opaque"):
                declare(kind, data)
            else:
                raise ValueError(f"unsupported declaration {kind}")

    labels = {name: ".".join(map(str, name)) for name in declarations}
    if len(set(labels.values())) != len(labels):
        raise ValueError("ambiguous declaration labels")
    deps = {}
    for name, d in declarations.items():
        edges = (d.type_refs | d.value_refs) - {name}
        deps[labels[name]] = sorted(labels[n] for n in edges)
    graph = dict(deps=deps, roots=roots, fixed=fixed)
    return meta, graph, {labels[n]: (n, d) for n, d in declarations.items()}


def compare_proofs(before, after, *, roots, fixed=()):
    """Compare retained declarations outside the fixed closure, in name order."""
    if isinstance(roots, str) or isinstance(fixed, str):
        raise ValueError("pass lists of declaration names")
    roots, fixed = list(roots), list(fixed)
    try:
        meta, left, a = _read(before, roots, fixed)
        other, right, b = _read(after, roots, fixed)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"incomplete or malformed export: {exc}") from exc
    if meta != other:
        raise ValueError("different export metadata")
    result = closure.compare(left, right)
    base, old = closure.snapshot(left)
    _, new = closure.snapshot(right)
    for name in base:
        if a[name] != b[name]:
            raise ValueError(f"changed fixed declaration {name}")
    result.update(changed_edges=[], changed_signatures=[], same_edges_changed_proofs=[],
                  same_edges_changed_values=[])
    for name in sorted(old & new):
        key, x = a[name]
        other_key, y = b[name]
        if key != other_key:
            raise ValueError(f"ambiguous declaration label {name}")
        same_edges = x.type_refs == y.type_refs and x.value_refs == y.value_refs
        if not same_edges:
            result["changed_edges"].append(name)
        if x.signature != y.signature:
            result["changed_signatures"].append(name)
        elif same_edges and x.body != y.body:
            field = "same_edges_changed_proofs" if x.signature[0] == "thm" else "same_edges_changed_values"
            result[field].append(name)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--root", action="append", required=True)
    parser.add_argument("--fixed", action="append", default=[])
    args = parser.parse_args()
    try:
        with args.before.open("rb") as before, args.after.open("rb") as after:
            result = compare_proofs(before, after, roots=args.root, fixed=args.fixed)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))
