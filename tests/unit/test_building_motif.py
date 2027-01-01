"""Tests for BuildingMOTIF instance setup: table creation and the context
manager that ties the SQL session to a block."""

import pytest
from rdflib import Graph, Namespace

from buildingmotif import BuildingMOTIF
from buildingmotif.dataclasses import Model
from buildingmotif.knowledge.errors import KnowledgeIndexNotConfigured

BLDG = Namespace("urn:bldg/")


@pytest.fixture
def db_uri(tmp_path):
    """A separate file-backed SQLite URI for each test."""
    yield f"sqlite:///{tmp_path}/bm.db"


def _some_graph() -> Graph:
    return Graph().parse(
        data="@prefix brick: <https://brickschema.org/schema/Brick#> .\n"
        "<urn:bldg/vav1> a brick:VAV .",
        format="turtle",
    )


def test_file_backed_db_creates_tables_without_setup_tables(db_uri):
    """A file-backed database is usable straight out of the constructor.

    This used to raise a bare ``OperationalError: no such table`` from the
    driver, because tables were only created automatically for in-memory
    SQLite.
    """
    bm = BuildingMOTIF(db_uri)
    try:
        model = Model.create("urn:bldg/", store=bm)
        assert model.id is not None
    finally:
        bm.close()


def test_setup_tables_is_idempotent(db_uri):
    """Calling setup_tables() explicitly still works and changes nothing --
    existing code and the CLI both do this."""
    bm = BuildingMOTIF(db_uri)
    try:
        Model.create("urn:bldg/", store=bm)
        bm.setup_tables()
        bm.setup_tables()
        assert Model.load(name="urn:bldg/", store=bm).id is not None
    finally:
        bm.close()


def test_create_tables_false_leaves_schema_alone(db_uri):
    """``create_tables=False`` is the opt-out for schema managed by Alembic."""
    bm = BuildingMOTIF(db_uri, create_tables=False)
    try:
        with pytest.raises(Exception):
            Model.create("urn:bldg/", store=bm)
    finally:
        bm.close()


def test_context_manager_commits_and_persists(db_uri):
    """Leaving the block cleanly commits, so a later instance sees the work."""
    with BuildingMOTIF(db_uri) as bm:
        model = Model.create("urn:bldg/", store=bm)
        model.add_graph(_some_graph())

    with BuildingMOTIF(db_uri) as bm:
        reloaded = Model.load(name="urn:bldg/", store=bm)
        assert len(reloaded.graph) > 0
        assert (BLDG["vav1"], None, None) in reloaded.graph


def test_context_manager_returns_the_instance(db_uri):
    with BuildingMOTIF(db_uri) as bm:
        assert isinstance(bm, BuildingMOTIF)
        assert not bm.closed


def test_context_manager_closes_store_on_exit(db_uri):
    """Each block owns a separate handle and releases it on exit."""
    with BuildingMOTIF(db_uri) as bm:
        first = bm
    assert first.closed

    with BuildingMOTIF(db_uri) as second:
        assert second is not first


class FakeKnowledgeService:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


def test_knowledge_service_is_owned_by_buildingmotif(db_uri):
    service = FakeKnowledgeService()

    with BuildingMOTIF(db_uri, knowledge_service=service) as bm:
        assert bm.has_knowledge
        assert bm.knowledge is service

    assert service.closed


def test_unconfigured_knowledge_service_has_actionable_error(db_uri):
    with BuildingMOTIF(db_uri) as bm:
        assert not bm.has_knowledge
        with pytest.raises(KnowledgeIndexNotConfigured, match="knowledge_index_path"):
            _ = bm.knowledge


def test_knowledge_configuration_options_are_mutually_exclusive(db_uri):
    with pytest.raises(ValueError, match="mutually exclusive"):
        BuildingMOTIF(
            db_uri,
            knowledge_index_path="unused",
            knowledge_service=FakeKnowledgeService(),
        )


def test_context_manager_rolls_back_on_exception(db_uri):
    """An exception inside the block rolls the SQL session back, so the model
    row never lands, and the exception still propagates."""
    with pytest.raises(RuntimeError, match="boom"):
        with BuildingMOTIF(db_uri) as bm:
            Model.create("urn:bldg/", store=bm)
            raise RuntimeError("boom")

    with BuildingMOTIF(db_uri) as bm:
        from buildingmotif.database.errors import ModelNotFound

        with pytest.raises(ModelNotFound):
            Model.load(name="urn:bldg/", store=bm)


# -- logging: a library should not reconfigure its host --------------------


def test_repeated_construction_does_not_stack_log_handlers(db_uri):
    """Each construction used to add two handlers to the root logger,
    unbounded, so a suite that builds and cleans the singleton hundreds of
    times formatted every record hundreds of times."""
    import logging

    root = logging.getLogger()
    before = len(root.handlers)
    for _ in range(5):
        bm = BuildingMOTIF(db_uri)
        bm.close()
    assert len(root.handlers) <= before + 1


def test_no_log_file_is_written_by_default(db_uri, tmp_path, monkeypatch):
    """`BuildingMOTIF.log` used to be created in the working directory on every
    construction, in truncating mode."""
    monkeypatch.chdir(tmp_path)
    bm = BuildingMOTIF(db_uri)
    try:
        assert not (tmp_path / "BuildingMOTIF.log").exists()
    finally:
        bm.close()


def test_log_file_is_opt_in(db_uri, tmp_path):
    target = tmp_path / "bm.log"
    bm = BuildingMOTIF(db_uri, log_file=target)
    try:
        assert target.exists()
    finally:
        bm.close()


def test_root_logger_level_is_not_forced_to_debug(db_uri):
    """Forcing the root logger to DEBUG hijacks the host application's
    logging configuration."""
    import logging

    root = logging.getLogger()
    root.setLevel(logging.WARNING)
    bm = BuildingMOTIF(db_uri)
    try:
        assert root.level == logging.WARNING
    finally:
        bm.close()
