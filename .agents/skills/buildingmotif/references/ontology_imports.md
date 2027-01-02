# Ontology inputs and imports

## One model file

An RDF model can identify its requirements directly. Use one named
`owl:Ontology` and put `owl:imports` on that subject. For example, a site
using WaTr 0.2 could start with this header.

```turtle
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix watr: <https://watermetadata.org/ontology/watr#> .

<urn:example:ro-train> a owl:Ontology ;
    owl:imports <https://watermetadata.org/ontology/0.2/watr> .
```

Use the release the project chose. `watr:` abbreviates term IRIs. The
versioned IRI identifies the imported ontology. Its download URL can differ.
Declare direct dependencies and let OntoEnv follow their own imports.
Keep site identifiers and imported definitions separate.

`Model.from_file(path, in_memory=True)` preserves the header. It does not
populate `model.manifest`. Conversely, `model.manifest.add(lib)` selects
definitions in Python without writing import triples to `model.graph`.
To export a reusable file, add the header to the assertion graph explicitly
and serialize that graph. Avoid exporting the store's manifest graph as the
model or copying every transitive dependency into the header.

## Validate the saved file

Run the [validation helper](../scripts/validate_model.py) with the Python
interpreter in the skill entry. Use the absolute path to the script when
working outside the skill directory. Resolve the model path from the working
directory. For trusted imports with permission to retrieve them, run

```bash
python scripts/validate_model.py draft.ttl --fetch-imports
```

Network access is off by default. If project files or a local cache are
available, register each relevant ontology with `--ontology PATH`. For
example, the following uses two local definitions.

```bash
python scripts/validate_model.py draft.ttl --ontology site.ttl --ontology devices.ttl
```

The helper uses the model's declared IRIs to select definitions, resolves
dependencies separately, and runs `prepare(shapes=...).validate(data)`.
It reports the loaded ontologies and findings. Exit 0 means the engine
reported conformance. Exit 1 accompanies a nonconforming report. A missing
header, unresolved import or absence of targets stops the check with exit 2.
An exception or missing report means validation did not finish.

If a download fails, look for a matching release in the project's cache or
published artifacts. An unresolved import is a reason to report incomplete
validation and name the IRI. Keep structural observations separate. Check
whether the intended classes and relationships actually occur in the model
and whether the loaded shapes target them. A clean report can be vacuous.

A project may also supply custom shapes or a preassembled snapshot.
[Prepared checks](validation.md) let you test that explicit scope. Name
the override if it differs from the version in the model. No conventional
sidecar filename is required.

## Local definitions

`Library.from_ontology(path, run_shacl_inference=False, infer_templates=False)`
reads the named resource into memory. The two flags skip rule execution on
the ontology and template generation respectively. Model inference is
separate. A local file can declare `owl:imports` without including those
definitions. Detached loading does not chase them.

Provide the matching libraries in `Model(uri, libraries=[...])` or use a
self-contained closure in `Library.in_memory("project", graph)`.
`model.vocabulary.missing_imports` lists unresolved declarations in its
snapshot. The bundled Brick graph alone can lack BACnet, REC and QUDT.
Validation checks imports by default. For a deliberately partial experiment,
`model.analyze(error_on_missing_imports=False)` and
`model.validate(error_on_missing_imports=False)` permit missing imports.
Identify the missing definitions and limit conclusions accordingly.

## Resolve a local collection with OntoEnv

```python
from buildingmotif import Store, Vocabulary

with Store("sqlite://", ontology_offline=True,
           ontology_search_directories=["/path/to/ontologies"]) as store:
    env = store.ontology_environment
    root = env.add("/path/to/ontologies/plant.ttl", fetch_imports=True)
    closure, names = env.closure_copy(root)
    print(root, names, env.missing_imports(root))
    v = Vocabulary(closure)
```

`env.graph_copy(root)` returns the direct graph. `closure_copy` includes
available imports. Use the name returned by `add`, since a file location,
ontology IRI and version IRI can differ. Record the resolved versions for a
repeatable check. If an import is absent, compare its declared IRI against
the local ontology headers and aliases.

## Catalog-backed loading

`Library.from_ontology(path, store=store, fetch_imports=True,
run_shacl_inference=False)` can also populate catalog libraries. This form
can overwrite existing entries by name. Use a scratch store when inspecting
a new release. `overwrite=False` can reuse an existing entry.

- `ontology_offline=True` limits resolution to local resources. Use trusted
  input paths. With network resolution enabled imports can initiate downloads.
- `ontology_fetch_imports` controls the store's default for library loads.
  `fetch_imports=False` skips fetching during a particular load.
- `ontology_strict=True` makes unresolved imports an error at resolution.
  `ontology_cache_path` allows reuse across sessions.
- Manifest membership controls reasoning. Inspect `model.manifest.library_names`
  and `model.manifest.shapes_graph()` when a loaded definition seems inactive.
