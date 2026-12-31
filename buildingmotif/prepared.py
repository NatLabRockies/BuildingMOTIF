"""Reusable pyshifty validation for a fixed library or shapes snapshot."""

from typing import TYPE_CHECKING, List, Optional

from rdflib import Graph
from rdflib.graph import ReadOnlyGraphAggregate

from buildingmotif.dataclasses.algebraic_validation import (
    AlgebraicValidationContext,
    RepairConfig,
    _without_redundant_point_inverse_axioms,
)
from buildingmotif.shacl import _shifty_shapes_input, require_shifty
from buildingmotif.utils import copy_graph

if TYPE_CHECKING:
    from buildingmotif.dataclasses import Library, Manifest


class PreparedValidation:
    """One set of shapes for repeated validation of independent data graphs.

    Prepare again after changing library membership or shape definitions.
    Use the ordinary Model.validate() path for shapes embedded in data.
    """

    def __init__(self, shapes: Graph):
        snapshot = _without_redundant_point_inverse_axioms(shapes)
        if not len(snapshot):
            raise ValueError("Preparation requires a nonempty shapes graph")
        self._shapes = ReadOnlyGraphAggregate([snapshot])
        self._input = _shifty_shapes_input(snapshot)
        self._validator = require_shifty().PreparedValidator(self._input)

    def validate(
        self,
        graph: Graph,
        *,
        repair_libraries: Optional[List["Library"]] = None,
        repair_config: Optional[RepairConfig] = None,
    ) -> AlgebraicValidationContext:
        """Validate a snapshot without modifying the caller's assertions.

        As in Model.validate, repair libraries supply optional template guidance.
        Keep those libraries open while requesting proposals.
        """
        return AlgebraicValidationContext(
            shape_collections=[],
            shapes_graph=self._shapes,
            data_graph=copy_graph(graph),
            model=None,
            libraries=list(repair_libraries or []),
            repair_config=repair_config,
            _prepared=self,
        )


def prepare(
    *, shapes: Optional[Graph] = None, manifest: Optional["Manifest"] = None
) -> PreparedValidation:
    """Prepare explicit RDF shapes or a model's resolved manifest once.

    Passing a graph requires no store. Passing a manifest preserves the
    manifest's import-depth choices and missing-import checks.
    """
    if manifest is not None and shapes is None:
        return PreparedValidation(manifest.shapes_graph())
    if shapes is not None and manifest is None:
        return PreparedValidation(shapes)
    raise ValueError("Supply exactly one of shapes or manifest")
