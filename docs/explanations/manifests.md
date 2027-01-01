# Manifests

A model's **manifest** is the set of libraries that model claims to satisfy. It is what
`model.validate()` and `model.compile()` check against when you give them nothing else,
which makes it the standing answer to "what is this model supposed to be?".

```python
model.manifest.add(brick, g36)           # Library objects, names, or iterables
model.manifest.remove(g36)
model.manifest.library_names             # ['https://brickschema.org/schema/1.4/Brick']
model.validate()                         # against exactly those libraries
```

## Why a set of libraries, and not a graph of shapes

Manifests used to be a shape collection you appended to:

```python
model.get_manifest().graph += my_shapes.graph      # no longer supported
```

Shapes arrived by being *copied in*, and that one fact caused the rest:

- **It could grow but not shrink.** Once a shape's triples were in the manifest graph,
  removing "the G36 requirements" meant finding and deleting the right triples. There was
  no name to subtract.
- **It could not say where anything came from.** Two shapes with the same URI, one from a
  library and one hand-written, were indistinguishable after the copy.
- **It went stale.** Re-loading a library with corrected shapes left the manifest holding
  the old copy.
- **It could only be inspected by reading triples.** "What is this model validated
  against?" had no cheap answer.

Naming libraries fixes all four at once. A manifest is now stored as an RDF graph
containing an `owl:Ontology` declaration and one `owl:imports` per member, and nothing
else:

```turtle
<urn:bldg/manifest> a owl:Ontology ;
    owl:imports <https://brickschema.org/schema/1.4/Brick> ;
    owl:imports <urn:my/site-requirements> .
```

`model.manifest.graph` hands you a copy of that graph to serialize or diff. Editing the
copy does nothing — the way to change a manifest is `add`/`remove`.

## Shapes get in by being a library

There is no back door for loose shapes, which is the point: a shape without a library has
no name for the manifest to hold. Writing the shapes into a graph with an `owl:Ontology`
declaration and loading it is the whole ceremony:

```python
shapes = rdflib.Graph().parse(data="""
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix sh: <http://www.w3.org/ns/shacl#> .
<urn:my/site-requirements> a owl:Ontology .
<urn:my/site-requirements#ahu> a sh:NodeShape ; sh:targetClass brick:AHU .
""")
model.manifest.add(Library.from_ontology(shapes, store=bm))
```

The library's name is the URI of that declaration, and that URI is what appears in the
manifest graph. A library loaded from a *directory* is named after the directory, which is
not a URI; those are carried in the graph under `urn:buildingmotif/library/<name>` and
mapped back when read, so they can be manifest members without inventing a URL for them.

## Adding a library you have not loaded

`add` takes names, not just `Library` objects, and resolves a name it does not recognize:

1. a library already in the database, then
2. an ontology the ontology environment already has cached — loaded as a library, no
   network, then
3. for an `http(s)` name, a fetch, if the active `BuildingMOTIF` permits fetching.

So `model.manifest.add("https://brickschema.org/schema/1.4/Brick")` works on a machine
that has never seen Brick. A name that resolves nowhere raises
`ManifestLibraryNotFound` **at `add` time** rather than at validation time, which is where
a typo would otherwise surface. To record an import deliberately before its library
exists, pass `resolve=False`; `model.validate(error_on_missing_imports=False)` then skips
what it cannot resolve instead of raising. `resolve=False` skips the import expansion below
too — nothing was loaded, so there is nothing to read imports from.

## Imports are followed when you add, not when you validate

Adding a library adds what it imports, transitively, as members of their own:

```python
model.manifest.add(shapes_lib)       # shapes_lib owl:imports Brick
model.manifest.library_names
# ['https://brickschema.org/schema/1.4/Brick', 'urn:my/shapes']
```

So a manifest is an **explicit and complete list**: what `library_names` shows is exactly
what the model is compiled and validated against, with no resolution step in between that
could quietly add or drop a graph. `model.manifest.shapes_graph()` is simply the union of
the members' shape collections — no OntoEnv call, no import resolution, nothing written on
a read path.

`import_depth` controls how far `add` follows, using OntoEnv's own meaning: `-1` (the
default) for the full closure, `0` for the named library alone, `1` for it and what it
imports directly. For a library OntoEnv knows, the names come from `list_closure`, which is
a name lookup rather than a graph build; for one it does not know — a directory-loaded
library, named after its directory — the same walk runs over the library's own shape
collection, which is where its `owl:imports` live.

Two consequences worth knowing:

- **Removal does not cascade.** `remove(shapes_lib)` leaves Brick a member, because the
  manifest is a flat set that reads as exactly what it is. Remove Brick too if you mean to.
- **Validation sees each library's own stored graph**, including whatever SHACL inference
  added when the library was loaded — not a separately stored copy of the same ontology.
  That is the reason imports expand into membership rather than being resolved through the
  ontology environment at validation time, where the graph served is OntoEnv's copy.

`shapes_graph()` still asks OntoEnv one question — the same one
`ShapeCollection.resolve_imports` has always asked: is anything imported here unaccounted
for? Expansion normally makes the answer no; it catches a library reloaded with new imports
since it was added, or one added with `import_depth=0`. It raises
`OntologyImportsNotFound` unless `error_on_missing_imports=False`.

## What validation actually sees

`model.manifest.shape_collections()` is the list `validate()` and `compile()` use: the
shape collection of each member library, in name order. The manifest's own graph is *not*
in that list — it holds imports, not shapes.

Both work on **exactly** those members. Neither resolves imports: a dependency is validated
and compiled against only if it is itself a member, which `add` arranges. Add a library
with `import_depth=0` and its imports are genuinely absent from both — that is the
difference between "the manifest lists it" and "something will find it later", and the
manifest only ever means the first.

Passing shape collections explicitly still bypasses the manifest entirely:
`model.validate([sc1, sc2])` checks against exactly those. To validate against the
manifest *plus* extras, spread it in:

```python
model.validate([*model.manifest.shape_collections(), extra.get_shape_collection()])
```

## The API

| | |
|---|---|
| `model.manifest` | the manifest; a fresh object each access, over the same stored graph |
| `.add(*libs, resolve=True, import_depth=-1)` | add libraries, their names, or iterables of either, plus what they import |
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
| `model.get_manifest().graph += shapes` | `model.manifest.add(Library.from_ontology(shapes))` |
| `model.add_to_manifest(shape_collection)` | `model.add_to_manifest(library)` — a `ShapeCollection` raises `TypeError` naming the fix |
| `model.replace_manifest(sc)` | `model.manifest.replace([lib])` |
| `model.update_manifest(sc)` | removed; it was already deprecated |
| `model.validate([model.get_manifest(), extra])` | `model.validate([*model.manifest.shape_collections(), extra])` |

The one migration that needs thought is the first form of appending shapes: those shapes
need a home with a name. `Library.from_ontology(graph)` gives them one, taking the name
from the graph's `owl:Ontology` declaration — add that declaration if the graph has none,
since it is what the manifest will record.
