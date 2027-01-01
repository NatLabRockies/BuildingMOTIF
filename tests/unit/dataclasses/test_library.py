from pathlib import Path
from typing import Optional

import pytest
from rdflib import RDF, Graph, URIRef
from rdflib.compare import isomorphic
from rdflib.namespace import FOAF

from buildingmotif import BuildingMOTIF
from buildingmotif.dataclasses import Library
from tests.unit.conftest import MockLibrary


def test_create(clean_building_motif):
    lib = Library.create("my_library", store=clean_building_motif)

    assert lib.name == "my_library"
    assert isinstance(lib.id, int)

    also_lib = Library.load(lib.id, store=clean_building_motif)

    assert also_lib.name == "my_library"
    assert also_lib.id == lib.id


def test_update_name(clean_building_motif):
    lib = Library.create("my_library", store=clean_building_motif)

    assert lib.name == "my_library"

    lib.name = "a_new_name"
    assert lib.name == "a_new_name"


def test_update_id(clean_building_motif):
    lib = Library.create("my_library", store=clean_building_motif)

    with pytest.raises(AttributeError):
        lib.id = 1


def test_get_templates(clean_building_motif):
    lib = Library.create("my_library", store=clean_building_motif)
    t1 = lib.create_template("my_template")
    t2 = lib.create_template("your_template")

    results = lib.get_templates()
    assert len(results) == 2
    assert [r.id for r in results] == [t1.id, t2.id]


def test_get_template_by_name_is_scoped_to_library(clean_building_motif):
    lib = Library.create("my_library", store=clean_building_motif)
    other_lib = Library.create("your_library", store=clean_building_motif)
    templ = lib.create_template("shared_template")
    other_templ = other_lib.create_template("shared_template")

    assert lib.get_template_by_name("shared_template").id == templ.id
    assert other_lib.get_template_by_name("shared_template").id == other_templ.id


def test_get_shape_collection(clean_building_motif):
    lib = Library.create("my_library", store=clean_building_motif)
    shape_collection = lib.get_shape_collection()
    shape_collection.graph.add(
        (URIRef("http://example.org/alex"), RDF.type, FOAF.Person)
    )

    assert lib.get_shape_collection() == shape_collection
    assert isomorphic(
        shape_collection.load(shape_collection.id, store=clean_building_motif).graph,
        shape_collection.graph,
    )


def test_load_library_from_ontology(bm: BuildingMOTIF):
    lib = Library.from_ontology(
        "tests/unit/fixtures/Brick1.3rc1-equip-only.ttl", store=bm
    )
    assert lib is not None
    assert len(lib.get_templates()) == 5
    # spot check a certain template
    templ = lib.get_template_by_name("https://brickschema.org/schema/Brick#AHU")
    assert templ is not None
    assert templ.parameters == {"name"}
    # check that Brick was loaded as a shape collection
    shapeg = lib.get_shape_collection()
    assert shapeg is not None
    assert len(shapeg.graph) > 1


def test_load_library_creates_imported_ontology_libraries(
    bm: BuildingMOTIF, tmp_path: Path, monkeypatch
):
    dependency = tmp_path / "dependency.ttl"
    dependency_iri = dependency.as_uri()
    dependency.write_text(
        f"""
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix sh: <http://www.w3.org/ns/shacl#> .
<{dependency_iri}> a owl:Ontology .
<urn:DependencyShape> a owl:Class, sh:NodeShape .
"""
    )
    root = tmp_path / "root.ttl"
    root.write_text(
        f"""
@prefix owl: <http://www.w3.org/2002/07/owl#> .
<urn:root> a owl:Ontology ;
    owl:imports <{dependency_iri}> .
"""
    )

    # Loading is read-only with respect to OntoEnv's source graph. Template
    # inference later makes the one expected mutable copy of the dependency.
    original_graph_copy = bm.ontology_environment.graph_copy
    copied = []

    def record_copy(ontology):
        copied.append(ontology)
        return original_graph_copy(ontology)

    monkeypatch.setattr(bm.ontology_environment, "graph_copy", record_copy)

    Library.from_ontology(str(root), run_shacl_inference=False, store=bm)

    assert copied == [dependency_iri]

    imported = Library.by_name(dependency_iri, store=bm)
    assert imported is not None
    assert len(imported.get_shape_collection().graph) > 0
    assert len(imported.get_templates()) == 1


def test_load_library_can_skip_import_fetch(bm: BuildingMOTIF, tmp_path: Path):
    dependency = tmp_path / "dependency.ttl"
    dependency_iri = dependency.as_uri()
    dependency.write_text(
        f"""
@prefix owl: <http://www.w3.org/2002/07/owl#> .
<{dependency_iri}> a owl:Ontology .
"""
    )
    root = tmp_path / "root.ttl"
    root.write_text(
        f"""
@prefix owl: <http://www.w3.org/2002/07/owl#> .
<urn:root> a owl:Ontology ;
    owl:imports <{dependency_iri}> .
"""
    )

    Library.from_ontology(
        str(root),
        fetch_imports=False,
        run_shacl_inference=False,
        store=bm,
    )

    with pytest.raises(Exception):
        Library.by_name(dependency_iri, store=bm)


def test_ontology_environment_uses_buildingmotif_graph_store(
    bm: BuildingMOTIF, tmp_path: Path
):
    dependency = tmp_path / "dependency.ttl"
    dependency_iri = dependency.as_uri()
    dependency.write_text(
        f"""
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix sh: <http://www.w3.org/ns/shacl#> .
<{dependency_iri}> a owl:Ontology .
<urn:DependencyShape> a owl:Class, sh:NodeShape .
"""
    )
    root = tmp_path / "root.ttl"
    root.write_text(
        f"""
@prefix owl: <http://www.w3.org/2002/07/owl#> .
<urn:root> a owl:Ontology ;
    owl:imports <{dependency_iri}> .
"""
    )

    ontology_name = bm.ontology_environment.add(str(root), fetch_imports=True)

    graph_ids = bm.graph_connection.get_all_graph_identifiers()
    assert ontology_name in graph_ids
    assert dependency_iri in graph_ids
    assert len(bm.ontology_environment.graph_copy(ontology_name)) > 0

    closure, closure_names = bm.ontology_environment.closure_copy(ontology_name)
    assert dependency_iri in closure_names
    assert len(closure) > 0
    assert len(list(bm.ontology_environment.iter_closure_triples(ontology_name))) > 0


def test_load_library_from_ontology_with_error(bm: BuildingMOTIF):
    with pytest.raises(Exception):
        Library.from_ontology("tests/unit/fixtures/bad_shape_template.ttl", store=bm)


def test_load_shapes_with_directory_library(bm: BuildingMOTIF):
    lib = Library.from_directory("tests/unit/fixtures/library-shape-test", store=bm)
    assert lib is not None
    assert len(lib.get_templates()) == 2


def test_load_library_from_directory(bm: BuildingMOTIF):
    lib = Library.from_directory("tests/unit/fixtures/templates", store=bm)
    assert lib is not None
    assert len(lib.get_templates()) == 7
    # spot check a certain template
    templ = lib.get_template_by_name("zone")
    assert templ is not None
    assert templ.parameters == {"name", "cav"}


def test_load_library_from_directory_with_shapes(bm: BuildingMOTIF):
    lib = Library.from_directory("tests/unit/fixtures/matching", store=bm)
    assert lib is not None
    shapeg = lib.get_shape_collection()
    assert shapeg is not None
    assert len(shapeg.graph) > 1


def test_load_library_overwrite_graph(bm: BuildingMOTIF):
    g1 = """@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix : <urn:shape/> .
: a owl:Ontology .
:abc a sh:NodeShape, owl:Class .
    """
    g = Graph()
    g.parse(data=g1, format="ttl")
    lib = Library.from_ontology(g, store=bm)
    assert lib is not None
    assert len(lib.get_templates()) == 1

    g1 = """@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix : <urn:shape/> .
: a owl:Ontology .
:abc a sh:NodeShape, owl:Class .
:def a sh:NodeShape, owl:Class .
    """
    g = Graph()
    g.parse(data=g1, format="ttl")
    lib = Library.from_ontology(g, overwrite=False, store=bm)
    assert (
        len(lib.get_templates()) == 1
    ), "Library is overwritten when it shouldn't have been"

    lib = Library.from_ontology(g, overwrite=True, store=bm)
    bm.session.commit()
    assert lib is not None
    assert len(lib.get_templates()) == 2, "Library is overwritten improperly"


def test_load_library_overwrite_directory(bm: BuildingMOTIF):
    first = "tests/unit/fixtures/overwrite-test/1/A"
    second = "tests/unit/fixtures/overwrite-test/2/A"

    lib = Library.from_directory(first, store=bm)
    assert lib is not None
    assert len(lib.get_templates()) == 1

    lib = Library.from_directory(second, overwrite=False, store=bm)
    assert lib is not None
    assert len(lib.get_templates()) == 1, "Library overwritten when overwrite=False"

    lib = Library.from_directory(second, overwrite=True, store=bm)
    bm.session.commit()
    assert lib is not None
    assert len(lib.get_templates()) == 2, "Library overwritten improperly"


def test_load_library_no_ipynb_checkpoints(bm: BuildingMOTIF):
    lib = Library.from_directory("tests/unit/fixtures/ipynb_checkpoint_test", store=bm)
    assert lib is not None
    assert len(lib.get_templates()) == 1
    # if the checkpoint file was loaded, BuildingMOTIF would complain about
    # duplicate templates


def test_libraries(monkeypatch, bm: BuildingMOTIF, library: str):
    """
    Test that the libraries can be loaded and used.
    """
    original_load = Library.load

    def mock_load(
        db_id: Optional[int] = None,
        ontology_graph: Optional[str] = None,
        directory: Optional[str] = None,
        name: Optional[str] = None,
        *,
        store,
    ):
        if name is not None:
            try:
                db_library = bm.table_connection.get_db_library_by_name(name)
                return MockLibrary(_id=db_library.id, _name=db_library.name, _bm=bm)
            except Exception:
                return MockLibrary.create(name, store=bm)
        else:
            return original_load(db_id, ontology_graph, directory, name, store=bm)

    monkeypatch.setattr(Library, "load", mock_load)
    # Brick dependencies always resolve for the test library
    MockLibrary.create("https://brickschema.org/schema/1.4/Brick", store=bm)
    lib = Library._load_from_directory(Path(library), overwrite=False, store=bm)
    assert lib is not None


def test_builtin_ontologies(bm: BuildingMOTIF, builtin_ontology):
    lib = Library.from_ontology(builtin_ontology, store=bm)
    assert lib is not None


def test_builtin_libraries(bm: BuildingMOTIF, builtin_library):
    lib = Library.from_directory(builtin_library, store=bm)
    assert lib is not None
