# Model a reverse osmosis train from a point list

Use the same 15 source records to explore two vocabularies, then investigate
an existing model. The exercises work independently. They use an ordinary
coding agent with the [BuildingMOTIF skill](agent-skill.md). No agent service
or workbench database is required.

## Prepare separate inputs

Use the NAWI annotator's `samples/ro-train` files. The reference run used
sample tree `f0a97255e64674d603729c5ae495c36a3f638b76`. Keep the existing
model out of the two build directories. Give the agent only the inputs in
its task directory. These directories protect the originals from accidental
edits. The agent still has the permissions of its process.

From the BuildingMOTIF checkout, activate the v2 environment. Each
generated `draft.ttl` should declare the project ontology and its direct
`owl:imports`. Generating the model needs no extra Turtle file. Validation
requires access to the imported definitions. Use trusted online sources or
point the agent to matching local ontologies for offline use.

```bash
source .venv/bin/activate
app=../nawi-annotator
src="$app/samples/ro-train"
work=$(mktemp -d)
echo "$work"
for task in brick watr repair reconcile; do
    mkdir "$work/$task"
    cp "$src/points.csv" "$work/$task/"
done
cp "$src/model.ttl" "$work/repair/"
cp "$src/model.ttl" "$src/historian.csv" "$work/reconcile/"
```

Start a fresh foreground session in each chosen directory. For example,
with an existing Pi provider, run `cd "$work/brick"` and start Pi with your
usual model. Give it the corresponding prompt below. In another agent,
replace `/skill:buildingmotif` with its skill invocation.

## Four prompts

**Brick**

> /skill:buildingmotif Build a Brick model from points.csv and save it as
> draft.ttl with the selected Brick release in owl:imports. Validate from
> the saved imports. Explain which rows you modeled, which need clarification,
> and what the checks establish.

**WaTr and ASHRAE 223**

> /skill:buildingmotif Model this water treatment point list with WaTr and
> ASHRAE 223. Save draft.ttl with the WaTr release in owl:imports. Validate
> from the saved imports and name any unresolved dependencies. Tell me what
> else you would need from the plant operator.

**Repair**

> /skill:buildingmotif Investigate the conductivity metadata in model.ttl.
> Compare plausible corrections using points.csv and the model's declared
> imports. Save a supported correction as draft.ttl, cite the source and
> explain what changed. Preserve the original and its ontology version.

**Reconciliation**

> /skill:buildingmotif Review points.csv, historian.csv and model.ttl
> together. Which point identities or equipment associations need review?
> Cite the conflicting records and suggest what would resolve them. Leave
> the inputs unchanged.

## Review a run

Keep the first response and any draft. Record the model, skill revision,
tools actually used, the first place help was needed and what changed after
a follow-up. An unmodeled point with a clear explanation can be a useful
result. Check coverage separately from conformance.

Inspect the saved `owl:Ontology` and `owl:imports` and check that the
draft actually uses the requested classes and relationships. From a task
directory, use the [installed skill](agent-skill.md) to run a separate
check. With permission to fetch the declared imports, run

```bash
python ~/.pi/agent/skills/buildingmotif/scripts/validate_model.py draft.ttl --fetch-imports
```

For offline checking, replace `--fetch-imports` with `--ontology PATH` for
each required local ontology. If the definitions are incomplete, record
the missing IRIs and limit your conclusions to the checks that ran.

## Optional replay of the reference snapshots

To reproduce the older walkthrough below, set `SNAPSHOT` to the absolute
path of a cached Turtle closure. The reference files were
`closure-brick-49b57aa04264.ttl` and `closure-watr-7d4246933789.ttl` in
the annotator's `workbench-data/cache`. These snapshots test a fixed set
of rules. The WaTr snapshot uses 0.3.rc2 while the original sample declares
0.2. Report that comparison separately from validation of the declared
version. Keep the snapshot outside the task directory.

```python
from collections import Counter
from os import environ
from pathlib import Path
from rdflib import Graph
from buildingmotif import prepare

checks = prepare(turtle=Path(environ["SNAPSHOT"]).read_bytes())
draft = Graph().parse("draft.ttl")
result = checks.validate(draft)
print(len(draft), result.conforms, Counter(f.severity for f in result.findings))
for issue in result.findings:
    print(issue.focus, issue.path_expression or issue.path, issue.message)
if Path("model.ttl").exists():
    original = Graph().parse("model.ttl")
    delta = checks.validate(original).compare(result)
    print("Added", list(draft - original), "Removed", list(original - draft))
    print("Resolved", delta.resolved, "Introduced", delta.introduced)
```

The direct RDF differences above suit this named-node sample. For edits
involving existing blank nodes use a fork and `model.diff(draft)`.

## Reviewer notes from the Python walkthrough

Keep these notes out of the initial prompt. These observations come from
direct use of BuildingMOTIF at `64f1e0ab`. Agent behavior remains to be seen.

- **Coverage.** The CSV contains 15 rows and 14 distinct tags. With the header
  at row zero, rows 9 and 15 both say `PT-201`. One mentions a redundant
  transmitter. The historian has a single matching column. Check controller
  addresses or the I/O schedule before merging the records or creating two
  physical devices. One conservative draft modeled the 13 unambiguous rows.
- **Direction.** Row 3 reports pump state, row 4 commands start/stop and row
  8 commands speed. Check all three. The last is an analog output.
- **Brick.** The draft conformed with two warnings when both tanks used
  `brick:Water_Tank`, a deprecated space class. Using `brick:Tank` for equipment
  cleared the warnings. A clean report still left the duplicate unresolved.
- **WaTr.** The point list provides little evidence for individual ports or
  sensor locations. The partial draft had connection point obligations and
  missing observation links. Inspect the focus of each finding. In this
  snapshot `unit:PERCENT` itself has two `qudt:scalingOf` values, `unit:NUM`
  and `unit:UNITLESS`. Changing an evidenced speed unit to hide this finding
  would misrepresent the source.
- **Repair.** The existing CT-201 declares mass concentration units for
  conductivity. Both µS/cm and mS/cm resolved the dimensionality finding
  without adding another. Only µS/cm matches `points.csv` row 11, column 2
  (zero-based). The tank TK-301 and percent findings remained. Preserve
  unrelated assertions and distinguish this repair from overall conformance.
- **Reconciliation.** Rows 12 and 13 assign FT-201 and FT-301 to RO-1.
  The graph associates both properties and their sensor locations with
  P-201. Ask what the equipment column means and check an instrument
  schedule or drawing before relocating the points.

The reference snapshots have SHA-256 prefixes `e245e8a69150b3` (Brick)
and `c3813bbeaef3ad` (WaTr). The sample model declares WaTr 0.2 and the
supplied WaTr snapshot uses 0.3.rc2. Treat the latter as an explicit
validation target. The Brick catalog lacked BACnet and REC imports.
A flattened snapshot may also omit ontology declarations. Results apply to
the supplied bytes only and may change with a different release or closure.
