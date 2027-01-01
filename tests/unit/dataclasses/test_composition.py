"""Exercise public operations together, including independent follow-up edits."""

from unittest.mock import patch

import pytest
import shifty
from rdflib import RDF, BNode, Graph, Literal
from rdflib.compare import isomorphic
from shifty.experimental import repair

from buildingmotif import (
    Analysis,
    BuildingMOTIF,
    Library,
    Manifest,
    Model,
    Patch,
    Store,
    Template,
    Trial,
)
from buildingmotif.dataclasses import IncompleteTemplateError
from buildingmotif.namespaces import PARAM
from tests.unit.dataclasses.test_in_memory import EX, rules

PUMP = (EX.P1, RDF.type, EX.Pump)
DEVICE = (EX.P1, RDF.type, EX.Device)
NAME = (EX.P1, EX.name, Literal("Pump"))


def equipment():
    lib = Library.in_memory("equipment", rules())
    lib.create_template("system", Graph().add((PARAM.name, RDF.type, EX.System)))
    lib.create_template(
        "pump",
        Graph()
        .add((PARAM.name, RDF.type, EX.Pump))
        .add((PARAM.name, EX.system, PARAM.system))
        .add((PARAM.name, EX.name, PARAM.label)),
        optional_args=["label"],
        dependencies=[{"template": "system", "args": {"name": "system"}}],
    )
    lib.create_template(
        "sensor",
        Graph()
        .add((PARAM.name, RDF.type, EX.Sensor))
        .add((PARAM.equipment, EX.point, PARAM.name))
        .add((PARAM.name, EX.unit, PARAM.unit)),
        optional_args=["unit"],
    )
    return lib


def test_modeling_and_composition():
    lib = equipment()
    model = Model("urn:plant/", libraries=[lib])
    assert isinstance(model.manifest, Manifest)
    pump, sensor = lib["pump"], lib["sensor"]
    assert isinstance(pump, Template) and not pump.get_dependencies()
    assert lib.get_template_by_name("pump").get_dependencies()
    shared = pump.bind(system=EX.CHW)
    assert shared.parameters == {"name", "label"} and shared.required == {"name"}
    joined = shared.join(sensor, on={"name": "equipment"}, prefix="temperature")
    assert joined.required == {"name", "temperature_name"}
    assert joined.parameters == joined.required | {"label", "temperature_unit"}
    with pytest.raises(IncompleteTemplateError, match="temperature_name"):
        joined(name=EX.P1)
    model.add(
        joined(name=EX.P1, temperature_name=EX.T1, label=NAME[2]),
        shared(name=EX.P2),
        (EX.P2, EX.name, Literal("Other")),
    )
    reference = Model(model.name, libraries=[lib])
    reference.add(
        shared(name=EX.P1, label=NAME[2]),
        shared(name=EX.P2),
        sensor(name=EX.T1, equipment=EX.P1),
        (EX.P2, EX.name, Literal("Other")),
    )
    assert isomorphic(model.graph, reference.graph)
    assert (EX.CHW, RDF.type, EX.System) in model.graph
    assert model.validate().conforms
    assert pump.required == {"name", "system"} and sensor.required == {
        "name",
        "equipment",
    }
    assert (EX.P1, EX.point, EX.T1) in model.graph
    assert not list(model.graph.triples((EX.T1, EX.unit, None)))
    with pytest.raises(TypeError):
        model.add((EX.P3, RDF.type, EX.Pump), shared)
    assert (EX.P3, RDF.type, EX.Pump) not in model.graph


def test_parameter_errors_and_renaming():
    lib = equipment()
    pump = lib["pump"]
    with pytest.raises(ValueError, match="collision"):
        pump.join(lib["sensor"], on={"name": "equipment"})
    with pytest.raises(ValueError, match="Unknown"):
        pump.join(lib["sensor"], on={"name": "none"})
    with pytest.raises(ValueError, match="collision"):
        pump.rename({"label": "name"})
    with pytest.raises(ValueError, match="Unknown"):
        pump.bind(typo=Literal("oops"))
    with pytest.raises(ValueError, match="Duplicate"):
        pump({"name": EX.P2}, name=EX.P1)
    with pytest.raises(TypeError, match="RDF"):
        pump.bind(name="P1")
    swapped = pump.rename({"name": "system", "system": "name", "label": "display-name"})
    assert swapped.required == {"name", "system"}
    assert NAME in swapped({"display-name": NAME[2]}, system=EX.P1, name=EX.CHW)
    assert PUMP in swapped(system=EX.P1, name=EX.CHW)
    # Required on either side wins, even when optional on the left.
    assert (
        "label"
        in pump.join(lib["sensor"], on={"label": "equipment"}, prefix="p").required
    )


def test_instances_and_match():
    lib = equipment()
    lib.create_template("node", Graph().add((PARAM.name, EX.part, BNode())))
    node = lib["node"]
    x = BNode()
    a, b = node(name=x), node(name=x)
    assert a.value(x, EX.part) and a.value(x, EX.part) != b.value(x, EX.part)
    model = Model(EX.model, libraries=[lib])
    sensor = lib["sensor"]
    model.add(sensor(name=EX.T1, equipment=EX.P1, unit=EX.C))
    matches = list(sensor.match(model))
    assert any(
        m.bindings == {"name": EX.T1, "equipment": EX.P1, "unit": EX.C}
        and m.remaining is None
        for m in matches
    )
    assert all(m.bindings.get("unit") in (None, EX.C) for m in matches)
    model.graph.remove((EX.T1, EX.unit, EX.C))
    model.add((EX.T1, EX.unrelated, EX.C))
    assert all("unit" not in m.bindings for m in sensor.match(model))
    partial = next(m for m in sensor.match(model) if m.bindings.get("name") == EX.T1)
    assert partial.remaining is not None and "unit" in partial.remaining.parameters
    assert (EX.T1, EX.unit, EX.C) in partial.remaining(unit=EX.C)


def test_ordered_edits_and_effective_inverse():
    model = Model(EX.model)
    old, new = (EX.T1, EX.unit, EX.F), (EX.T1, EX.unit, EX.C)
    model.add(old, PUMP)
    remove = Patch.remove(old)
    edit = remove.add(*new)
    assert not remove.add
    assert set(edit.add) == set(Patch.replace(*old, EX.C).add) == {new}
    with pytest.raises(ValueError, match="same triple"):
        edit.remove(new)
    combined = edit.add(PUMP).remove(NAME).then(Patch.remove(new).add(NAME))
    candidate = model.apply(combined)
    assert set(candidate.graph) == set(
        model.apply(edit).apply(Patch.add(NAME).remove(new)).graph
    )
    reverse = combined.inverse(model)
    assert set(reverse.add) == {old} and set(reverse.remove) == {NAME}
    assert set(candidate.apply(reverse).graph) == set(model.graph)
    assert not Patch.add(PUMP).remove(NAME).inverse(model)
    assert NAME not in model.graph


def test_composed_edits_preserve_scope():
    a, b = Model(EX.model), Model(EX.model)
    node = BNode()
    a.add((node, RDF.type, EX.Pump))
    b.add((node, RDF.type, EX.Pump))
    left, right = a.fork(), b.fork()
    left.add((node, EX.name, Literal("x")))
    right.add((node, EX.name, Literal("y")))
    with pytest.raises(ValueError, match="Blank nodes"):
        a.diff(left).then(b.diff(right))
    with pytest.raises(ValueError, match="blank nodes"):
        a.apply(a.diff(a).then(Patch.add(node, EX.name, Literal("x"))))
    with pytest.raises(ValueError, match="Blank nodes"):
        b.apply(Patch.add(NAME).then(a.diff(left)))
    other = Model(EX.other)
    with pytest.raises(ValueError, match="URI"):
        a.diff(a).then(other.diff(other))


def test_chained_trials_share_schema_but_keep_independent_results():
    lib = equipment()
    model = Model(EX.model, libraries=[lib])
    add = Patch.add(lib["pump"](name=EX.P1, system=EX.CHW))
    expected = model.apply(add).validate()
    with patch.object(
        shifty, "PreparedValidator", wraps=shifty.PreparedValidator
    ) as validators, patch.object(
        shifty, "infer", wraps=shifty.infer
    ) as infer, patch.object(
        repair, "RepairSession", wraps=repair.RepairSession
    ) as sessions:
        base = model.analyze()
        assert isinstance(base, Analysis)
        model.add(NAME)
        lib.get_shape_collection().graph.remove((None, None, None))
        assert NAME not in base.asserted and len(base.shapes)
        validators.assert_not_called()
        t = base.evaluate(add)
        assert isinstance(t, Trial)
        first = t.after
        assert first.report is t.report and first.findings == expected.findings
        assert base.conforms and not first.conforms
        (issue,) = first.findings
        second = first.evaluate(Patch.add(NAME)).after
        alternative = first.evaluate(Patch.remove(PUMP)).after
        assert second.conforms and alternative.conforms
        assert issue in t.introduced and first.findings == (issue,)
        assert NAME in second.asserted and NAME not in alternative.asserted
        assert PUMP in first.asserted and PUMP not in base.asserted
        validators.assert_called_once()
        infer.assert_not_called()
        assert DEVICE in first.inferred and DEVICE in first.closure
        assert DEVICE in first.facts.inferred
        infer.assert_called_once()
        assert set(t.inferred_delta.add) == {DEVICE}
        assert DEVICE not in alternative.inferred
        first.facts.inferred.remove(DEVICE)
        first.asserted.remove(PUMP)
        first.shapes.remove((None, None, None))
        assert DEVICE in first.inferred and PUMP in first.asserted and len(first.shapes)
        sessions.assert_not_called()
        assert first.explain(issue).focus == EX.P1
        sessions.assert_called_once()
        validators.assert_called_once()


def test_inference_alone_skips_validator():
    a = Model(EX.model, libraries=[equipment()])
    a.add(PUMP)
    with patch.object(shifty, "PreparedValidator") as ctor:
        assert DEVICE in a.analyze().inferred
        ctor.assert_not_called()


def test_store_returns_detached_snapshots(tmp_path):
    uri = f"sqlite:///{tmp_path}/plant.db"
    with Store(uri) as store:
        lib = equipment()
        model = Model(EX.model, libraries=[lib])
        model.add(lib["pump"](name=EX.P1, system=EX.CHW))
        assert Library.create("local").id is None and Model.create(EX.local).id is None
        store.save(lib)
        store.save(model)
        assert model.id is lib.id is None
        with pytest.raises(ValueError, match="already exists"):
            store.save(model)
    with Store(uri) as store:
        loaded = store.model(EX.model)
        templates = store.library("equipment")
        loaded.add(NAME)
        assert NAME not in store.model(EX.model).graph
    assert loaded.id is templates.id is None
    assert loaded.validate().conforms
    assert PUMP in templates["pump"](name=EX.P1, system=EX.CHW)
    with BuildingMOTIF("sqlite://"):
        assert Model(EX.model).id is None


def test_directory_lookup_expands_real_templates():
    with Store("sqlite://"):
        lib = Library.from_directory("tests/unit/fixtures/templates")
        template = lib["single-zone-vav-ahu"]
        assert "sf-spd" in template.parameters
        values = {k: EX[k] for k in template.required}
        graph = template(values)
        assert isomorphic(graph, template.substitute(values).to_graph())
        with pytest.raises(KeyError):
            lib["absent"]


@pytest.mark.parametrize("present", [False, True])
def test_then_and_inverse_for_every_pair_of_triple_operations(present):
    model = Model(EX.model)
    if present:
        model.add(PUMP)
    edits = [Patch(), Patch.add(PUMP), Patch.remove(PUMP)]
    for first in edits:
        for second in edits:
            combined = first.then(second)
            candidate = model.apply(combined)
            expected = model.apply(first).apply(second)
            assert set(candidate.graph) == set(expected.graph)
            assert set(candidate.apply(combined.inverse(model)).graph) == set(
                model.graph
            )


def test_qualified_findings_distinguish_rules_without_engine_local_ids():
    shapes = Graph().parse(
        data="""
        @prefix ex: <urn:plant:> .
        @prefix sh: <http://www.w3.org/ns/shacl#> .
        ex:Shape a sh:NodeShape ; sh:targetNode ex:P1 ;
            sh:property [ sh:path ex:point ; sh:qualifiedMaxCount 0 ;
                sh:qualifiedValueShape [ sh:class ex:Sensor ] ] ;
            sh:property [ sh:path ex:point ; sh:qualifiedMaxCount 0 ;
                sh:qualifiedValueShape [ sh:class ex:Command ] ] .
    """,
        format="turtle",
    )
    model = Model(EX.model, libraries=[Library.in_memory("rules", shapes)])
    model.add((EX.P1, EX.point, EX.T1), (EX.T1, RDF.type, EX.Sensor))
    base = model.analyze()
    (issue,) = base.findings
    assert "Sensor" in issue.constraint
    assert model.validate().findings == (issue,)
    change = Patch.replace(EX.T1, RDF.type, EX.Sensor, EX.Command)
    trial = base.evaluate(change)
    assert trial.resolved == (issue,)
    (replacement,) = trial.introduced
    assert "Command" in replacement.constraint and replacement != issue
    assert trial.after.findings == model.apply(change).validate().findings


def test_reordered_class_alternatives_compare_equal():
    def finding(first, second):
        shapes = Graph().parse(
            data=f"""
            @prefix ex: <urn:plant:> .
            @prefix sh: <http://www.w3.org/ns/shacl#> .
            ex:Shape a sh:NodeShape ; sh:targetNode ex:P1 ;
                sh:property [ sh:path ex:point ; sh:qualifiedMaxCount 0 ;
                    sh:qualifiedValueShape [ sh:or (
                        [ sh:class ex:{first} ] [ sh:class ex:{second} ]
                    ) ] ] .
        """,
            format="turtle",
        )
        model = Model(EX.model, libraries=[Library.in_memory("rules", shapes)])
        model.add((EX.P1, EX.point, EX.T1), (EX.T1, RDF.type, EX.Sensor))
        (issue,) = model.analyze().findings
        return issue

    issue = finding("Sensor", "Command")
    assert "Command" in issue.constraint and "Sensor" in issue.constraint
    assert issue == finding("Command", "Sensor")
    assert issue != finding("Sensor", "Setpoint")
