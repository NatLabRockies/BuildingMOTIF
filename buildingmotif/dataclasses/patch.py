"""Assertion edits on related RDFLib snapshots."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Optional

from rdflib import BNode, Graph
from rdflib.graph import ReadOnlyGraphAggregate
from rdflib.term import Node

from buildingmotif.utils import Triple, copy_graph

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


class _Changes(ReadOnlyGraphAggregate):
    """Keep the graph API of patch.add/remove while supporting chained calls."""

    def __init__(self, patch: "Patch", adding: bool):
        super().__init__([patch._add if adding else patch._remove])
        self._patch = patch
        self._adding = adding

    def __call__(self, *args: Graph | Triple | Node) -> "Patch":
        if len(args) == 1 and isinstance(args[0], Graph):
            graph = args[0]
        else:
            triple = args[0] if len(args) == 1 and isinstance(args[0], tuple) else args
            if len(triple) != 3 or not all(isinstance(n, Node) for n in triple):
                raise TypeError("Expected an RDF graph or triple")
            graph = Graph().add(triple)
        change = Patch(add=graph) if self._adding else Patch(remove=graph)
        if not self._patch and self._patch._context is None:
            return change
        return self._patch._combine(change, sequential=False)


class _Side:
    def __init__(self, adding: bool):
        self.adding = adding

    def __get__(self, instance: Optional["Patch"], owner: type["Patch"]) -> _Changes:
        return _Changes(owner() if instance is None else instance, self.adding)


@dataclass(frozen=True, eq=False, init=False)
class Patch:
    """Simultaneous assertion changes. Use then() for ordered edits.

    A hand-authored patch is portable. Use Model.diff for references to
    existing blank nodes or to pin the model URI and reasoning context.
    """

    add = _Side(True)
    remove = _Side(False)
    _add: Graph
    _remove: Graph
    _context: Optional[_Context] = field(repr=False)
    _scope: Optional[object] = field(repr=False)

    def __init__(
        self,
        add: Optional[Graph] = None,
        remove: Optional[Graph] = None,
        *,
        _context: Optional[_Context] = None,
        _scope: Optional[object] = None
    ):
        if add is not None and remove is not None and any(t in remove for t in add):
            raise ValueError("Cannot add and remove the same triple")
        object.__setattr__(
            self, "_add", copy_graph(add) if add is not None else Graph()
        )
        object.__setattr__(
            self, "_remove", copy_graph(remove) if remove is not None else Graph()
        )
        object.__setattr__(self, "_context", _context)
        object.__setattr__(self, "_scope", _scope)

    def __bool__(self) -> bool:
        return bool(self._add or self._remove)

    @classmethod
    def replace(cls, subject: Node, predicate: Node, old: Node, new: Node) -> "Patch":
        """Remove one exact assertion and add its replacement."""
        return cls.remove(subject, predicate, old).add(subject, predicate, new)

    def then(self, other: "Patch") -> "Patch":
        """Compose in order. The last operation on each triple wins."""
        return self._combine(other, sequential=True)

    def _combine(self, other: "Patch", *, sequential: bool) -> "Patch":
        if self._context and other._context:
            self._context.check(other._context)
        # Never lend a pinned scope to hand-authored blank-node references.
        scopes = {p._scope for p in (self, other) if p._blank_nodes()}
        if len(scopes) > 1:
            raise ValueError("Blank nodes require related model snapshots")
        add = self._add - other._remove if sequential else self._add
        remove = self._remove - other._add if sequential else self._remove
        return Patch(
            add + other._add,
            remove + other._remove,
            _context=self._context or other._context,
            _scope=next(iter(scopes), None),
        )

    def inverse(self, model: "Model") -> "Patch":
        """Undo only effective changes against this model, ignoring no-ops."""
        context = _Context.capture(model)
        self._check(model.graph, context, model._scope)
        return Patch(
            self._remove & model.graph,
            self._add - model.graph,
            _context=context,
            _scope=model._scope,
        )

    def _blank_nodes(self) -> set[BNode]:
        return {
            n
            for side in (self._add, self._remove)
            for t in side
            for n in t
            if isinstance(n, BNode)
        }

    def _check(self, graph: Graph, context: _Context, scope: object) -> None:
        if self._context is not None:
            self._context.check(context)
        nodes = self._blank_nodes()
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
