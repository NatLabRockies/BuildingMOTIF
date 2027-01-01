"""Evaluate every alternative against one unchanged assertion baseline."""

from dataclasses import replace
from unittest.mock import patch

import pytest
import shifty
from rdflib import RDF, BNode, Graph, Literal
from shifty.experimental import repair

from buildingmotif import Patch
from buildingmotif.dataclasses import Library, Model
from tests.unit.dataclasses.test_algebraic_validation import BLDG
from tests.unit.dataclasses.test_algebraic_validation import EX as TERMS
from tests.unit.dataclasses.test_algebraic_validation import (
    _mincount_class_shapes,
    _thing_template,
)
from tests.unit.dataclasses.test_device_validation import EX, device_shapes
from tests.unit.dataclasses.test_in_memory import EX as PLANT
from tests.unit.dataclasses.test_in_memory import rules


def device():
    model = Model.create(EX.base, in_memory=True)
    model.manifest.add(Library.in_memory("devices", device_shapes()))
    model.add_triples((EX.pump, RDF.type, EX.Device))
    return model


def test_alternatives_and_late_changes():
    model = device()
    good, bad = model.fork(), model.fork()
    good.add_triples((EX.pump, EX.name, Literal("Pump")))
    bad.add_triples((EX.pump, EX.name, Literal(123)))
    string, integer = model.diff(good), model.diff(bad)
    with patch.object(
        shifty, "PreparedValidator", wraps=shifty.PreparedValidator
    ) as ctor, patch.object(
        repair, "RepairSession", wraps=repair.RepairSession
    ) as sessions:
        base = model.analyze()
        (missing,) = base.report.findings
        assert missing.focus == EX.pump and missing.path == EX.name
        assert missing.message and missing.severity == "Violation"
        assert replace(missing, message="translated") == missing
        model.graph.remove((None, None, None))
        model.manifest.libraries[0].get_shape_collection().graph.remove(
            (None, None, None)
        )
        with pytest.raises(ValueError, match="library content"):
            base.evaluate(model.diff(model))
        fixed = base.evaluate(string)
        assert fixed.conforms and fixed.is_progress and fixed.is_sound
        assert fixed.resolved == (missing,)
        assert not fixed.introduced and not fixed.remaining
        misleading = base.evaluate(integer)
        assert (
            not misleading.conforms
            and misleading.is_progress
            and not misleading.is_sound
        )
        assert misleading.resolved == (missing,) and not misleading.remaining
        (wrong_type,) = misleading.introduced
        assert wrong_type.shape == missing.shape and wrong_type.value == Literal(123)
        assert wrong_type.constraint_kind != missing.constraint_kind
        again = base.evaluate(Patch())
        assert again.report == base.report and again.remaining == (missing,)
        assert not again.is_progress and again.is_sound and not again.conforms
        ctor.assert_called_once()
        sessions.assert_not_called()
        assert base.explain(missing).focus == EX.pump
        with pytest.raises(ValueError, match="this analysis"):
            base.explain(again.remaining[0])
        sessions.assert_called_once()


def test_hand_and_template_proposals():
    model = Model.create(BLDG, in_memory=True)
    lib = Library.in_memory("equipment", _mincount_class_shapes())
    _thing_template(lib)
    model.manifest.add(lib)
    model.add_triples((BLDG.x, RDF.type, BLDG.Foo))
    original = set(model.graph)
    base = model.analyze()
    (issue,) = base.report.findings
    proposals = base.repairs(issue, templates=lib, limit=3)
    assert 0 < len(proposals) <= 3
    template = next(p for p in proposals if p.origin.startswith("template:"))
    candidate = template.patch.apply(model)
    value = candidate.graph.value(BLDG.x, TERMS.p)
    edge = (BLDG.x, TERMS.p, value)
    hand = Patch(add=Graph().add(edge).add((value, RDF.type, TERMS.Thing)))
    manual = base.evaluate(hand)
    generated = base.evaluate(template.patch)
    assert set(manual.asserted_delta.add) == set(generated.asserted_delta.add)
    assert manual.report == generated.report and manual.conforms
    assert manual.resolved == generated.resolved == (issue,)
    assert candidate.validate().conforms
    incomplete = base.evaluate(Patch(add=Graph().add(edge)))
    assert not incomplete.conforms and incomplete.introduced
    assert set(model.graph) == original
    assert not base.report.conforms


@pytest.mark.parametrize("subject", [PLANT.pump, BNode()], ids=["iri", "blank"])
def test_support_retraction_and_asserting_an_entailed_fact(subject):
    model = Model.create(PLANT.model, in_memory=True)
    model.manifest.add(Library.in_memory("rules", rules()))
    support = (subject, RDF.type, PLANT.Pump)
    consequence = (subject, RDF.type, PLANT.Device)
    model.add_triples(support)
    base = model.analyze()
    (issue,) = base.report.findings
    assert issue.focus == subject
    removed = model.fork()
    removed.graph.remove(support)
    trial = base.evaluate(model.diff(removed))
    assert set(trial.asserted_delta.remove) == {support}
    assert set(trial.inferred_delta.remove) == {consequence}
    assert trial.resolved == (issue,) and trial.conforms
    added = removed.analyze().evaluate(removed.diff(model))
    assert set(added.inferred_delta.add) == {consequence}
    assert added.introduced == (issue,)
    explicit = model.fork()
    explicit.add_triples(consequence)
    promoted = base.evaluate(model.diff(explicit))
    assert promoted.remaining == (issue,)
    assert set(promoted.asserted_delta.add) == {consequence}
    assert set(promoted.inferred_delta.remove) == {consequence}
    assert set(explicit.infer().closure) == set(model.infer().closure)


def test_noops_and_multiple_bad_values():
    model = device()
    first, second = ((EX.pump, EX.name, Literal(i)) for i in (1, 2))
    model.add_triples(first, second)
    base = model.analyze()
    absent = (EX.pump, EX.name, Literal("absent"))
    trial = base.evaluate(
        Patch(add=Graph().add(first), remove=Graph().add(second).add(absent))
    )
    assert set(trial.noops.add) == {first} and set(trial.noops.remove) == {absent}
    assert set(trial.asserted_delta.remove) == {second} and not trial.asserted_delta.add
    assert {f.value for f in trial.resolved} == {second[2]}
    assert {f.value for f in trial.remaining} == {first[2]}
    assert trial.is_progress and trial.is_sound and not trial.conforms


def test_empty_manifest():
    model = Model.create(EX.base, in_memory=True)
    base = model.analyze()
    assert base.evaluate(
        Patch(add=Graph().add((EX.pump, RDF.type, EX.Device)))
    ).conforms


def test_sequence_path_and_explicit_partial_imports():
    from rdflib import OWL

    from buildingmotif.ontology_environment import OntologyImportsNotFound

    shapes = Graph().parse(
        data="""
    @prefix sh: <http://www.w3.org/ns/shacl#> .
    <urn:test:Shape> a sh:NodeShape ; sh:targetNode <urn:plant:x> ;
        sh:property [ sh:path ( <urn:test:p> <urn:test:q> ) ; sh:minCount 1 ] .
    """,
        format="turtle",
    )
    shapes.add((EX.lib, OWL.imports, EX.missing))
    model = Model.create(EX.base, in_memory=True)
    model.manifest.add(Library.in_memory("rules", shapes))
    with pytest.raises(OntologyImportsNotFound):
        model.analyze()
    base = model.analyze(error_on_missing_imports=False)
    (issue,) = base.report.findings
    assert issue.path is None
    assert issue.path_expression == "<urn:test:p>/<urn:test:q>"
    assert base.evaluate(Patch()).remaining == (issue,)


def test_unavailable_witness_is_explicit():
    base = device().analyze()
    (issue,) = base.report.findings
    witness = base.explain(issue)
    base._validation.witnesses.append(witness)
    assert base.explain(issue) is None
    with pytest.raises(ValueError, match="unique repair witness"):
        base.repairs(issue)
