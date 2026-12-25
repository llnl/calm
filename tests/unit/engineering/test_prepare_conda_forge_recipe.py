"""The public recipe identifies an immutable source artifact."""
from __future__ import annotations

import hashlib
import io
from pathlib import Path
import tarfile
import tomllib

import pytest

from engineering.qualification.prepare_conda_forge_recipe import prepare

ROOT = Path(__file__).resolve().parents[3]


def _source(tmp_path, name="calm-interface"):
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    prefix = f"calm_interface-{version}"
    path = tmp_path / f"{prefix}.tar.gz"
    with tarfile.open(path, "w:gz") as archive:
        metadata = f"Name: {name}\nVersion: {version}\n\n".encode()
        member = tarfile.TarInfo(f"{prefix}/PKG-INFO")
        member.size = len(metadata)
        archive.addfile(member, io.BytesIO(metadata))
    return path, version


def test_candidate_points_at_exact_source_and_preserves_internal_recipe(tmp_path):
    source, version = _source(tmp_path)
    target = tmp_path / "public"
    original = (ROOT / "conda-recipe/meta.yaml").read_bytes()
    digest = prepare(source, target)
    assert digest == hashlib.sha256(source.read_bytes()).hexdigest()
    recipe = (target / "meta.yaml").read_text()
    assert f"calm_interface-{version}.tar.gz" in recipe
    assert f"sha256: {digest}" in recipe
    assert "path: .." not in recipe
    assert "python >={{ python_min }},<3.13" in recipe
    assert "spglib ==2.8.0" in recipe
    assert (target / "run_test.py").read_bytes() == (ROOT / "conda-recipe/run_test.py").read_bytes()
    assert (ROOT / "conda-recipe/meta.yaml").read_bytes() == original
    with pytest.raises(FileExistsError):
        prepare(source, target)


def test_candidate_rejects_unrelated_distribution(tmp_path):
    source, _ = _source(tmp_path, name="calm")
    with pytest.raises(ValueError, match="metadata"):
        prepare(source, tmp_path / "public")
    assert not (tmp_path / "public").exists()
