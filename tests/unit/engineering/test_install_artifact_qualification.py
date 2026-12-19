"""Dependency-light tests for stable artifact and packaging qualification."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys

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
    assert result["version"] == "1.0.0"
    assert result["requires_python"] == ">=3.11,<3.13"
    assert result["base_dependencies"] == ["numpy"]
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
    assert result["minimum_dependency_track"] == [
        "ase",
        "numpy",
        "scipy",
        "spglib",
    ]
    constraints = (
        REPO_ROOT
        / "engineering"
        / "qualification"
        / "constraints"
        / "minimum-py311-py312.txt"
    ).read_text(encoding="utf-8")
    assert "numpy==1.26.0" in constraints
    assert "scipy==1.11.2" in constraints
    assert "ase==3.30.0" in constraints
    assert "spglib==2.8.0" in constraints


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


def test_artifact_requirements_select_exact_extra(tmp_path: Path) -> None:
    wheel = tmp_path / "calm-1.0.0-py3-none-any.whl"
    wheel.write_bytes(b"wheel")
    assert _artifact_requirement(wheel, "base") == f"calm @ {wheel.as_uri()}"
    assert _artifact_requirement(wheel, "science") == (
        f"calm[science] @ {wheel.as_uri()}"
    )
    assert _artifact_requirement(wheel, "project") == (
        f"calm[science,project] @ {wheel.as_uri()}"
    )
    assert "project" in check_install_artifacts.CURRENT_TARGETS
    assert _artifact_version() == "1.0.0"
    assert _sha256(wheel) == hashlib.sha256(b"wheel").hexdigest()


def test_installed_smoke_rejects_source_checkout_import() -> None:
    with pytest.raises(RuntimeError, match="source checkout"):
        _assert_installed_module(
            str(REPO_ROOT / "calm" / "__init__.py"),
            REPO_ROOT,
        )


def test_science_smoke_does_not_require_sqlalchemy(tmp_path: Path) -> None:
    from calm import __version__

    output = tmp_path / "science.json"
    result = subprocess.run(
        [sys.executable, "-c", """
import importlib.abc
import importlib.util
import sys

class NoSQLAlchemy(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.partition('.')[0] == 'sqlalchemy':
            raise ModuleNotFoundError('SQLAlchemy unavailable in science-only smoke', name=fullname)
        if fullname == 'calm.project.snapshot_project':
            raise AssertionError('Science smoke attempted to import snapshot Project')

sys.meta_path.insert(0, NoSQLAlchemy())
from engineering.qualification.check_installed_package import _science_smoke

try:
    importlib.util.find_spec('sqlalchemy')
except ModuleNotFoundError as exc:
    assert exc.name == 'sqlalchemy'
else:
    raise AssertionError('SQLAlchemy import blocker is not active')
from pathlib import Path
import json
report = _science_smoke(sys.argv[1], Path(sys.argv[2]))
Path(sys.argv[3]).write_text(json.dumps(report))
assert 'sqlalchemy' not in sys.modules
assert 'calm.project.snapshot_project' not in sys.modules
""", __version__, str(tmp_path / "unrelated"), str(output)],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(output.read_text())
    assert report["mode"] == "science"


def test_base_smoke_needs_no_science_or_project_dependencies(tmp_path: Path) -> None:
    from calm import __version__

    output = tmp_path / "base.json"
    result = subprocess.run(
        [sys.executable, "-c", """
import importlib.abc
import importlib.util
import sys
blocked = {'ase', 'spglib', 'scipy', 'pandas', 'matplotlib', 'sqlalchemy'}
class BlockOptional(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.partition('.')[0] in blocked:
            raise ModuleNotFoundError(fullname, name=fullname)
sys.meta_path.insert(0, BlockOptional())
find_spec = importlib.util.find_spec
importlib.util.find_spec = lambda name: None if name in blocked else find_spec(name)
from engineering.qualification.check_installed_package import main
main(sys.argv[1:])
""", "--mode", "base", "--expected-version", __version__, "--forbidden-source-root",
         str(tmp_path / "unrelated"), "--output", str(output)],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(output.read_text())
    assert report["mode"] == "base"
    contract = REPO_ROOT / "engineering/architecture/current-public-contract.json"
    exports = json.loads(contract.read_text(encoding="utf-8"))["exports"]
    assert report["public_exports"] == [item["name"] for item in exports]
    assert report["checked_optional_errors"] == ["ase", "pandas"]


def test_project_smoke_round_trips_snapshot(tmp_path: Path) -> None:
    import calm
    from engineering.qualification.check_installed_package import main

    output = tmp_path / "project.json"
    assert main(["--mode", "project", "--expected-version", calm.__version__,
                 "--forbidden-source-root", str(tmp_path / "unrelated"), "--output", str(output)]) == 0
    result = json.loads(output.read_text())
    assert result["mode"] == "project"
    assert result["scientific_id"]
    assert result["sqlalchemy_version"]


def test_dataframe_smoke_executes_public_dataframe_conversion(tmp_path: Path) -> None:
    pytest.importorskip("pandas")
    import calm
    from engineering.qualification.check_installed_package import main

    output = tmp_path / "dataframe.json"
    assert main(["--mode", "dataframe", "--expected-version", calm.__version__,
                 "--forbidden-source-root", str(tmp_path / "unrelated"),
                 "--output", str(output)]) == 0
    assert json.loads(output.read_text())["mode"] == "dataframe"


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


def test_plot_only_profile_draws_without_science_or_project(tmp_path: Path) -> None:
    pytest.importorskip("matplotlib")
    script = """
import sys
from pathlib import Path
for module in ("ase", "spglib", "scipy", "pandas", "sqlalchemy"):
    sys.modules[module] = None
import calm
from engineering.qualification.check_installed_package import _extra_smoke
report = _extra_smoke("plot", calm.__version__, Path(sys.argv[1]))
assert report["mode"] == "plot"
"""
    subprocess.run([sys.executable, "-c", script, str(tmp_path)], check=True, timeout=30)
