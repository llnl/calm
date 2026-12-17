#!/usr/bin/env python3
"""Smoke-test one isolated installed CALM artifact environment."""

from __future__ import annotations

import argparse
import importlib.util
import json
import tempfile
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
    report = calm.CampaignReport("smoke", "run", 1, "completed", ())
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

        comparison = calm.CampaignComparison(("case_name",), ({"case_name": "smoke"},), ({},))
        frame = comparison.to_dataframe()
        if not isinstance(frame, pd.DataFrame) or frame.to_dict("records") != list(comparison.to_rows()):
            raise RuntimeError("installed DataFrame conversion did not preserve the comparison row")
    if extra in ("plot", "viz"):
        import matplotlib

        matplotlib.use("Agg")
        from matplotlib import pyplot

        row = dict(case_name="control", status="completed", build_n_completed=2)
        comparison = calm.CampaignComparison(tuple(row), (row,), ({},))
        view = comparison.plot()
        try:
            if view.points.tolist() != [[0.0, 2.0]]:
                raise RuntimeError("Campaign plot changed the retained count")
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
