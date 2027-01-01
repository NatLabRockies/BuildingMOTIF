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
