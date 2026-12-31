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
