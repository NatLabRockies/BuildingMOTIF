"""Assertions and library membership stay local, even with a stored parent."""

import pytest
from rdflib import RDF, XSD, BNode, Graph, Literal
from rdflib.compare import isomorphic
from sqlalchemy import event

from buildingmotif import Patch
from buildingmotif.dataclasses import Library, ManifestLibraryNotFound, Model
from buildingmotif.namespaces import PARAM
from tests.unit.dataclasses.test_device_validation import EX, device_shapes
from tests.unit.helpers import shapes_as_library

DEVICE = (EX.pump, RDF.type, EX.Device)
NAME = (EX.pump, EX.name, Literal("Pump", datatype=XSD.string))


def test_round_trip_and_blank_node_scope():
    model = Model.create(EX.base, description="Plant", in_memory=True)
    node = BNode()
    model.add_triples((node, RDF.type, EX.Device))
    assert not model.diff(model)
    assert isomorphic(Patch().apply(model).graph, model.graph)
    a, b = model.fork(), model.fork()
    a.graph.remove((node, RDF.type, EX.Device))
    a.add_triples((node, EX.name, Literal("a")), (node, EX.related, BNode()))
    forward = model.diff(a)
    assert isomorphic(forward.apply(b).graph, a.graph)
    assert isomorphic(a.diff(model).apply(a).graph, model.graph)
    assert set(b.graph) == set(model.graph)
    assert a.description == "Plant" and a.name == model.name
    unrelated = Model.from_graph(model.graph, in_memory=True)
    with pytest.raises(ValueError, match="Blank nodes"):
        forward.apply(unrelated)
    with pytest.raises(ValueError, match="Blank nodes"):
        model.diff(unrelated)
    with pytest.raises(ValueError, match="blank nodes"):
        Patch(add=Graph().add((node, EX.name, Literal("oops")))).apply(model)


def test_patch_snapshots_and_noops():
    model = Model.create(EX.base, in_memory=True)
    model.add_triples(DEVICE)
    additions = Graph().add(DEVICE)
    with pytest.raises(ValueError, match="same triple"):
        Patch(additions, additions)
    patch = Patch(additions, Graph().add(NAME))
    additions.add(NAME)
    assert set(patch.apply(model).graph) == set(model.graph)
    assert NAME not in patch.add


def test_reject_context_changes_and_isolate_siblings():
    model = Model.create(EX.base, in_memory=True)
    lib = Library.in_memory("equipment", device_shapes())
    model.manifest.add(lib)
    a, b = model.fork(), model.fork()
    a.add_triples(DEVICE)
    patch = model.diff(a)
    b.manifest.clear()
    assert model.manifest.library_names == a.manifest.library_names == ["equipment"]
    with pytest.raises(ValueError, match="manifest"):
        model.diff(b)
    with pytest.raises(ValueError, match="manifest"):
        patch.apply(b)
    with pytest.raises(ValueError, match="URI"):
        model.diff(Model.create(EX.other, in_memory=True))
    lib.get_shape_collection().graph.remove((None, None, None))
    model.add_triples(NAME)
    assert NAME not in a.graph and not a.validate().conforms
    with pytest.raises(ValueError, match="library content"):
        model.diff(a)
    with pytest.raises(ValueError, match="library content"):
        patch.apply(model)


def test_stored_fork_is_read_only_on_store(bm):
    model = Model.create(EX.base, store=bm)
    lib = shapes_as_library(device_shapes(), store=bm)
    device = lib.create_template(
        "device", Graph().add((PARAM.name, RDF.type, EX.Device))
    )
    named = lib.create_template(
        "named",
        Graph().add((PARAM.name, EX.name, Literal("Pump", datatype=XSD.string))),
    )
    named.add_dependency(device, {"name": "name"})
    model.manifest.add(lib)
    before = set(model.graph)
    bm.session.flush()

    @event.listens_for(bm.engine, "before_cursor_execute")
    def forbid_writes(conn, cursor, statement, *args):
        assert statement.lstrip().upper().startswith("SELECT"), statement

    try:
        fork = model.fork()
        (copy,) = fork.manifest.libraries
        template = copy.get_template_by_name("device")
        assert fork.id is copy.id is template.id is None
        named_copy = copy.get_template_by_name("named")
        assert set(named_copy.substitute({"name": EX.pump}).to_graph()) == {
            DEVICE,
            NAME,
        }
        fork.add_graph(template.substitute({"name": EX.pump}).to_graph())
        delta = model.diff(fork)
        assert set(delta.add) == {DEVICE}
        assert set(delta.apply(model).graph) == set(fork.graph)
        assert model.analyze().evaluate(delta).introduced
        assert set(model.graph) == before
    finally:
        event.remove(bm.engine, "before_cursor_execute", forbid_writes)


def test_no_implicit_loading_on_snapshot(bm):
    model = Model.create(EX.base, store=bm)
    model.manifest.add("urn:missing", resolve=False)
    with pytest.raises(ManifestLibraryNotFound):
        model.fork()


def test_stored_blank_nodes_keep_their_identity(bm):
    model = Model.create(EX.base, store=bm)
    model.add_triples((BNode(), RDF.type, EX.Device))
    (node,) = model.graph.subjects(RDF.type, EX.Device)
    fork = model.fork()
    assert not model.diff(fork)
    fork.add_triples((node, EX.name, Literal("A")))
    edited = model.diff(fork).apply(model)
    assert set(edited.graph) == set(fork.graph)
    assert isomorphic(fork.diff(model).apply(edited).graph, model.graph)
