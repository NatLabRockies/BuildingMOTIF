# BuildingMOTIF

[![codecov](https://codecov.io/gh/NatLabRockies/BuildingMOTIF/branch/main/graph/badge.svg?token=HAFSYH45NX)](https://codecov.io/gh/NatLabRockies/BuildingMOTIF)
[![Documentation Status](https://readthedocs.org/projects/buildingmotif/badge/?version=latest)](https://buildingmotif.readthedocs.io/en/latest/?badge=latest)
![PyPI](https://img.shields.io/pypi/v/buildingmotif)
![PyPI - Downloads](https://img.shields.io/pypi/dm/buildingmotif)

BuildingMOTIF is a Python toolkit for building and checking RDF models of
buildings and water treatment systems. Use libraries to share vocabulary,
SHACL requirements and templates. A model holds the assertions about a
particular site. You can try changes in memory and save a selected result.

## Start with v2

This guide describes the `v2-develop` branch. If you are upgrading an
application, read [the migration guide](guides/v2-migration.md) first.
Database operations take an explicit store.

From a [v2 checkout](reference/developer_documentation.md), run
`uv sync --locked` and activate the environment. To use this revision in
another uv project, pin the Git commit you tested. For example, this
revision includes the skill installer.

```bash
uv add "buildingmotif @ git+https://github.com/NatLabRockies/BuildingMOTIF.git@64f1e0ab072d8ce677dec6cc44bb710c55faf09a"
```

## Try an edit without changing the model

This offline example uses one local requirement. Every pump needs a label.

```python
from rdflib import Graph, Literal, Namespace, RDF, RDFS
from buildingmotif import Library, Model, Patch

site = Namespace("urn:plant:")
shapes = Graph().parse(data="""
    @prefix sh: <http://www.w3.org/ns/shacl#> .
    @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
    <urn:LabelRule> a sh:PropertyShape ; sh:targetClass <urn:plant:Pump> ;
        sh:path rdfs:label ; sh:minCount 1 .
""", format="turtle")
model = Model(str(site), libraries=[Library.in_memory("requirements", shapes)])
model.add((site.P1, RDF.type, site.Pump))

base = model.analyze()
issue, = base.findings
edit = Patch.add(site.P1, RDFS.label, Literal("Feed pump"))
trial = base.evaluate(edit)
assert trial.conforms and trial.resolved == (issue,)
assert (site.P1, RDFS.label, None) not in model.graph
```

The trial shows that the proposed label satisfies the requirement. Use a
schedule or other source to establish the actual name. For a supported
edit, `candidate = model.apply(edit)` returns a separate model.

For an end-to-end example, [build a small office model](tutorials/model_creation.md),
[validate it](tutorials/model_validation.md) and [correct it using a point list](tutorials/model_correction.md).

## Choose a task

| Goal | Start here |
|---|---|
| Build a model, compare alternatives and save a result | [Templates, patches and stores](tutorials/composition.md) |
| Find a term or follow a relationship between two classes | [Vocabulary and paths](tutorials/vocabulary.md) |
| Turn a point list into triples | [CSV import](guides/csv-import.md) |
| Explain a failed check or try a repair | [Validation and repair](tutorials/pyshifty_validation_repair.md) |
| Cite a source cell or search a document | [Evidence](tutorials/evidence.md) and [retrieval](guides/knowledge-retrieval.md) |
| Work with a coding agent | [Install the skill](guides/agent-skill.md) and [try the point list exercises](guides/point-list-exercises.md) |
| Use the command line or look up API details | [CLI](reference/cli_tool.md) and [Python reference](reference/apidoc/index.rst) |
