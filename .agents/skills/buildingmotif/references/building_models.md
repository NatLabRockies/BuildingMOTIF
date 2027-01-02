# Models, edits and alternatives

A `Model` owns an assertion graph and selects `Library` objects through its
manifest. A library can contribute shapes, vocabulary and reusable templates.
For a new graph, use `Model("urn:plant:", libraries=[lib])`. For an existing
graph use the project's ontology identifier and preserve its instance IRIs.
`Model` includes an ontology declaration. Add [the selected imports](ontology_imports.md)
to that declaration before exporting. Manifest membership alone is invisible
in the saved Turtle. Use `prepare` with the original RDFLib
graph when you need to check exactly the supplied triples.

## Construct assertions

```python
from rdflib import Graph, Namespace, RDF
from buildingmotif import Model, Patch

site = Namespace("urn:plant:")
model = Model(str(site))
model.add((site.P1, RDF.type, site.Pump))
```

`add` also accepts graphs, including `Graph().parse("points.ttl")` and the
result of calling a [template](templates.md). It mutates the receiver.
Deduplicate equipment by stable site and equipment identifiers. Scope point
names by their owner if they repeat across assets. A shared suffix alone
cannot establish identity or ownership.

## Alternatives from the same baseline

```python
draft = model.fork()
draft.add((site.P1, site.feeds, site.L1))
edit = model.diff(draft)              # original → draft
alternative = Patch.add(site.P1, site.feeds, site.L2)
base = model.analyze()
left = base.evaluate(edit)
right = base.evaluate(alternative)
```

A fork detaches the graph and resolved libraries. It isolates model changes.
Python code still has its process's filesystem, network and database access.
The example has no project requirements, so conformance cannot choose a line.

`model.diff(draft)` compares assertions. Use it for edits involving existing
blank nodes and keep the patch with its originating baseline. Changes to
requirements need a separate analysis with the new manifest.

## Select, compose or reverse edits

- `Patch.add(s, p, o)` and `Patch.remove(s, p, o)` also accept a triple or graph.
  `Patch.replace(s, p, old, new)` removes just that value and adds the new one.
  Check for an absent old value in `trial.noops.remove`.
- `Patch(add=additions, remove=removals)` describes one simultaneous change.
  Contradictory operations conflict. For ordered edits, `first.then(second)`
  gives the later operation precedence on a shared triple.
- `trial.after.evaluate(next_edit)` continues a branch. Evaluate the final
  combined change against the original baseline to measure its net effect.
- `candidate = model.apply(edit)` returns a detached model. Compute
  `undo = edit.inverse(model)` against the original for a graph-level undo.
  Keep [citations](evidence.md) alongside the edit history.
- `candidate.graph.serialize(destination="candidate.ttl", format="turtle")`
  exports assertions. Use a separate, clearly labeled output for a materialized
  closure. See [storage](setup.md) for catalog saves.

For bulk mapping, a small representative example can expose a systematic error.
Cross-record constraints such as uniqueness or connectedness need the combined
graph. Preserve the mapping decisions and report unresolved records when handing
off a build. See [source records](point_labels.md).
