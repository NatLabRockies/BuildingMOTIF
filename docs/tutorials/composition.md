# Compose templates and try edits

A pump needs a name. Two pumps belong to the same chilled water system and one has a temperature sensor. Build this example offline with RDFLib and BuildingMOTIF.

## Define the reusable pieces

~~~python
from rdflib import Graph, Literal, Namespace, RDF
from buildingmotif import Library, Model, Patch, Store
from buildingmotif.namespaces import PARAM

ex = Namespace("urn:plant:")
shapes = Graph().parse(data="""
    @prefix ex: <urn:plant:> .
    @prefix sh: <http://www.w3.org/ns/shacl#> .
    ex:PumpShape a sh:NodeShape ; sh:targetClass ex:Pump ;
        sh:property [ sh:path ex:name ; sh:minCount 1 ] .
""", format="turtle")
equipment = Library.in_memory("equipment", shapes)
equipment.create_template(
    "pump",
    Graph().add((PARAM.name, RDF.type, ex.Pump))
           .add((PARAM.name, ex.system, PARAM.system)),
)
equipment.create_template(
    "sensor",
    Graph().add((PARAM.name, RDF.type, ex.Sensor))
           .add((PARAM.equipment, ex.point, PARAM.name))
           .add((PARAM.name, ex.unit, PARAM.unit)),
    optional_args=["unit"],
)
~~~

For an existing library, use `Library.from_directory(path)` or `Library.from_ontology(path)`. Indexing a library expands the named template's dependencies. Use `get_template_by_name` to edit its original definition.

Detached libraries read local definitions only. For example, the bundled
`Library.from_ontology("brick/Brick.ttl")` still declares imports of BACnet,
QUDT and REC. Add the imported libraries to the manifest or use a catalog
with [OntoEnv import resolution](../explanations/manifests.md). Validation
and analysis check imports by default. For a deliberately partial experiment,
pass `error_on_missing_imports=False` to both methods. Results then cover
only the available definitions.

## Share a system and connect a sensor

~~~python
model = Model("urn:plant/", libraries=[equipment])
pump = equipment["pump"].bind(system=ex.CHW)
sensor = equipment["sensor"]
instrumented = pump.join(sensor, on={"name": "equipment"}, prefix="temperature")
assert instrumented.required == {"name", "temperature_name"}
assert "temperature_unit" in instrumented.parameters

model.add(
    instrumented(name=ex.P1, temperature_name=ex.T1),
    pump(name=ex.P2),
    (ex.P2, ex.name, Literal("Standby")),
)
assert (ex.P1, ex.point, ex.T1) in model.graph
assert not model.validate().conforms
~~~

`bind` returns a template. Calling it produces a graph, drops triples with unbound optional parameters and raises if any required parameter is missing. Supply RDFLib terms. For keys containing hyphens, pass a dictionary as the first argument.

`on` maps left parameters to right parameters. An identified parameter is required if either side requires it. The prefix applies to every other right parameter. Accidental collisions raise an error. Use `sensor.rename({"unit": "scale"})` to choose names directly. Each operation leaves the inputs reusable.

`sensor.match(model)` yields full and partial matches. Inspect `match.bindings`, `match.graph` and `match.remaining`. The last is a partially bound template or `None` for a complete match. Matching enumerates subgraphs, so use small patterns.

## Try two continuations from one result

~~~python
base = model.analyze()
missing, = base.findings
assert missing.focus == ex.P1
name = Patch.add(ex.P1, ex.name, Literal("Primary"))
named = base.evaluate(name)
assert named.resolved == (missing,) and named.conforms

celsius = Patch.add(ex.T1, ex.unit, ex.Celsius)
fahrenheit = Patch.add(ex.T1, ex.unit, ex.Fahrenheit)
a = named.after.evaluate(celsius)
b = named.after.evaluate(fahrenheit)
assert a.conforms and b.conforms
assert (ex.T1, ex.unit, ex.Celsius) not in b.after.asserted
assert not base.conforms
~~~

Each analysis captures assertions and library shapes. Its `asserted`, `inferred`, `closure` and `shapes` properties return independent graphs. `facts` groups the asserted and inferred graphs. Validation, explicit inference and repair sessions run on demand. Each trial validates the edited assertions in full. With manifest shapes, descendants share one prepared pyshifty validator. Use `trial.after.explain(issue)` for a finding from the trial.

Both units satisfy these shapes. Suppose the point list says Celsius. Choose the corresponding edit and keep the original model for comparison.

~~~python
edit = name.then(celsius)
candidate = model.apply(edit)
assert set(candidate.graph) == set(a.after.asserted)
undo = edit.inverse(model)
assert set(candidate.apply(undo).graph) == set(model.graph)
~~~

`Patch.add` and `Patch.remove` take a graph, a triple or three terms. Chaining them describes one simultaneous change and rejects contradictions. `Patch.replace(s, p, old, new)` changes one exact value. With `then`, the last operation on a triple wins. Compute the inverse against the original model so redundant additions and absent removals stay harmless. Use a fork and `model.diff(fork)` for existing blank nodes.

## Save the selected model

~~~python
from pathlib import Path
from tempfile import TemporaryDirectory

with TemporaryDirectory() as directory:
    uri = f"sqlite:///{Path(directory) / 'plant.db'}"
    with Store(uri) as store:
        store.save(equipment)
        store.save(candidate)
    with Store(uri) as store:
        saved = store.model(model.name)
        definitions = store.library("equipment")

assert saved.validate().conforms
assert "unit" in definitions["sensor"].parameters
~~~

Saves create new entries and reject duplicate names. Reads return detached snapshots that survive closing the store. For live catalog handles, see the [migration guide](../guides/v2-migration.md).
