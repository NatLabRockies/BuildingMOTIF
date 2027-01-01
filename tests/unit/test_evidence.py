"""Source references travel with assertions without affecting RDF semantics."""

import json
from hashlib import sha256
from io import StringIO

import pytest
from rdflib import RDF, Literal, Namespace

from buildingmotif import EvidenceRef, Model, Patch
from buildingmotif.ingresses import CSVIngress, NamingConventionIngress
from buildingmotif.ingresses.base import RecordIngressHandler
from buildingmotif.knowledge import EvidenceChunk

EX = Namespace("urn:test:")
UNIT = (EX.CT201, EX.unit, EX.micro)
LABEL = (EX.CT201, EX.label, Literal("Permeate"))
TYPE = (EX.CT201, RDF.type, EX.Sensor)


def test_row_coordinates_are_pinned_to_bytes_and_survive_json(tmp_path):
    path = tmp_path / "schedule.csv"
    raw = '\ufeffTag,Units,Description\r\nA,ft,"two\nlines"\r\n\r\nCT-201,uS/cm,Permeate\r\nB,,\r\nC\r\n'.encode()
    path.write_bytes(raw)
    table = CSVIngress(path, source_id="points")
    path.write_bytes(raw.replace(b"uS/cm", b"mS/cm"))
    a, b, c, d = list(table.iter_records())
    assert a.fields["Description"] == "two\nlines"
    assert b.fields["Units"] == "uS/cm"
    ref = b.refs["Units"]
    assert ref.locator == {"kind": "csv_cell", "row": 3, "column": 1}
    assert ref.matches_source("points", sha256(raw).hexdigest())
    assert not ref.matches_source("points", CSVIngress(path).version)
    assert not ref.matches_source("other", ref.version)
    assert c.fields["Units"] == "" and "Units" in c.refs
    assert d.fields["Units"] is None and "Units" not in d.refs
    assert CSVIngress.loads(table.dumps()).records == [a, b, c, d]
    assert list(CSVIngress.loads(table.dumps()).iter_records()) == table.records
    assert (
        not RecordIngressHandler.loads('[{"rtype":"old","fields":{}}]').records[0].refs
    )


def test_wide_records_keep_original_coordinates():
    table = CSVIngress(
        data=StringIO("Field;TT-101;TT-102\nUnits;degC;degF\n\nType;AI;AO"),
        layout="columns",
        source_id="wide",
        delimiter=";",
    )
    a, b = table.records
    assert a.fields == {"Field": "TT-101", "Units": "degC", "Type": "AI"}
    assert b.refs["Field"].locator == {"kind": "csv_cell", "row": 0, "column": 2}
    assert b.refs["Units"].locator == {"kind": "csv_cell", "row": 1, "column": 2}
    assert b.refs["Type"].locator["row"] == 3
    with pytest.raises(ValueError, match="Duplicate"):
        _ = CSVIngress(data="Field,A\nUnits,C\nUnits,F", layout="columns").records


def test_spreadsheet_coordinates(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    from buildingmotif.ingresses.xlsx import XLSXIngress

    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Equipment"
    sheet.append(["label", "count"])
    sheet.append(["Pump", 3])
    file = tmp_path / "sheet.xlsx"
    book.save(file)
    (record,) = XLSXIngress(file, source_id="list").records
    ref = record.refs["count"]
    assert ref.version == sha256(file.read_bytes()).hexdigest()
    assert ref.locator == {
        "kind": "xlsx_cell",
        "sheet": "Equipment",
        "row": 1,
        "column": 1,
    }


def test_repeated_labels_keep_their_own_origin():
    from buildingmotif.label_parsing.combinators import (
        COMMON_EQUIP_ABBREVIATIONS_BRICK,
        abbreviations,
        regex,
        sequence,
    )
    from buildingmotif.label_parsing.tokens import Delimiter, Identifier

    parser = sequence(
        abbreviations(COMMON_EQUIP_ABBREVIATIONS_BRICK),
        regex("-", Delimiter),
        regex(r"[0-9]+", Identifier),
    )
    table = CSVIngress(data="label\nAHU-1\n!\nAHU-1\n")
    parsed = NamingConventionIngress(table, parser)
    assert [r.refs["tokens"].locator["row"] for r in parsed.records] == [1, 3]
    assert "!" in parsed.failures


def test_patch_citations_remain_external_and_follow_direction():
    table = CSVIngress(data="Tag,Units\nCT-201,uS/cm")
    tag, unit = table.records[0].refs.values()
    draft = Patch.add(UNIT).add(TYPE).remove(LABEL)
    edit = draft.cite(UNIT, unit, unit).cite(TYPE, tag).cite(LABEL, tag)
    assert not draft.citations
    with pytest.raises(ValueError, match="triple"):
        Patch().cite(UNIT, unit)
    with pytest.raises(TypeError):
        edit.citations[UNIT] = ()
    assert edit.then(Patch.add(UNIT).cite(UNIT, tag)).citations[UNIT] == (unit, tag)
    assert UNIT not in edit.then(Patch.remove(UNIT)).citations
    assert edit.then(Patch.remove(UNIT).cite(UNIT, tag)).citations[UNIT] == (tag,)
    model = Model(EX.model)
    model.add(TYPE)
    base = model.analyze()
    trial = base.evaluate(edit)
    assert trial.asserted_delta.citations == {UNIT: (unit,)}
    assert trial.noops.citations == {TYPE: (tag,), LABEL: (tag,)}
    assert not trial.inferred_delta.citations
    assert not edit.inverse(model).citations
    assert trial.report == base.evaluate(draft).report
    assert set(model.apply(edit).graph) == set(model.graph) | {UNIT}
    assert UNIT not in base.asserted


def test_document_observation_region_and_generated_text():
    source = {"id": "file1", "sha256": "v1"}
    obs = {
        "id": "obs1",
        "source_id": "file1",
        "run_id": "run1",
        "location": {
            "kind": "document",
            "source_id": "file1",
            "page": 3,
            "text_range": [10, 20],
            "bbox": None,
        },
        "content": {
            "passage": "p3",
            "box_pt": [1, 2, 3, 4],
            "text": "private text",
            "generated": True,
        },
    }
    ref = EvidenceRef.from_observation(obs, source)
    assert ref.locator["box_pt"] == [1, 2, 3, 4] and ref.locator["generated"]
    assert ref.locator["page"] == 3 and ref.locator["text_range"] == [10, 20]
    assert ref.locator["observation_id"] == "obs1" and ref.locator["passage"] == "p3"
    encoded = json.dumps(ref.to_dict())
    assert "private text" not in encoded
    assert EvidenceRef(**json.loads(encoded)) == ref
    obs["content"]["text"] = "changed"
    assert ref != EvidenceRef.from_observation(obs, source)
    obs["location"]["source_id"] = "other"
    with pytest.raises(ValueError, match="belong"):
        EvidenceRef.from_observation(obs, source)


def test_chunk_identity_ignores_rank_and_snapshots_nested_regions():
    from dataclasses import replace

    hit = EvidenceChunk(
        0.1,
        1,
        "version",
        "source",
        "",
        "doc.pdf",
        "application/pdf",
        0,
        "Pump",
        {"doc_items": [{"page_no": 2, "bbox": {"l": 23}}]},
    )
    ref = hit.ref
    assert replace(hit, score=0.8).ref == ref
    assert replace(hit, text="Other").ref != ref
    assert replace(hit, chunk_ordinal=1).ref != ref
    hit.provenance["doc_items"][0]["bbox"]["l"] = 42
    assert hit.ref != ref
    ref.locator["provenance"].clear()
    assert ref.locator["provenance"]["doc_items"][0]["bbox"]["l"] == 23
