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
# Model Validation

Does the office AHU have all its parts? Does it expose the point a
controls application needs? Each question gets its own
[SHACL](https://www.w3.org/TR/shacl/) shape and named library so you can
check the requirements together or separately.

## Setup

Read `office.ttl` from [model creation](model_creation.md). If starting
here, run from `docs/tutorials` in a checkout to use the included sample
`tutorial1_model.ttl`. `Model.from_file` takes the model URI from the
`owl:Ontology` declaration. For a graph without that declaration, create a
`Model(uri)` and add the graph with `model.add(graph)`.

```{code-cell}
from pathlib import Path
from rdflib import Graph, Namespace, RDF
from buildingmotif import Library, Model
from buildingmotif.namespaces import BRICK

source = Path("office.ttl")
if not source.exists():
    source = Path("tutorial1_model.ttl")
model = Model.from_file(str(source), in_memory=True)
BLDG = Namespace("urn:bldg/")
ahu = BLDG["Core_ZN-PSC_AC"]
assert (ahu, RDF.type, BRICK.AHU) in model.graph
```

## Check the equipment schedule

For this building the design specifies a heating coil on each AHU.
A simple count of `brick:hasPart` values would accept a fan or a cooling
coil. `sh:qualifiedMinCount` counts only parts with the required class.

```{code-cell}
equipment = Library.in_memory("urn:office:equipment", Graph().parse(data="""
    @prefix sh: <http://www.w3.org/ns/shacl#> .
    @prefix brick: <https://brickschema.org/schema/Brick#> .
    <urn:office:equipment#AHU> a sh:NodeShape ;
        sh:targetClass brick:AHU ;
        sh:property [
            sh:path brick:hasPart ;
            sh:qualifiedValueShape [ sh:class brick:Heating_Coil ] ;
            sh:qualifiedMinCount 1
        ] .
""", format="turtle"))
model.manifest.add(equipment)
result = model.validate()
assert not result.conforms
for finding in result.findings:
    print(finding.focus, finding.path, finding.message)
```

The AHU already has four parts. None is identified as a heating coil.
Review the schedule before editing. In our example it confirms the
coil and its tag.

```{code-cell}
coil = BLDG["Core_ZN-PSC_AC-Htg_Coil"]
model.add((coil, RDF.type, BRICK.Heating_Coil), (ahu, BRICK.hasPart, coil))
assert model.validate().conforms
```

## Check an application requirement

The controls application needs a supply air temperature sensor. The
existing zone sensor measures a different quantity. Add a second library
and check both requirements using the model's manifest.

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
print(model.manifest.library_names)
combined = model.validate()
assert not combined.conforms
assert model.validate([equipment.get_shape_collection()]).conforms
for finding in combined.findings:
    print(finding.focus, finding.path, finding.message)
```

An explicit, nonempty list of shape collections selects the rules for one
call. It leaves the manifest intact. This example checks two local
requirements using Brick terms. Full ontology or Guideline 36 validation
requires the corresponding libraries and their imports. See
[manifests](../explanations/manifests.md) for how to supply them.

## Save the assertions

Write the revised model to `office-with-coil.ttl`. The next tutorial
[reviews the missing point](model_correction.md). It reloads the controls
rule explicitly because the assertions file omits the manifest.

```{code-cell}
model.graph.serialize(destination="office-with-coil.ttl", format="turtle")
```
