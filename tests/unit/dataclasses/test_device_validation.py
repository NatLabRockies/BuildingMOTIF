"""A local library and independent candidates for the same device."""

from unittest.mock import patch

import pytest
import shifty
from rdflib import RDF, Graph, Literal, Namespace
from rdflib.util import from_n3
from shifty.experimental import repair

from buildingmotif import prepare
from buildingmotif.dataclasses import Model
from tests.unit.helpers import shapes_as_library

EX = Namespace("urn:device-test:")


def device_shapes():
    return Graph().parse(
        data="""
        @prefix ex: <urn:device-test:> .
        @prefix sh: <http://www.w3.org/ns/shacl#> .
        @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
        ex:DeviceShape a sh:NodeShape ; sh:targetClass ex:Device ;
            sh:property ex:RequiredName, ex:StringName .
        ex:RequiredName sh:path ex:name ; sh:minCount 1 .
        ex:StringName sh:path ex:name ; sh:datatype xsd:string .
        """,
        format="turtle",
    )


def assert_name_issue(result, kind):
    assert not result.conforms
    (violation,) = result.violations
    (reason,) = violation.reasons
    assert from_n3(violation.focus_node) == EX.pump
    assert from_n3(reason.path, nsm=device_shapes().namespace_manager) == EX.name
    assert reason.constraint_kind == kind


@pytest.mark.parametrize("explicit", [False, True], ids=["manifest", "collections"])
def test_device_alternatives(bm, explicit):
    library = shapes_as_library(device_shapes(), store=bm)
    collections = [library.get_shape_collection()] if explicit else None

    def device(uri, name=None):
        model = Model.create(uri, store=bm)
        model.manifest.add(library)
        model.add_triples((EX.pump, RDF.type, EX.Device))
        if name is not None:
            model.add_triples((EX.pump, EX.name, Literal(name)))
        return model

    original = device(EX.base)
    before = set(original.graph)
    good = device(EX.good, "Pump")
    bad = device(EX.bad, 123)
    prepared = prepare(manifest=original.manifest)
    for validate in (
        lambda m: m.validate(collections),
        lambda m: prepared.validate(m.graph),
    ):
        assert_name_issue(validate(original), shifty.ConstraintKind.Cardinality)
        assert validate(good).conforms
        assert_name_issue(validate(bad), shifty.ConstraintKind.ValueType)
        assert_name_issue(validate(original), shifty.ConstraintKind.Cardinality)
    assert set(original.graph) == before


def test_prepare_once_and_explain_lazily():
    shapes = device_shapes()
    data = Graph().add((EX.pump, RDF.type, EX.Device))
    with patch.object(
        shifty, "PreparedValidator", wraps=shifty.PreparedValidator
    ) as ctor, patch.object(
        repair, "RepairSession", wraps=repair.RepairSession
    ) as sessions:
        prepared = prepare(shapes=shapes)
        shapes.remove((None, None, None))
        missing = prepared.validate(data)
        data.add((EX.pump, EX.name, Literal("Pump")))
        for _ in range(100):
            assert prepared.validate(data).conforms
        ctor.assert_called_once()
        assert_name_issue(missing, shifty.ConstraintKind.Cardinality)
        assert len(missing.report)
        sessions.assert_not_called()
        (witness,) = missing.witnesses
        assert witness.focus == EX.pump
        assert missing.session is missing.session
        sessions.assert_called_once()


def test_manifest_snapshot_survives_removal(bm):
    model = Model.create(EX.base, store=bm)
    model.add_triples((EX.pump, RDF.type, EX.Device))
    model.manifest.add(shapes_as_library(device_shapes(), store=bm))
    prepared = prepare(manifest=model.manifest)
    model.manifest.clear()
    assert_name_issue(prepared.validate(model.graph), shifty.ConstraintKind.Cardinality)
    with pytest.raises(ValueError, match="nonempty"):
        prepare(manifest=model.manifest)
    with pytest.raises(ValueError, match="exactly one"):
        prepare(manifest=model.manifest, shapes=device_shapes())
    with pytest.raises(ValueError, match="exactly one"):
        prepare()


def test_prepared_inference_keeps_assertions_unchanged():
    shapes = device_shapes()
    shapes.parse(
        data="""
        @prefix ex: <urn:device-test:> .
        @prefix sh: <http://www.w3.org/ns/shacl#> .
        ex:PumpShape a sh:NodeShape ; sh:targetClass ex:Pump ;
            sh:rule [ a sh:TripleRule ; sh:subject sh:this ;
                sh:predicate <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> ;
                sh:object ex:Device ] .
        """,
        format="turtle",
    )
    data = Graph().add((EX.pump, RDF.type, EX.Pump))
    result = prepare(shapes=shapes).validate(data)
    assert_name_issue(result, shifty.ConstraintKind.Cardinality)
    assert (EX.pump, RDF.type, EX.Device) not in data
    assert result.witnesses[0].focus == EX.pump


def test_offline_imports_survive_reopen(tmp_path):
    """Reopen both the OntoEnv catalog and the graph store before preparing."""
    from rdflib import OWL

    from buildingmotif import BuildingMOTIF

    uri = f"sqlite:///{tmp_path / 'building.db'}"
    catalog = tmp_path / "catalog"
    dependency = device_shapes().add((EX.schema, RDF.type, OWL.Ontology))
    root = Graph().add((EX.root, RDF.type, OWL.Ontology))
    root.add((EX.root, OWL.imports, EX.schema))
    with BuildingMOTIF(uri, ontology_cache_path=catalog, ontology_offline=True) as bm:
        bm.ontology_environment.add(dependency, fetch_imports=False)
        bm.ontology_environment.add(root, fetch_imports=False)

    with BuildingMOTIF(uri, ontology_cache_path=catalog, ontology_offline=True) as bm:
        shapes, names = bm.ontology_environment.closure_copy(str(EX.root))
        assert set(names) == {str(EX.root), str(EX.schema)}
    data = Graph().add((EX.pump, RDF.type, EX.Device))
    assert_name_issue(
        prepare(shapes=shapes).validate(data), shifty.ConstraintKind.Cardinality
    )


def test_cached_turtle_reuses_exact_input_and_compares_full_results():
    shapes = device_shapes()
    payload = shapes.serialize(format="turtle", encoding="utf-8")
    data = Graph().add((EX.pump, RDF.type, EX.Device))
    with patch.object(Graph, "parse", side_effect=AssertionError("eager parse")):
        checks = prepare(turtle=payload)
        missing = checks.validate(data)
        assert not missing.conforms
        data.add((EX.pump, EX.name, Literal(123)))
        wrong = checks.validate(data)
        assert not wrong.conforms
    delta = missing.compare(wrong)
    assert delta.resolved == missing.findings
    assert delta.introduced == wrong.findings
    assert not delta.remaining
    assert missing.findings[0].path == EX.name
    assert missing.shapes_graph is wrong.shapes_graph
    assert len(missing.shapes_graph) == len(shapes)
    assert missing.witnesses[0].violation is missing.violations[0]
    with pytest.raises(ValueError, match="same prepared"):
        wrong.compare(prepare(turtle=payload).validate(data))


def test_cached_turtle_preserves_inverse_axioms():
    from buildingmotif.namespaces import BRICK, OWL

    axiom = (BRICK.hasPoint, OWL.inverseOf, BRICK.isPointOf)
    shapes = device_shapes().add(axiom)
    payload = shapes.serialize(format="turtle", encoding="utf-8")
    assert axiom in prepare(turtle=payload).validate(Graph()).shapes_graph
    assert axiom not in prepare(shapes=shapes).validate(Graph()).shapes_graph
    with pytest.raises(ValueError, match="exactly one"):
        prepare(turtle=payload, shapes=shapes)
    with pytest.raises(ValueError, match="nonempty"):
        prepare(turtle=b"")


@pytest.mark.parametrize(
    "change, expected",
    [
        ("renumber", "named-statement"),
        ("other-shape", "unavailable"),
        ("unnamed", "unavailable"),
        ("other-statement", "unavailable"),
        ("duplicate-witness", "unavailable"),
        ("duplicate-violation", "unavailable"),
    ],
)
def test_constraint_renumbering_requires_unique_named_statement(change, expected):
    from types import SimpleNamespace

    context = prepare(shapes=device_shapes()).validate(
        Graph().add((EX.pump, RDF.type, EX.Device))
    )
    (violation,) = context.violations
    failure = SimpleNamespace(
        focus=violation.focus_node,
        statement_id=violation.statement_id + int(change == "other-statement"),
        constraint_id=violation.constraint_id + 1,
        shape_iri={"other-shape": str(EX.Other), "unnamed": None}.get(
            change, violation.shape_name
        ),
    )
    context.session = SimpleNamespace(
        witnesses=lambda: [failure] * (2 if change == "duplicate-witness" else 1)
    )
    if change == "duplicate-violation":
        context._algebra = SimpleNamespace(violations=[violation, violation])
    for witness in context.witnesses:
        assert witness.violation_alignment == expected
        assert (witness.violation is violation) == (expected == "named-statement")
