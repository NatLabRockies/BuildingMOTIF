# Cite the source of an assertion

A point list says that CT-201 measures in microSiemens per centimeter. A reviewer needs to see where that unit came from. Attach a reference to the proposed triple, then evaluate the edit. You can run these examples without a database, document processor or search service.

## Keep the original cell

~~~python
from rdflib import URIRef
from buildingmotif import EvidenceRef, Model, Patch
from buildingmotif.ingresses import CSVIngress
from buildingmotif.namespaces import QUDT, UNIT

table = CSVIngress(data="Tag,Units\nCT-201,uS/cm\n", source_id="points")
row, = table.records
assert row.fields["Units"] == "uS/cm"
cell = row.refs["Units"]
assert cell.locator == {"kind": "csv_cell", "row": 1, "column": 1}

wide = CSVIngress(
    data="Field,CT-200,CT-201\nUnits,mS/cm,uS/cm\n",
    source_id="wide-points",
    layout="columns",
)
assert wide.records[1].refs["Units"].locator == {
    "kind": "csv_cell", "row": 1, "column": 2
}
~~~

The first row supplies field names in row layout. The first column supplies them in column layout. Both coordinates start at zero and include the header. Blank rows count and a quoted newline stays in one record. An explicit empty cell has a reference. A missing field in a short row has none. Spreadsheet references also include the sheet name.

Use a stable source ID within your corpus. For files the default is the supplied path. For text streams the default changes with the content. The CSV reader snapshots UTF-8 input and computes a SHA-256 version. Use `table.iter_records()` to avoid caching every record. Column layout also buffers the table for transposition.

~~~python
updated = CSVIngress(data="Tag,Units\nCT-201,mS/cm\n", source_id="points")
assert not cell.matches_source(updated.source_id, updated.version)
assert EvidenceRef(**cell.to_dict()) == cell
~~~

## Cite a proposed change

~~~python
claim = (URIRef("urn:plant:CT-201"), QUDT.hasUnit, UNIT["MicroS-PER-CentiM"])
edit = Patch.add(claim).cite(claim, cell)
model = Model("urn:plant:")
trial = model.analyze().evaluate(edit)
assert trial.asserted_delta.citations[claim] == (cell,)
assert claim not in model.graph

repeated = model.apply(edit).analyze().evaluate(edit)
assert repeated.noops.citations[claim] == (cell,)
~~~

A citation records the caller's interpretation of a source. It does not affect validation or transfer to inferred triples. You can cite additions and removals. If a later edit reverses direction, the old citations no longer apply. An inverse patch carries no citations. Save references with the application’s edit history if reviewers need them after applying or undoing an edit. The model stores the RDF assertions only.

## Add a second source

~~~python
region = EvidenceRef("drawing-7", "rev-3", {
    "kind": "page_region", "page": 2, "box_pt": [72, 80, 140, 96]
})
reviewed = edit.cite(claim, region)
assert reviewed.citations[claim] == (cell, region)
assert edit.citations[claim] == (cell,)
~~~

Pages start at one. Keep the coordinate convention of the source document. For an existing annotator observation, pass its JSON mapping and the source metadata **from the same extraction** to `EvidenceRef.from_observation(observation, source)`. The reference retains the observation ID, content digest, location and available extraction details, including the generated flag. The application keeps the source text and decides whether it supports the claim.

## Check a retrieved passage

With a configured `KnowledgeService`, use `service.search(query, document_ids=allowed_ids)` to get candidates from permitted documents. The application supplies the allowed IDs. Search filters hits whose source was deleted or replaced. Review a hit before attaching it with `edit.cite(claim, hit.ref)`.

Use `service.is_current(ref)` in the same corpus when reopening a passage citation. A changed or missing document returns `False`. The Qdrant adapter also checks the passage at the recorded ordinal, including its text digest and provenance. Reusing that ordinal for new text invalidates the old citation even when the file bytes are unchanged. A different retrieval score alone leaves it valid. An adapter unable to verify an individual passage returns `None` for a matching document. Only `True` confirms the passage is current.
