import pytest
from rdflib import OWL, RDF, Graph, URIRef

from buildingmotif import BuildingMOTIF, Library, Model
from buildingmotif.ontology_environment import OntologyImportsNotFound

SPL = URIRef("http://spinrdf.org/spl")
ROOT = URIRef("urn:test:root")


def importing(name, dependency):
    graph = Graph()
    graph.add((name, RDF.type, OWL.Ontology))
    graph.add((name, OWL.imports, dependency))
    return graph


@pytest.mark.parametrize("cache", [True, False])
def test_retired_spl_import_is_local_and_transitive(tmp_path, cache):
    child = tmp_path / "child.ttl"
    child_iri = URIRef(child.as_uri())
    importing(child_iri, SPL).serialize(child, format="turtle")
    root = importing(ROOT, child_iri)
    options = dict(
        ontology_offline=True,
        ontology_strict=True,
        ontology_cache_path=tmp_path / "cache" if cache else None,
    )
    uri = f"sqlite:///{tmp_path / 'catalog.db'}"
    with BuildingMOTIF(uri, **options) as bm:
        lib = Library.from_ontology(root, store=bm, run_shacl_inference=False)
        model = Model.create("urn:test:site", store=bm)
        model.manifest.add(lib)
        assert set(model.manifest.library_names) == {str(ROOT), str(child_iri)}
        model.manifest.shapes_graph()
        assert not bm.ontology_environment.missing_imports(root)

    with BuildingMOTIF(uri, **options) as bm:
        env = bm.ontology_environment
        assert not env.missing_imports()
        assert set(env.closure_names(str(ROOT))) == {str(ROOT), str(child_iri)}
        assert (child_iri, OWL.imports, SPL) in env.graph_copy(str(child_iri))
        graph = importing(URIRef("urn:test:another"), SPL)
        name = env.add(graph)
        assert set(env.iter_closure_triples(name)) == set(graph)
        assert env.closure_names(name) == [name]
        assert len(env.dependencies_copy(graph)[0]) == 0
        assert env.import_dependencies(graph, fetch_missing=True) == []
        assert set(graph.subjects(RDF.type, OWL.Ontology)) == {URIRef(name)}


def test_retired_import_is_exact():
    other = URIRef(str(SPL) + "-other")
    graph = importing(ROOT, SPL)
    graph.add((ROOT, OWL.imports, other))
    with BuildingMOTIF("sqlite://", ontology_offline=True) as bm:
        env = bm.ontology_environment
        env.add(graph, fetch_imports=False)
        assert env.missing_imports(graph) == [str(other)]

    lib = Library.in_memory(str(ROOT), graph)
    model = Model("urn:test:site", libraries=[lib])
    for check in (
        model.manifest.shapes_graph,
        lib.get_shape_collection().resolve_imports,
    ):
        with pytest.raises(OntologyImportsNotFound) as exc:
            check()
        assert exc.value.imports == [str(other)]


def test_local_spl_takes_precedence():
    with BuildingMOTIF("sqlite://", ontology_offline=True) as bm:
        env = bm.ontology_environment
        env.add(importing(ROOT, SPL))
        local = Graph().add((SPL, RDF.type, OWL.Ontology))
        env.add(local)
        assert set(env.graph_copy(str(SPL))) == set(local)
        assert str(SPL) in env.closure_names(str(ROOT))
