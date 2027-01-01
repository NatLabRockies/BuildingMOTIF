"""Compose a reusable pump pattern with an optional measurement unit."""

from rdflib import RDF, Graph, Namespace

from buildingmotif import Library, Model
from buildingmotif.namespaces import PARAM

ex = Namespace("urn:plant:")
lib = Library.in_memory("equipment")
lib.create_template(
    "pump",
    Graph()
    .add((PARAM.name, RDF.type, ex.Pump))
    .add((PARAM.name, ex.system, PARAM.system)),
)
lib.create_template(
    "meter",
    Graph()
    .add((PARAM.name, RDF.type, ex.Meter))
    .add((PARAM.owner, ex.point, PARAM.name))
    .add((PARAM.name, ex.unit, PARAM.unit)),
    optional_args=["unit"],
)
pump = lib["pump"].bind(system=ex.CHW)
pair = pump.join(lib["meter"], on={"name": "owner"}, prefix="flow")
assert pair.required == {"name", "flow_name"}
model = Model("urn:plant:", libraries=[lib])
model.add(pump(name=ex.P1), pair(name=ex.P2, flow_name=ex.F2))
assert (ex.P2, ex.point, ex.F2) in model.graph
assert not list(model.graph.objects(ex.F2, ex.unit))
print(model.graph.serialize(format="turtle"))
