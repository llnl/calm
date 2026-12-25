"""Dependency-light tests for stable artifact and packaging qualification."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from engineering.qualification import check_install_artifacts
from engineering.qualification.check_install_artifacts import (
    _artifact_requirement,
    _artifact_version,
    _sha256,
    _work_root_policy_error,
)
from engineering.qualification.check_installed_package import (
    _assert_installed_module,
)
from engineering.qualification.check_packaging_contract import validate


REPO_ROOT = Path(__file__).resolve().parents[3]


def test_packaging_contract_is_exact_and_current() -> None:
    result = validate()
    assert result["errors"] == []
    assert result["version"] == "2.0.1"
    assert result["requires_python"] == ">=3.11,<3.13"
    assert result["base_dependencies"] == [
        "ase", "matplotlib", "numpy", "pandas", "scipy", "spglib", "sqlalchemy",
    ]
    assert result["optional_extras"] == ["chgnet", "dev", "grace", "mace"]
    assert result["schema"] == "calm.packaging_contract.v5"
    assert result["license_status"] == "approved"
    assert result["license_expression"] == "MIT"
    assert result["sdist_profile"] == "minimal_installation_source"
    assert result["wheel_profile"] == "installable_package_only"
    assert result["conda_profile"] == "local_source_base_package"
    assert result["conda_source_kind"] == "local_path"
    assert result["source_environment_schema"] == "calm.source_environments.v1"
    assert result["source_environment_recipe_count"] == 1
    assert result["source_environment_provider_count"] == 5
    assert result["minimum_dependency_track"] == result["base_dependencies"]
    constraints = (
        REPO_ROOT
        / "engineering"
        / "qualification"
        / "constraints"
        / "minimum-py311-py312.txt"
    ).read_text(encoding="utf-8")
    assert "numpy==1.26.0" in constraints
    assert "scipy==1.11.2" in constraints
    assert "spglib==2.8.0" in constraints
    assert "sqlalchemy==2.0.0" in constraints
    assert "matplotlib==3.8.0" in constraints
    assert "pandas==2.1.4" in constraints


def test_artifact_source_identity_fails_closed_when_status_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_git_value(*args: str) -> str | None:
        if args == ("rev-parse", "HEAD"):
            return "abc123"
        return None

    monkeypatch.setattr(check_install_artifacts, "_git_value", fake_git_value)
    assert check_install_artifacts._source_identity() == {
        "git_commit": "abc123",
        "git_dirty": None,
    }


def test_artifact_requirement_uses_plain_default_install(tmp_path: Path) -> None:
    wheel = tmp_path / "calm_interface-2.0.1-py3-none-any.whl"
    wheel.write_bytes(b"wheel")
    assert _artifact_requirement(wheel) == f"calm-interface @ {wheel.as_uri()}"
    assert _artifact_version() == "2.0.1"
    assert _sha256(wheel) == hashlib.sha256(b"wheel").hexdigest()


def test_installed_smoke_rejects_source_checkout_import() -> None:
    with pytest.raises(RuntimeError, match="source checkout"):
        _assert_installed_module(
            str(REPO_ROOT / "calm" / "__init__.py"),
            REPO_ROOT,
        )


def test_default_smoke_exercises_public_surface(monkeypatch, tmp_path: Path) -> None:
    import matplotlib
    from calm import __version__
    from engineering.qualification import check_installed_package as installed

    # Source tests may run in dev or MLIP environments. Actual wheel/sdist
    # qualification still checks all prohibited extras in isolated venvs.
    monkeypatch.setattr(installed, "_require_absent", lambda names: None)
    output = tmp_path / "default.json"
    original_backend = matplotlib.get_backend()
    try:
        assert installed.main([
            "--expected-version", __version__,
            "--forbidden-source-root", str(tmp_path / "unrelated"),
            "--output", str(output),
        ]) == 0
    finally:
        matplotlib.use(original_backend)
    report = json.loads(output.read_text())
    assert report["mode"] == "default"
    contract = REPO_ROOT / "engineering/architecture/current-public-contract.json"
    exports = json.loads(contract.read_text(encoding="utf-8"))["exports"]
    assert report["public_exports"] == [item["name"] for item in exports]
    assert report["scientific_id"]
    assert report["dataframe_rows"] == 1
    assert report["headless_png_export"] is True
    assert set(report["dependencies"]) == {
        "ase", "numpy", "scipy", "spglib", "sqlalchemy", "pandas", "matplotlib",
    }


@pytest.mark.parametrize("extra", ["torch", "sphinx"])
def test_default_smoke_rejects_docs_and_ml_stacks(monkeypatch, extra: str) -> None:
    from engineering.qualification import check_installed_package as installed

    monkeypatch.setattr(installed.importlib.util, "find_spec", lambda name: name == extra or None)
    with pytest.raises(RuntimeError, match=extra):
        installed._check_default_dependencies()


@pytest.mark.parametrize("track", ["current", "minimum"])
def test_artifact_runner_smokes_each_artifact_once(
    monkeypatch, tmp_path: Path, track: str,
) -> None:
    calls = []
    work_root = tmp_path / "install-artifacts"
    monkeypatch.setattr(check_install_artifacts, "_source_identity", lambda: {
        "git_commit": "abc", "git_dirty": False,
    })
    monkeypatch.setattr(check_install_artifacts, "_distribution_version", lambda name: "1")

    def fake_run(command, **kwargs):
        if command[1:3] == ["-m", "build"]:
            dist = Path(command[-1])
            (dist / "calm.whl").write_text("wheel")
            (dist / "calm.tar.gz").write_text("sdist")
        elif "--output" in command:
            Path(command[-1]).write_text("{}")

    def fake_smoke(**kwargs):
        calls.append(kwargs)
        return {"smoke": {"mode": "default"}}

    monkeypatch.setattr(check_install_artifacts, "_run", fake_run)
    monkeypatch.setattr(check_install_artifacts, "_install_smoke", fake_smoke)
    assert check_install_artifacts.main([
        "--work-root", str(work_root), "--dependency-track", track,
    ]) == 0
    assert len(calls) == 2
    assert {call["artifact"].name for call in calls} == {"calm.whl", "calm.tar.gz"}
    expected = check_install_artifacts.MINIMUM_CONSTRAINTS if track == "minimum" else None
    assert all(call["constraints"] == expected for call in calls)


def test_artifact_work_root_accepts_ignored_repository_output() -> None:
    work_root = REPO_ROOT / "build" / "qualification" / "install-artifacts"
    assert _work_root_policy_error(work_root) is None


def test_artifact_work_root_accepts_external_output(tmp_path: Path) -> None:
    assert _work_root_policy_error(tmp_path / "install-artifacts") is None


def test_artifact_work_root_rejects_visible_repository_output() -> None:
    work_root = REPO_ROOT / "work" / "install-artifacts"
    assert _work_root_policy_error(work_root) == (
        "--work-root inside the repository must be beneath a Git-ignored "
        "generated-output directory; use build/qualification/... or a path "
        "outside the checkout"
    )


def test_artifact_work_root_rejects_repository_ancestor() -> None:
    assert _work_root_policy_error(REPO_ROOT) == (
        "--work-root must not be the repository root or one of its ancestors"
    )
    assert _work_root_policy_error(REPO_ROOT.parent) == (
        "--work-root must not be the repository root or one of its ancestors"
    )


def test_artifact_work_root_rejection_precedes_mutation() -> None:
    work_root = REPO_ROOT / "work" / "install-artifacts-policy-test"
    assert not work_root.exists()

    with pytest.raises(SystemExit) as exc_info:
        check_install_artifacts.main(["--work-root", str(work_root)])

    assert exc_info.value.code == 2
    assert not work_root.exists()
