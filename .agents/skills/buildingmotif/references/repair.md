# Investigating findings and testing repairs

A [runnable example](../examples/repair.py) resolves a missing value but
introduces a datatype problem. Equal finding counts can conceal that swap.

## Explore a finding

```python
base = model.analyze()
for issue in base.findings:
    witness = base.explain(issue)
    if witness is None:
        print("Inspect manually", issue.focus, issue.constraint)
        continue
    for proposal in base.repairs(issue, limit=3):
        trial = base.evaluate(proposal.patch)
        print(trial.asserted_delta.add, trial.asserted_delta.remove)
        print(trial.resolved, trial.introduced, trial.remaining)
```

Use a finding from the same snapshot. `explain` returns `None` when no
unique witness aligns. `repairs` requires a unique witness and may return
no proposals. Supply `templates=lib` for template guidance. Proposals
address a failing statement and can affect multiple reasons.

Look for an existing node with a missing type or link before treating a fresh
identifier as a real device. Check whether a deletion simply removes the
shape's target. When a proposal invents a placeholder, construct an explicit
[patch](building_models.md) with supported bindings or keep the gap open.

## Compare consequences

| Observation | Interpretation |
|---|---|
| `trial.is_progress` | At least one original finding resolved. Other findings can appear. |
| `trial.is_sound` | No new findings appeared. A no-op can satisfy this. |
| `trial.conforms` | The full resulting graph passes the selected checks. |
| `trial.remaining` | Original findings still present, excluding new ones. |
| `trial.asserted_delta` and `trial.noops` | Which requested edits took effect and which were redundant. |
| `trial.inferred_delta` | Changes to rule consequences, computed on demand. |

Compare independent trials from `base` or continue from `trial.after`.
Interacting changes can be tested together. If the source contradicts a
requirement, flag the conflict and identify the governing shape. Weakening
requirements changes the question being tested. Preserve the original report.
A trial supplies logical consequences. [Source evidence](evidence.md) supplies
the reason to prefer a particular claim.
