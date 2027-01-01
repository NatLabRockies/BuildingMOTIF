# Using BuildingMOTIF with a coding agent

The v2 skill lives in `.agents/skills/buildingmotif/`. It explains how to
use models, libraries, templates, vocabulary, validation, edits and evidence.
It works with any coding agent that can read files and run Python. The
examples also run directly without an agent.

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

For a project model, provide the relevant files, allowed evidence sources
and desired output. For example, ask for a report of issues in `plant.ttl`
against `requirements.ttl`, or request a candidate graph and a comparison
with the original. The caller chooses the execution environment, permissions
and review policy. A model fork isolates graph edits. Code execution still
uses the permissions of the Python process.

## Use the skill in another project

Install the Python package from the matching v2 revision in the project's
environment. The skill is a separate directory in the source tree. Copy the
entire directory so the relative links, examples and helper script travel
with it. For example, from a project that uses `.agents/skills/` and has
no existing BuildingMOTIF skill, run the following with the local checkout path.

```bash
src=/path/to/BuildingMOTIF-v2
mkdir -p .agents/skills
test ! -e .agents/skills/buildingmotif && cp -R "$src/.agents/skills/buildingmotif" .agents/skills/
```

If the agent uses a different discovery location, place the directory there
or point the agent directly at `SKILL.md`. No integration with a particular
agent loop, retrieval service or model provider is required.
