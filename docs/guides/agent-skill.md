# Using BuildingMOTIF with a coding agent

The v2 skill lives in `.agents/skills/buildingmotif/`. It explains how to
use models, libraries, templates, vocabulary, validation, edits and evidence.
It works with any coding agent that can read files and run Python. The
examples also run directly without an agent.

## Install for Pi

Run the command in the Python environment you want the agent to use. Both
an installed wheel and an editable v2 checkout include the skill.

```bash
buildingmotif skill install --pi
```

For a local checkout, run `.venv/bin/buildingmotif skill install --pi` from
its root. The command adds the installing interpreter's path to the skill
instructions. Using that environment's Python keeps an editable checkout
live. Activate the same environment before starting Pi if you also want
bare `python` commands to use it.

Pi reads the installed copy from `~/.pi/agent/skills/buildingmotif` or
`$PI_CODING_AGENT_DIR/skills/buildingmotif` when set. Start Pi with your
usual provider or run `/reload` in an existing session. In a directory
with a point list, try the following prompt.

```text
/skill:buildingmotif Use CSVIngress to inspect points.csv. Identify duplicate tags and cite source rows. Leave the file unchanged.
```

The installer leaves provider settings alone. Repeating an identical
installation is safe. To change interpreters or refresh the skill files,
move the previous skill directory outside the skills tree and run the
command again. This preserves any local edits.

## Try it in this checkout

From the repository root with the locked v2 environment installed, run
any example independently.

```bash
.venv/bin/python .agents/skills/buildingmotif/examples/point_units.py
.venv/bin/python .agents/skills/buildingmotif/examples/repair.py
.venv/bin/python .agents/skills/buildingmotif/examples/relationships.py
.venv/bin/python .agents/skills/buildingmotif/examples/templates.py
```

For a new checkout, `uv sync --locked` creates the environment. The examples
use synthetic data and local requirements. They need no network or catalog
once the dependencies are installed.

In an agent that discovers repository skills, try this prompt.

> Use $buildingmotif to investigate CT-201 in the point units example.
> Explain what the shape tells you and what the CSV adds. In a scratch
> copy change the unit to mS/cm, then remove it. Which claims can you
> still support? Leave the original files alone.

Or try a question that only needs the vocabulary.

> Use $buildingmotif to find possible paths from Pump to Sensor in the
> relationships example. Explain which direction each edge goes and what
> the data would need to show for P1 to reach F1.

For a project model, name the vocabulary and expected deliverable.

> /skill:buildingmotif Create a WaTr model from points.csv. Write draft.ttl
> with the site's ontology declaration and selected imports. Validate the
> saved file using its imports. Report missing definitions and unmapped rows.

The model carries the ontology IRIs. Validation also needs access to the
definitions. The skill includes `scripts/validate_model.py`, which accepts
`--ontology PATH` for each local ontology or `--fetch-imports` for trusted
sources. No separate requirements file is needed.

The caller chooses the execution environment, permissions
and review policy. A model fork isolates graph edits. Code execution still
uses the permissions of the Python process.

For a larger example, try the [reverse osmosis point list exercises](point-list-exercises.md).

## Use the skill in another project

For a project with a different skill discovery directory, specify its
parent skills directory. The installer creates the `buildingmotif` directory
under it, including the examples, references and ontology helper.

```bash
buildingmotif skill install --dir .agents/skills
```

The installed copy contains a machine-specific interpreter path. For a
portable copy, use the original `.agents/skills/buildingmotif/` directory
from the checkout and configure Python separately on each machine.
