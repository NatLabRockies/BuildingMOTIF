"""Exercise the portable BuildingMOTIF skill with local inputs."""

import re
import runpy
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[2] / ".agents" / "skills" / "buildingmotif"


def test_skill_entry_points():
    entry = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    resources = set(re.findall(r"\]\(((?:references|examples)/[^)]+)\)", entry))
    assert resources
    for resource in resources:
        assert (SKILL / resource).is_file(), resource
    for example in (SKILL / "examples").glob("*.py"):
        assert example.relative_to(SKILL).as_posix() in resources


@pytest.mark.parametrize(
    "example", sorted((SKILL / "examples").glob("*.py")), ids=lambda p: p.stem
)
def test_offline_example(example, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    runpy.run_path(str(example), run_name="__main__")


@pytest.mark.parametrize("include_imports", [False, True])
def test_inspect_ontology_scope_and_iris(
    include_imports, tmp_path, monkeypatch, capsys
):
    prefix = "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    other = tmp_path / "other.ttl"
    other.write_text(
        prefix + f"<{other.as_uri()}> a owl:Ontology . <urn:other:Pump> a owl:Class .",
        encoding="utf-8",
    )
    root = tmp_path / "plant.ttl"
    root.write_text(
        prefix + f"<urn:plant> a owl:Ontology ; owl:imports <{other.as_uri()}> . "
        "<urn:plant:Pump> a owl:Class .",
        encoding="utf-8",
    )
    script = SKILL / "scripts" / "inspect_ontology.py"
    args = [str(script), str(root), "--term", "Pump"]
    if include_imports:
        args.append("--fetch-imports")
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit) as result:
        runpy.run_path(str(script), run_name="__main__")
    assert result.value.code == 0
    output = capsys.readouterr().out
    assert "IRI: urn:plant:Pump" in output
    assert ("IRI: urn:other:Pump" in output) == include_imports


def test_install_pi_from_current_python(tmp_path, monkeypatch):
    import shlex

    from buildingmotif.bin.cli import app

    monkeypatch.chdir(tmp_path)
    agent = tmp_path / "pi home"
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(agent))
    monkeypatch.setattr(sys, "argv", ["buildingmotif", "skill", "install", "--pi"])
    app()
    installed = agent / "skills" / "buildingmotif"
    entry = (installed / "SKILL.md").read_text(encoding="utf-8")
    assert entry.startswith("---\nname: buildingmotif\n")
    assert shlex.quote(sys.executable) in entry
    for path in SKILL.rglob("*"):
        if (
            path.is_file()
            and path.suffix in {".py", ".md", ".yaml"}
            and path.name != "SKILL.md"
        ):
            assert (
                installed / path.relative_to(SKILL)
            ).read_bytes() == path.read_bytes()
    app()  # identical installs are harmless
    runpy.run_path(str(installed / "examples" / "point_units.py"), run_name="__main__")


def test_pi_default_directory(tmp_path, monkeypatch):
    from buildingmotif.bin.skill import pi_skills_dir

    monkeypatch.delenv("PI_CODING_AGENT_DIR", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert pi_skills_dir() == tmp_path / ".pi" / "agent" / "skills"


def test_install_keeps_local_edits(tmp_path, monkeypatch, capsys):
    from buildingmotif.bin.cli import app

    monkeypatch.setattr(
        sys, "argv", ["buildingmotif", "skill", "install", "--dir", str(tmp_path)]
    )
    app()
    ref = tmp_path / "buildingmotif" / "references" / "repair.md"
    ref.write_text("Local notes", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        app()
    assert exc.value.code != 0
    assert "Existing skill differs" in capsys.readouterr().err
    assert ref.read_text(encoding="utf-8") == "Local notes"


def test_install_preserves_symlink(tmp_path):
    from buildingmotif.bin.skill import install_skill

    link = tmp_path / "buildingmotif"
    link.symlink_to(tmp_path / "missing", target_is_directory=True)
    with pytest.raises(FileExistsError):
        install_skill(tmp_path)
    assert link.is_symlink()
    assert not link.exists()


def test_skill_generates_model_with_imports(tmp_path, monkeypatch):
    from rdflib import OWL, RDF, Graph, URIRef

    monkeypatch.chdir(tmp_path)
    entry = (SKILL / "SKILL.md").read_text()
    code = entry.split("```python\n", 1)[1].split("```", 1)[0]
    exec(code, {})
    data = Graph().parse("draft.ttl")
    (root,) = data.subjects(RDF.type, OWL.Ontology)
    assert (
        root,
        OWL.imports,
        URIRef("https://watermetadata.org/ontology/0.3.rc2/watr"),
    ) in data
    assert (
        URIRef("urn:plant:C1"),
        RDF.type,
        URIRef("https://watermetadata.org/ontology/watr#Clarifier"),
    ) in data


def test_validate_saved_model_imports(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    script = SKILL / "scripts" / "validate_model.py"
    header = """
        @prefix owl: <http://www.w3.org/2002/07/owl#> .
        @prefix sh: <http://www.w3.org/ns/shacl#> .
        @prefix : <urn:plant:> .
    """
    model = tmp_path / "draft.ttl"
    ontology = tmp_path / "local.ttl"
    ontology.write_text(
        header
        + """
        :library a owl:Ontology .
        :Label a sh:PropertyShape ; sh:targetClass :Pump ;
            sh:path :name ; sh:minCount 1 .
    """
    )

    def run(*args, status):
        monkeypatch.setattr(sys, "argv", [str(script), str(model), *args])
        with pytest.raises(SystemExit) as result:
            runpy.run_path(str(script), run_name="__main__")
        assert result.value.code == status
        return capsys.readouterr()

    model.write_text(header + ":P1 a :Pump .")
    assert "owl:Ontology" in run(status=2).err
    model.write_text(header + ":plant a owl:Ontology . :P1 a :Pump .")
    assert "owl:imports" in run(status=2).err
    model.write_text(
        header + ":plant a owl:Ontology ; owl:imports :library . :P1 a :Pump ."
    )
    assert "urn:plant:library" in run(status=2).err
    failed = run("--ontology", str(ontology), status=1)
    assert "urn:plant:P1" in failed.out
    model.write_text(model.read_text() + ' :P1 :name "Feed pump" .')
    assert "SHACL conforms True" in run("--ontology", str(ontology), status=0).out
    model.write_text(
        model.read_text().replace(":library", "<" + ontology.as_uri() + ">")
    )
    ontology.write_text(
        ontology.read_text().replace(":library", "<" + ontology.as_uri() + ">")
    )
    assert "SHACL conforms True" in run("--fetch-imports", status=0).out
    model.write_text(model.read_text().replace(":Pump", ":Unrelated"))
    assert "urn:plant:Unrelated" in run("--fetch-imports", status=0).out
    ontology.write_text(header + f"<{ontology.as_uri()}> a owl:Ontology .")
    assert "No SHACL targets" in run("--fetch-imports", status=2).err
