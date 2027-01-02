# Moving to BuildingMOTIF v2

**Opening a BuildingMOTIF handle no longer installs a default database.**
Each handle owns its SQL catalog, graph store and ontology environment.
Start with [the public API](../tutorials/composition.md). `Model(uri, libraries=[...])`
always creates a detached model. Opening a `Store` leaves constructor defaults
alone. Save with `store.save(obj)` and read independent snapshots with
`store.model(uri)` and `store.library(name)`.

For live catalog objects, use `store=bm` explicitly. A legacy `BuildingMOTIF`
handle keeps the migration guard active until it closes. While one is open,
old factory calls such as `Model.create(uri)` need either `store=bm` or
`in_memory=True` to catch scripts that expected an implicit write.

| Previous code | v2 |
|---|---|
| `BuildingMOTIF.instance`, `get_building_motif()` | Keep the handle returned by `BuildingMOTIF(uri)` and pass it to the caller. |
| `BuildingMOTIF.clean()` | Use a context manager or commit explicitly and call `bm.close()`. |
| `Model.create(uri)` for a stored model | `Model.create(uri, store=bm)` or create in memory and call `stored = model.save(store=bm)`. |
| `Model.load(name=uri)` | `Model.load(name=uri, store=bm)` |
| `Library.by_name(name)` | `Library.by_name(name, store=bm)` |
| `Library.from_directory(path)` for a catalog | `Library.from_directory(path, store=bm)` |
| `Library.from_ontology(graph)` for catalog imports | `Library.from_ontology(graph, store=bm)` |
| `Template.load(id)`, `ShapeCollection.load(id)` | `Template.load(id, store=bm)`, `ShapeCollection.load(id, store=bm)` |
| `template.evaluate(bindings)` | `template.bind(bindings)` for a partial template or `template(bindings)` for a graph |
| `compiled.graph` | `compiled.asserted`, `compiled.inferred`, `compiled.shapes` or `compiled.union` |
| `proposal.advance()` | `trial = base.evaluate(proposal.patch)` then `next_base = trial.after` |

## Choose where to keep state

| What your application already owns | Entry point | What to keep |
|---|---|---|
| RDFLib graphs and a fixed set of shapes | `prepare(shapes=shapes)` | Reuse one validator across graphs. |
| A model, templates and several candidate edits | `Model(uri, libraries=[...])` | Use `model.analyze()` to try patches against one snapshot. |
| A catalog of reusable definitions | `Store(database_uri)` | Read detached copies with `store.model(uri)` or `store.library(name)`. |
| Code that edits catalog objects in place | `Model.load(name=uri, store=bm)` | Keep the handle open through the last use of every live object. |

## Reuse a validator in an existing RDF pipeline

If your application owns the assertions, you can keep using its RDFLib
graphs directly. For example, check whether adding a point label fixes
the reported problem.

```python
from rdflib import Graph, Literal, Namespace, RDF, RDFS
from buildingmotif import prepare

site = Namespace("urn:site:")
shapes = Graph().parse(data="""
    @prefix sh: <http://www.w3.org/ns/shacl#> .
    @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
    <urn:Label> a sh:NodeShape ; sh:targetClass <urn:site:Point> ;
        sh:property [ sh:path rdfs:label ; sh:minCount 1 ] .
""", format="turtle")
checks = prepare(shapes=shapes)
data = Graph().add((site.SAT, RDF.type, site.Point))
before = checks.validate(data)
data.add((site.SAT, RDFS.label, Literal("Supply air temperature")))
after = checks.validate(data)
delta = before.compare(after)
assert len(delta.resolved) == 1 and not delta.introduced
assert after.conforms
```

Each result captures the assertions at validation time. Compare two results
from the **same** `checks` object. Inspect `result.findings` for individual
reasons, including warnings that can coexist with `result.conforms`.
For derived facts use `checks.infer(data).inferred` or `.closure` for
assertions plus inferences. Keep the original assertions for future edits.

Supply exactly one source when preparing checks. Rebuild the validator
when your rules change.

- `shapes=graph` uses a nonempty graph you supply. Resolve its imports first.
- `manifest=model.manifest` checks imports and uses the member libraries.
- `turtle=closure_bytes` replays an already assembled UTF-8 Turtle snapshot
  verbatim. This includes Brick inverse axioms that the graph and manifest
  paths normally suppress during validation. Choose this for exact replay
  of cached rules.

## Work in memory and save once

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from rdflib import Graph, Namespace, RDF
from buildingmotif import Library, Model, Store
from buildingmotif.namespaces import PARAM

plant = Namespace("urn:plant:")
equipment = Library.in_memory("equipment")
equipment.create_template("pump", Graph().add((PARAM.name, RDF.type, plant.Pump)))
model = Model(plant.model, libraries=[equipment])
model.add(equipment["pump"](name=plant.P1))

with TemporaryDirectory() as directory:
    uri = f"sqlite:///{Path(directory) / 'plant.db'}"
    with Store(uri) as store:
        store.save(equipment)
        store.save(model)
    with Store(uri, create_tables=False) as store:
        snapshot = store.model(plant.model)
        definition = store.library("equipment")["pump"]

snapshot.add(definition(name=plant.P2))
assert (plant.P2, RDF.type, plant.Pump) in snapshot.graph
assert (plant.P2, RDF.type, plant.Pump) not in model.graph
```

Replace the temporary database with a persistent path to keep your work.
`store.save(obj)` inserts a new copy, rejects a name collision and returns
`None`. Save each manifest library first. A model save checks each destination
library's shape graph and records the manifest membership. Keep a model and
its libraries together, either all detached or all live on the same handle.

## Read an existing catalog and detach a definition

The catalog schema and graph identifiers are unchanged. Reopen the same
database with its existing graph store path. Pass `graph_store_path` if
the installation used a custom location. For example, use a live
in-memory catalog to load and detach an existing definition.

```python
with Store("sqlite://") as store:
    store.save(equipment)
    store.save(model)
    live = Model.load(name=plant.model, store=store)
    snapshot = live.fork()
    library = Library.by_name("equipment", store=store)
    definition = library.get_template_by_name("pump").resolve()
```

`model.save(store=store)` also returns a live object on insertion. A stored
object writes through to its own store. The context commits on success and
rolls SQL back on error. The graph store receives triples immediately, so use
`model.fork()` for speculative changes. Keep separate databases and graph
store directories for independent handles.

Resolve before closing a store. `template.resolve()` returns one independent
definition with dependencies expanded. `library.resolve()` does the same for
the entire library. A model fork includes these resolved libraries. To
copy the original dependency mappings, call `library.save(store=destination)`
while the source is open and copy its referenced libraries too.

Detached directory loading reads the existing YAML and RDF files. For
cross-library dependencies, call `equipment.link(parts)` before resolving
a template that names the parts library. Local template inference uses
the supplied ontology graph. Use an explicit catalog for OntoEnv import
discovery. Manifest membership controls model reasoning separately.

## Bind a stream of records

Continue with `definition`, `plant` and `snapshot` from the in-memory example.
Pass an iterable of `(source coordinate, bindings)` pairs to a resolved
template's `instantiate_rows`. Each input yields its coordinate and either
a graph or an `IncompleteTemplateError` listing the missing parameters.
A caller can stop, skip the failed row, or collect several graphs into
one patch for validation.

```python
from buildingmotif import Patch
from buildingmotif.dataclasses import IncompleteTemplateError

batch = Graph()
rows = [(2, {"name": plant.P3}), (3, {})]
for row, result in definition.instantiate_rows(rows):
    if isinstance(result, IncompleteTemplateError):
        print(row, result.missing)
    else:
        batch += result
trial = snapshot.analyze().evaluate(Patch(add=batch))
```
