# Developing BuildingMOTIF v2

## Install a checkout

Use Python 3.11 or 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/).
From a new directory, run the following commands.

```bash
git clone --branch v2-develop https://github.com/NatLabRockies/BuildingMOTIF.git
cd BuildingMOTIF
uv sync --locked --python 3.11
uv run --locked python -c "import buildingmotif; print(buildingmotif.__file__)"
```

The printed path should point inside this checkout. The editable installation
picks up Python source changes. Run `uv sync --locked` again when package
metadata or the lockfile changes. For a shell session, use
`source .venv/bin/activate` on Bash or `.venv\Scripts\Activate.ps1` on PowerShell.

The default environment includes the development group. Select optional
features as needed, for example `uv sync --locked --extra knowledge` for
[document retrieval](../guides/knowledge-retrieval.md). Use Python 3.11
for the optional BACnet drivers that import `asyncore`.

## Use a local build in an application

For a quick test without changing the application's dependency files, use a
separate environment with the local package installed.

```bash
client=$(mktemp -d)
uv venv --python 3.11 "$client/.venv"
uv pip install --python "$client/.venv/bin/python" --editable "$PWD"
(cd "$client" && .venv/bin/python -c "import buildingmotif; print(buildingmotif.__file__)")
```

Running outside the checkout verifies that Python can import the installed
package. For a shared project, pin a published commit as shown in
[Start with v2](../README.md) and commit the project's lockfile.
Review the [migration guide](../guides/v2-migration.md) when switching
between versions.

## Test changes

From the repository root, start with a few offline examples and unit tests.

```bash
uv run --locked pytest -q tests/unit/test_agent_skill.py tests/unit/dataclasses/test_composition.py
uv run --locked flake8 buildingmotif
uv run --locked mypy --ignore-missing-imports
```

Use `uv run --locked pre-commit install` to install the Git hooks locally.
`uv run --locked pre-commit run --all-files` can update formatting. Inspect
the diff before committing. The [CI workflow](https://github.com/NatLabRockies/BuildingMOTIF/blob/v2-develop/.github/workflows/ci.yml)
lists the full unit, integration, library and BACnet jobs. Some require
optional dependencies, external services or a network connection.

## Run a local API or change the database schema

In-memory modeling needs no database configuration. To try the API with
a new SQLite catalog, run `uv run --locked buildingmotif serve --db sqlite:///plant.db`.
See the [CLI reference](cli_tool.md) for graph storage and bind options.

For an existing deployment, back up the SQL catalog and its graph store
together before changing the schema. Set `DB_URI` for the intended catalog
and run `uv run --locked alembic upgrade head` from the checkout. When
changing table definitions, generate a candidate migration with
`uv run --locked alembic revision --autogenerate -m "Describe the schema change"`.
Review the generated migration and test it on a copy of the catalog.

PostgreSQL development uses `psycopg2-binary` from the development group.
To build a deployment with `psycopg2`, select the `postgres` extra and omit
the development group. Supply a persistent graph store directory for each
catalog.

## Build documentation

The book uses Jupyter Book 0.15 and Sphinx. For a local HTML review with
notebook execution disabled, run these commands from the checkout.

```bash
uv run --locked jupyter-book config sphinx docs/
uv run --locked sphinx-build -b html -D nb_execution_mode=off docs docs/_build/html
```

Open `docs/_build/html/index.html`. The first command regenerates
`docs/conf.py` from `docs/_config.yml`. Omitting `-D nb_execution_mode=off`
enables the configured notebook execution. Prepare the required services
and ontology inputs before running those examples.

## Build packages and run the web app

`uv build` writes the source distribution and wheel into `dist/`.
Both include the [agent skill](../guides/agent-skill.md).

See the [web app README](https://github.com/NatLabRockies/BuildingMOTIF/blob/v2-develop/buildingmotif-app/README.md)
for frontend development. The checkout's Compose configuration expects
database settings in `.env` and an external volume named `buildingmotif-db`.
Create the volume with `docker volume create buildingmotif-db` for a new
installation. Run `docker compose up --build` to start the API on port 5000
and the app on port 4200.
