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
