# Discover vocabulary and follow relationship paths

Suppose a pump has a property that a sensor observes. To find the sensor from the pump, follow `hasProperty` forward and `observes` backward. BuildingMOTIF can discover this path from class definitions before any particular pump or sensor exists.

## Start with a snapshot

~~~python
from rdflib import Graph, Namespace, RDF
from buildingmotif import Library, Model

ex = Namespace("urn:plant:")
schema = Graph().parse(data="""
    @prefix ex: <urn:plant:> .
    @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
    @prefix sh: <http://www.w3.org/ns/shacl#> .

    ex:Pump rdfs:subClassOf ex:Equipment .
    ex:ObservableProperty rdfs:subClassOf ex:Property .
    ex:hasProperty rdfs:domain ex:Equipment ; rdfs:range ex:Property .
    ex:SensorShape sh:targetClass ex:Sensor ;
        sh:property [ sh:path ex:observes ; sh:class ex:ObservableProperty ;
                      sh:minCount 1 ] .
""", format="turtle")

library = Library.in_memory("equipment", schema)
model = Model("urn:plant/", libraries=[library])
v = model.vocabulary
assert not v.missing_imports
assert v.search("pump")[0].iri == ex.Pump
assert ex.Equipment in v.superclasses(ex.Pump)
assert ex.hasProperty in v.properties(ex.Pump)
~~~

Keep `v` for repeated queries. Each access to `model.vocabulary` takes a new snapshot of the loaded manifest members. Instance assertions are excluded. The snapshot survives later edits and closing the store. For a single library use `library.vocabulary`. For standalone inputs use `Vocabulary(graph)` or `Vocabulary([library_a, library_b])`.

The snapshot does not fetch imports. A missing manifest member raises an error. An import declared by a loaded library but absent from the snapshot appears in `v.missing_imports`. Load the missing libraries before relying on complete results.

## Discover a path and use it

~~~python
route, = v.relationships(ex.Pump, ex.Sensor, max_hops=2, include_inverse=True)
assert route.steps == (ex.hasProperty, ~ex.observes)
assert route.classes == (ex.Pump, ex.ObservableProperty, ex.Sensor)
print(route.path.n3(schema.namespace_manager))  # ex:hasProperty/^ex:observes

model.add(
    (ex.P1, RDF.type, ex.Pump),
    (ex.P1, ex.hasProperty, ex.flow),
    (ex.flow, RDF.type, ex.ObservableProperty),
    (ex.T1, RDF.type, ex.Sensor),
    (ex.T1, ex.observes, ex.flow),
)
assert list(model.graph.objects(ex.P1, route.path)) == [ex.T1]
~~~

The first edge accepts any property. The second requires an observable one. The route records this more specific intermediate type. A SHACL sequence can also specify multiple edges without naming the intermediate types. Those positions contain `None`.

Path search returns candidate predicate sequences shortest first. The defaults are `max_hops=3`, `limit=20` and `include_inverse=False`. Use `max_hops=1` for direct relationships. Each route stops on reaching a compatible destination. The search avoids revisiting classes, allowing one same-class step for distinct instances such as equipment containing equipment. Each distinct sequence appears once with one possible set of class bindings.

- Named RDFS domain and range pairs, class-targeted property shapes, inverse properties and symmetric properties supply links. Explicit inverse SHACL paths retain their direction. Enable `include_inverse` to also traverse any link backward.
- The search considers class inheritance, `sh:class`, class alternatives in `sh:or` and `sh:xone`, qualified values, and class constraints reached through `sh:node`. It expands finite SHACL sequence, alternative and inverse paths. Repetition operators and arbitrary shape-to-shape search are outside this API.
- Domain and range declarations provide hints. The returned RDFLib path tests connectivity only. Check actual endpoint types and validate any candidate edits against all the shapes. Matching the path alone does not establish conformance.

## Inspect the definitions

~~~python
term = v.describe(ex.Pump)
assert term.sources[0].library == "equipment"

constraint, = v.constraints(ex.Sensor)
assert constraint.path == ex.observes
assert constraint.min_count == 1
assert constraint.classes == (ex.ObservableProperty,)

for statement in v.statements(ex.Sensor):
    print(statement.shape_iri, statement.constraint.definition)

rows = v.query("SELECT ?parent WHERE { ?cls rdfs:subClassOf ?parent }", cls=ex.Pump)
assert list(rows) == [(ex.Equipment,)]
~~~

- `search` matches full IRIs, local names and labels. `describe` preserves original IRIs, RDF language tags, definitions, deprecation flags and source library metadata. `sources` lists libraries that make assertions about the subject. Versions describe the source library as a whole. A flattened graph cannot reconstruct individual file origins.
- `subclasses` and `superclasses` follow named RDFS links transitively. Pass `direct=True` for one step. `compatible_units` reads explicit QUDT applicable-unit and quantity-kind links.
- `constraints` summarizes active SHACL property shapes, including inherited ones. Its `path` is the original RDF term. For a compound path, use the blank node as an initial binding in `query` to inspect its RDF definition.
- `statements` compiles the vocabulary with Shifty on first use and reuses the resulting class index. It exposes the engine's algebra for whole class-targeted shapes, including node constraints. It uses an empty data graph with inference disabled. For actual model violations, use `model.analyze()`.
- `query` accepts trusted RDFLib SPARQL and keyword bindings. As with RDFLib, queries containing `SERVICE` or external datasets can access other resources.
