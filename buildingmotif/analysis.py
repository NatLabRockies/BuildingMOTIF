"""Full revalidation of independent edits against one prepared baseline."""

from collections import Counter
from dataclasses import dataclass, field
from typing import Optional

from rdflib import Graph
from rdflib.namespace import NamespaceManager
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
from buildingmotif.prepared import InferenceResult, _infer, prepare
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


def _report(
    context: AlgebraicValidationContext, namespaces: NamespaceManager
) -> Report:
    findings = []
    for v in context.violations:
        for reason in v.reasons or [None]:
            path, expression = _obligation_path(
                getattr(reason, "path", None), namespaces
            )
            constraint = getattr(reason, "constraint", None)
            findings.append(
                Finding(
                    focus=_engine_term_to_node(v.focus_node),
                    shape=str(v.shape_name) if v.shape_name else None,
                    constraint_kind=str(getattr(reason, "constraint_kind", "")),
                    constraint=getattr(constraint, "render", ""),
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
    return Report(context.conforms, tuple(findings))


@dataclass(frozen=True)
class Trial:
    """Effective edits and their consequences. Remaining excludes new findings."""

    asserted_delta: Patch
    inferred_delta: Patch
    noops: Patch
    report: Report
    resolved: tuple[Finding, ...]
    introduced: tuple[Finding, ...]
    remaining: tuple[Finding, ...]

    @property
    def is_progress(self) -> bool:
        return bool(self.resolved)

    @property
    def is_sound(self) -> bool:
        return not self.introduced

    @property
    def conforms(self) -> bool:
        return self.report.conforms


class Analysis:
    """One pyshifty baseline. Each trial starts from the original assertions."""

    def __init__(self, model: Model, *, error_on_missing_imports: bool = True):
        self._scope = model._scope
        self._context = _Context.capture(model)
        shapes = model.manifest.shapes_graph(error_on_missing=error_on_missing_imports)
        self._prepared = prepare(shapes=shapes) if len(shapes) else None
        self._facts, self._validation = self._run(model.graph)
        self.report = _report(self._validation, self._validation._engine_namespaces)

    def _run(self, graph: Graph) -> tuple[InferenceResult, AlgebraicValidationContext]:
        # Validate asserted data with the engine's own inference. Feeding an
        # old closure back in would leave retracted consequences in the trial.
        if self._prepared is not None:
            return self._prepared.infer(graph), self._prepared.validate(graph)
        return _infer(graph, None), AlgebraicValidationContext(
            [], Graph(), copy_graph(graph), None
        )

    def _delta(self, add: Graph, remove: Graph) -> Patch:
        return Patch(add, remove, _context=self._context, _scope=self._scope)

    def evaluate(self, patch: Patch) -> Trial:
        """Recompute both inference and validation, without creating a repair session."""
        before = self._facts.asserted
        patch._check(before, self._context, self._scope)
        asserted = self._delta(patch.add - before, patch.remove & before)
        noops = self._delta(patch.add & before, patch.remove - before)
        graph = copy_graph(before)
        graph -= asserted.remove
        graph += asserted.add
        facts, validation = self._run(graph)
        inferred = self._delta(
            facts.inferred - self._facts.inferred, self._facts.inferred - facts.inferred
        )
        namespaces = (
            self._validation._engine_namespaces
            if self._prepared
            else validation._engine_namespaces
        )
        report = _report(validation, namespaces)
        # Keep the actual instances (and their diagnostics) from each side.
        unmatched = Counter(self.report.findings)
        remaining, introduced = [], []
        for finding in report.findings:
            if unmatched[finding]:
                remaining.append(finding)
                unmatched[finding] -= 1
            else:
                introduced.append(finding)
        resolved = []
        for finding in self.report.findings:
            if unmatched[finding]:
                resolved.append(finding)
                unmatched[finding] -= 1
        return Trial(
            asserted,
            inferred,
            noops,
            report,
            tuple(resolved),
            tuple(introduced),
            tuple(remaining),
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
            proposal._context = self._context
            proposal._scope = self._scope
        return proposals
