"""Full revalidation of independent edits against one prepared baseline."""

import re
from collections import Counter
from dataclasses import dataclass, field
from functools import cached_property
from typing import Optional

from rdflib import Graph
from rdflib.term import Node

from buildingmotif.dataclasses import Library, Model, Patch
from buildingmotif.dataclasses.algebraic_validation import (
    AlgebraicValidationContext,
    AlgebraicViolation,
    RepairProposal,
    RepairWitness,
    TemplateGuidedRepair,
    _engine_term_to_node,
    _obligation_path,
)
from buildingmotif.dataclasses.patch import _Context
from buildingmotif.prepared import InferenceResult, PreparedValidation, _infer
from buildingmotif.utils import copy_graph


@dataclass(frozen=True)
class Finding:
    """One failing reason. Messages and native IDs do not define equality."""

    focus: Optional[Node]
    shape: Optional[str]
    constraint_kind: str
    constraint: str
    path: Optional[Node]
    path_expression: Optional[str]
    value: Optional[Node]
    severity: str
    message: str = field(compare=False)
    _violation: AlgebraicViolation = field(compare=False, repr=False)


@dataclass(frozen=True)
class Report:
    conforms: bool
    findings: tuple[Finding, ...]


def _constraint_definition(constraint: object) -> str:
    """Expand native @N references and stabilize unordered class tests.

    pyshifty may lower the same union or intersection in any order. Only
    reorder homogeneous groups of class tests, never paths or literal text.
    """
    definition = getattr(constraint, "definition", "")
    if "instance of " not in definition or '"' in definition or "'" in definition:
        return definition

    def ordered(match: re.Match[str]) -> str:
        group = match.group(1)
        for sep in (" or ", " and "):
            parts = group.split(sep)
            if len(parts) > 1 and all(
                re.fullmatch(r"(?:not an )?instance of [^()\s]+", p) for p in parts
            ):
                return "(" + sep.join(sorted(parts)) + ")"
        return match.group()

    return re.sub(r"\(([^()]+)\)", ordered, definition)


def _findings(context: AlgebraicValidationContext) -> tuple[Finding, ...]:
    findings = []
    for v in context.violations:
        for reason in v.reasons or [None]:
            path, expression = _obligation_path(
                getattr(reason, "path", None), context._engine_namespaces
            )
            constraint = getattr(reason, "constraint", None)
            findings.append(
                Finding(
                    focus=_engine_term_to_node(v.focus_node),
                    shape=str(v.shape_name) if v.shape_name else None,
                    constraint_kind=str(getattr(reason, "constraint_kind", "")),
                    constraint=_constraint_definition(constraint),
                    path=path,
                    path_expression=expression,
                    value=_engine_term_to_node(getattr(reason, "value", None)),
                    severity=str(
                        getattr(reason, "severity", getattr(v, "severity", ""))
                    ),
                    message=getattr(reason, "author_message", None)
                    or getattr(reason, "message", "")
                    or "",
                    _violation=v,
                )
            )
    return tuple(findings)


@dataclass(frozen=True)
class FindingDelta:
    """Changes in individual reasons, preserving repeated findings."""

    resolved: tuple[Finding, ...]
    introduced: tuple[Finding, ...]
    remaining: tuple[Finding, ...]

    @classmethod
    def between(
        cls, before: tuple[Finding, ...], after: tuple[Finding, ...]
    ) -> "FindingDelta":
        # Keep the actual instances (and their diagnostics) from each side.
        unmatched = Counter(before)
        remaining, introduced = [], []
        for finding in after:
            if unmatched[finding]:
                remaining.append(finding)
                unmatched[finding] -= 1
            else:
                introduced.append(finding)
        resolved = []
        for finding in before:
            if unmatched[finding]:
                resolved.append(finding)
                unmatched[finding] -= 1
        return cls(tuple(resolved), tuple(introduced), tuple(remaining))


@dataclass(frozen=True)
class Trial:
    """Effective edits and their consequences. Remaining excludes new findings."""

    asserted_delta: Patch
    noops: Patch
    _before: "Analysis" = field(repr=False)
    after: "Analysis"
    resolved: tuple[Finding, ...]
    introduced: tuple[Finding, ...]
    remaining: tuple[Finding, ...]

    @property
    def report(self) -> Report:
        return self.after.report

    @cached_property
    def inferred_delta(self) -> Patch:
        before, after = self._before._facts.inferred, self.after._facts.inferred
        return self._before._delta(after - before, before - after)

    @property
    def is_progress(self) -> bool:
        return bool(self.resolved)

    @property
    def is_sound(self) -> bool:
        return not self.introduced

    @property
    def conforms(self) -> bool:
        return self.report.conforms


@dataclass(frozen=True)
class _Environment:
    """Shared by a baseline and its descendants, without retaining their history."""

    context: _Context
    scope: object
    shapes: Graph

    @cached_property
    def prepared(self) -> Optional[PreparedValidation]:
        return PreparedValidation(self.shapes) if len(self.shapes) else None


class Analysis:
    """An assertion snapshot with independently lazy validation, inference and repairs."""

    def __init__(self, model: Model, *, error_on_missing_imports: bool = True):
        if model._default_engine != "pyshifty":
            raise ValueError("Model.analyze requires the pyshifty backend")
        self._env = _Environment(
            _Context.capture(model),
            model._scope,
            model.manifest.shapes_graph(error_on_missing=error_on_missing_imports),
        )
        self._graph = copy_graph(model.graph)

    @property
    def asserted(self) -> Graph:
        """A fresh copy, so callers cannot change later trials."""
        return copy_graph(self._graph)

    @property
    def shapes(self) -> Graph:
        return copy_graph(self._env.shapes)

    @cached_property
    def _facts(self) -> InferenceResult:
        prepared = self._env.prepared
        return prepared.infer(self._graph) if prepared else _infer(self._graph, None)

    @property
    def facts(self) -> InferenceResult:
        return InferenceResult(self.asserted, self.inferred)

    @property
    def inferred(self) -> Graph:
        return copy_graph(self._facts.inferred)

    @property
    def closure(self) -> Graph:
        return self._facts.closure

    @cached_property
    def _validation(self) -> AlgebraicValidationContext:
        # Validate assertions directly. The engine runs its own inference.
        prepared = self._env.prepared
        if prepared is not None:
            return prepared.validate(self._graph)
        return AlgebraicValidationContext([], Graph(), self.asserted, None)

    @cached_property
    def report(self) -> Report:
        return Report(self._validation.conforms, self._validation.findings)

    @property
    def conforms(self) -> bool:
        return self._validation.conforms

    @property
    def findings(self) -> tuple[Finding, ...]:
        return self.report.findings

    def _delta(
        self, add: Graph, remove: Graph, *, source: Optional[Patch] = None
    ) -> Patch:
        citations = (
            {t: refs for t, refs in source.citations.items() if t in add or t in remove}
            if source is not None
            else None
        )
        return Patch(
            add,
            remove,
            _context=self._env.context,
            _scope=self._env.scope,
            _citations=citations,
        )

    def evaluate(self, patch: Patch) -> Trial:
        """Validate a fresh branch. Derived edits are computed on demand."""
        before = self._graph
        patch._check(before, self._env.context, self._env.scope)
        asserted = self._delta(patch.add - before, patch.remove & before, source=patch)
        noops = self._delta(patch.add & before, patch.remove - before, source=patch)
        after = Analysis.__new__(Analysis)
        after._env = self._env
        after._graph = self.asserted
        after._graph -= asserted.remove
        after._graph += asserted.add
        delta = FindingDelta.between(self.findings, after.findings)
        return Trial(
            asserted,
            noops,
            self,
            after,
            delta.resolved,
            delta.introduced,
            delta.remaining,
        )

    def explain(self, issue: Finding) -> Optional[RepairWitness]:
        """Return None when the engine cannot uniquely align this finding."""
        if not any(issue is finding for finding in self.report.findings):
            raise ValueError("Finding does not belong to this analysis")
        matches = [
            w for w in self._validation.witnesses if w.violation is issue._violation
        ]
        return matches[0] if len(matches) == 1 else None

    def repairs(
        self, issue: Finding, *, templates: Optional[Library] = None, limit: int = 8
    ) -> list[RepairProposal]:
        """Generate proposals for the failing statement with optional template guidance."""
        if limit <= 0:
            return []
        witness = self.explain(issue)
        if witness is None:
            raise ValueError("No unique repair witness is available for this finding")
        ctx = self._validation
        engine = (
            ctx.engine
            if templates is None
            else TemplateGuidedRepair(
                ctx.session,
                templates.get_templates(),
                ctx.data_graph,
                ctx.data_graph + ctx.shapes_graph,
            )
        )
        proposals = engine.propose(witness, limit=limit)
        for proposal in proposals:
            proposal._context = self._env.context
            proposal._scope = self._env.scope
        return proposals
