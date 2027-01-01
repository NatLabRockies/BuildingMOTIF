"""Assertion edits on related RDFLib snapshots."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Optional

from rdflib import BNode, Graph
from rdflib.graph import ReadOnlyGraphAggregate

from buildingmotif.utils import copy_graph

if TYPE_CHECKING:
    from buildingmotif.dataclasses.model import Model


@dataclass(frozen=True)
class _Context:
    """Exact library content, including prefixes needed by SPARQL rules."""

    name: str
    members: tuple

    @classmethod
    def capture(cls, model: "Model") -> "_Context":
        members = []
        for lib in model.manifest._loaded_libraries():
            shapes = lib.get_shape_collection().graph
            members.append(
                (lib.name, frozenset(shapes), frozenset(shapes.namespaces()))
            )
        return cls(model.name, tuple(members))

    def check(self, other: "_Context") -> None:
        if self.name != other.name:
            raise ValueError("Different model URIs")
        if self.members != other.members:
            raise ValueError("Different manifest membership or library content")


@dataclass(frozen=True, eq=False)
class Patch:
    """Add and remove triples simultaneously. Neither input graph is retained.

    A hand-authored patch is portable. Use Model.diff for references to
    existing blank nodes or to pin the model URI and reasoning context.
    """

    add: Graph = field(default_factory=Graph)
    remove: Graph = field(default_factory=Graph)
    _context: Optional[_Context] = field(default=None, repr=False, kw_only=True)
    _scope: Optional[object] = field(default=None, repr=False, kw_only=True)

    def __post_init__(self):
        if any(t in self.remove for t in self.add):
            raise ValueError("Cannot add and remove the same triple")
        for side in ("add", "remove"):
            graph = copy_graph(getattr(self, side))
            object.__setattr__(self, side, ReadOnlyGraphAggregate([graph]))

    def __bool__(self) -> bool:
        return bool(self.add or self.remove)

    def _check(self, graph: Graph, context: _Context, scope: object) -> None:
        if self._context is not None:
            self._context.check(context)
        nodes = {
            n
            for side in (self.add, self.remove)
            for t in side
            for n in t
            if isinstance(n, BNode)
        }
        if not nodes:
            return
        if self._scope is not None:
            if self._scope is not scope:
                raise ValueError("Blank nodes require related model snapshots")
        elif any(n in nodes for g in (self.remove, graph) for t in g for n in t):
            raise ValueError("Use Model.diff to reference existing blank nodes")

    def apply(self, model: "Model") -> "Model":
        """Return an edited fork, leaving the input and its store untouched."""
        self._check(model.graph, _Context.capture(model), model._scope)
        result = model.fork()
        result.graph -= self.remove
        result.graph += self.add
        return result
