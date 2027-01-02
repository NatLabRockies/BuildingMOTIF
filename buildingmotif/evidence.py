"""External source coordinates. No storage, indexing or ranking dependencies."""

from __future__ import annotations

import json
from dataclasses import dataclass
from hashlib import sha256
from typing import Any, Mapping


@dataclass(frozen=True, init=False)
class EvidenceRef:
    """A versioned source and a JSON locator, independent of its contents.

    Source identifiers are scoped to the caller's corpus. Rows, columns,
    passage ordinals and character offsets are zero-based. Pages start at one.
    """

    source_id: str
    version: str
    _locator: str

    def __init__(self, source_id: str, version: str, locator: Mapping[str, Any]):
        if not source_id.strip() or not version.strip():
            raise ValueError("Evidence requires a source ID and version")
        if not locator.get("kind"):
            raise ValueError("A locator needs a kind")
        # Snapshot nested provenance too. Reordering JSON keys must not change identity.
        encoded = json.dumps(
            dict(locator), sort_keys=True, separators=(",", ":"), allow_nan=False
        )
        object.__setattr__(self, "source_id", source_id)
        object.__setattr__(self, "version", version)
        object.__setattr__(self, "_locator", encoded)

    @property
    def locator(self) -> dict[str, Any]:
        """Return a private copy of the source coordinates."""
        return json.loads(self._locator)

    def to_dict(self) -> dict[str, Any]:
        """Return a mapping that can be restored with ``EvidenceRef(**data)``."""
        return {
            "source_id": self.source_id,
            "version": self.version,
            "locator": self.locator,
        }

    def matches_source(self, source_id: str, version: str) -> bool:
        """Check source identity and version. Compare full refs to check coordinates too."""
        return (self.source_id, self.version) == (source_id, version)

    @classmethod
    def from_observation(
        cls, observation: Mapping[str, Any], source: Mapping[str, Any]
    ) -> EvidenceRef:
        """Adapt a serialized observation and the source metadata from its extraction."""
        location = dict(observation["location"])
        if (
            observation["source_id"] != source["id"]
            or location.pop("source_id") != source["id"]
        ):
            raise ValueError(
                "Observation and location must belong to the supplied source"
            )
        content = observation["content"]
        locator = {k: v for k, v in location.items() if v is not None}
        locator["observation_id"] = observation["id"]
        locator["content_sha256"] = sha256(
            json.dumps(
                content, sort_keys=True, separators=(",", ":"), allow_nan=False
            ).encode()
        ).hexdigest()
        for key in ("passage", "box_pt", "generated"):
            if key in content:
                locator[key] = content[key]
        if observation.get("run_id") is not None:
            locator["run_id"] = observation["run_id"]
        return cls(source["id"], source["sha256"], locator)

    @classmethod
    def passage(
        cls,
        document_id: int,
        version: str,
        ordinal: int,
        text: str,
        provenance: Mapping[str, Any],
    ) -> EvidenceRef:
        """Identify a knowledge index passage even if a processor reuses its ordinal."""
        return cls(
            f"knowledge:{document_id}",
            version,
            {
                "kind": "passage",
                "ordinal": ordinal,
                "provenance": dict(provenance),
                "text_sha256": sha256(text.encode()).hexdigest(),
            },
        )
