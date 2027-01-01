# Running BuildingMOTIF v2

Use the project's existing Python environment and lockfile. This skill uses
the public v2 imports. If they fail, check the interpreter and installed
revision before changing dependencies.

```bash
python -c "from buildingmotif import Model, Library, Patch, Store, Vocabulary, prepare"
```

In a v2 checkout, `uv sync --locked` installs the project and its compatible
pyshifty and OntoEnv versions. For a separate scratch environment with a local
checkout, use Python 3.11 or 3.12 and `uv pip install /path/to/BuildingMOTIF-v2`.
Use the same commit as the skill for reproducibility. Only [document indexing
and retrieval](knowledge_service.md) need the knowledge extra.

## Choose the lifetime of the data

`Model(uri, libraries=[lib])`, `Library.in_memory(name, graph)` and
`Library.from_directory(path)` work in memory. Use a `Store` for durable
catalog entries or [import resolution](ontology_imports.md).

```python
from buildingmotif import Store

with Store("sqlite:///project.db") as store:
    store.save(lib)
    store.save(model)

with Store("sqlite:///project.db") as store:
    snapshot = store.model(model.name)
    definitions = store.library(lib.name)
```

Save each new manifest library before its model. Saves insert new entries
and reject duplicate names. Reads above are detached snapshots that survive
closing the store. Saving a modified snapshot under the same name will fail.

For live catalog handles use explicit `store=store` with `Model.create`,
`Model.load`, `Library.from_ontology` or `Library.by_name`. Live graphs write
through immediately, even before SQL commit. Fork a live model for tentative
changes and resolve any live template dependencies before closing.
In code with a legacy `BuildingMOTIF` handle open, use `in_memory=True` on
factory calls intended to be detached.

## Locate definitions

Packaged resources include `brick/Brick.ttl`, `constraints/constraints.ttl` and
`bacnet/brick.yml`. For an external path that collides with a builtin, pass
the absolute path. Sample Guideline 36, chiller plant and 223P template
directories live in the source repository. Supply the project's chosen
223P or WaTr release separately.
