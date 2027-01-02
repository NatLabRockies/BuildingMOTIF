---
name: buildingmotif
description: Use BuildingMOTIF v2 to build, query, validate or repair RDF models of buildings and water treatment plants. Use for Brick, ASHRAE 223P, WaTr, SHACL requirements, model and template composition, relationship paths, or mapping BMS, BACnet and SCADA records and documents to supported graph assertions.
---

# BuildingMOTIF

Use the operations that answer the question. A vocabulary lookup can stand alone.
A model can be explored, edited and checked entirely in memory.

## What a result means

- **Identity.** Keep complete IRIs and the source identifiers they refer to. The same local name can denote a class, a tag or a term in another namespace. Preserve units and scale.
- **Evidence.** Keep source assertions, inferred facts and hypotheses distinguishable. A path, template, search hit or passing repair can suggest a possibility. Claim a real building fact only when a source supports it. Leave unresolved alternatives visible. Ask when the distinction blocks the requested result.
- **Scope.** State which requirements and imports a conformance claim covers. Missing targets or partial definitions can give a misleading pass.
- **Changes.** Preserve the baseline when comparing alternatives. Check the combined effect of selected edits, including new findings. Keep exploratory changes separate from writes to files or a live catalog.

## Generating and validating a model

Use the requested vocabulary for the assertions. For a WaTr point list,
read [WaTr](references/watr_vocabulary.md) and [223](references/223p_vocabulary.md)
before mapping tags. Check the project's existing model for its release.

Write one Turtle model with an `owl:Ontology` header and `owl:imports`
for the selected ontology roots. Preserve existing imports when editing.
Use the ontology IRI declared by the release. For example, this WaTr
0.3.rc2 draft assumes a clarifier identified as C1.

```python
from rdflib import OWL, RDF, Namespace, URIRef
from buildingmotif import Model

model = Model("urn:plant")
site = Namespace("urn:plant:")
watr = Namespace("https://watermetadata.org/ontology/watr#")
release = URIRef("https://watermetadata.org/ontology/0.3.rc2/watr")
model.add((URIRef(model.name), OWL.imports, release))
model.add((site.C1, RDF.type, watr.Clarifier))
model.graph.serialize(destination="draft.ttl", format="turtle")
```

The model needs no separate requirements file. To validate from the saved
header, run [validate_model.py](scripts/validate_model.py) with the skill's
Python and the model path. Use `--fetch-imports` for trusted imports when
network access is allowed, or `--ontology PATH` for each local definition.
See [import resolution](references/ontology_imports.md) for examples.
Report missing IRIs if resolution fails. Counting triples or checking
prefixes cannot establish SHACL conformance.

## Objects you can compose

`model.graph` holds assertions and the header. `model.manifest` selects
libraries for `model.analyze()`. File imports and manifest membership
are independent. With libraries loaded, `model.vocabulary` indexes their
definitions and `a = model.analyze()` snapshots the model. Access `a.findings`,
`a.inferred` or `a.closure` as needed. Take a fresh snapshot after edits.

| Question | Operation | More detail |
|---|---|---|
| What can connect these classes? | `v.relationships(source, target)` on `v = model.vocabulary` | [Terms and paths](references/vocabulary.md) |
| What follows from the rules? What fails? | `a.inferred`, `a.explain(issue)`, `prepare` | [Inference and validation](references/validation.md) |
| What would change? | `model.fork()`, `model.diff(draft)`, `a.evaluate(patch)` | [Models and edits](references/building_models.md) |
| Which repairs help? | `a.repairs(issue)`, `trial.introduced`, `trial.after` | [Investigating findings](references/repair.md) |
| Can I reuse a pattern? | `lib["pump"].bind(...)`, `join`, `match` | [Templates](references/templates.md) |
| What does a point record say? | `CSVIngress`, naming conventions, mapping tables | [Parsing and mapping](references/point_labels.md) |
| Which source supports an edit? | `patch.cite(triple, ref)`, `service.search` | [Evidence](references/evidence.md) · [Document retrieval](references/knowledge_service.md) |

## Domain and authoring references

- [Brick](references/brick_vocabulary.md) for class verification and point families.
- [ASHRAE 223P](references/223p_vocabulary.md) for ports, media, properties and sensors.
- [WaTr](references/watr_vocabulary.md) for treatment equipment, processes, objectives and water composition.
- [Write SHACL shapes](references/writing_shapes.md) or [define templates](references/writing_templates.md).
- [Setup and storage](references/setup.md) and [ontology imports](references/ontology_imports.md) for version, persistence or dependency questions.

## Runnable examples

Run any file with Python and BuildingMOTIF v2 installed. Each uses small synthetic
inputs and needs no network, database or agent framework.

- [Choose between two conforming units using a CSV cell](examples/point_units.py)
- [Investigate a fix that introduces a different failure](examples/repair.py)
- [Follow a forward and inverse path from a pump to a sensor](examples/relationships.py)
- [Compose pumps with and without meters](examples/templates.py)
