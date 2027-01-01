"""CSV records with zero-based coordinates in the original table."""

from csv import reader
from functools import cached_property
from hashlib import sha256
from io import BytesIO, StringIO, TextIOWrapper
from itertools import zip_longest
from pathlib import Path
from typing import Iterator, List, Literal, Optional, Union

from buildingmotif.evidence import EvidenceRef
from buildingmotif.ingresses.base import Record, RecordIngressHandler


class CSVIngress(RecordIngressHandler):
    """Read records by row (first row gives keys) or column (first column gives keys).

    Snapshot the exact input bytes once. The header counts as row or column zero.
    Embedded newlines belong to their CSV record. Blank records retain their position.
    """

    def __init__(
        self,
        filename: Optional[Union[Path, str]] = None,
        data: Optional[Union[str, StringIO]] = None,
        *,
        source_id: Optional[str] = None,
        layout: Literal["rows", "columns"] = "rows",
        delimiter: str = ",",
    ):
        if (filename is None) == (data is None):
            raise ValueError("Supply exactly one of filename and data")
        if layout not in ("rows", "columns"):
            raise ValueError("Expected layout='rows' or 'columns'")
        if filename is not None:
            self.rtype = str(filename)
            self._content = Path(filename).read_bytes()
        else:
            assert data is not None
            self.rtype = "data stream"
            self._content = (data if isinstance(data, str) else data.read()).encode()
        self.version = sha256(self._content).hexdigest()
        self.source_id = (
            source_id
            if source_id is not None
            else (self.rtype if filename is not None else f"sha256:{self.version}")
        )
        self.layout = layout
        self.delimiter = delimiter

    def iter_records(self) -> Iterator[Record]:
        """Yield uncached records. Column layout buffers the table to transpose it."""
        if "records" in self.__dict__:
            yield from self.records
            return
        with TextIOWrapper(
            BytesIO(self._content), encoding="utf-8-sig", newline=""
        ) as stream:
            rows = reader(stream, delimiter=self.delimiter)
            wide = self.layout == "columns"
            table = zip_longest(*rows) if wide else rows
            keys = next(table, ())
            headers = [key for key in keys if key is not None]
            if len(headers) != len(set(headers)):
                raise ValueError("Duplicate field names would lose cell coordinates")
            for i, values in enumerate(table, 1):
                if not values:
                    continue
                fields = {}
                refs = {}
                for j, key in enumerate(keys):
                    if key is None:
                        continue
                    value = values[j] if j < len(values) else None
                    fields[key] = value
                    if value is not None:
                        row, column = (j, i) if wide else (i, j)
                        refs[key] = EvidenceRef(
                            self.source_id,
                            self.version,
                            {"kind": "csv_cell", "row": row, "column": column},
                        )
                if len(values) > len(keys):
                    # Preserve DictReader's unnamed overflow fields.
                    fields[None] = list(values[len(keys) :])
                yield Record(self.rtype, fields, refs=refs)

    @cached_property
    def records(self) -> List[Record]:
        return list(self.iter_records())
