"""Detached modeling and inference should never consult an active store."""

import pytest
from rdflib import OWL, RDF, BNode, Graph, Literal, Namespace

from buildingmotif import prepare
from buildingmotif.database.errors import LibraryNotFound, ModelNotFound
from buildingmotif.dataclasses import Library, Manifest, Model
from buildingmotif.dataclasses.manifest import ManifestLibraryNotFound
from buildingmotif.namespaces import PARAM
from buildingmotif.ontology_environment import OntologyImportsNotFound

EX = Namespace("urn:plant:")


def rules():
    return Graph().parse(
        data="""
        @prefix ex: <urn:plant:> .
        @prefix sh: <http://www.w3.org/ns/shacl#> .
        @prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
        ex:PumpShape a sh:NodeShape ; sh:targetClass ex:Pump ;
            sh:rule [ a sh:TripleRule ; sh:subject sh:this ;
                sh:predicate rdf:type ; sh:object ex:Device ] .
        ex:DeviceShape a sh:NodeShape ; sh:targetClass ex:Device ;
            sh:property [ sh:path ex:name ; sh:minCount 1 ] .
        """,
        format="turtle",
    )


def test_local_library_template_and_validation():
    shapes = rules()
    lib = Library.in_memory("equipment", shapes)
    shapes.remove((None, None, None))
    model = Model.create(uri=EX.model, in_memory=True)
    model.manifest.add(lib)
    assert model.id is None and lib.id is None
    assert Manifest.for_model(model).libraries == [lib]
    template = lib.create_template("pump", Graph().add((PARAM.name, RDF.type, EX.Pump)))
    assert lib.get_template_by_name("pump").defining_library is lib
    model.add_graph(template.substitute({"name": EX.pump}).to_graph())
    assert not model.validate().conforms
    assert (EX.pump, RDF.type, EX.Device) in model.compile().union
    model.add_triples((EX.pump, EX.name, Literal("A")))
    assert model.validate().conforms
    assert (EX.pump, RDF.type, EX.Device) not in model.graph


@pytest.mark.parametrize("subject", [EX.pump, BNode()], ids=["iri", "blank"])
def test_inference_snapshots_and_retraction(subject):
    model = Model.create(EX.model, in_memory=True)
    model.manifest.add(Library.in_memory("equipment", rules()))
    support = (subject, RDF.type, EX.Pump)
    consequence = (subject, RDF.type, EX.Device)
    model.add_triples(support)
    original = set(model.graph)
    checks = prepare(manifest=model.manifest)
    first = model.infer()
    for result in (first, checks.infer(model.graph)):
        assert set(result.asserted) == original
        assert set(result.inferred) == {consequence}
        assert set(result.closure) == original | {consequence}
        assert set(model.graph) == original
    model.graph.remove(support)
    assert not len(model.infer().inferred)
    assert support in first.asserted and consequence in first.inferred
    model.add_triples(support, consequence)
    assert not len(model.infer().inferred)
    assert consequence in model.infer().asserted


def test_detached_copies_and_manifest_membership(tmp_path):
    source = Graph().add((EX.model, RDF.type, OWL.Ontology))
    path = tmp_path / "example.ttl"
    source.serialize(path, format="turtle")
    a = Model.from_file(str(path), in_memory=True)
    b = Model.from_graph(source, in_memory=True)
    a.manifest.add(Library.in_memory("equipment", rules()))
    a.add_triples((EX.pump, RDF.type, EX.Pump))
    assert not a.validate().conforms
    assert b.validate().conforms
    assert set(b.graph) == set(source)
    a.replace_graph(source)
    source.remove((None, None, None))
    assert len(a.graph) == len(b.graph) == 1
    a.manifest.clear()
    assert not len(a.manifest)


def test_local_imports_only_use_explicit_members(bm):
    stored = Library.create(str(EX.dependency), store=bm)
    root = Library.in_memory(
        str(EX.root), Graph().add((EX.root, OWL.imports, EX.dependency))
    )
    dep = Library.in_memory(str(EX.dependency), rules())
    model = Model.create(EX.model, in_memory=True)
    model.add_triples((EX.pump, RDF.type, EX.Pump))
    with pytest.raises(ManifestLibraryNotFound):
        model.manifest.add(str(EX.dependency))
    with pytest.raises(ValueError):
        model.manifest.add(stored)
    model.manifest.add(root)
    with pytest.raises(OntologyImportsNotFound):
        model.validate()
    with pytest.raises(OntologyImportsNotFound):
        model.infer()
    assert not len(model.infer(error_on_missing_imports=False).inferred)
    model.manifest.add(dep)
    assert not model.validate().conforms
    model.manifest.remove(dep)
    with pytest.raises(OntologyImportsNotFound):
        prepare(manifest=model.manifest)
    assert Library.by_name(str(EX.dependency), store=bm).id == stored.id
    with pytest.raises(LibraryNotFound):
        Library.by_name(str(EX.root), store=bm)
    with pytest.raises(ModelNotFound):
        Model.load(name=str(EX.model), store=bm)


def test_stored_model_inference(bm):
    from tests.unit.helpers import shapes_as_library

    model = Model.create(EX.model, store=bm)
    model.manifest.add(shapes_as_library(rules(), store=bm))
    model.add_triples((EX.pump, RDF.type, EX.Pump))
    assert set(model.infer().inferred) == {(EX.pump, RDF.type, EX.Device)}
    assert (EX.pump, RDF.type, EX.Device) not in model.graph


def test_local_rule_prefixes_survive_manifest_union():
    graph = Graph().parse(
        data="""
        @prefix plant: <urn:plant:> .
        @prefix sh: <http://www.w3.org/ns/shacl#> .
        plant:S a sh:NodeShape ; sh:targetClass plant:Pump ;
            sh:rule [ a sh:SPARQLRule ; sh:prefixes plant: ;
                sh:construct "CONSTRUCT { $this a plant:Device } WHERE { $this a plant:Pump }" ] .
        """,
        format="turtle",
    )
    model = Model.create(EX.model, in_memory=True)
    model.manifest.add(Library.in_memory("rules", graph))
    model.add_triples((EX.pump, RDF.type, EX.Pump))
    derived = (EX.pump, RDF.type, EX.Device)
    assert derived in model.infer().inferred
    assert derived in prepare(manifest=model.manifest).infer(model.graph).inferred
    assert derived in model.compile().union

    embedded = Model.create(EX.model, in_memory=True)
    embedded.graph.bind("plant", EX)
    embedded.add_graph(graph)
    embedded.add_triples((EX.pump, RDF.type, EX.Pump))
    assert derived in embedded.infer().inferred


def test_local_batch_resolves_names_without_polluting_catalog_on_error():
    model = Model.create(EX.model, in_memory=True)
    first = Library.in_memory("devices")
    second = Library.in_memory("devices")
    with pytest.raises(ValueError, match="Duplicate"):
        model.manifest.add(first, second)
    assert not len(model.manifest)
    model.manifest.add("devices", second)
    assert model.manifest.libraries[0] is second


def test_explicit_inference_keeps_brick_inverse_axioms():
    from buildingmotif.namespaces import BRICK

    shapes = Graph().parse(
        data="""
        @prefix sh: <http://www.w3.org/ns/shacl#> .
        <urn:rule> a sh:NodeShape ; sh:targetNode <urn:plant:point> ;
            sh:rule [ a sh:SPARQLRule ;
              sh:construct "CONSTRUCT { $this ?inv ?o } WHERE { ?o ?p $this . ?p <http://www.w3.org/2002/07/owl#inverseOf> ?inv }" ] .
        """,
        format="turtle",
    )
    shapes.add((BRICK.hasPoint, OWL.inverseOf, BRICK.isPointOf))
    model = Model.create(EX.model, in_memory=True)
    model.manifest.add(Library.in_memory("brick", shapes))
    model.add_triples((EX.pump, BRICK.hasPoint, EX.point))
    inverse = (EX.point, BRICK.isPointOf, EX.pump)
    assert inverse in model.infer().inferred
    assert inverse in prepare(manifest=model.manifest).infer(model.graph).inferred
    candidate = model.fork()
    candidate.graph.remove((EX.pump, BRICK.hasPoint, EX.point))
    trial = model.analyze().evaluate(model.diff(candidate))
    assert inverse in trial.inferred_delta.remove
    assert inverse not in trial.asserted_delta.remove
