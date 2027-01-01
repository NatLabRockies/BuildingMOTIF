# Vocabulary and relationship paths

`v = model.vocabulary` snapshots definitions in the manifest. Use
`lib.vocabulary`, `Vocabulary(graph)` or `Vocabulary([lib1, lib2])` without a
model. Reuse the snapshot for repeated queries and refresh it after library
changes. Check `v.missing_imports` before interpreting an empty result.

## Find terms and obligations

```python
for term in v.search("pump", limit=10):
    print(term.iri, term.labels, term.types, term.deprecated, term.sources)
```

Keep the actual `term.iri` through mapping and assertion. A matching label may
belong to a tag or individual. `v.describe(iri)` also exposes definitions.
Check `sources` for support in the selected release. For a command-line
probe from the skill directory, run
`python scripts/inspect_ontology.py brick/Brick.ttl --term AHU`.
The default scope is the named graph. `--fetch-imports` searches its available
closure and can access the network. Check any unresolved imports in the output.

- `v.superclasses(cls)` and `v.properties(cls)` help find inherited patterns.
- `v.constraints(cls)` exposes targeted paths, classes, datatypes, counts and
  qualified constraints. `v.statements(cls)` uses Shifty to inspect whole
  class-targeted shapes without instance data. Use [analysis](validation.md)
  for actual violations.
- `v.query("SELECT ?p WHERE { ?c rdfs:subClassOf ?p }", c=cls)` binds RDF
  terms in trusted SPARQL. External datasets and `SERVICE` may access the network.

## From a class pair to instance connections

```python
for route in v.relationships(source_class, target_class,
                             max_hops=3, include_inverse=True, limit=10):
    print(route.classes, route.steps, route.path)
    for end in model.graph.objects(start_node, route.path):
        print(start_node, end)
```

Use `max_hops=1` for direct links. Search returns bounded candidate predicate
sequences shortest first. Domain/range hints and class-targeted SHACL constraints
can supply links. `include_inverse=True` also allows backward traversal.
`A hasProperty P` and `B observes P` let you reach B from A along
`hasProperty/^observes`. Asserting `A observes B` would change the meaning.

Paths test connectivity only. Check endpoint types and relevant intermediate
nodes. `route.classes` describes one possible binding and can contain `None`
for unknown intermediate types. Query `model.analyze().closure` to include
inferred edges. Empty results can reflect direction, search bounds, missing
definitions or unsupported path features. Arbitrary shape-to-shape search
and repetition operators are outside this API.

See the [offline path example](../examples/relationships.py).
