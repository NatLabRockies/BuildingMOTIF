"""Explicit storage and portable template definitions."""

import pytest
from rdflib import RDF, BNode, Graph, Literal, Namespace
from rdflib.compare import isomorphic

from buildingmotif import BuildingMOTIF
from buildingmotif.database.errors import ModelNotFound, TemplateNotFound
from buildingmotif.dataclasses import Library, Model
from buildingmotif.namespaces import PARAM

EX = Namespace("urn:portable:")


def test_concurrent_stores_and_legacy_guard():
    with BuildingMOTIF("sqlite://") as second:
        with BuildingMOTIF("sqlite://") as first:
            for store, kind in ((first, EX.Sensor), (second, EX.Pump)):
                lib = Library.create("equipment", store=store)
                lib.create_template("part", Graph().add((PARAM.name, RDF.type, kind)))
                lib.create_template(
                    "unit",
                    dependencies=[{"template": "part", "args": {"name": "name"}}],
                )
                model = Model.create(EX.model, store=store)
                model.manifest.add(lib)
                model.add_triples((EX.one, RDF.type, kind))
            with pytest.raises(ValueError, match="store="):
                Model.create(EX.oops)
            with pytest.raises(ValueError, match="store="):
                Library.create("equipment")
            with pytest.raises(TypeError, match="store"):
                Model.load(name=EX.model)  # type: ignore[call-arg]
            with pytest.raises(ValueError, match="same store"):
                model.manifest.add(Library.by_name("equipment", store=first))
            left = Model.load(name=str(EX.model), store=first)
            (library,) = left.manifest.libraries
            unit = library.get_template_by_name("unit").resolve()
            detached = left.fork()
        assert unit.id is None and unit.defining_library.id is None
        assert (EX.one, RDF.type, EX.Sensor) in unit.substitute(
            {"name": EX.one}
        ).to_graph()
        assert (EX.one, RDF.type, EX.Sensor) in detached.graph
        with pytest.raises(RuntimeError, match="closed"):
            Library.by_name("equipment", store=first)
        right = Model.load(name=str(EX.model), store=second)
        assert (EX.one, RDF.type, EX.Pump) in right.graph
        (library,) = right.manifest.libraries
        assert (PARAM.name, RDF.type, EX.Pump) in library.get_template_by_name(
            "unit"
        ).resolve().body
        with pytest.raises(ModelNotFound):
            Model.load(name=str(EX.oops), store=second)


def test_directory_and_database_roundtrip(tmp_path):
    lib = Library.from_directory("tests/unit/fixtures/templates", in_memory=True)
    unit = lib.get_template_by_name("single-zone-vav-ahu")
    flat = unit.resolve()
    assert "sf-spd" in flat.parameters and not flat.get_dependencies()
    model = Model.create(EX.model, description="Plant", in_memory=True)
    model.manifest.add(lib)
    model.add_graph(flat.fill(EX)[1])
    uri = f"sqlite:///{tmp_path}/plant.db"
    with BuildingMOTIF(uri) as store:
        saved = lib.save(store=store)
        result = model.save(store=store)
        assert saved.id is not None and result.id is not None
        assert model.id is lib.id is None
        with pytest.raises(ValueError, match="already exists"):
            model.save(store=store)
        with pytest.raises(ValueError, match="already exists"):
            lib.save(store=store)
    with BuildingMOTIF(uri, create_tables=False) as store:
        loaded = Model.load(name=str(EX.model), store=store)
        (source,) = loaded.manifest.libraries
        stored = source.get_template_by_name(unit.name)
        assert {
            d.dependency_template_name: d.args for d in stored.get_dependencies()
        } == {d.dependency_template_name: d.args for d in unit.get_dependencies()}
        exported = loaded.fork()
        resolved = source.resolve()
    assert isomorphic(exported.graph, model.graph)
    assert exported.description == model.description
    assert isomorphic(resolved.get_template_by_name(unit.name).body, flat.body)
    with BuildingMOTIF("sqlite://") as other:
        resolved.save(store=other)
        assert isomorphic(exported.save(store=other).graph, model.graph)


def test_missing_dependency_cycle_and_binding_errors():
    a, b = Library.in_memory("one"), Library.in_memory("two")
    left = a.create_template("left")
    right = b.create_template("right")
    with pytest.raises(ValueError, match="name"):
        left.add_dependency(right, {})
    left.add_dependency_by_name("two", "absent", {"name": "name"})
    with pytest.raises(TemplateNotFound):
        left.resolve()
    left = a.create_template("loop")
    left.add_dependency(right, {"name": "name"})
    right.add_dependency(left, {"name": "name"})
    with pytest.raises(ValueError, match="loop -> right -> loop"):
        left.resolve()
    with pytest.raises(ValueError, match="cycle"):
        left.parameters_with_dependencies()


def test_template_rdf_terms_and_fresh_blank_nodes():
    lib = Library.in_memory("local")
    node = BNode()
    body = Graph().add((PARAM.name, EX.part, node)).add((node, EX.value, PARAM.value))
    t = lib.create_template("part", body).resolve()
    partial = t.substitute({"name": EX.one})
    assert partial.missing_parameters == {"value"}
    a, b = [
        partial.substitute({"value": v}).to_graph()
        for v in (Literal(42), Literal("ici", lang="fr"))
    ]
    x, y = a.value(EX.one, EX.part), b.value(EX.one, EX.part)
    assert x != y
    assert (x, EX.value, Literal(42)) in a and (
        y,
        EX.value,
        Literal("ici", lang="fr"),
    ) in b


def test_shared_system_recognition_and_repair():
    shapes = Graph().parse(
        data="""
      @prefix ex: <urn:portable:> .
      @prefix sh: <http://www.w3.org/ns/shacl#> .
      @prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
      ex:S a sh:NodeShape ; sh:targetClass ex:Device ;
        sh:rule [ a sh:TripleRule ; sh:subject sh:this ; sh:predicate rdf:type ; sh:object ex:Asset ] ;
        sh:property [ sh:path ex:system ; sh:minCount 1 ; sh:class ex:System ] .
    """,
        format="turtle",
    )
    lib = Library.in_memory("equipment", shapes)
    lib.create_template("system", Graph().add((PARAM.name, RDF.type, EX.System)))
    lib.create_template(
        "device",
        Graph()
        .add((PARAM.name, RDF.type, EX.Device))
        .add((PARAM.name, EX.system, PARAM.system))
        .add((PARAM.name, EX.point, PARAM.point)),
        optional_args=["point"],
        dependencies=[{"template": "system", "args": {"name": "system"}}],
    )
    lib = lib.resolve()
    definition = lib.get_template_by_name("device")
    model = Model.create(EX.model, in_memory=True)
    model.manifest.add(lib)
    shared = definition.substitute({"system": EX.shared})
    model.add_graph(shared.substitute({"name": EX.one, "point": EX.sensor}).to_graph())
    model.add_graph(shared.substitute({"name": EX.two}).to_graph())
    direct = Model.create(EX.model, in_memory=True)
    direct.manifest.add(lib)
    direct.add_triples((EX.shared, RDF.type, EX.System), (EX.one, EX.point, EX.sensor))
    for item in (EX.one, EX.two):
        direct.add_triples((item, RDF.type, EX.Device), (item, EX.system, EX.shared))
    assert isomorphic(model.graph, direct.graph)
    assert model.analyze().report == direct.analyze().report
    assert isomorphic(model.infer().inferred, direct.infer().inferred)
    compiled = model.compile()
    assert set(compiled.asserted) == set(model.graph)
    assert set(compiled.inferred) == set(model.infer().inferred)
    assert set(compiled.shapes) == set(shapes)
    assert set(compiled.union) == set(model.infer().closure) | set(shapes)
    model.graph.remove((EX.two, EX.system, EX.shared))
    assert (EX.two, EX.system, EX.shared) in compiled.asserted
    assert any(EX.one in mapping for mapping, _, _ in definition.find_subgraphs(model))
    base = model.analyze()
    (missing,) = base.report.findings
    proposals = base.repairs(missing, templates=lib)
    reuse = next(p for p in proposals if EX.shared in p.reused_nodes)
    assert base.evaluate(reuse.patch).conforms
    assert isomorphic(reuse.patch.apply(model).graph, direct.graph)


def test_streaming_partial_rows_and_one_batch():
    from buildingmotif import Patch
    from buildingmotif.dataclasses import IncompleteTemplateError

    lib = Library.in_memory("local")
    template = lib.create_template(
        "point", Graph().add((PARAM.name, EX.hasUnit, PARAM.unit))
    )
    rows = iter(
        [
            (4, {"name": EX.one, "unit": EX.celsius}),
            (5, {"name": EX.two}),
            (6, {"name": EX.three, "unit": EX.percent}),
        ]
    )
    model = Model.create(EX.model, in_memory=True)
    batch = Graph()
    failed = {}
    for row, result in template.instantiate_rows(rows):
        if isinstance(result, IncompleteTemplateError):
            failed[row] = result.missing
        else:
            batch += result
    assert failed == {5: {"unit"}}
    trial = model.analyze().evaluate(Patch(add=batch))
    assert set(trial.asserted_delta.add) == {
        (EX.one, EX.hasUnit, EX.celsius),
        (EX.three, EX.hasUnit, EX.percent),
    }


def test_local_ontology_and_conflicting_destination():
    from rdflib import OWL, RDFS, SH

    graph = Graph().add((EX.library, RDF.type, OWL.Ontology))
    graph.add((EX.Pump, RDF.type, SH.NodeShape)).add((EX.Pump, RDF.type, OWL.Class))
    graph.add((EX.Pump, RDFS.label, Literal("Pump")))
    lib = Library.from_ontology(graph, in_memory=True, run_shacl_inference=False)
    assert lib.get_template_by_name(str(EX.Pump)).id is None
    model = Model.create(EX.model, in_memory=True)
    model.manifest.add(lib)
    with BuildingMOTIF("sqlite://") as bm:
        lib.save(store=bm)
        assert model.save(store=bm).manifest.library_names == [str(EX.library)]
    with BuildingMOTIF("sqlite://") as bm:
        Library.create(lib.name, store=bm)
        with pytest.raises(ValueError, match="Different library content"):
            model.save(store=bm)
        with pytest.raises(ModelNotFound):
            Model.load(name=str(EX.model), store=bm)


def test_cli_persists_directory(tmp_path):
    from buildingmotif.bin.cli import cli

    uri = f"sqlite:///{tmp_path}/cli.db"
    args = cli.parse_args(
        ["load", "--db", uri, "--dir", "tests/unit/fixtures/templates"]
    )
    args.func(args)
    with BuildingMOTIF(uri, create_tables=False) as bm:
        lib = Library.by_name("templates", store=bm)
        assert lib.get_template_by_name("zone").parameters == {"name", "cav"}


@pytest.mark.parametrize("stored", [True, False])
def test_nested_repair_detaches_dependencies(bm, stored):
    from buildingmotif.dataclasses.validation import (
        PathShapeCount,
        diffset_to_templates,
    )

    store = bm if stored else None
    model = Model.create(EX.model, store=store, in_memory=not stored)
    lib = Library.create("equipment", store=store, in_memory=not stored)
    model.manifest.add(lib)
    lib.create_template("part", Graph().add((PARAM.name, RDF.type, EX.Sensor)))
    dep = {"template": "part", "args": {"name": PARAM.point}}
    gap = PathShapeCount(
        EX.one,
        Graph(),
        Graph(),
        EX.device,
        1,
        None,
        EX.Device,
        Graph().add((PARAM.name, EX.point, PARAM.point)),
        (dep,),
    )
    for _ in range(2):
        (repair,) = diffset_to_templates({EX.one: {gap}}, model=model)
        assert repair.defining_library.id is None
        body = (
            repair.resolve().substitute({"name": EX.two, "point": EX.sensor}).to_graph()
        )
        assert (EX.sensor, RDF.type, EX.Sensor) in body
    assert dep["args"]["name"] == PARAM.point
