# Reviewing a rewrite

Record the Lean version, dependency revision, source digest, baseline, candidate, rule, preconditions and counterexample. Keep one record per comparison. Preserve unsuccessful attempts when they expose a missing precondition.

1. Inspect elaborated terms. Equivalent surface syntax can yield identical terms.
2. Compare all relevant roots together. Review added dependencies as well as removed ones.
3. Check the candidate in a clean environment with the original imports. Verify the declaration inventory, statement identity and allowed axioms using the host project’s checks.
4. Measure the intended workload independently. Keep per-input observations and failures.

| Question | Measurement |
| --- | --- |
| Did proof search get cheaper? | Compilation time under controlled cache conditions |
| Did the proof get cheaper to check? | Kernel replay of the relevant declaration closure |
| Did evaluation get cheaper? | Reduction of the selected computation target on matched inputs |

For example, a direct lemma can avoid tactic search while producing exactly the same proof term. Conversely, reflexivity can remove helper declarations while forcing a long reduction. Hold the surrounding build configuration constant when measuring downstream effects.

[Lean kernel source](https://github.com/leanprover/lean4/blob/v4.37.0/src/kernel/type_checker.cpp#L660-L727) illustrates why primitive reductions and cached results matter.
