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

# Shapes and Templates

A SHACL shape checks an RDF graph. A template generates one. Template
inference translates a subset of shape constraints into a starting graph.
Validate the result against your requirements after binding parameters.

## Converting Shapes to Templates

### When Loading a Library

`Library.from_ontology` and `Library.from_directory` can infer templates
from named shapes declared as both `sh:NodeShape` and `owl:Class`. Other
shapes can still participate in validation. Set `infer_templates=False`
to skip generation.

`get_template_parts_from_shape` uses these SHACL properties to construct
a template body and dependencies.

- `sh:property`
- `sh:qualifiedValueShape`
- `sh:node`
- `sh:class`
- `sh:targetClass`
- `sh:datatype`
- `sh:minCount` / `sh:qualifiedMinCount`
- `sh:maxCount` / `sh:qualifiedMaxCount`

BuildingMOTIF currently uses the name of the SHACL shape as the name of the generated Template.
All other parameters (i.e., nodes corresponding to `sh:property`) are given invented names *unless*
 there is a `sh:name` attribute on the property shape.

### From Shape Collections

For an existing shape collection, call `infer_templates` with the destination
library. Here the source and destination belong to the same detached library.

```{code-cell} python3
from rdflib import Graph
from buildingmotif import Library

my_shapes_source = """
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix brick: <https://brickschema.org/schema/Brick#> .
@prefix ex: <http://example.org/> .

ex:SimpleShape a sh:NodeShape, owl:Class ;
    sh:property [
        sh:path ex:hasPoint ;
        sh:qualifiedValueShape [ sh:class brick:Sensor ] ;
        sh:qualifiedMinCount 1 ;
    ] .
"""

shapes = Graph().parse(data=my_shapes_source, format="turtle")
lib = Library.in_memory("my-library", shapes)
lib.get_shape_collection().infer_templates(lib)
print([template.name for template in lib.get_templates()])
```

### Example

A terminal unit has a heating coil, a supply air flow sensor and a supply
air temperature sensor. The heating coil shape defines another point.
Here we load the two shapes together without a database or a network request.

```{code-cell} python3
source = """
@prefix brick: <https://brickschema.org/schema/Brick#> .
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix : <urn:example/> .

: a owl:Ontology .

:vav a sh:NodeShape, owl:Class ;
    sh:targetClass brick:Terminal_Unit ;
    sh:property [
        sh:path brick:hasPart ;
        sh:qualifiedValueShape [ sh:node :heating-coil ] ;
        sh:name "hc" ;
        sh:qualifiedMinCount 1 ;
    ] ;
    sh:property [
        sh:path brick:hasPoint ;
        sh:qualifiedValueShape [ sh:class brick:Supply_Air_Flow_Sensor ] ;
        sh:qualifiedMinCount 1 ;
    ] ;
    sh:property [
        sh:path brick:hasPoint ;
        sh:qualifiedValueShape [ sh:class brick:Supply_Air_Temperature_Sensor ] ;
        sh:name "sat" ;
        sh:qualifiedMinCount 1 ;
    ] ;
.

:heating-coil a sh:NodeShape, owl:Class ;
    sh:targetClass brick:Heating_Coil ;
    sh:property [
        sh:path brick:hasPoint ;
        sh:qualifiedValueShape [ sh:class brick:Position_Command ] ;
        sh:name "damper_pos" ; # will be used as the parameter name
        sh:qualifiedMinCount 1 ;
    ] ;
.
"""
graph = Graph().parse(data=source, format="turtle")
lib = Library.from_ontology(graph, run_shacl_inference=False)
```

To read a local Turtle file, pass its path in place of `graph`. Look up
the declared body by the full shape IRI.

```{code-cell} python3
template = lib.get_template_by_name("urn:example/vav")
print(template.body.serialize(format="turtle"))
```

Use `lib[name]` to resolve the template and expand the heating coil
dependency. Inspect `required` before choosing bindings. The `sh:name`
annotations supply the base name, for example `sat` in `sat0`. BuildingMOTIF generates a name for
the supply air flow sensor because its property shape has none.

```{code-cell} python3
resolved = lib["urn:example/vav"]
print(sorted(resolved.required))
print(resolved.body.serialize(format="turtle"))
```
