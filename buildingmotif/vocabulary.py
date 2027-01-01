"""Offline exploration of the RDF definitions in a library or manifest."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from functools import cache, cached_property
from heapq import heappop, heappush
from itertools import chain, count, product
from typing import TYPE_CHECKING, Iterable, Iterator, TypeAlias

from rdflib import OWL, RDF, RDFS, SH, SKOS, Graph, Literal, URIRef
from rdflib.namespace import DCTERMS, XSD
from rdflib.paths import InvPath, SequencePath
from rdflib.query import Result
from rdflib.term import Node

from buildingmotif.namespaces import QUDT
from buildingmotif.shacl import _shifty_shapes_input, require_shifty
from buildingmotif.utils import combine_graphs

if TYPE_CHECKING:
    from shifty import StatementEvaluation

    from buildingmotif.dataclasses import Library

Step: TypeAlias = URIRef | InvPath
Steps: TypeAlias = tuple[Step, ...]
_Edges: TypeAlias = dict[URIRef, set[tuple[Steps, URIRef]]]


@dataclass(frozen=True)
class Source:
    """One contributing library with its declared ontology and version metadata."""

    library: str | None
    ontologies: tuple[URIRef, ...]
    versions: tuple[Node, ...]


@dataclass(frozen=True)
class Term:
    iri: URIRef
    types: tuple[URIRef, ...]
    labels: tuple[Literal, ...]
    definitions: tuple[Literal, ...]
    deprecated: bool
    sources: tuple[Source, ...]


@dataclass(frozen=True)
class PropertyConstraint:
    """A SHACL property shape applicable through a named class target."""

    target_class: URIRef
    shape: Node
    property_shape: Node
    path: Node
    classes: tuple[URIRef, ...]
    datatype: URIRef | None
    min_count: int | None
    max_count: int | None
    qualified_classes: tuple[URIRef, ...]
    qualified_min_count: int | None
    qualified_max_count: int | None
    sources: tuple[Source, ...]


@dataclass(frozen=True)
class RelationshipPath:
    """An instance-level RDF path and the classes at its boundaries."""

    steps: Steps
    classes: tuple[URIRef | None, ...]

    @property
    def path(self) -> Step | SequencePath:
        """Use in graph.objects(instance, route.path) or a SPARQL query."""
        return self.steps[0] if len(self.steps) == 1 else SequencePath(*self.steps)


def _iris(nodes: Iterable[Node]) -> tuple[URIRef, ...]:
    return tuple(sorted({n for n in nodes if isinstance(n, URIRef)}))


def _text(value: str) -> str:
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", value)
    return " ".join(re.findall(r"[^\W_]+", words.casefold()))


def _reverse(steps: Steps) -> Steps:
    return tuple(
        step.arg if isinstance(step, InvPath) else ~step for step in reversed(steps)
    )


def _routes(
    g: Graph, path: Node, budget: int, seen: frozenset[Node] = frozenset()
) -> Iterator[Steps]:
    """Expand finite SHACL paths. Leave repetition and malformed paths for inspection."""
    if budget < 1 or path in seen or path == RDF.nil:
        return
    if isinstance(path, URIRef):
        yield (path,)
        return
    seen = seen | {path}
    inverse = g.value(path, SH.inversePath)
    if inverse is not None:
        for steps in _routes(g, inverse, budget, seen):
            yield _reverse(steps)
        return
    alternatives = g.value(path, SH.alternativePath)
    try:
        items = list(g.items(alternatives if alternatives is not None else path))
    except ValueError:
        return
    if len(items) < 2:
        return
    if alternatives is not None:
        for item in items:
            yield from _routes(g, item, budget, seen)
    elif len(items) <= budget:
        # Each other sequence member consumes at least one predicate.
        remaining = budget - len(items) + 1
        for parts in product(*(_routes(g, item, remaining, seen) for item in items)):
            if sum(map(len, parts)) <= budget:
                yield tuple(step for part in parts for step in part)


class Vocabulary:
    """A detached index of loaded RDF definitions. No import fetching or inference."""

    def __init__(self, source: Graph | Iterable[Library]):
        members: list[tuple[str | None, Graph]] = (
            [(None, source)]
            if isinstance(source, Graph)
            else [(lib.name, lib.get_shape_collection().graph) for lib in source]
        )
        self._graph = combine_graphs(*(graph for _, graph in members))
        self._edge_index: tuple[int, _Edges, _Edges] = (0, {}, {})
        self._sources: dict[Node, list[Source]] = defaultdict(list)
        known: set[URIRef] = set()
        for name, graph in members:
            ontologies = _iris(graph.subjects(RDF.type, OWL.Ontology))
            versions = {
                v
                for iri in ontologies
                for pred in (OWL.versionIRI, OWL.versionInfo)
                for v in graph.objects(iri, pred)
            }
            origin = Source(name, ontologies, tuple(sorted(versions)))
            for subject in set(graph.subjects()):
                self._sources[subject].append(origin)
            known.update(ontologies)
            known.update(_iris(versions))
            if name and ":" in name:
                known.add(URIRef(name))
        self.missing_imports = _iris(
            i for i in self._graph.objects(None, OWL.imports) if i not in known
        )

    def sources(self, node: Node) -> tuple[Source, ...]:
        """Libraries that make assertions about this subject."""
        return tuple(self._sources.get(node, ()))

    def query(self, sparql: str, **bindings: Node) -> Result:
        """Run trusted RDFLib SPARQL over the vocabulary with initial variable bindings."""
        return self._graph.query(sparql, initBindings=bindings)

    def _literals(self, iri: URIRef, *predicates: URIRef) -> tuple[Literal, ...]:
        return tuple(
            sorted(
                {
                    v
                    for p in predicates
                    for v in self._graph.objects(iri, p)
                    if isinstance(v, Literal)
                },
                key=lambda v: v.n3(),
            )
        )

    def describe(self, iri: URIRef) -> Term:
        """Preserve RDF terms including datatypes, language tags and original IRIs."""
        g = self._graph
        types = _iris(g.objects(iri, RDF.type))
        deprecated = any(
            str(v).casefold() in ("true", "1")
            for p in (OWL.deprecated, QUDT.deprecated)
            for v in g.objects(iri, p)
        )
        return Term(
            iri,
            types,
            self._literals(iri, RDFS.label, SKOS.prefLabel, SKOS.altLabel, SH.name),
            self._literals(
                iri, SKOS.definition, RDFS.comment, SH.description, DCTERMS.description
            ),
            deprecated
            or OWL.DeprecatedClass in types
            or OWL.DeprecatedProperty in types,
            self.sources(iri),
        )

    @cached_property
    def _names(self) -> dict[URIRef, tuple[str, ...]]:
        names = {}
        # Many local shapes mention a class or predicate without defining it.
        terms = set(_iris(self._sources))
        for predicate in (
            SH.path,
            SH.inversePath,
            SH.targetClass,
            SH["class"],
            RDFS.subClassOf,
            RDFS.domain,
            RDFS.range,
        ):
            terms.update(_iris(self._graph.objects(None, predicate)))
        for iri in terms:
            local = re.split(r"[/#:]", str(iri).rstrip("/#"))[-1]
            labels = self._literals(
                iri, RDFS.label, SKOS.prefLabel, SKOS.altLabel, SH.name
            )
            names[iri] = tuple(_text(v) for v in (local, *labels))
        return names

    def search(self, text: str, *, limit: int = 20) -> list[Term]:
        """Rank IRI, local-name and label matches, breaking ties by IRI."""
        needle = _text(text)
        if not needle or limit <= 0:
            return []
        words = needle.split()
        matches = []
        for iri, names in self._names.items():
            if str(iri) == text.strip():
                return [self.describe(iri)]
            if needle in names:
                matches.append((0, iri))
            elif any(all(word in name for word in words) for name in names):
                matches.append((1, iri))
        return [self.describe(iri) for _, iri in sorted(matches)[:limit]]

    def _hierarchy(self, iri: URIRef, up: bool, direct: bool) -> tuple[URIRef, ...]:
        g = self._graph
        seen = {iri}
        pending = [iri]
        while pending:
            node = pending.pop()
            adjacent = (
                g.objects(node, RDFS.subClassOf)
                if up
                else g.subjects(RDFS.subClassOf, node)
            )
            for other in adjacent:
                if isinstance(other, URIRef) and other not in seen:
                    seen.add(other)
                    if not direct:
                        pending.append(other)
        return tuple(sorted(seen - {iri}))

    def subclasses(self, iri: URIRef, *, direct: bool = False) -> tuple[URIRef, ...]:
        """Named subclasses, transitively by default."""
        return self._hierarchy(iri, False, direct)

    def superclasses(self, iri: URIRef, *, direct: bool = False) -> tuple[URIRef, ...]:
        """Named superclasses, transitively by default."""
        return self._hierarchy(iri, True, direct)

    def compatible_units(self, quantity_kind: URIRef) -> tuple[URIRef, ...]:
        """Units explicitly associated through QUDT in either direction."""
        g = self._graph
        return _iris(
            (
                *g.objects(quantity_kind, QUDT.applicableUnit),
                *g.subjects(QUDT.hasQuantityKind, quantity_kind),
            )
        )

    @cached_property
    def _classes(self) -> set[URIRef]:
        g = self._graph
        return set(
            _iris(
                (
                    *g.subjects(RDF.type, OWL.Class),
                    *g.subjects(RDF.type, RDFS.Class),
                    *g.subjects(RDFS.subClassOf, None),
                    *g.objects(None, RDFS.subClassOf),
                )
            )
        )

    def _value_classes(
        self, shape: Node, seen: frozenset[Node] = frozenset()
    ) -> Iterator[Node]:
        g = self._graph
        if shape in seen or (shape, SH.deactivated, Literal(True)) in g:
            return
        seen = seen | {shape}
        yield from g.objects(shape, SH["class"])
        for child in g.objects(shape, SH.node):
            if child in self._classes:
                yield child
            yield from self._value_classes(child, seen)
        for head in chain(g.objects(shape, SH["or"]), g.objects(shape, SH.xone)):
            try:
                options = list(g.items(head))
            except ValueError:
                continue
            for option in options:
                yield from self._value_classes(option, seen)

    @cached_property
    def _constraints(self) -> dict[URIRef, list[PropertyConstraint]]:
        g = self._graph
        index: dict[URIRef, list[PropertyConstraint]] = defaultdict(list)
        owners = set(g.subjects(SH.property, None)) | set(
            g.subjects(SH.targetClass, None)
        )
        for owner in owners:
            if (owner, SH.deactivated, Literal(True)) in g:
                continue
            targets = set(_iris(g.objects(owner, SH.targetClass)))
            if isinstance(owner, URIRef) and owner in self._classes:
                targets.add(owner)
            props = set(g.objects(owner, SH.property))
            if (owner, SH.path, None) in g:
                props.add(owner)
            for prop in props:
                path = g.value(prop, SH.path)
                if path is None or (prop, SH.deactivated, Literal(True)) in g:
                    continue

                def cardinality(predicate: URIRef) -> int | None:
                    value = g.value(prop, predicate)
                    return int(value) if isinstance(value, Literal) else None

                datatype = g.value(prop, SH.datatype)
                qualified = _iris(
                    c
                    for q in g.objects(prop, SH.qualifiedValueShape)
                    for c in self._value_classes(q)
                )
                for target in targets:
                    index[target].append(
                        PropertyConstraint(
                            target,
                            owner,
                            prop,
                            path,
                            _iris(self._value_classes(prop)),
                            datatype if isinstance(datatype, URIRef) else None,
                            cardinality(SH.minCount),
                            cardinality(SH.maxCount),
                            qualified,
                            cardinality(SH.qualifiedMinCount),
                            cardinality(SH.qualifiedMaxCount),
                            self.sources(prop),
                        )
                    )
        return index

    def constraints(self, iri: URIRef) -> tuple[PropertyConstraint, ...]:
        """Active SHACL property constraints, including inherited targets."""
        found = [
            c
            for cls in (iri, *self.superclasses(iri))
            for c in self._constraints.get(cls, ())
        ]
        return tuple(
            sorted(
                found,
                key=lambda c: (str(c.path), str(c.target_class), str(c.property_shape)),
            )
        )

    @cached_property
    def _statements(self) -> dict[URIRef, list[StatementEvaluation]]:
        """Compile once, independently of instance data and property inspection."""
        index: dict[URIRef, list[StatementEvaluation]] = defaultdict(list)
        if not len(self._graph):
            return index
        shifty = require_shifty()
        session = shifty.EvidenceSession(
            _shifty_shapes_input(self._graph), Graph(), infer=False, graph_mode="data"
        )
        # EvidenceRun retains the authored statements even for empty targets.
        for statement in session.validate(minimum_severity="info").statements:
            target = statement.selector
            if target.kind == shifty.TargetKind.Class and target.value:
                term = shifty.terms.parse(target.value)
                if isinstance(term, shifty.Iri):
                    index[URIRef(term.value)].append(statement)
        return index

    def statements(self, iri: URIRef) -> tuple[StatementEvaluation, ...]:
        """Native Shifty statements targeting this class or a named superclass.

        Inspect statement.constraint.definition for the full algebra, including
        node-level constraints. This schema-only session uses an empty data graph.
        """
        return tuple(
            st
            for cls in (iri, *self.superclasses(iri))
            for st in self._statements.get(cls, ())
        )

    def properties(self, iri: URIRef) -> tuple[URIRef, ...]:
        """Direct predicate IRIs named by property shapes or domain declarations."""
        result = {c.path for c in self.constraints(iri) if isinstance(c.path, URIRef)}
        for cls in (iri, *self.superclasses(iri)):
            result.update(_iris(self._graph.subjects(RDFS.domain, cls)))
        return tuple(sorted(result))

    def _edges(self, max_hops: int) -> tuple[int, _Edges, _Edges]:
        """Index named class endpoints. Do not infer shape targets from sh:node."""
        g = self._graph
        if self._edge_index[0] >= max_hops:
            return self._edge_index
        edges: _Edges = defaultdict(set)

        def add(start: URIRef, steps: Steps, end: URIRef) -> None:
            edges[start].add((steps, end))
            if len(steps) != 1:
                return
            predicate = steps[0]
            if isinstance(predicate, InvPath):
                start, end, predicate = end, start, predicate.arg
                edges[start].add(((predicate,), end))
            if (predicate, RDF.type, OWL.SymmetricProperty) in g:
                edges[end].add(((predicate,), start))
            for inv in _iris(
                (
                    *g.objects(predicate, OWL.inverseOf),
                    *g.subjects(OWL.inverseOf, predicate),
                )
            ):
                edges[end].add(((inv,), start))

        for predicate, domain in g.subject_objects(RDFS.domain):
            if not isinstance(domain, URIRef) or not isinstance(predicate, URIRef):
                continue
            if (predicate, RDF.type, OWL.DatatypeProperty) in g:
                continue
            for target in _iris(g.objects(predicate, RDFS.range)):
                if (
                    target != RDFS.Literal
                    and (target, RDF.type, RDFS.Datatype) not in g
                    and not str(target).startswith(str(XSD))
                ):
                    add(domain, (predicate,), target)
        for cls, constraints in self._constraints.items():
            for c in constraints:
                if (
                    c.max_count == 0
                    or c.datatype
                    or (c.property_shape, SH.nodeKind, SH.Literal) in g
                ):
                    continue
                targets = set(c.classes)
                if c.qualified_max_count != 0:
                    targets.update(c.qualified_classes)
                if targets:
                    for steps in _routes(g, c.path, max_hops):
                        for target in targets:
                            add(cls, steps, target)
        incoming: _Edges = defaultdict(set)
        for start, links in edges.items():
            for path, end in links:
                incoming[end].add((_reverse(path), start))
        self._edge_index = (max_hops, edges, incoming)
        return self._edge_index

    def relationships(
        self,
        start: URIRef,
        end: URIRef,
        *,
        max_hops: int = 3,
        limit: int = 20,
        include_inverse: bool = False,
    ) -> list[RelationshipPath]:
        """Find candidate instance paths, shortest first, following named class links.

        Count predicates, including those inside SHACL sequences. Inherit source
        constraints and accept subclasses of a declared range at the destination.
        Include reverse traversal of arbitrary links only on request. No model
        assertions are required or consulted.
        """
        if max_hops < 1 or limit <= 0:
            return []

        _, forward, reverse = self._edges(max_hops)
        indexes = (forward, reverse) if include_inverse else (forward,)

        @cache
        def outgoing(
            current: URIRef, narrow: bool
        ) -> list[tuple[Steps, URIRef, URIRef]]:
            # At a junction a more specific type can satisfy both ends. For
            # example, one link reaches a Point and the next requires a Sensor.
            owners = {current, *self.superclasses(current)}
            choices = {
                (steps, target, current)
                for index in indexes
                for cls in owners
                for steps, target in index.get(cls, ())
            }
            if narrow:
                for child in self.subclasses(current):
                    for index in indexes:
                        for steps, target in index.get(child, ()):
                            if (steps, target, current) not in choices:
                                choices.add((steps, target, child))
            return sorted(
                choices, key=lambda c: (tuple(p.n3() for p in c[0]), c[1], c[2])
            )

        ranges = {end, *self.superclasses(end)}
        destinations = ranges.union(self.subclasses(end))
        order = count()
        queue = [(0, next(order), RelationshipPath((), (start,)))]
        found: list[RelationshipPath] = []
        seen: set[Steps] = set()
        while queue and len(found) < limit:
            length, _, route = heappop(queue)
            current = route.classes[-1]
            assert current is not None
            if length and current in destinations:
                if route.steps not in seen:
                    final = end if current in ranges else current
                    found.append(
                        RelationshipPath(route.steps, (*route.classes[:-1], final))
                    )
                    seen.add(route.steps)
                continue
            if length >= max_hops:
                continue
            for steps, target, junction in outgoing(current, length > 0):
                hops = length + len(steps)
                if hops > max_hops or (hops == max_hops and target not in destinations):
                    continue
                # Two different instances may share a class, e.g. an Equipment
                # hasPart another Equipment. Permit one such step per class.
                if target not in destinations and target in route.classes:
                    if target != current or target in route.classes[:-1]:
                        continue
                classes = (
                    (*route.classes[:-1], junction)
                    + (None,) * (len(steps) - 1)
                    + (target,)
                )
                heappush(
                    queue,
                    (hops, next(order), RelationshipPath(route.steps + steps, classes)),
                )
        return found
