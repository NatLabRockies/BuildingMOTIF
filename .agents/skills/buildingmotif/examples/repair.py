"""Compare an incomplete fix with one supported by a sample schedule."""

from rdflib import RDF, Graph, Literal, Namespace

from buildingmotif import Library, Model, Patch

ex = Namespace("urn:plant:")
shapes = Graph().parse(
    data="""
    @prefix ex: <urn:plant:> .
    @prefix sh: <http://www.w3.org/ns/shacl#> .
    @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
    ex:PumpRule a sh:NodeShape ; sh:targetClass ex:Pump ;
        sh:rule [ a sh:TripleRule ; sh:subject sh:this ;
            sh:predicate <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> ;
            sh:object ex:Device ] .
    ex:RequiredName a sh:PropertyShape ; sh:targetClass ex:Device ;
        sh:path ex:name ; sh:minCount 1 .
    ex:StringName a sh:PropertyShape ; sh:targetClass ex:Device ;
        sh:path ex:name ; sh:datatype xsd:string .
    """,
    format="turtle",
)
model = Model("urn:plant:", libraries=[Library.in_memory("requirements", shapes)])
model.add((ex.P1, RDF.type, ex.Pump))
base = model.analyze()
device = (ex.P1, RDF.type, ex.Device)
assert device in base.inferred and device not in base.asserted
print("Inferred type", device)
(issue,) = base.findings
print(issue.focus, issue.path, issue.message)
if base.explain(issue) is not None:
    for proposal in base.repairs(issue, limit=2):
        print("Suggested additions", list(proposal.patch.add))

number = base.evaluate(Patch.add(ex.P1, ex.name, Literal(1)))
assert number.is_progress and not number.is_sound
print("New problem", number.introduced[0].constraint_kind)

schedule = {ex.P1: "Primary"}
draft = model.fork()
draft.add((ex.P1, ex.name, Literal(schedule[ex.P1])))
change = model.diff(draft)
named = base.evaluate(change)
assert named.resolved == (issue,) and named.conforms
assert not list(model.graph.objects(ex.P1, ex.name))
print("Schedule name", schedule[ex.P1], "conforms", named.conforms)
