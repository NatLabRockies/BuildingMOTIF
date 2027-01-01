"""Discover directed paths in definitions and test one on actual instances."""

from rdflib import RDF, Graph, Namespace

from buildingmotif import Library, Model

ex = Namespace("urn:plant:")
schema = Graph().parse(
    data="""
    @prefix ex: <urn:plant:> .
    @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
    @prefix sh: <http://www.w3.org/ns/shacl#> .
    ex:Pump rdfs:subClassOf ex:Equipment .
    ex:hasProperty rdfs:domain ex:Equipment ; rdfs:range ex:Property .
    ex:SensorShape sh:targetClass ex:Sensor ;
        sh:property [ sh:path ex:observes ; sh:class ex:Property ] .
    """,
    format="turtle",
)
model = Model("urn:plant:", libraries=[Library.in_memory("equipment", schema)])
v = model.vocabulary
(route,) = v.relationships(ex.Pump, ex.Sensor, max_hops=2, include_inverse=True)
assert route.steps == (ex.hasProperty, ~ex.observes)
print("Possible path", route.path.n3(schema.namespace_manager))
model.add(
    (ex.P1, RDF.type, ex.Pump),
    (ex.P1, ex.hasProperty, ex.flow),
    (ex.flow, RDF.type, ex.Property),
    (ex.F1, RDF.type, ex.Sensor),
)
assert not list(model.graph.objects(ex.P1, route.path))
model.add((ex.F1, ex.observes, ex.flow))
(end,) = model.graph.objects(ex.P1, route.path)
assert (end, RDF.type, ex.Sensor) in model.graph
print("Observed connection", ex.P1, end)
