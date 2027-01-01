# Evidence for an assertion

## Locate a source

Use the source that can settle the question. A schedule may establish an
equipment tag, a points export the measurement scale, and a drawing the
physical connection. Search by the plant's labels and local abbreviations.
For example, `rg -in '\bVAV[-_ ]?0*1\b'` finds several spellings of VAV-1.
`ZN-T`, `ZNT` and `ROOM_TEMP` can all be useful queries.

For encoded labels see [point parsing](point_labels.md). For a managed corpus
see [document search](knowledge_service.md). Keep page and sheet coordinates
when converting files. PDF text extraction can lose table alignment.

## Read the hit in context

Check the equipment identity, neighboring rows, column headers, units, I/O
type and document revision. An AI point labeled `VAV1_ZN_T` with °F and a
description of measured room temperature supports a sensor interpretation.
A writable setpoint on the same controller can use °F too. A required
sequence describes intent and may differ from installed equipment. A
generated summary or a score alone cannot establish either one.

## Cite specific triples

```python
from buildingmotif import Patch
from buildingmotif.ingresses import CSVIngress

table = CSVIngress("points.csv", source_id="plant-points")
for row in table.iter_records():
    if row.fields["Tag"] == "CT-201":
        print(row.fields.get("Units"), row.refs.get("Units"))
```

`row.refs["Units"]` carries the source ID, exact input version and cell
locator. Attach the reviewed reference to the relevant triple with
`edit = Patch.add(claim).cite(claim, cell)`. Additional calls to `cite` can
attach other evidence. For an application observation, pass the matching
extraction pair to `EvidenceRef.from_observation(observation, source)`.
Retain generated flags and check the original content.

`trial.asserted_delta.citations` and `trial.noops.citations` separate effective
and redundant changes. Citations belong to the edit. Keep `ref.to_dict()`
alongside the relevant triple and operation if the evidence needs to survive
serialization. Model RDF, inferred consequences and inverse edits do not
inherit the citation. Recheck `cell.matches_source(table.source_id, table.version)`
when reopening a source. See [the unit example](../examples/point_units.py).

## Report evidence honestly

- **Direct**. Identify the supporting source, location and relevant value.
  State which interpretation depends on site conventions.
- **Ambiguous**. Preserve the candidates and say what would distinguish them.
  A request to compare options can be complete with this uncertainty.
- **Contradictory**. Cite both versions and check scope and revision dates.
  Ask for a decision when the conflict blocks a required assertion.
- **Absent**. Name what was searched and leave the gap visible. A missing
  record does not establish that a device is absent from the building.
