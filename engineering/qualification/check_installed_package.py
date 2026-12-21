#!/usr/bin/env python3
"""Smoke-test one isolated installed CALM artifact environment."""

from __future__ import annotations

import argparse
import importlib.util
import json
import tempfile
import subprocess
import sys
from importlib import metadata
from pathlib import Path


def _require_absent(names: tuple[str, ...]) -> None:
    present = [name for name in names if importlib.util.find_spec(name) is not None]
    if present:
        raise RuntimeError(
            "base installation unexpectedly contains optional modules: "
            + ", ".join(present)
        )


def _assert_installed_module(module_path: str, forbidden_source_root: Path) -> None:
    resolved = Path(module_path).resolve()
    forbidden = forbidden_source_root.resolve()
    if resolved == forbidden or forbidden in resolved.parents:
        raise RuntimeError(
            "isolated artifact smoke imported CALM from the source checkout: "
            f"{resolved}"
        )


def _page():
    # A detached inventory page has no calculator or database dependency.
    from calm.project.discovery import InventoryEntry, InventoryPage

    entry = InventoryEntry("material", ("LiF",), "LiF", 1, "lif", "sample", {"formula": "LiF"})
    return InventoryPage((entry,), 0, False)


def _check_project_surface(calm, path: Path) -> None:
    from calm import types

    for module in (calm, calm.api, types):
        for name in (
            "Campaign", "CampaignCase", "CampaignSettings", "CampaignReport",
            "CampaignComparison", "CampaignComparisonGroup", "CampaignBuildSelection",
            "CampaignCaseResult", "CampaignStageOutcome", "CampaignIdentityConflictError",
            "Dataset", "DatasetFeature", "DatasetTarget", "DatasetSettings", "DatasetSplitSettings",
            "DatasetIdentityConflictError", "LearningSample", "ValidationReport", "DatasetValidationIssue",
            "prepare_batch", "batch_status", "restart_batch", "run_job",
        ):
            if name in dir(module) or hasattr(module, name):
                raise RuntimeError(f"Unexpected workflow export: {module.__name__}.{name}")
    for method in ("create_campaign", "campaigns", "create_dataset", "datasets", "collect_batch"):
        if hasattr(calm.Project, method):
            raise RuntimeError(f"Unexpected project method: {method}")
    if not callable(calm.Surface.diagnose_molecular_cut):
        raise RuntimeError("Missing selected-cut diagnostic")
    for method in ("calculate", "create_selection", "history", "lineage", "export_manifest"):
        if not callable(getattr(calm.Project, method)):
            raise RuntimeError(f"Missing project method: {method}")
    # Exercise the same entry point in source tests and the actual console
    # wrapper when installed. Never pick an unrelated executable from PATH.
    command = [sys.executable, "-m", "calm.project.cli"]
    if Path(calm.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()):
        executable = "calm.exe" if sys.platform == "win32" else "calm"
        command = [str(Path(sys.executable).with_name(executable))]

    def run(*args):
        return subprocess.run([*command, *map(str, args)], text=True, capture_output=True, timeout=60)

    for subcommand in ("prepare", "run", "status", "collect", "restart"):
        result = run(subcommand, "--help")
        if result.returncode != 2 or "invalid choice" not in result.stderr:
            raise RuntimeError(f"Unexpected CLI command: {subcommand}")
    for args in (("campaigns",), ("datasets",), ("materials", "--campaign", "x")):
        result = run("inspect", path, *args)
        if result.returncode != 2 or "usage:" not in result.stderr:
            raise RuntimeError(f"Unexpected inspection arguments: {args}")
    for args in (("summary", path), ("inspect", path, "materials"), ("validate", path),
                 ("export", path, path.parent / "POSCAR", "--name", "LiF")):
        result = run(*args)
        result.check_returncode()
        report = json.loads(result.stdout)
        if args[0] == "summary" and report["materials"] != 1:
            raise RuntimeError("Missing material in summary")
        if args[0] == "inspect" and report["rows"][0]["names"] != ["LiF"]:
            raise RuntimeError("Inspection lost the saved material")
        if args[0] == "validate" and report["status"] != "verified":
            raise RuntimeError("Project validation failed")
        if args[0] == "export":
            from ase.io import read

            # VASP output groups F before Li, reversing this fixture.
            target = path.parent / "POSCAR"
            if report["paths"] != [str(target)]:
                raise RuntimeError("Material export returned the wrong path")
            _assert_same_atoms(_bulk_input()[[1, 0]], read(target, format="vasp"))


def _base_smoke(
    expected_version: str, forbidden_source_root: Path
) -> dict[str, object]:
    import calm
    import calm.api

    if calm.__version__ != expected_version:
        raise RuntimeError(
            f"installed CALM version {calm.__version__!r} does not match "
            f"artifact version {expected_version!r}"
        )
    _assert_installed_module(calm.__file__, forbidden_source_root)
    _require_absent(("ase", "spglib", "scipy", "pandas", "matplotlib", "lammps", "sqlalchemy"))
    try:
        calm.Material.from_ase(None)
    except ImportError as exc:
        if "ase" not in str(exc) or "calm[science]" not in str(exc):
            raise RuntimeError("missing ASE error lacks science installation guidance") from exc
    else:
        raise RuntimeError("base artifact unexpectedly resolved Material without ASE")
    report = _page()
    try:
        report.to_dataframe()
    except ImportError as exc:
        if "requires pandas" not in str(exc) or "to_rows()" not in str(exc):
            raise RuntimeError("missing pandas error lacks a dependency hint or fallback") from exc
    else:
        raise RuntimeError("base artifact converted a DataFrame without pandas")
    return {
        "mode": "base",
        "version": calm.__version__,
        "module_path": str(Path(calm.__file__).resolve()),
        "public_exports": list(calm.api.PUBLIC_EXPORTS),
        "checked_optional_errors": ["ase", "pandas"],
    }


def _bulk_input():
    import numpy as np
    from ase import Atoms

    return Atoms(
        numbers=[3, 9],
        cell=np.eye(3) * 4.0,
        scaled_positions=[[0.0, 0.0, 0.0], [0.5, 0.5, 0.5]],
        pbc=True,
    )


def _assert_same_atoms(expected, actual) -> None:
    import numpy as np

    np.testing.assert_array_equal(actual.numbers, expected.numbers)
    np.testing.assert_array_equal(actual.pbc, expected.pbc)
    np.testing.assert_array_equal(actual.positions, expected.positions)
    np.testing.assert_array_equal(actual.cell.array, expected.cell.array)


def _science_smoke(
    expected_version: str, forbidden_source_root: Path
) -> dict[str, object]:
    import ase
    import numpy as np
    import scipy
    import spglib

    import calm

    if spglib.__version__ != "2.8.0" or metadata.version("spglib") != "2.8.0":
        raise RuntimeError("installed science workflows require spglib==2.8.0")
    if calm.__version__ != expected_version:
        raise RuntimeError(
            f"installed CALM version {calm.__version__!r} does not match "
            f"artifact version {expected_version!r}"
        )
    _assert_installed_module(calm.__file__, forbidden_source_root)
    atoms = _bulk_input()
    material = calm.Material.from_ase(atoms)
    restored = material.to_ase()
    _assert_same_atoms(atoms, restored)
    if calm.Material.from_ase(restored).scientific_id != material.scientific_id:
        raise RuntimeError("standalone ASE round-trip changed the scientific identity")

    return {
        "mode": "science",
        "version": calm.__version__,
        "module_path": str(Path(calm.__file__).resolve()),
        "dependencies": {
            "ase": ase.__version__,
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "spglib": spglib.__version__,
        },
    }


def _check_missing_project_extra() -> str:
    import calm

    _require_absent(("sqlalchemy",))
    with tempfile.TemporaryDirectory(prefix="calm-missing-project-extra-") as tmp:
        try:
            calm.open_project(Path(tmp) / "without-project-extra.calm")
        except calm.ProjectPersistenceError as exc:
            if "requires SQLAlchemy" not in str(exc) or "calm[project]" not in str(exc):
                raise RuntimeError("missing SQLAlchemy error lacks project installation guidance") from exc
            return str(exc)
        raise RuntimeError("snapshot storage worked without the project extra")


def _project_smoke(
    expected_version: str, forbidden_source_root: Path
) -> dict[str, object]:
    import calm

    result = _science_smoke(expected_version, forbidden_source_root)
    for name in calm.api.PUBLIC_EXPORTS:
        getattr(calm, name)
    atoms = _bulk_input()
    material = calm.Material.from_ase(atoms)
    with tempfile.TemporaryDirectory(prefix="calm-project-smoke-") as root:
        path = Path(root) / "science-project.calm"
        with calm.open_project(path) as project:
            project.save(material, name="LiF")
        with calm.open_project(path) as project:
            saved = project.load("LiF")
        if not isinstance(saved, calm.Material) or saved.scientific_id != material.scientific_id:
            raise RuntimeError("snapshot round-trip changed the material type or scientific identity")
        _assert_same_atoms(atoms, saved.to_ase())
        _check_project_surface(calm, path)

    return {**result, "mode": "project", "scientific_id": saved.scientific_id,
            "sqlalchemy_version": metadata.version("sqlalchemy")}


def _extra_smoke(
    extra: str, expected_version: str, forbidden_source_root: Path
) -> dict[str, object]:
    import calm

    if calm.__version__ != expected_version:
        raise RuntimeError("installed version does not match artifact version")
    _assert_installed_module(calm.__file__, forbidden_source_root)
    modules = {
        "dataframe": ("pandas",),
        "plot": ("matplotlib",),
        "viz": ("matplotlib", "seaborn", "plotly"),
    }[extra]
    versions = {name: metadata.version(name) for name in modules}
    if extra == "dataframe":
        import pandas as pd

        comparison = _page()
        frame = comparison.to_dataframe()
        if not isinstance(frame, pd.DataFrame) or frame.to_dict("records") != list(comparison.to_rows()):
            raise RuntimeError("installed DataFrame conversion did not preserve the inventory row")
    if extra in ("plot", "viz"):
        import matplotlib

        matplotlib.use("Agg")
        from matplotlib import pyplot

        from calm.types import LineageSummary

        graph = LineageSummary("cu", {"cu": {
            "kind": "material", "names": ["Cu"], "scientific_id": "cu", "dependencies": (),
            "status": None, "occurrence_id": None, "rank": None,
        }})
        view = graph.plot()
        try:
            if view.points.tolist() != [[0.0, 0.0]] or view.rows[0]["content_id"] != "cu":
                raise RuntimeError("Provenance plot changed the material node")
            with tempfile.TemporaryDirectory() as directory:
                path, = view.export(Path(directory) / "control.png")
                if not path.read_bytes().startswith(b"\x89PNG"):
                    raise RuntimeError("Headless plot export failed")
        finally:
            pyplot.close(view.figure)
    return {
        "mode": extra,
        "version": calm.__version__,
        "module_path": str(Path(calm.__file__).resolve()),
        "dependencies": versions,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=("base", "science", "project", "dataframe", "plot", "viz"),
        required=True,
    )
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--forbidden-source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)

    if args.mode == "base":
        result = _base_smoke(args.expected_version, args.forbidden_source_root)
    elif args.mode == "science":
        result = _science_smoke(args.expected_version, args.forbidden_source_root)
        result["optional_project_dependency_error"] = _check_missing_project_extra()
    elif args.mode == "project":
        result = _project_smoke(args.expected_version, args.forbidden_source_root)
    else:
        result = _extra_smoke(
            args.mode, args.expected_version, args.forbidden_source_root
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
