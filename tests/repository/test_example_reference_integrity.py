from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "examples"
PUBLIC_PROSE = (
    ROOT / "README.md",
    EXAMPLES / "README.md",
    EXAMPLES / "in_memory" / "README.md",
    EXAMPLES / "with_project" / "README.md",
    EXAMPLES / "recipes" / "README.md",
    EXAMPLES / "research" / "README.md",
)
EXAMPLE_PATH_RE = re.compile(r"(?P<path>(?:\.\.?/)*examples/[A-Za-z0-9_.\-/]+\.py)")
TUTORIAL_COMMAND_RE = re.compile(r"^python ([A-Za-z0-9_.-]+\.py)\b", re.MULTILINE)


def _required_public_prose() -> tuple[Path, ...]:
    missing = [path.relative_to(ROOT).as_posix() for path in PUBLIC_PROSE if not path.is_file()]
    assert missing == [], f"Missing public prose files: {missing}"
    return PUBLIC_PROSE


def _normalize_example_reference(raw: str) -> Path:
    suffix = raw.split("examples/", 1)[1]
    return EXAMPLES / suffix


def test_public_prose_example_script_references_exist() -> None:
    offenders: list[str] = []

    for path in _required_public_prose():
        text = path.read_text(encoding="utf-8")
        if path.is_relative_to(EXAMPLES):
            for link in re.findall(r"\]\(([^)]+)\)", text):
                if "://" not in link and not (path.parent / link.split("#")[0]).exists():
                    offenders.append(f"{path.relative_to(ROOT)} links to missing {link!r}")
        for match in EXAMPLE_PATH_RE.finditer(text):
            raw = match.group("path")
            candidate = _normalize_example_reference(raw)
            if not candidate.is_file():
                offenders.append(
                    f"{path.relative_to(ROOT)} references missing example {raw!r}"
                )

    assert offenders == [], "\n".join(offenders)


def test_examples_readme_inventory_matches_canonical_tutorials() -> None:
    from engineering.qualification.run_numbered_examples import TRACKS

    for folder, scripts in TRACKS.items():
        directory = EXAMPLES / folder
        readme = (directory / "README.md").read_text(encoding="utf-8")
        first_block = readme.split("```bash", 1)[1].split("```", 1)[0]
        assert TUTORIAL_COMMAND_RE.findall(first_block) == [f"{name}.py" for name in scripts]
        entries = {p.name for p in directory.iterdir() if not p.name.startswith(("_", "."))}
        if (directory / "outputs").is_dir():
            entries.discard("outputs")
        assert entries == {"README.md", *(f"{name}.py" for name in scripts)}


def test_example_index_routes_to_each_workflow():
    text = (EXAMPLES / "README.md").read_text(encoding="utf-8")
    groups = re.findall(r"\]\((\w+)/README.md\)", text)
    assert groups == ["in_memory", "with_project", "recipes", "research"]
    assert not list(EXAMPLES.glob("*.py"))
    for group in groups:
        directory = EXAMPLES / group
        guide = (directory / "README.md").read_text(encoding="utf-8")
        scripts = [path for path in directory.glob("*.py") if not path.name.startswith("_")]
        assert scripts
        assert "python examples/" not in guide and "python -m examples." not in guide
        for script in scripts:
            assert f"python {script.name}" in guide


def test_research_guide_separates_the_two_steps_from_optional_tools():
    folder = EXAMPLES / "research"
    guide = (folder / "README.md").read_text(encoding="utf-8")
    steps, analyses = guide.split("## Optional analyses", 1)
    numbered = sorted(path.name for path in folder.glob("[0-9]*.py"))
    assert numbered == ["01_search_lif_li2o.py", "02_refine_and_relax.py"]
    assert re.findall(r"^python .*", steps, re.MULTILINE) == [
        f"python {numbered[0]}",
        f"python {numbered[1]} --selection-only",
        f"python {numbered[1]} --save-plan",
        f"python {numbered[1]}",
    ]
    for script in folder.glob("[a-z]*.py"):
        assert f"python {script.name}" in analyses
