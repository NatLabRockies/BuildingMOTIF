"""Vocabulary queries use only the supplied definitions, without model data or a service."""

import pytest
from rdflib import OWL, RDFS, Graph, Literal, Namespace

from buildingmotif import Library, Model, Store, Vocabulary
from buildingmotif.dataclasses import ManifestLibraryNotFound
from buildingmotif.namespaces import BRICK

EX = Namespace("urn:ex:")


def schema(data):
    return Graph().parse(
        data="""
        @prefix : <urn:ex:> .
        @prefix owl: <http://www.w3.org/2002/07/owl#> .
        @prefix sh: <http://www.w3.org/ns/shacl#> .
        @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
        @prefix skos: <http://www.w3.org/2004/02/skos/core#> .
        @prefix qudt: <http://qudt.org/schema/qudt/> .
    """
        + data,
        format="turtle",
    )


def equipment():
    return Library.in_memory(
        "equipment",
        schema(
            """
        :Pump a owl:Class ; rdfs:subClassOf :Equipment .
        :CentrifugalPump rdfs:subClassOf :Pump ;
            skos:prefLabel "Centrifugal pump"@en ; rdfs:label "Pompe"@fr ;
            skos:definition "Moves water"@en .
        :Old_Pump a owl:Class ; owl:deprecated true .
        :Temperature_Sensor rdfs:subClassOf :Sensor .
        :EquipmentShape sh:targetClass :Equipment ;
            sh:property :pointShape, [ sh:path :feeds ; sh:or (
                [ sh:class :Loop ] [ sh:class :Tank ] ) ],
                [ sh:path :serial ; sh:datatype <http://www.w3.org/2001/XMLSchema#string> ] .
        :pointShape sh:path :hasPoint ; sh:class :Sensor ; sh:minCount 1 ; sh:maxCount 3 .
        :monitoredBy rdfs:domain :Loop ; rdfs:range :Sensor ; owl:inverseOf :monitors .
        :Tank a owl:Class, sh:NodeShape ; sh:property [
            sh:path :instrument ; sh:qualifiedValueShape [ sh:class :Sensor ] ;
            sh:qualifiedMinCount 1 ] .
    """
        ),
    )


def test_catalog_preserves_versions_and_rdf_terms():
    lib = equipment()
    lib.get_shape_collection().graph.add((EX.Old_Pump, OWL.deprecated, Literal(True)))
    other = Library.in_memory(
        "other",
        schema(
            """
       :ontology a owl:Ontology ; owl:versionIRI :v1 ; owl:imports :missing .
       :Pump rdfs:comment "Additional note" .
       <urn:other:Pump> rdfs:label "Pump"@en .
    """
        ),
    )
    model = Model(EX.plant, libraries=[lib, other])
    model.add((EX.fake, RDFS.label, Literal("Pump")))
    v = model.vocabulary
    model.manifest.clear()
    lib.get_shape_collection().graph.remove((None, None, None))
    assert not model.vocabulary.search("pump")
    assert v.missing_imports == (EX.missing,)
    (term,) = v.search("CENTRIFUGAL pump")
    assert term.iri == EX.CentrifugalPump and not term.deprecated
    assert Literal("Pompe", lang="fr") in term.labels
    assert term.definitions == (Literal("Moves water", lang="en"),)
    assert v.search("pompe") == [term]
    assert v.search(str(EX.Pump)) == [v.describe(EX.Pump)]
    assert v.describe(EX.Old_Pump).deprecated
    assert [t.iri for t in v.search("pump", limit=2)] == [
        EX.Pump,
        Namespace("urn:other:").Pump,
    ]
    assert EX.fake not in {t.iri for t in v.search("pump")}
    assert not v.search("") and not v.search("pump", limit=0)
    origins = v.describe(EX.Pump).sources
    assert [s.library for s in origins] == ["equipment", "other"]
    assert origins[1].versions == (EX.v1,)
    rows = v.query("SELECT ?parent WHERE { ?cls rdfs:subClassOf ?parent }", cls=EX.Pump)
    assert list(rows) == [(EX.Equipment,)]


def test_hierarchy_and_constraints():
    v = equipment().vocabulary
    assert v.subclasses(EX.Equipment, direct=True) == (EX.Pump,)
    assert v.superclasses(EX.CentrifugalPump) == (EX.Equipment, EX.Pump)
    assert v.subclasses(EX.Equipment) == (EX.CentrifugalPump, EX.Pump)
    assert v.properties(EX.Pump) == (EX.feeds, EX.hasPoint, EX.serial)
    assert v.properties(EX.Loop) == (EX.monitoredBy,)
    point = next(c for c in v.constraints(EX.Pump) if c.path == EX.hasPoint)
    assert (point.min_count, point.max_count, point.classes) == (1, 3, (EX.Sensor,))
    assert point.shape == EX.EquipmentShape and point.property_shape == EX.pointShape
    assert (
        point.target_class == EX.Equipment and point.sources[0].library == "equipment"
    )
    (qualified,) = v.constraints(EX.Tank)
    assert (
        qualified.qualified_classes == (EX.Sensor,)
        and qualified.qualified_min_count == 1
    )
    v = Vocabulary(schema(":A rdfs:subClassOf :B . :B rdfs:subClassOf :A ."))
    assert v.superclasses(EX.A) == v.subclasses(EX.A) == (EX.B,)


def test_shortest_routes_are_executable_and_bounded():
    model = Model(EX.plant, libraries=[equipment()])
    v = model.vocabulary
    routes = v.relationships(EX.CentrifugalPump, EX.Temperature_Sensor)
    assert [r.steps for r in routes] == [
        (EX.hasPoint,),
        (EX.feeds, EX.monitoredBy),
        (EX.feeds, EX.instrument),
    ]
    assert routes[1].classes == (EX.CentrifugalPump, EX.Loop, EX.Temperature_Sensor)
    assert routes[:1] == v.relationships(
        EX.CentrifugalPump, EX.Temperature_Sensor, max_hops=1
    )
    assert routes[:2] == v.relationships(
        EX.CentrifugalPump, EX.Temperature_Sensor, limit=2
    )
    assert not list(model.graph.objects(EX.P1, routes[1].path))
    model.add((EX.P1, EX.feeds, EX.L1), (EX.L1, EX.monitoredBy, EX.T1))
    assert list(model.graph.objects(EX.P1, routes[1].path)) == [EX.T1]
    assert not v.relationships(EX.Pump, EX.unknown)
    assert not v.relationships(EX.Pump, EX.Sensor, max_hops=0)
    assert not v.relationships(EX.Pump, EX.Sensor, limit=0)
    assert not v.relationships(EX.Sensor, EX.Pump)
    assert v.relationships(EX.Sensor, EX.Loop, max_hops=1)[0].steps == (EX.monitors,)
    reverse = v.relationships(EX.Sensor, EX.Pump, include_inverse=True)
    assert (~EX.monitoredBy, ~EX.feeds) in [r.steps for r in reverse]


def test_sequences_alternatives_inverse_and_invalid_lists():
    v = Vocabulary(
        schema(
            """
       :S sh:targetClass :Pump ;
           sh:property [
             sh:path (:feeds [ sh:alternativePath (:monitoredBy [ sh:inversePath :monitors ]) ]) ;
             sh:node [ sh:class :Sensor ]
           ], [ sh:path :bad ; sh:node :Recursive ],
           [ sh:path [ sh:zeroOrMorePath :ignored ] ; sh:class :Sensor ],
           [ sh:path [sh:inversePath :hasPump] ; sh:class :Plant ] .
       :Recursive sh:node :Recursive .
    """
        )
    )
    assert not v.relationships(EX.Pump, EX.Sensor, max_hops=1)
    routes = v.relationships(EX.Pump, EX.Sensor, max_hops=2)
    assert {r.steps for r in routes} == {
        (EX.feeds, EX.monitoredBy),
        (EX.feeds, ~EX.monitors),
    }
    assert routes[0].classes == (EX.Pump, None, EX.Sensor)
    assert v.relationships(EX.Pump, EX.Plant)[0].steps == (~EX.hasPump,)
    assert v.relationships(EX.Plant, EX.Pump)[0].steps == (EX.hasPump,)
    data = schema(":p :feeds :loop . :t :monitors :loop .")
    assert any(EX.t in data.objects(EX.p, r.path) for r in routes)


def test_inactive_literal_and_prohibited_edges_do_not_create_routes():
    v = Vocabulary(
        schema(
            """
       :Root sh:targetClass :Pump ;
          sh:property [ sh:path :a ; sh:class :Sensor ; sh:maxCount 0 ],
             [ sh:path :b ; sh:class :Sensor ; sh:deactivated true ],
             [ sh:path :c ; sh:qualifiedValueShape [ sh:class :Sensor ] ; sh:qualifiedMaxCount 0 ],
             [ sh:path :d ; sh:node :SensorShape ] .
       :SensorShape sh:targetClass :Sensor .
       :Ignore sh:deactivated true ; sh:targetClass :Pump ;
           sh:property [ sh:path :e ; sh:class :Sensor ] .
       :f a owl:DatatypeProperty ; rdfs:domain :Pump ; rdfs:range :Sensor .
    """
        )
    )
    assert not v.relationships(EX.Pump, EX.Sensor)
    assert len(v.constraints(EX.Pump)) == 3


def test_versioned_units_and_detached_store_snapshot():
    libs = [
        Library.in_memory(
            "v1",
            schema(
                """
        :ontology a owl:Ontology ; owl:versionIRI :V1 .
        :kind qudt:applicableUnit :u .
        :u rdfs:label "Old" .
    """
            ),
        ),
        Library.in_memory(
            "v2",
            schema(
                """
        :ontology a owl:Ontology ; owl:versionIRI :V2 .
        :u qudt:hasQuantityKind :kind .
        :other qudt:hasQuantityKind :kind .
    """
            ),
        ),
    ]
    with Store("sqlite://") as store:
        for lib in libs:
            store.save(lib)
        store.save(Model(EX.plant, libraries=libs))
        v = Model.load(name=EX.plant, store=store).vocabulary
    assert v.compatible_units(EX.kind) == (EX.other, EX.u)
    assert {s.versions for s in v.describe(EX.u).sources} == {(EX.V1,), (EX.V2,)}


def test_missing_member_is_not_fetched():
    m = Model(EX.model)
    m.manifest.add(str(EX.missing), resolve=False)
    with pytest.raises(ManifestLibraryNotFound):
        _ = m.vocabulary


def test_packaged_brick_implicit_class_shape():
    lib = Library.from_ontology(
        "brick/Brick.ttl",
        infer_templates=False,
        run_shacl_inference=False,
        in_memory=True,
    )
    v = lib.vocabulary
    assert BRICK.Pump in {t.iri for t in v.search("pump")}
    assert BRICK.Equipment in v.superclasses(BRICK.Pump)
    assert BRICK.hasPoint in v.properties(BRICK.Pump)
    routes = v.relationships(BRICK.Pump, BRICK.Temperature_Sensor)
    assert (BRICK.hasPoint,) in [r.steps for r in routes]
    assert (BRICK.feeds, BRICK.hasPoint) in [r.steps for r in routes]


def test_intermediate_instances_can_have_the_same_type():
    v = Vocabulary(
        schema(
            """
       :hasPart rdfs:domain :Equipment ; rdfs:range :Equipment .
       :point rdfs:domain :Equipment ; rdfs:range :TemperatureSensor .
       :TemperatureSensor rdfs:subClassOf :Sensor .
    """
        )
    )
    routes = v.relationships(EX.Equipment, EX.Sensor, max_hops=5)
    assert [r.steps for r in routes] == [(EX.point,), (EX.hasPart, EX.point)]
    assert routes[-1].classes == (EX.Equipment, EX.Equipment, EX.TemperatureSensor)
    assert v.search("sensor")[0].iri == EX.Sensor


def test_bundled_qudt_versions_preserve_origins():
    from buildingmotif.namespaces import QUDTQK, UNIT

    libraries = [
        Library.from_ontology(
            f"libraries/qudt/VOCAB_QUDT-UNITS-ALL{suffix}.ttl",
            infer_templates=False,
            run_shacl_inference=False,
            in_memory=True,
        )
        for suffix in ("-v2.1", "")
    ]
    v = Vocabulary(libraries)
    ampere = v.describe(UNIT.A)
    assert ampere.definitions
    assert {str(version) for s in ampere.sources for version in s.versions} == {
        "http://qudt.org/2.1/vocab/unit",
        "http://qudt.org/3.1.0/vocab/unit",
    }
    assert UNIT.A in v.compatible_units(QUDTQK.ElectricCurrent)


def test_exclusive_alternatives_and_more_specific_junction():
    v = Vocabulary(
        schema(
            """
        :hasProperty rdfs:domain :Pump ; rdfs:range :Property .
        :Sensor a owl:Class, sh:NodeShape ; sh:property [
            sh:path :observes ; sh:xone ( [ sh:class :Temperature ] [ sh:class :Status ] )
        ] .
        :Temperature rdfs:subClassOf :Quantity, :Property .
        :Status rdfs:subClassOf :Property .
    """
        )
    )
    (direct,) = v.relationships(EX.Sensor, EX.Quantity)
    assert direct.steps == (EX.observes,) and direct.classes == (
        EX.Sensor,
        EX.Temperature,
    )
    (route,) = v.relationships(EX.Pump, EX.Sensor, include_inverse=True, max_hops=2)
    assert route.steps == (EX.hasProperty, ~EX.observes)
    assert route.classes[1] in {EX.Temperature, EX.Status}
    assert not v.relationships(EX.Pump, EX.Sensor)


def test_native_statements_are_lazy_and_cover_node_constraints():
    from unittest.mock import patch

    import shifty
    from rdflib import RDF

    lib = equipment()
    lib.get_shape_collection().graph += schema(
        """
        :NoTank sh:targetClass :Pump ; sh:not [sh:class :Tank] .
        :unrelated sh:targetNode :Pump ; sh:class :Tank .
    """
    )
    model = Model(EX.plant, libraries=[lib])
    model.add((EX.P1, RDF.type, EX.Pump))
    with patch.object(
        shifty, "EvidenceSession", wraps=shifty.EvidenceSession
    ) as sessions:
        v = model.vocabulary
        assert v.search("pump") and v.constraints(EX.Pump)
        assert v.relationships(EX.Pump, EX.Sensor)
        sessions.assert_not_called()
        statements = v.statements(EX.CentrifugalPump)
        assert {s.shape_iri for s in statements} == {
            str(EX.NoTank),
            str(EX.EquipmentShape),
        }
        assert all(not s.selected_foci for s in statements)
        assert any("Tank" in s.constraint.definition for s in statements)
        assert v.statements(EX.Equipment)[0].constraint.definition
        assert v.statements(EX.unknown) == ()
        sessions.assert_called_once()
    assert Model(EX.model).vocabulary.statements(EX.Pump) == ()
