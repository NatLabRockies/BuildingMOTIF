"""Install the BuildingMOTIF agent skill from a checkout or a wheel."""

import os
import shlex
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def skill_source() -> Path:
    package = Path(__file__).resolve().parents[1]
    bundled = package / "resources" / "skill"
    if (bundled / "SKILL.md").is_file():
        return bundled
    checkout = package.parent / ".agents" / "skills" / "buildingmotif"
    if not (checkout / "SKILL.md").is_file():
        raise FileNotFoundError("BuildingMOTIF skill resources are missing")
    return checkout


def pi_skills_dir() -> Path:
    agent = os.environ.get("PI_CODING_AGENT_DIR") or "~/.pi/agent"
    return Path(agent).expanduser() / "skills"


def install_skill(skills_dir: Path) -> Path:
    """Publish a complete copy without following or overwriting existing installs."""
    source = skill_source()
    parent = skills_dir.expanduser().absolute()
    if parent.resolve().is_relative_to(source):
        raise ValueError("Choose a skills directory outside the source skill")
    dest = parent / "buildingmotif"
    if dest.is_symlink() or (dest.exists() and not dest.is_dir()):
        raise FileExistsError(f"Refusing to overwrite {dest}")

    # Resolving sys.executable would follow a venv symlink to the base interpreter.
    python = shlex.quote(sys.executable)
    entry = (source / "SKILL.md").read_text(encoding="utf-8")
    title = "# BuildingMOTIF\n"
    if title not in entry:
        raise ValueError("Missing BuildingMOTIF skill title")
    entry = entry.replace(
        title,
        title + f"\nUse `{python}` for BuildingMOTIF Python commands and examples.\n",
        1,
    )

    parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=parent, prefix=".install-") as tmp:
        staged = Path(tmp) / "buildingmotif"
        shutil.copytree(
            source, staged, ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
        )
        (staged / "SKILL.md").write_text(entry, encoding="utf-8")
        if dest.exists():
            for file in staged.rglob("*"):
                existing = dest / file.relative_to(staged)
                if existing.is_symlink() or (
                    file.is_file()
                    and (
                        not existing.is_file()
                        or existing.read_bytes() != file.read_bytes()
                    )
                ):
                    raise FileExistsError(
                        f"Existing skill differs at {existing}. Move {dest} aside before installing."
                    )
        else:
            staged.rename(dest)
    return dest
