# Validating and repairing with pyshifty

BuildingMOTIF v2 uses pyshifty 0.7.0 for algebraic validation and repair.
For a single model, call `model.validate()`. When comparing multiple
graphs with the same rules, prepare those rules once.

```python
from rdflib import Graph, Literal, Namespace, RDF
from buildingmotif import prepare

ex = Namespace("urn:plant:")
shapes = Graph().parse(
    data="""
    @prefix sh: <http://www.w3.org/ns/shacl#> .
    @prefix ex: <urn:plant:> .
    ex:DeviceShape a sh:NodeShape ; sh:targetClass ex:Device ;
        sh:property [ sh:path ex:name ; sh:minCount 1 ] .
    """,
    format="turtle",
)
checks = prepare(shapes=shapes)
device = Graph().add((ex.pump, RDF.type, ex.Device))
before = checks.validate(device)
device.add((ex.pump, ex.name, Literal("Pump")))
after = checks.validate(device)
assert not before.conforms and after.conforms
assert before.findings[0].focus == ex.pump
assert len(before.compare(after).resolved) == 1
```

This example works without a database. With an existing model, use
`checks = prepare(manifest=model.manifest)` and `checks.validate(model.graph)`.
The manifest resolves its members at preparation time. Prepare again after
changing a library or manifest. An empty selection cannot be prepared.
Use `model.validate()` when the shapes are embedded in the data.

Each validation copies the input assertions. Inspect `result.findings`
for structured findings. Reading `result.witnesses` initializes a repair
session for that snapshot. For template guidance, supply
`repair_libraries=[library]` to `checks.validate` and keep the library open
while generating proposals. Validate a proposed graph before saving it and
check its factual claims against the available evidence.

See the [model repair notebook](https://github.com/NatLabRockies/BuildingMOTIF/blob/v2-develop/notebooks/Existing-model-repair-with-pyshifty.ipynb)
for a longer walkthrough.

## Work without a store

Use `Model(uri)` to create a detached model. You can also pass `in_memory=True` on `Model.create`, `Model.from_graph` or `Model.from_file`
to keep the model independent of any open database. The stored constructors require
`store=bm`. An in-memory library copies a local RDF graph. Supply its
imports as additional library objects in the same manifest. Detached
manifests never fetch imports or look up a stored library by name.
Missing imports raise by default. If you deliberately want partial results,
`model.infer(error_on_missing_imports=False)` logs unresolved imports and
runs the available rules. For an already resolved RDF graph, use
`prepare(shapes=graph)` to apply the usual validation policy. To replay an
exact serialized closure, see the [migration guide](../guides/v2-migration.md).

```python
from rdflib import Graph, Namespace, RDF
from buildingmotif import Library, Model
from buildingmotif.namespaces import PARAM

plant = Namespace("urn:plant:")
rules = Graph().parse(
    data="""
    @prefix ex: <urn:plant:> .
    @prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
    @prefix sh: <http://www.w3.org/ns/shacl#> .
    ex:PumpShape a sh:NodeShape ; sh:targetClass ex:Pump ;
        sh:rule [ a sh:TripleRule ; sh:subject sh:this ;
                  sh:predicate rdf:type ; sh:object ex:Device ] .
    """,
    format="turtle",
)
library = Library.in_memory("equipment", rules)
pump = library.create_template("pump", Graph().add((PARAM.name, RDF.type, plant.Pump)))
model = Model(plant.model, libraries=[library])
model.add(pump(name=plant.P1))

facts = model.infer()
assert (plant.P1, RDF.type, plant.Pump) in facts.asserted
assert (plant.P1, RDF.type, plant.Device) in facts.inferred
assert (plant.P1, RDF.type, plant.Device) not in model.graph
assert model.validate().conforms
```

Both `model.infer()` and `checks.infer(model.graph)` run pyshifty rules.
The latter reuses the shapes snapshot selected when preparing the checks.
The result contains the original assertions, newly inferred triples and
their union (`facts.closure`). Each call takes a fresh snapshot. Removing
a supporting assertion can therefore retract a derived fact on the next
call. Export `model.graph` to retain the assertions alone.

Detached libraries support template definitions, dependency resolution and
substitution. Use an explicit catalog for import-aware
template inference. To retain a detached model across sessions, serialize
its graph and keep its library sources separately.

Explicit inference keeps Brick inverse axioms. A rule can therefore derive
`brick:isPointOf` from an asserted `brick:hasPoint`. Validation retains its
existing normalization for point templates. Validate the assertions directly
to avoid promoting inferred relationships into asserted data.

## Compare edits without saving

A fork is an ordinary in-memory Model. It copies assertions, blank nodes,
description and loaded libraries, including their templates. Forking a stored
model inlines template dependencies and allocates no stored IDs. Load any
missing manifest members before taking a snapshot.

```python
from rdflib import Graph, Literal, Namespace, RDF
from buildingmotif import Patch
from buildingmotif import Library, Model

ex = Namespace("urn:device:")
rules = Graph().parse(
    data="""
    @prefix sh: <http://www.w3.org/ns/shacl#> .
    @prefix ex: <urn:device:> .
    @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
    ex:DeviceShape a sh:NodeShape ; sh:targetClass ex:Device ;
        sh:property [ sh:path ex:name ; sh:minCount 1 ; sh:datatype xsd:string ] .
    """,
    format="turtle",
)
equipment = Library.in_memory("equipment", rules)
model = Model(ex.plant, libraries=[equipment])
model.add((ex.pump, RDF.type, ex.Device))

base = model.analyze()
candidate = model.fork()
candidate.add((ex.pump, ex.name, Literal("Pump")))
change = model.diff(candidate)
good = base.evaluate(change)
assert good.conforms and good.is_sound and good.is_progress
assert set(change.apply(model).graph) == set(candidate.graph)

bad = base.evaluate(Patch(add=Graph().add((ex.pump, ex.name, Literal(42)))))
assert bad.is_progress and not bad.is_sound
assert len(bad.resolved) == len(bad.introduced) == 1
assert not base.report.conforms
```

Each call on `base` validates a fresh edit to the original assertions.
Use `good.after.evaluate(patch)` to [continue from a trial](composition.md).
The engine validates each candidate in full. Explicit inference runs only
when you inspect derived facts or their changes. With manifest shapes, all
descendants reuse one prepared validator. With no shapes in the manifest, pyshifty reads shapes from each
data graph. Import checks are strict by default. Use
`model.analyze(error_on_missing_imports=False)` only for intentionally
partial closures. Missing imports produce warnings. A missing member
library still prevents a snapshot.

- `asserted_delta.add` and `.remove` contain the effective edits.
  `noops` records redundant additions and absent removals. A triple on
  both sides of a patch raises an error.
- `inferred_delta` compares the derived-only sets. Asserting a previously
  inferred fact removes it from that set while retaining it in the closure.
- `resolved`, `introduced` and `remaining` count individual reasons,
  including duplicates. A simple predicate is in `finding.path`. A compound
  path is in `finding.path_expression`. `trial.report` contains all findings
  after the change.
- A diff pins the model URI, manifest membership, library triples and prefix
  bindings. Start a new comparison after changing them. Use a fork and diff
  when referencing existing blank nodes. Independently parsed graphs have
  separate blank-node scopes.

Repair uses the same evaluation path. The witness is available only when
pyshifty can align a unique repair failure to the finding.

```python
issue = base.report.findings[0]
witness = base.explain(issue)
if witness is not None:
    for proposal in base.repairs(issue, templates=equipment, limit=3):
        if proposal.is_blocked:
            continue
        trial = base.evaluate(proposal.patch)
        print(proposal.origin, trial.resolved, trial.introduced)
```

Template guidance is optional. The proposal retains its origin and native
gate verdict. A successful trial establishes conformance under the selected
rules. Check the source evidence before choosing an edit. Neither evaluation
nor applying a patch publishes a change.
