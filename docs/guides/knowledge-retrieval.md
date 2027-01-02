# Document indexing and retrieval

BuildingMOTIF can retain source documents in SQL and build a derived retrieval index with
[Docling](https://docling-project.github.io/docling/) and
[Qdrant](https://qdrant.tech/). The SQL blob remains the authoritative source. Indexed
chunks are disposable and can always be regenerated from it.

SQL storage accepts any non-empty file. The default Docling processor can index common
document formats including PDF, plain text/Markdown, HTML, office documents, and images.
A successfully stored blob is not necessarily indexable by every configured processor.

Install the optional dependencies:

```bash
uv sync --locked --extra knowledge
```

## HTTP API setup

Set a persistent Qdrant path before starting the API:

```bash
export KNOWLEDGE_INDEX_PATH=.buildingmotif-knowledge
buildingmotif serve --db sqlite:///buildingmotif.db
```

The first indexing request downloads the configured Docling tokenizer and FastEmbed
models. `HF_HOME` and `FASTEMBED_CACHE_PATH` can be set to persistent model-cache
directories. Do not share a local Qdrant path between multiple server processes; use a
Qdrant server and construct `QdrantKnowledgeIndex` with a remote client for that
deployment shape.

Upload a PDF from a path relative to the shell's current directory, then index it:

```bash
curl -F 'name=AHU schedule' \
     -F 'description=Controls submittal' \
     -F 'file=@./documents/ahu-schedule.pdf;type=application/pdf' \
     http://localhost:5000/knowledge/documents

curl -X POST http://localhost:5000/knowledge/documents/1/index
```

Absolute paths work with curl as well. The API accepts multipart uploads up to 100 MiB by
default; set `KNOWLEDGE_MAX_DOCUMENT_BYTES` to change that limit. A Python HTTP client can
upload the same local file:

```python
from pathlib import Path

import requests  # pip install requests

path = Path("documents/ahu-schedule.pdf")
with path.open("rb") as stream:
    response = requests.post(
        "http://localhost:5000/knowledge/documents",
        data={"name": "AHU schedule", "description": "Controls submittal"},
        files={"file": (path.name, stream, "application/pdf")},
        timeout=60,
    )
response.raise_for_status()
document = response.json()
```

Indexing is synchronous in this first implementation. Updating a document or its
metadata removes its existing chunks, so call the index endpoint again afterward.
Deleting a document also removes its indexed chunks.

Retrieve evidence:

```bash
curl -X POST -H 'Content-Type: application/json' \
     -d '{"query":"Does AHU-1 have a supply fan?","limit":5}' \
     http://localhost:5000/knowledge/search
```

Because the request above omits `document_ids`, it searches all chunks in the configured
index and returns the highest-ranked five. This means all documents that have been
successfully indexed—not every document merely stored in SQL. Add `document_ids` to
restrict a query to selected sources. Every result contains the SQL document ID, source
SHA-256, filename, chunk ordinal, and Docling provenance. A retrieval result is evidence
for a user to review before asserting metadata or applying a repair.

## Python API

Stop the local API before opening the same catalog and index in Python.
The following example adds a new document, indexes it and searches within its
contents. To reuse an uploaded document, use `bm.knowledge.get_document(id)`
with its SQL ID and skip indexing if the index is current.

```python
from buildingmotif import BuildingMOTIF

with BuildingMOTIF(
    "sqlite:///buildingmotif.db",
    knowledge_index_path=".buildingmotif-knowledge",
) as bm:
    document = bm.knowledge.add_document(
        "documents/ahu-schedule.pdf",  # relative to the current working directory
        name="AHU schedule",
        description="Controls submittal",
    )
    chunk_count = bm.knowledge.index_document(document.id)
    evidence = bm.knowledge.search(
        "AHU-1 supply fan",
        limit=5,
        document_ids=[document.id],
    )
    for hit in evidence:
        print(hit.text, hit.ref, bm.knowledge.is_current(hit.ref))
```

Omit `document_ids` to search the entire index. `search` discards candidates
whose source is missing or has different bytes in SQL, so it may return fewer
than `limit` hits. The HTTP endpoint and Python `retrieve` method return the
underlying index results without this additional SQL version check.

Keep `hit.ref` with [edits supported by the passage](../tutorials/evidence.md).
When reviewing a saved reference, `is_current` returns `True` for a verified
passage, `False` for a stale reference and `None` when the source matches
but the index cannot verify the passage. Check that the text supports the
claim even when the reference is current.

## Manage documents

`add_document` accepts a string or `Path`; relative paths resolve from the Python
process's current working directory, and absolute paths work unchanged. It reads the file
(PDF, text, image, or another supported type) and infers its MIME type from the filename.
Pass `mime_type=` to override the inference. For bytes already in memory,
use `create_document`. This example uses a separate catalog and removes its
test document before exiting.

```python
from buildingmotif import BuildingMOTIF

with BuildingMOTIF(
    "sqlite:///example.db", knowledge_index_path=".example-knowledge"
) as bm:
    service = bm.knowledge
    document = service.create_document(
        name="Sequence of operations",
        description="Text export",
        file_name="sequence.txt",
        mime_type="text/plain",
        content=b"Enable AHU-1 when occupied.",
    )
    service.index_document(document.id)
    documents = service.list_documents()
    source = service.get_document(document.id, include_content=True).content
    service.update_document(
        document.id, name="Reviewed sequence", description="Approved text"
    )
    service.index_document(document.id)
    service.delete_document(document.id)
```

Listing documents fetches metadata. Request `include_content=True` to read the
stored bytes. Reindex after an update, including a metadata change. Deletion
removes the SQL source and its indexed chunks. The store commits SQL writes
on normal context exit and rolls them back if an exception escapes.

## Custom indexes

The service depends only on BuildingMOTIF's `DocumentProcessor` and `KnowledgeIndex`
protocols. For a remote Qdrant deployment, construct the adapter explicitly:

```python
from qdrant_client import QdrantClient

from buildingmotif import BuildingMOTIF
from buildingmotif.knowledge import (
    DoclingDocumentProcessor,
    KnowledgeService,
    QdrantKnowledgeIndex,
)

with BuildingMOTIF("postgresql://...") as bm:
    client = QdrantClient(url="http://qdrant:6333")
    processor = DoclingDocumentProcessor()
    index = QdrantKnowledgeIndex(client=client)
    bm.configure_knowledge(KnowledgeService(bm, processor, index))

    # The API stays the same regardless of the index backend.
    evidence = bm.knowledge.search("AHU-1 supply fan", limit=5)
```

An alternative pgvector or domain-specific retriever can implement `KnowledgeIndex`
without changing the SQL document API or downstream repair workflow.
