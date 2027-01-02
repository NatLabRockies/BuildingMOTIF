---
jupytext:
  cell_metadata_filter: -all
  formats: md:myst
  text_representation:
    extension: .md
    format_name: myst
kernelspec:
  display_name: Python 3
  language: python
  name: python3
---
# Model Correction

The controls application needs a supply air temperature measurement. Use
validation to locate the missing relationship and a point list to decide
what to assert.

## Setup

Read `office-with-coil.ttl` from [model validation](model_validation.md).
To start here from a checkout, run from `docs/tutorials` to use the
included `tutorial2_model.ttl`. Reattach the controls requirement so we
can investigate it on its own.

```{code-cell}
from pathlib import Path
from rdflib import Graph, Namespace, RDF
from buildingmotif import Library, Model
from buildingmotif.namespaces import BRICK

source = Path("office-with-coil.ttl")
if not source.exists():
    source = Path("tutorial2_model.ttl")
model = Model.from_file(str(source), in_memory=True)
BLDG = Namespace("urn:bldg/")
ahu = BLDG["Core_ZN-PSC_AC"]
assert (ahu, RDF.type, BRICK.AHU) in model.graph
```

```{code-cell}
controls = Library.in_memory("urn:office:controls", Graph().parse(data="""
    @prefix sh: <http://www.w3.org/ns/shacl#> .
    @prefix brick: <https://brickschema.org/schema/Brick#> .
    <urn:office:controls#AHU> a sh:NodeShape ;
        sh:targetClass brick:AHU ;
        sh:property [
            sh:path brick:hasPoint ;
            sh:qualifiedValueShape [ sh:class brick:Supply_Air_Temperature_Sensor ] ;
            sh:qualifiedMinCount 1
        ] .
""", format="turtle"))
model.manifest.add(controls)
base = model.analyze()
assert not base.report.conforms
issue = next(f for f in base.report.findings if f.focus == ahu)
print(issue.path, issue.message)
```

## Review possible edits

`analyze()` takes a snapshot. Each call to `base.evaluate(patch)` tries
an independent edit to that snapshot. A finding may have no unique
repair witness, or the engine may offer no usable proposals.

```{code-cell}
if base.explain(issue) is not None:
    for proposal in base.repairs(issue, limit=3):
        if proposal.is_blocked:
            continue
        preview = base.evaluate(proposal.patch)
        print(proposal.origin, preview.is_progress, preview.is_sound)
        print(list(proposal.additions), list(proposal.deletions))
```

A sound proposal introduces no new violations. Check the identifiers
against the source before accepting a proposal. For example, reusing the
zone temperature sensor would conflate two measurements. For a repeated
pattern, `proposal.as_template()` can turn additions into a template.
A deletion-only proposal returns `None`.

## Confirm the point and its relationship

This sample point list identifies the sensor and its owner. Preserve the
source cells for both claims. The site convention maps each tag to an IRI
in the building namespace.

```{code-cell}
from buildingmotif import Patch
from buildingmotif.ingresses import CSVIngress

schedule = CSVIngress(
    data="Equipment,Tag,Description\nCore_ZN-PSC_AC,Core_ZN-PSC_AC-SAT,Supply air temperature\n",
    source_id="office-points",
)
row, = schedule.records
assert BLDG[row.fields["Equipment"]] == ahu
sensor = BLDG[row.fields["Tag"]]
kind = (sensor, RDF.type, BRICK.Supply_Air_Temperature_Sensor)
link = (ahu, BRICK.hasPoint, sensor)
edit = Patch.add(kind).add(link)
edit = edit.cite(kind, row.refs["Tag"], row.refs["Description"])
edit = edit.cite(link, row.refs["Equipment"], row.refs["Tag"])
```

## Preview and apply

```{code-cell}
trial = base.evaluate(edit)
assert trial.is_progress and trial.is_sound and trial.conforms
corrected = model.apply(edit)
assert corrected.validate().conforms
assert link in corrected.graph and link not in model.graph
```

`model.apply` returns an independent model. Continue with `corrected`
or evaluate another patch against `trial.after`. Save the
[citations](evidence.md) with your application's edit history if you need
to show reviewers why the two assertions were added. When publishing,
check the complete set of requirements again.
