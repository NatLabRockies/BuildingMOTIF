import os
import tempfile

import pytest

from buildingmotif import BuildingMOTIF


@pytest.fixture
def clean_building_motif():
    with tempfile.TemporaryDirectory() as tempdir:
        temp_db_path = os.path.join(tempdir, "temp.db")
        uri = f"sqlite:///{temp_db_path}"
        building_motif = BuildingMOTIF(uri)
        # add tables to db
        building_motif.setup_tables()

        yield building_motif

        building_motif.session.commit()
        building_motif.close()


@pytest.fixture
def clean_building_motif_topquadrant():
    with tempfile.TemporaryDirectory() as tempdir:
        temp_db_path = os.path.join(tempdir, "temp.db")
        uri = f"sqlite:///{temp_db_path}"
        building_motif = BuildingMOTIF(uri, shacl_engine="topquadrant")
        # add tables to db
        building_motif.setup_tables()

        yield building_motif

        building_motif.session.commit()
        building_motif.close()
