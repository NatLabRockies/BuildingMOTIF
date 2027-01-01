# Moving to explicit storage in v2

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

## Work in memory and save once

```python
from rdflib import Graph, Namespace, RDF
from buildingmotif import BuildingMOTIF
from buildingmotif.dataclasses import Library, Model
from buildingmotif.namespaces import PARAM

plant = Namespace("urn:plant:")
equipment = Library.in_memory("equipment")
pump = equipment.create_template("pump", Graph().add((PARAM.name, RDF.type, plant.Pump)))
model = Model.create(plant.model, in_memory=True)
model.manifest.add(equipment)
model.add_graph(pump.substitute({"name": plant.P1}).to_graph())

with BuildingMOTIF("sqlite:///plant.db") as bm:
    equipment.save(store=bm)
    stored = model.save(store=bm)
    assert stored.id is not None and model.id is None
```

Both save methods create a new stored copy and reject a name collision.
Save each library first. A model save checks each destination library's
shape graph and records the manifest membership. A stored object writes
through to its own store. The context commits on success and rolls SQL
back on error. The graph store receives triples immediately, so use
`model.fork()` for speculative changes. Keep separate databases and graph
store directories for independent handles.

## Read an existing catalog and detach a definition

The catalog schema and graph identifiers are unchanged. Reopen the same
database with its existing graph store path. Pass `graph_store_path` if
the installation used a custom location.

```python
with BuildingMOTIF("sqlite:///plant.db", create_tables=False) as bm:
    saved = Model.load(name=str(plant.model), store=bm)
    snapshot = saved.fork()
    library = Library.by_name("equipment", store=bm)
    definition = library.get_template_by_name("pump").resolve()

second = definition.substitute({"name": plant.P2}).to_graph()
snapshot.add_graph(second)
assert (plant.P2, RDF.type, plant.Pump) in snapshot.graph
```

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

Pass an iterable of (source coordinate, bindings) pairs to a resolved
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
