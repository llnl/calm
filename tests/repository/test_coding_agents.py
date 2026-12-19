"""Validate CALM's Codex model settings, reviewer definitions and skill entrypoints."""

from __future__ import annotations

from pathlib import Path
import re

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[2]
MODEL = "gpt-6.3-astra"
WORKER_MODEL = "gpt-6.2-sol"
HIGH_REVIEWERS = {"calm_science", "calm_storage"}
REVIEWERS = {
    "calm_architecture",
    "calm_performance",
    "calm_quality",
    "calm_science",
    "calm_storage",
    "calm_ui",
    "calm_ux",
}


def test_project_model_for_lead_and_delegated_work():
    codex = tomllib.loads((ROOT / ".codex/config.toml").read_text(encoding="utf-8"))
    assert codex["model"] == MODEL
    assert codex["model_reasoning_effort"] == "medium"
    assert codex["agents"]["default_subagent_model"] == WORKER_MODEL
    assert codex["agents"]["max_concurrent_threads_per_session"] == 3
    assert "model_provider" not in codex


def test_codex_reviewers_use_project_model_and_reference_existing_skills():
    codex = {
        path.stem: tomllib.loads(path.read_text(encoding="utf-8"))
        for path in (ROOT / ".codex/agents").glob("*.toml")
    }
    assert codex.keys() == REVIEWERS
    guide = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for name, role in codex.items():
        assert role["name"] == name
        assert role["description"].strip()
        assert role["model"] == MODEL, name
        assert role["model_reasoning_effort"] == ("high" if name in HIGH_REVIEWERS else "medium"), name
        instructions = role["developer_instructions"]
        skill = name.replace("_", "-")
        assert f"`{skill}` | `{name}`" in guide
        path = Path(".agents/skills") / skill / "SKILL.md"
        assert path.as_posix() in instructions and (ROOT / path).is_file()


def test_skills_are_discoverable_and_references_resolve():
    skills = ROOT / ".agents/skills"
    expected = {name.replace("_", "-") for name in REVIEWERS} | {"calm-milestone"}
    entries = list(skills.glob("calm-*/SKILL.md"))
    assert {path.parent.name for path in entries} == expected
    for path in entries:
        header, metadata, body = path.read_text(encoding="utf-8").split("---", 2)
        assert not header
        assert f"name: {path.parent.name}" in metadata.splitlines()
        assert re.search(r"^description: \S", metadata, re.MULTILINE)
        assert body.strip()
        for reference in re.findall(
            r"`((?:design|calm|docs|engineering|tests|examples|benchmarks)/[\w./-]+)`",
            body,
        ):
            assert (ROOT / reference).exists(), (path, reference)
