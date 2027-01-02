# Inference and validation

## Start from the model

For a saved Turtle model, first inspect its `owl:Ontology` and `owl:imports`.
[Validate from the header](ontology_imports.md) with the supplied script.
If a requested draft lacks a header, add it using the project's ontology
IRI and selected release. Preserve an existing source file unless asked to
edit it. For an in-memory model, check `model.manifest.library_names` before
using `analyze()`. A bare file load leaves that manifest empty.

## Ask separate questions of a snapshot

```python
a = model.analyze()
for issue in a.findings:
    print(issue.severity, issue.focus, issue.shape,
          issue.path_expression or issue.path, issue.value,
          issue.constraint, issue.message)
print("Conforms", a.conforms)
```

`analyze()` captures assertions and library shapes. Validation and explicit
inference run on demand. `a.asserted`, `a.inferred`, `a.closure` and `a.shapes`
return independent graphs. Query the closure to include rule consequences.
For a derived fact, trace its supporting assertions and rules. Removing a
derived edge from a copy of the closure leaves its cause intact.

`model.validate()` gives the engine context directly, including `conforms`,
`violations` and `witnesses`. Use `a.findings` for one entry per failing reason
and [repair](repair.md) to explore changes. A focus node can have several
reasons. Include severity and distinguish the application's acceptance policy
from the engine result.

## Read a finding in building terms

A missing qualified value can mean the link is absent, points in the wrong
direction, or reaches something with the wrong type. Inspect the focus node's
neighbors in both assertions and closure. Follow the actual path, including
inverse edges, and check qualifications on the end node. A report that VAV-1
has no *modeled* temperature sensor leaves the physical sensor's existence open.

For an unexpected pass, check the shape's target population, manifest members,
[imports](ontology_imports.md), and whether inference fulfilled a requirement.
For a custom requirement, try a deliberately failing fixture and a passing one.
If the task is to assess application readiness, identify requirements outside
the tested shapes, such as live data availability.

## Reuse prepared checks

`prepare` requires a nonempty shape graph. Here `model` and `candidate`
are two models to compare under the same original requirements.

```python
from buildingmotif import prepare

checks = prepare(manifest=model.manifest)
before = checks.validate(model.graph)
after = checks.validate(candidate.graph)
delta = before.compare(after)
print(delta.resolved, delta.introduced, delta.remaining)
facts = checks.infer(candidate.graph)
```

Use `prepare(shapes=graph)` for a self-contained RDFLib graph. Manifest and
graph inputs use the normal model policy for Brick inverse axioms.
`prepare(turtle=closure_bytes)` replays an already resolved UTF-8 Turtle
snapshot verbatim, including inverse axioms. Choose the same inputs and policy
for both sides of a comparison. Rebuild the checks if definitions change.
