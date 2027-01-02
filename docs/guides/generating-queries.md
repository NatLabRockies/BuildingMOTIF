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

# Generating SPARQL Queries

BuildingMOTIF contains support for generating SPARQL queries from SHACL shapes.
Recall that SHACL shapes ensure that a given model contains sufficient metadata to support a given application or suite of applications.
Generating a SPARQL query for a shape allows these applications to *retrieve* the metadata used to validate the graph, which is likely the same metadata the applications need for their own configuration and operation.

![](Query-Generation-Flow.png)

The figure above illustrates how the SHACL shape can be used to both validate a model as well as retrieve information from it.
The variables of the SPARQL query (i.e. the "columns" of the result) are derived from the PropertyShapes included in the SHACL shape.

## Supported SHACL Features

The following SHACL patterns can be translated into SPARQL equivalents

```{list-table}
:header-rows: 1
* - SHACL Pattern
  - SPARQL "Equivalent"
* - `<shape> sh:targetClass <class>`
  - `?target rdf:type/rdfs:subClassOf* <class>`
* - `<shape> sh:property [ sh:path <path>; sh:class <class>; sh:name <name> ]`
  - `?target <path> ?name . ?name rdf:type/rdfs:subClassOf* <class>`
* - `<shape> sh:property [ sh:path <path>; sh:hasValue <value>]`
  - `?target <path> <value>`
```

```{caution}
Not all SHACL features are currently supported!
If you need other patterns supported, please [file an issue](https://github.com/NatLabRockies/BuildingMOTIF/issues)
```

## Generating a Query

### Setup

Before we can generate a query, we need a `ShapeCollection` with at least 1 shape in it.
We can create a simple `ShapeCollection` as follows:

```{code-cell}
from rdflib import URIRef
from buildingmotif import Library, Model
from buildingmotif.namespaces import BRICK

library = Library.in_memory("queries")
sc = library.get_shape_collection()
sc.graph.parse(data="""
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix brick: <https://brickschema.org/schema/Brick#> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix bmotif: <https://nrel.gov/BuildingMOTIF#> .
@prefix : <urn:simpleapp/> .

: a owl:Ontology .

:app1 a sh:NodeShape ;
    sh:targetClass brick:Fan_Coil_Unit ;
    sh:property [
        sh:path brick:hasPoint ;
        sh:qualifiedMinCount 1 ;
        sh:qualifiedValueShape [ sh:class brick:Occupied_Cooling_Temperature_Setpoint ] ;
        sh:name "coolsp" ;
    ] ;
    sh:property [
        sh:path brick:hasPoint ;
        sh:qualifiedMinCount 1 ;
        sh:qualifiedValueShape [ sh:class brick:Occupied_Heating_Temperature_Setpoint ] ;
        sh:name "heatsp" ;
    ] .
""", format="turtle")
```

### Finding Shapes

We can ask the `ShapeCollection` for what shapes it contains which target certain classes.

```{code-cell}
for shape_name in sc.get_shapes_about_class(BRICK.Fan_Coil_Unit):
    print(shape_name)
```

We can also query the `ShapeCollection`'s graph directly:

```{code-cell}
shape_query = """
PREFIX sh: <http://www.w3.org/ns/shacl#>
SELECT ?shape WHERE { ?shape a sh:NodeShape }
"""
for (name,) in sc.graph.query(shape_query):
    print(f"{name} is a NodeShape")
```

### Generating Queries from Shapes

To generate a query, we call the `shape_to_query` function with the URI of a shape as the argument.

```{code-cell}
# refer to the shape by its URI
app1_shape = URIRef("urn:simpleapp/app1")

print(sc.shape_to_query(app1_shape))
```

Run the query against the example Turtle file in `docs/guides`. Run the
cells from that directory so the relative path resolves.

```{code-cell}
import pandas as pd

app_query = sc.shape_to_query(app1_shape)
model = Model("urn:building1", libraries=[library])
model.graph.parse("query_generation_example.ttl")

res = model.graph.query(app_query)
df = pd.DataFrame(res.bindings)
print(df.iloc[0])
```

### Follow a sequence of properties

Extend the shape to follow the fan coil to a zone, the zone to a space,
and the space to its air temperature sensor. The SHACL list becomes the
SPARQL path `brick:feeds / brick:hasPart / brick:hasPoint`. Generate the
query again to include the new property.

```{code-cell}
sc.graph.parse(data="""
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix brick: <https://brickschema.org/schema/Brick#> .
<urn:simpleapp/app1>
    sh:property [
        sh:path ( brick:feeds brick:hasPart brick:hasPoint ) ;
        sh:qualifiedMinCount 1 ;
        sh:qualifiedValueShape [ sh:class brick:Air_Temperature_Sensor ] ;
        sh:name "roomTemp" ;
    ] .
""", format="turtle")
query = sc.shape_to_query(app1_shape)
row, = model.graph.query(query)
assert row.roomTemp == URIRef("urn:building1/:BuildingName_01:FCU048_RoomTmp")
print(row.roomTemp)
```

### Extract values directly with SHACL

`shape_to_query` translates [a subset of SHACL](../explanations/shacl_to_sparql.md).
For results that account for the full shape, compile the model and inspect
the bindings from the SHACL engine.

```{code-cell}
compiled = model.compile()
df = compiled.shape_to_df(app1_shape)
print(df)
```

`shape_to_df` returns one row per conforming focus node, with a `target` column and
one column per `sh:name`. In this example, the row for `FCU048` includes
`coolsp`, `heatsp` and `roomTemp`.

The underlying *shape map* carries more than a table can. Each entry pairs one shape with
one focus node and reports, per slot, the values bound, whether the slot was satisfied, how
many values were expected against how many were found, and which near-miss values were
rejected:

```{code-cell}
shape_map = compiled.shape_map(app1_shape)
print("all conform:", shape_map.conforms)

for mapping in shape_map:
    print(mapping.focus, "conforms:", mapping.conforms)
    for binding in mapping.values():
        print("   ", binding.name, "=", [v.to_rdflib() for v in binding.values],
              "" if binding.ok else f"(short {binding.missing})")
```

This is what makes a shape usable as an *extraction schema* and as a contract at the same
time: the focus nodes that are missing a required value still appear, described, instead of
dropping out of the result. Pass `include_nonconforming=True` to `shape_to_df` to keep
those rows in the table as well, with their unfilled slots left null.
