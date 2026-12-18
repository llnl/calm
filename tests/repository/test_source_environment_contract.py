"""Repository contracts for source-checkout environment ownership."""

from __future__ import annotations

import json
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

from calm.calculators.registry import default_registry
from engineering.qualification.check_source_environments import validate


ROOT = Path(__file__).resolve().parents[2]
ENVIRONMENTS = ROOT / "environments"
CONTRACT = (
    ROOT
    / "engineering"
    / "architecture"
    / "current-source-environments.json"
)


def test_source_environment_contract_is_exact_and_current() -> None:
    payload = json.loads(CONTRACT.read_text(encoding="utf-8"))
    result = validate()

    assert result == {
        "errors": [],
        "owned_files": [
            "README.md",
            "calm-chgnet.yml",
            "calm-grace.yml",
            "calm-mace.yml",
            "calm-science.yml",
            "validate_environment.py",
            "workers/chgnet-osx-arm64.yml",
            "workers/grace-osx-arm64.yml",
            "workers/mace-osx-arm64.yml",
            "workers/nequip-osx-arm64.yml",
            "workers/sevennet-osx-arm64.yml",
            "workers/uma-osx-arm64.yml",
        ],
        "provider_families": ["ase", "chgnet", "grace", "lammps", "mace"],
        "recipes": [
            "calm-chgnet.yml",
            "calm-grace.yml",
            "calm-mace.yml",
            "calm-science.yml",
        ],
        "schema": "calm.source_environments.v1",
    }
    assert payload["provider_profiles"].keys() == dict.fromkeys(
        default_registry().families()
    ).keys()
    assert payload["validation"]["supported_profiles"] == [
        "base",
        "provider",
        "science",
    ]
    assert payload["dependency_profiles"]["base"]["imports"] == {"numpy": "numpy"}
    assert payload["validation"]["project_smoke"] is True


def test_environment_recipes_are_pyproject_derived_runtime_layers() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = pyproject["project"]
    shared = [*project["dependencies"], *project["optional-dependencies"]["science"]]
    expected_provider_requirements = {
        "calm-chgnet.yml": project["optional-dependencies"]["chgnet"],
        "calm-grace.yml": project["optional-dependencies"]["grace"],
        "calm-mace.yml": project["optional-dependencies"]["mace"],
        "calm-science.yml": [],
    }
    assert project["dependencies"] == ["numpy>=1.26,<3"]
    assert project["optional-dependencies"]["project"] == ["sqlalchemy>=2.0,<3"]
    assert shared == ["numpy>=1.26,<3", *project["optional-dependencies"]["science"]]

    for recipe_name, provider_requirements in expected_provider_requirements.items():
        text = (ENVIRONMENTS / recipe_name).read_text(encoding="utf-8")
        assert f"  - python{project['requires-python']}" in text
        assert "  - conda-forge\n  - nodefaults\n" in text
        for requirement in shared:
            assert f"  - {requirement}\n" in text
        for requirement in provider_requirements:
            assert f"      - {requirement}\n" in text
        for excluded in (
            "jupyter",
            "mkdocs",
            "notebook",
            "pytest",
            "matplotlib",
            "pandas",
        ):
            assert excluded not in text


def test_retired_and_unregistered_environment_recipes_are_absent() -> None:
    retired = {
        "calm-base.yml",
        "calm-full.yml",
        "calm-grace-gpu.yml",
        "calm-m3gnet.yml",
        "calm-mattersim.yml",
        "calm-nequip.yml",
        "calm-orb.yml",
        "calm-sevennet.yml",
        "calm-universal.yml",
    }
    duplicate_guides = {"PLATFORMS.md", "POSTINSTALL.md", "QUICKSTART.md"}

    assert all(not (ENVIRONMENTS / name).exists() for name in retired)
    assert all(not (ENVIRONMENTS / name).exists() for name in duplicate_guides)


def test_environment_validator_uses_profile_selection_not_name_inference() -> None:
    source = (ENVIRONMENTS / "validate_environment.py").read_text(encoding="utf-8")

    assert 'choices=("base", "science")' in source
    assert '"--provider"' in source
    assert 'validation["default_profile"]' in source
    assert "CONDA_DEFAULT_ENV" in source
    assert "permitted, so this is informational." in source
    assert "JUPYTER" not in source.upper()


def test_worker_recipes_pin_separate_native_provider_stacks():
    profiles = {
        "chgnet": "chgnet==0.4.2",
        "grace": "tensorpotential==0.6.2.2",
        "mace": "mace-torch==0.3.17",
        "nequip": "nequip==0.19.2",
        "sevennet": "sevenn==0.13.0",
        "uma": "fairchem-core==2.27.0",
    }
    for family, provider in profiles.items():
        recipe = ENVIRONMENTS / "workers" / f"{family}-osx-arm64.yml"
        text = recipe.read_text()
        assert f"name: calm-worker-{family}\n" in text
        assert "  - conda-forge\n  - nodefaults\n" in text
        pinned = [line.strip()[2:] for line in text.splitlines() if line.startswith("      - ")]
        assert all("==" in entry for entry in pinned)
        assert set(pinned).intersection(profiles.values()) == {provider}
        if family == "grace":
            assert "tensorflow==2.20.0" in pinned
        elif family == "uma":
            assert "torch==2.13.0" in pinned
        else:
            assert "torch==2.8.0" in pinned
        if family == "nequip":
            assert "nequip-allegro==0.8.3" in pinned
