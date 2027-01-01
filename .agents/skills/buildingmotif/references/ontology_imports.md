# Ontology inputs and imports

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
