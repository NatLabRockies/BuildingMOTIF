# Reusing graph patterns

See the [runnable pump and meter example](../examples/templates.py) for
composition or [writing templates](writing_templates.md) for YAML.

## Load and inspect

```python
from buildingmotif import Library

lib = Library.from_directory("equipment")
for definition in lib.get_templates():
    print(definition.name, definition.parameters)
pump = lib["pump"]
print(pump.required, pump.parameters)
```

`lib["pump"]` resolves dependencies. To inspect the original definition use
`lib.get_template_by_name("pump")`. For cross-library dependencies in
detached libraries, call `lib.link(parts)` before resolving a template that
names `parts`. Use `template.resolve()` to detach a live definition while its
store is open.

`Library.from_ontology("brick/Brick.ttl", run_shacl_inference=False)`
generates templates from eligible class and shape definitions. Inspect their
parameters and actual triples. Alternative shapes can yield several patterns.
A template covers only part of what a shape can require. Check the result
against the selected requirements.

## Compose, instantiate or match

- `pump.bind(system=site.CHW)` returns a reusable partial template.
  `pump(name=site.P1, system=site.CHW)` produces a graph. Pass RDFLib
  terms. A dictionary works for names containing hyphens. Missing required
  bindings raise `IncompleteTemplateError`. Unbound optional parameters drop
  the triples that depend on them.
- `pump.join(meter, on={"name": "owner"}, prefix="flow")` identifies
  the left pump name with the right meter owner. Other right parameters
  gain the prefix. `meter.rename({"unit": "scale"})` changes a parameter
  name. These operations preserve the original definitions.
- `meter.match(model)` yields candidate subgraphs. Inspect `match.bindings`,
  `match.graph` and `match.remaining`. A complete match has `remaining is None`.
  For a partial match, inspect the missing bindings and supporting evidence.
  Matching can grow rapidly with pattern size. Try a small, bound pattern.

## Repeated source rows

```python
from buildingmotif.dataclasses import IncompleteTemplateError

# rows yields (source coordinate, dict of parameter → RDF term)
for source, result in pump.instantiate_rows(rows):
    if isinstance(result, IncompleteTemplateError):
        print(source, result.missing)
    else:
        draft.add(result)
```

Use `draft = model.fork()` for an exploratory batch. Keep row identifiers
with the generated triples for review. See [edits](building_models.md) and
[evidence](evidence.md).
