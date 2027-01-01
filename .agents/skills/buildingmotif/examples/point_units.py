"""Two scales pass a local shape. Only one matches the example source cell."""

from rdflib import RDF, Graph, Namespace

from buildingmotif import Library, Model, Patch
from buildingmotif.ingresses import CSVIngress
from buildingmotif.namespaces import QUDT, UNIT

plant = Namespace("urn:plant:")
table = CSVIngress(data="Tag,Units\nCT-201,uS/cm\n", source_id="points")
(row,) = table.records
point = plant[row.fields["Tag"]]
shapes = Graph().parse(
    data="""
    @prefix sh: <http://www.w3.org/ns/shacl#> .
    @prefix unit: <http://qudt.org/vocab/unit/> .
    <urn:UnitShape> a sh:PropertyShape ; sh:targetClass <urn:plant:Conductivity> ;
        sh:path <http://qudt.org/schema/qudt/hasUnit> ; sh:minCount 1 ;
        sh:in (unit:MicroS-PER-CentiM unit:MilliS-PER-CentiM) .
    """,
    format="turtle",
)
model = Model("urn:plant:", libraries=[Library.in_memory("demo", shapes)])
model.add((point, RDF.type, plant.Conductivity))
base = model.analyze()
assert not base.conforms

# A local mapping for this illustration. Verify unit IRIs in the project's QUDT.
units = {"uS/cm": UNIT["MicroS-PER-CentiM"], "mS/cm": UNIT["MilliS-PER-CentiM"]}
for symbol, unit in units.items():
    trial = base.evaluate(Patch.add(point, QUDT.hasUnit, unit))
    print(symbol, "conforms", trial.conforms)
    assert trial.conforms

symbol = row.fields.get("Units")
if symbol not in units:
    print(point, "unresolved scale", symbol, row.refs.get("Units"))
    assert not list(model.graph.objects(point, QUDT.hasUnit))
else:
    claim = (point, QUDT.hasUnit, units[symbol])
    edit = Patch.add(claim).cite(claim, row.refs["Units"])
    chosen = base.evaluate(edit)
    candidate = model.apply(edit)
    assert claim in candidate.graph and claim not in model.graph
    (cell,) = chosen.asserted_delta.citations[claim]
    print(point, claim[2], cell.to_dict())
