"""Reusable pyshifty validation for a fixed library or shapes snapshot."""

from dataclasses import dataclass
from functools import cached_property
from typing import TYPE_CHECKING, List, Optional

from rdflib import Graph
from rdflib.graph import ReadOnlyGraphAggregate
from rdflib.namespace import NamespaceManager

from buildingmotif.dataclasses.algebraic_validation import (
    AlgebraicValidationContext,
    RepairConfig,
    _without_redundant_point_inverse_axioms,
)
from buildingmotif.shacl import _has_sparql_bodies, _shifty_shapes_input, require_shifty
from buildingmotif.utils import copy_graph

if TYPE_CHECKING:
    from buildingmotif.dataclasses import Library, Manifest


@dataclass(frozen=True)
class InferenceResult:
    """An assertion snapshot and only the additional facts entailed by it."""

    asserted: Graph
    inferred: Graph

    @property
    def closure(self) -> Graph:
        """A fresh union of asserted and inferred data, without the shapes."""
        return self.asserted + self.inferred


def _infer(graph: Graph, rules: Optional[bytes]) -> InferenceResult:
    """Preserve blank node identity by deriving into a private copy."""
    asserted = copy_graph(graph)
    closure = copy_graph(asserted)
    if rules is None and _has_sparql_bodies(asserted):
        rules = _shifty_shapes_input(asserted)
    require_shifty().infer(closure, rules, in_place=True)
    return InferenceResult(asserted, closure - asserted)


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
        # Validation suppresses redundant Brick inverse axioms so an inferred
        # isPointOf cannot break a hasPoint template. Explicit inference must
        # still see those axioms. Keep the original rules for that case.
        self._rules = (
            self._input
            if len(snapshot) == len(shapes)
            else _shifty_shapes_input(shapes)
        )

    @cached_property
    def _validator(self):
        return require_shifty().PreparedValidator(self._input)

    @cached_property
    def _engine_namespaces(self) -> NamespaceManager:
        """Parse the serialized diagnostic prefixes once across related validations."""
        return Graph().parse(data=self._input, format="turtle").namespace_manager

    def infer(self, graph: Graph) -> InferenceResult:
        """Apply the snapshot's SHACL rules without validation or repair."""
        return _infer(graph, self._rules)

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
        shapes = manifest.shapes_graph()
    elif shapes is None or manifest is not None:
        raise ValueError("Supply exactly one of shapes or manifest")
    prepared = PreparedValidation(shapes)
    # Explicit preparation still compiles eagerly and reports invalid shapes here.
    _ = prepared._validator
    return prepared
