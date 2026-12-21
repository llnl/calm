"""Dependency-light tests for explicit environment validation profiles."""

from __future__ import annotations

from importlib import util
from pathlib import Path
from types import ModuleType

import pytest


ROOT = Path(__file__).resolve().parents[3]


def _module() -> ModuleType:
    path = ROOT / "environments" / "validate_environment.py"
    spec = util.spec_from_file_location("calm_environment_validator", path)
    assert spec is not None and spec.loader is not None
    module = util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _stub_checks(module: ModuleType, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []
    monkeypatch.setattr(module, "_module_available", lambda _name: False)
    monkeypatch.setattr(
        module,
        "_check_python",
        lambda checks, validation: calls.append("python"),
    )
    monkeypatch.setattr(
        module,
        "_check_distribution_imports",
        lambda checks, imports: calls.append(
            "distributions:" + ",".join(sorted(imports))
        ),
    )
    monkeypatch.setattr(
        module,
        "_check_required_imports",
        lambda checks, imports: calls.append(
            "required:" + ",".join(sorted(imports))
        ),
    )
    monkeypatch.setattr(
        module,
        "_check_any_import",
        lambda checks, imports: calls.append("any:" + ",".join(sorted(imports))),
    )
    monkeypatch.setattr(
        module,
        "_check_calm_installation",
        lambda checks, project_smoke: calls.append(f"calm:{project_smoke}"),
    )
    monkeypatch.setattr(
        module,
        "_check_provider_registry",
        lambda checks, family: calls.append(f"provider:{family}"),
    )
    monkeypatch.delenv("CONDA_DEFAULT_ENV", raising=False)
    return calls


@pytest.mark.parametrize(
    ("installed", "imported"), [("2.7.0", "2.8.0"), ("2.8.0", "2.7.0")]
)
def test_science_validator_rejects_mismatched_spglib(
    monkeypatch: pytest.MonkeyPatch, installed: str, imported: str
) -> None:
    module = _module()
    monkeypatch.setattr(module.metadata, "version", lambda _: installed)
    spglib = ModuleType("spglib")
    spglib.__version__ = imported
    monkeypatch.setattr(module, "import_module", lambda _: spglib)
    checks = []
    module._check_distribution_imports(checks, {"spglib": "spglib"})
    assert checks[0]["passed"] is False
    assert "spglib==2.8.0" in checks[0]["detail"]


def test_validator_defaults_to_the_import_light_base(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = _module()
    calls = _stub_checks(module, monkeypatch)

    report = module.validate_environment()

    assert report["schema"] == "calm.source_environment_validation.v1"
    assert report["profile"] == "base"
    assert report["provider"] is None
    assert report["passed"] is True
    assert calls == ["python", "distributions:numpy", "calm:False"]


def test_validator_science_profile_adds_only_the_science_layer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = _module()
    calls = _stub_checks(module, monkeypatch)

    report = module.validate_environment(profile="science")

    assert report["profile"] == "science"
    assert calls == [
        "python",
        "distributions:numpy",
        "distributions:ase,scipy,spglib",
        "calm:False",
    ]


def test_validator_runs_optional_project_smoke_when_extra_is_installed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = _module()
    calls = _stub_checks(module, monkeypatch)
    monkeypatch.setattr(module, "_module_available", lambda name: name == "sqlalchemy")

    module.validate_environment(profile="science")

    assert calls[-1] == "calm:True"


def test_validator_skips_optional_project_smoke_for_numpy_only_base(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = _module()
    calls = _stub_checks(module, monkeypatch)
    monkeypatch.setattr(module, "_module_available", lambda _name: True)

    module.validate_environment(profile="base")

    assert calls[-1] == "calm:False"


def test_validator_provider_profile_adds_one_registered_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = _module()
    calls = _stub_checks(module, monkeypatch)

    report = module.validate_environment(provider="grace")

    assert report["profile"] == "provider"
    assert report["provider"] == "grace"
    assert calls == [
        "python",
        "distributions:numpy",
        "distributions:ase,scipy,spglib",
        "distributions:tensorpotential",
        "required:",
        "any:",
        "calm:False",
        "provider:grace",
    ]


def test_validator_records_external_runtime_boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = _module()
    _stub_checks(module, monkeypatch)

    report = module.validate_environment(provider="lammps")

    assert len(report["notes"]) == 1
    assert "external runtime or files" in report["notes"][0]


def test_validator_rejects_ambiguous_or_unknown_selection() -> None:
    module = _module()

    with pytest.raises(ValueError, match="mutually exclusive"):
        module.validate_environment(profile="base", provider="ase")
    with pytest.raises(ValueError, match="unknown provider"):
        module.validate_environment(provider="orb")
    with pytest.raises(ValueError, match="unknown profile"):
        module.validate_environment(profile="full")
