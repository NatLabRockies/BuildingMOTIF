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
# Model Creation

Model the air handling unit (AHU) in a small office, inspired by the
[commercial prototype buildings](https://www.energycodes.gov/prototype-building-models#Commercial).
Start with the equipment schedule, then use Brick templates for the parts
and points. Run these three tutorials in the same empty directory with
BuildingMOTIF installed. The examples work offline.

## Creating a Model

Use one namespace for all identifiers in the building. The AHU and the
other entities are RDF resources. Their types and relationships are
assertions in the model's RDFLib graph.

```{code-cell}
from rdflib import Namespace, RDF
from buildingmotif import Library, Model
from buildingmotif.namespaces import BRICK

BLDG = Namespace("urn:bldg/")
model = Model(BLDG, description="A small office")
ahu = BLDG["Core_ZN-PSC_AC"]
model.add((ahu, RDF.type, BRICK.AHU))
assert (ahu, RDF.type, BRICK.AHU) in model.graph
```

This model is detached. You can edit it in memory without opening a
database. `model.add` accepts RDF triples, graphs or a mix of both.

## Loading Libraries

Use the Brick ontology packaged with BuildingMOTIF to get a supply fan
template. Turning off SHACL inference here skips rule execution while
loading the library. The loader still creates templates from shapes.

```{code-cell}
brick = Library.from_ontology("brick/Brick.ttl", run_shacl_inference=False)
fan_template = brick[str(BRICK.Supply_Fan)]
print(sorted(fan_template.required))
```

## Adding equipment and points

Calling a template with a name produces a graph. Add the graph and the
relationship between the AHU and the fan together.

```{code-cell}
fan = BLDG["Core_ZN-PSC_AC-Fan"]
model.add(fan_template(name=fan), (ahu, BRICK.hasPart, fan))
assert (fan, RDF.type, BRICK.Supply_Fan) in model.graph
```

Repeat this pattern for the other components. An outside air damper has
a position command, while the zone temperature sensor belongs to the AHU.
Use `brick:hasPart` for the equipment and `brick:hasPoint` for its points.

```{code-cell}
def connect(parent, relationship, tag, kind):
    child = BLDG[tag]
    template = brick[str(kind)]
    model.add(template(name=child), (parent, relationship, child))
    return child

connect(ahu, BRICK.hasPart, "Core_ZN-PSC_AC-Clg_Coil", BRICK.Cooling_Coil)
connect(ahu, BRICK.hasPart, "Core_ZN-PSC_AC-Damper", BRICK.Damper)
outside = connect(ahu, BRICK.hasPart, "Core_ZN-PSC_AC-OutsideDamper",
                  BRICK.Outside_Damper)
connect(outside, BRICK.hasPoint, "Core_ZN-PSC_AC-OutsideDamperPosition",
        BRICK.Damper_Position_Command)
connect(ahu, BRICK.hasPoint, "zone-temp", BRICK.Zone_Air_Temperature_Sensor)
assert len(set(model.graph.objects(ahu, BRICK.hasPart))) == 4
```

## Persisting your work

Inspect the assertions and save them as [Turtle](https://www.w3.org/TR/turtle/)
for [model validation](model_validation.md). This cell writes `office.ttl`
in your working directory, replacing any previous tutorial output.

```{code-cell}
model.graph.bind("bldg", BLDG)
model.graph.bind("brick", BRICK)
print(model.graph.serialize(format="turtle"))
model.graph.serialize(destination="office.ttl", format="turtle")
```

Using a template does not add its library to the model's
[manifest](../explanations/manifests.md). The Turtle file contains the
assertions, including the model's ontology declaration. To keep libraries
and manifest membership with your model, see
[saving to a catalog](../guides/v2-migration.md).
