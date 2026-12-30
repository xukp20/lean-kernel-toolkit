# Lean Kernel Toolkit

Offline utilities for reviewing Lean proof changes. The first tool compares declaration dependencies across two snapshots. It helps answer whether removing a reference from one proof frees any dependencies when other declarations still refer to them.

## Reversible source edits

[Apply and reverse a batch of UTF-8 edits](REWRITE.md) with exact source checks and a byte-offset map. The tool works offline. Validate the resulting source separately with your original checker.

## Graph comparison

Python 3.10+ and its standard library suffice for the graph comparison.

    python3 closure.py examples/before.json examples/after.json
    python3 -m unittest -v

In the example, left stops using shared, but right still needs it. Only old disappears and new enters the graph. Both snapshots have four reachable declarations outside the fixed set.

## Input contract

Supply two JSON objects with these fields.

| Field | Meaning |
| --- | --- |
| roots | Nonempty list of declaration names to analyze together |
| fixed | Optional list of declarations required independently of the proof |
| deps | Direct dependencies by declaration, including empty lists for leaves |

Use consistent, fully qualified names and include references from types and bodies. A collector must include every referenced declaration. The tool rejects unresolved edges and changes to the fixed subgraph. It cannot detect a missing edge that was never exported, or a changed term with the same references. Check input provenance separately. Use one toolchain, dependency revision and target statement for comparisons.

## Interpreting results

Removed and added sets describe reachability by name after subtracting the fixed closure. Counts do not predict kernel instructions. A short proof can require expensive definitional equality. Review new dependencies alongside removed ones, and validate each candidate independently with the original checker.

For integration, export graphs from an existing collector and call compare(before, after) in closure.py. Keep instrumentation and manifests outside the final Lean source. See [measurement notes](MEASUREMENTS.md).

## Proof bodies with unchanged dependencies

Use complete lean4export 3.1.0 NDJSON exports with matching metadata. For example, run

    python3 proof_changes.py before.ndjson after.ndjson --root Goal --fixed Base

The comparison follows the named roots and excludes the closure of the fixed declarations. It checks signatures and direct references separately from the body. A theorem in `same_edges_changed_proofs` has different expression structure despite retaining its signature and direct references. Export numbering, node sharing and local binder names can vary. Check both exports with the original verifier and measure replay costs separately.
