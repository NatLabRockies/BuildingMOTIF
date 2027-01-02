# Import a point list from CSV

Use a template when each row describes the same kind of relationship. Here
each thermostat has a temperature sensor. The CSV supplies their identifiers.
The template supplies the classes and the relationship.

## Define the template

This example runs in memory with no downloads. It uses Brick terms without
loading the ontology.

```python
from rdflib import Graph, Namespace, RDF
from buildingmotif import Library, Model
from buildingmotif.ingresses import CSVIngress, TemplateIngress
from buildingmotif.namespaces import BRICK, PARAM

site = Namespace("urn:plant:")
lib = Library.in_memory("equipment")
body = Graph()
body.add((PARAM.name, RDF.type, BRICK.Thermostat))
body.add((PARAM.name, BRICK.hasPoint, PARAM.temp))
body.add((PARAM.temp, RDF.type, BRICK.Temperature_Sensor))
lib.create_template("thermostat", body)
template = lib["thermostat"]
print(template.generate_csv().getvalue())
```

To write a blank header to a new file, use `template.generate_csv("points.csv")`.
This overwrites any existing file. Match columns by name because the order
can vary. For a template with dependencies, call `template.inline_dependencies()`
first to expose the nested parameters.

## Generate the model

```python
table = CSVIngress(data="name,temp\nTS1,T1\nTS2,T2\n", source_id="points")
ingress = TemplateIngress(template, mapper=None, upstream=table)
model = Model(str(site), libraries=[lib])
model.add(ingress.graph(site))
assert (site.TS1, BRICK.hasPoint, site.T1) in model.graph
assert (site.TS2, BRICK.hasPoint, site.T2) in model.graph
print(model.graph.serialize())
```

For a completed file, replace the first line with `table = CSVIngress("points.csv")`.
With `mapper=None` the column headers must match the template parameters.
If the headers differ, supply a function that maps each header to its
parameter name. Reusing an identifier in the same namespace refers to the
same resource, so check for collisions before combining point lists.

The assertions check the generated triples. To check site requirements,
add the relevant shape libraries and [analyze the model](../tutorials/pyshifty_validation_repair.md).
For ambiguous rows, [keep the source cell with a proposed edit](../tutorials/evidence.md)
so you can review the evidence before accepting the change.
