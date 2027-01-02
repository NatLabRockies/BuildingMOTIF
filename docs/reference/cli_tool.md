# Command line interface

[Install BuildingMOTIF](developer_documentation.md) and activate its Python
environment. From a uv checkout you can also run `uv run --locked buildingmotif`.
Use `buildingmotif --help` to list commands and `buildingmotif load --help`
to inspect the options for a specific command.

## Agent skill installation

```bash
buildingmotif skill install --pi
```

For another client, use `buildingmotif skill install --dir .agents/skills`.
Supply the parent skills directory. The installer copies the bundle into
a `buildingmotif` subdirectory and includes the current interpreter's path
in the instructions. See [the skill guide](../guides/agent-skill.md) for
updates and example prompts.

## Database configuration

`load` and `serve` require a SQL catalog. Pass `--db` or `-d`, or export
`DB_URI` in your shell. An explicit argument takes precedence. Skill
installation, generating a library list and scanning use no SQL catalog.

```bash
export DB_URI=sqlite:///plant.db
```

A file-backed SQLite catalog uses a sibling Oxigraph directory by default,
here `plant.db.oxigraph`. Other persistent backends default to
`.buildingmotif-oxigraph` in the working directory. Override the location
with `--graph-store-path` or `GRAPH_STORE_PATH`. Use the same pair of paths
when reopening a catalog and keep the graph store exclusive to one process.

## Load libraries

For individual local inputs, run either command with the corresponding files.

```bash
buildingmotif load --dir path/to/template-library
buildingmotif load --ont path/to/ontology.ttl
```

`--dir` takes library directories. `--ont` (or `-o`) takes ontology files
or URLs. Ontology loading can fetch imports. Use trusted sources and a
scratch catalog when trying a new release.

### Load a list of libraries

`buildingmotif get_default_libraries_yml` writes `libraries.default.yml`
in the current directory. Review the paths and remote sources, then save
the desired list as `libraries.yml`. For example, the following file loads a
local ontology before the template library that uses it.

```yaml
- ontology: ontologies/plant.ttl
- directory: libraries/equipment
```

Relative paths use the current working directory. To load a directory from
a Git checkout, a list entry can instead provide a repository, branch and path.

```yaml
- git:
    repo: https://github.com/NatLabRockies/BuildingMOTIF
    branch: v2-develop
    path: libraries/chiller-plant
```

```bash
buildingmotif load --libraries libraries.yml
```

The loader processes entries in order. See [manifests](../explanations/manifests.md)
for how to select the loaded libraries that govern a model.

## Serve the API

```bash
buildingmotif serve --bind localhost --port 5000 --db sqlite:///plant.db
```

The default bind address is `localhost` and the default port is 5000.
[Document retrieval](../guides/knowledge-retrieval.md) needs additional
configuration.

## BACnet scanning

With the `bacnet-ingress` extra installed, use `buildingmotif scan --help` for
the interface and output options. The [BACnet guide](../guides/ingress-bacnet-to-brick.md)
includes a virtual network for testing. `BACnetNetwork.load(path)` reopens
an exported scan.
