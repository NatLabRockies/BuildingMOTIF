# Validating and repairing with pyshifty

BuildingMOTIF v2 uses pyshifty 0.7.0 for algebraic validation and repair.
For a single stored model, call `model.validate()`. When comparing multiple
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
assert before.witnesses[0].focus == ex.pump
```

This example works without a database. With an existing model, use
`checks = prepare(manifest=model.manifest)` and `checks.validate(model.graph)`.
The manifest resolves its members at preparation time. Prepare again after
changing a library or manifest. An empty selection cannot be prepared.
Use `model.validate()` when the shapes are embedded in the data.

Each validation copies the input assertions. Inspect `result.violations`
for structured findings. Reading `result.witnesses` initializes a repair
session for that snapshot. For template guidance, supply
`repair_libraries=[library]` to `checks.validate` and keep the library open
while generating proposals. Validate a proposed graph before saving it and
check its factual claims against the available evidence.

See the [model repair notebook](https://github.com/NatLabRockies/BuildingMOTIF/blob/v2-develop/notebooks/Existing-model-repair-with-pyshifty.ipynb)
for a longer walkthrough.

## Work without a store

Use `in_memory=True` on `Model.create`, `Model.from_graph` or `Model.from_file`
to keep the model independent of any open database. The default still uses
the active store. An in-memory library copies a local RDF graph. Supply its
imports as additional library objects in the same manifest. Detached
manifests never fetch imports or look up a stored library by name.
Missing imports raise by default. If you deliberately want partial results,
`model.infer(error_on_missing_imports=False)` logs unresolved imports and
runs the available rules. For an already resolved RDF graph, use
`prepare(shapes=graph)` to use exactly the supplied shapes without
reconstructing the import catalog.

```python
from rdflib import Graph, Namespace, RDF
from buildingmotif.dataclasses import Library, Model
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
model = Model.create(uri=plant.model, in_memory=True)
model.manifest.add(library)
model.add_graph(pump.substitute({"name": plant.P1}).to_graph())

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

This first in-memory path supports independent template definitions and
substitution. Use a stored library for dependency resolution and automatic
template inference. To retain a detached model across sessions, serialize
its graph and keep its library sources separately.

Explicit inference keeps Brick inverse axioms. A rule can therefore derive
`brick:isPointOf` from an asserted `brick:hasPoint`. Validation retains its
existing normalization for point templates. Validate the assertions directly
to avoid promoting inferred relationships into asserted data.
