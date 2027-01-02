# Manifests

A model's **manifest** names the libraries that supply the rules for
`model.validate()`, `model.infer()` and `model.compile()` by default.
Using a template to make assertions leaves this selection unchanged.

## Choose requirements in memory

For example, require a point on each air handler. Use `Library.in_memory`
to give a graph of shapes a name without an ontology declaration.

```python
from rdflib import Graph, Namespace, RDF
from buildingmotif import Library, Model
from buildingmotif.namespaces import BRICK

site = Namespace("urn:site:")
shapes = Graph().parse(data="""
    @prefix sh: <http://www.w3.org/ns/shacl#> .
    @prefix brick: <https://brickschema.org/schema/Brick#> .
    <urn:site:PointCheck> a sh:NodeShape ; sh:targetClass brick:AHU ;
        sh:property [ sh:path brick:hasPoint ; sh:minCount 1 ] .
""", format="turtle")
controls = Library.in_memory("urn:site:controls", shapes)
model = Model(site.building, libraries=[controls])
model.add((site.AHU, RDF.type, BRICK.AHU))
assert model.manifest.library_names == ["urn:site:controls"]
assert not model.validate().conforms
model.add((site.AHU, BRICK.hasPoint, site.SAT))
assert model.validate().conforms
```

`model.manifest.graph` is a copy of the membership graph. It contains an
`owl:Ontology` declaration and an `owl:imports` triple per member. Names
without an IRI use the `urn:buildingmotif/library/` prefix in this graph.
Use `model.manifest.shapes_graph()` for the combined rules. Editing either
returned graph leaves membership unchanged.

## Supply imports

Detached models, including `store.model(uri)` snapshots, have no catalog
lookup or network access for resolving imports. Add the library objects
for all imported ontologies explicitly. For example, if `controls` imports
`base`, use `model.manifest.add(controls, base)`. A name alone can refer
to a known local library. Each name must identify one library.

For a live model, pass libraries from the same open store. Adding a name
looks first in the catalog and then in the ontology environment. A missing
HTTP(S) ontology can be fetched when the store permits it. By default,
`add` also records imported libraries as members. The `import_depth`
argument controls this expansion for live models only.

| Depth | Membership added |
|---|---|
| `-1` (default) | The named libraries and their transitive imports |
| `0` | The named libraries alone |
| `1` | The named libraries and their direct imports |

Removal never cascades. If you remove a library, its imports stay in the
manifest until you remove them too. Inspect `library_names` to see the
selection without loading any members.

The retired import `http://spinrdf.org/spl` contributes no rules by default.
BuildingMOTIF uses an OntoEnv alias to a local, empty ontology when SPL is
unavailable. This avoids a download even for transitive imports. The source
graph keeps its `owl:imports` triple. The empty ontology stays out of model
manifests. Other import IRIs are checked as usual.

## Handle missing libraries

An unknown name raises `ManifestLibraryNotFound` at addition time. Pass
`resolve=False` to record a name before the library is available. This
also skips import expansion. Reading `manifest.libraries` attempts to
resolve the members. Building the shapes graph also checks for missing
imports, which can raise `OntologyImportsNotFound`.

For an intentionally incomplete check, `model.validate(error_on_missing_imports=False)`
logs and skips missing members or imports. `model.fork()` and
`model.analyze()` need every member to build a snapshot, even if you
allow missing imports during analysis. `prepare(manifest=model.manifest)`
performs strict import checks. See [reusing validation
rules](../guides/v2-migration.md) for fixed RDF graphs.

## What validation actually sees

The default checks use the members' own shape collections, including
inferences made when loading them. A nonempty list of shape collections
passed to `model.validate` replaces that selection for one call. To try
an extra library temporarily, include the existing collections as well.

```python
extra = Library.in_memory("urn:site:extra", Graph().parse(data="""
    @prefix sh: <http://www.w3.org/ns/shacl#> .
    @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
    <urn:site:LabelCheck> a sh:NodeShape ; sh:targetNode <urn:site:AHU> ;
        sh:property [ sh:path rdfs:label ; sh:minCount 1 ] .
""", format="turtle"))
result = model.validate([*model.manifest.shape_collections(), extra.get_shape_collection()])
assert not result.conforms
assert model.manifest.library_names == ["urn:site:controls"]
```

## The API

| | |
|---|---|
| `model.manifest` | the manifest; a fresh object each access, over the same stored graph |
| `.add(*libs, resolve=True, import_depth=-1)` | add libraries or names, expanding imports for live libraries by default |
| `.remove(*libs)` / `.discard(*libs)` | remove; `remove` raises `KeyError` if absent, `discard` does not |
| `.clear()` / `.replace(libs)` | empty it / make `libs` the whole membership |
| `.library_names` / `.libraries` | member names, sorted / the `Library` objects, loading any not yet loaded |
| `.imports` | the members as the IRIs the graph stores them under |
| `.shape_collections()` | what `validate()`/`compile()` use |
| `.shapes_graph()` | those collections merged into one graph |
| `.graph` / `.uri` | a copy of the stored graph / the URI it declares itself under |
| `x in m`, `len(m)`, `for name in m` | membership by name, size, iteration over names |

`model.add_to_manifest(...)` and `model.remove_from_manifest(...)` are conveniences for
`add` and `discard`.

## Coming from the old API

| Was | Now |
|---|---|
| `model.get_manifest()` → `ShapeCollection` | `model.manifest` → `Manifest`; `get_manifest()` still works, warns, and returns the `Manifest` |
| `model.get_manifest().graph += shapes` | `model.manifest.add(Library.in_memory(name, shapes))` for a detached model |
| `model.add_to_manifest(shape_collection)` | `model.add_to_manifest(library)` — a `ShapeCollection` raises `TypeError` naming the fix |
| `model.replace_manifest(sc)` | `model.manifest.replace([lib])` |
| `model.update_manifest(sc)` | removed; it was already deprecated |
| `model.validate([model.get_manifest(), extra])` | `model.validate([*model.manifest.shape_collections(), extra])` |

For a live catalog, give the graph an `owl:Ontology` declaration and
load it with `Library.from_ontology(graph, store=bm)`. The ontology IRI
serves as the name. Use [explicit storage](../guides/v2-migration.md)
to choose between live handles and detached snapshots.
