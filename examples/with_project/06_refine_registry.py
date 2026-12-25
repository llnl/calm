"""Sample relative shifts of the frozen occurrence using ASE EMT."""

from pathlib import Path
from tempfile import TemporaryDirectory

import calm
from _study import (
    REGISTRY, SELECT, START, USE_SCAN, check_alias, checked_scan,
    refinement_directory, require, selected_build, stage,
)


def main() -> None:
    root, output = refinement_directory("06  Sample translations at fixed strain with EMT", "registry/POSCAR")
    require(root, START, SELECT)
    with calm.open_project(root / "cu-ni.calm", create=False) as project:
        built = selected_build(project)
        # Running 05 alone never changes the input. Select its minimum explicitly.
        source = checked_scan(project, built).require_best_interface() if USE_SCAN else built
        print(f"Starting partition   α = {source.alpha:g}")
        # Keep the cell and strain partition fixed. Fractional shifts wrap modulo one.
        table = output / "registry/samples.csv"
        if table.exists() and stage("registry") not in project.names():
            raise SystemExit("Preserving samples without a named registry.")
        registry = project.calculate(source, operation="search_registry", settings=REGISTRY,
                                     name=stage("registry"), reuse=True)
        refined = registry.require_source(source, settings=REGISTRY).require_best_interface()
        if stage("refined") in project.names():
            check_alias(project, stage("refined"), refined)
        else:
            project.save(refined, name=stage("refined"))
        table.parent.mkdir(parents=True, exist_ok=True)
        if table.exists():
            with TemporaryDirectory() as scratch:
                expected = registry.write_table(Path(scratch) / "samples.csv")
                if expected.read_bytes() != table.read_bytes():
                    raise SystemExit("Preserving a different registry table.")
        else:
            registry.write_table(table)
        calm.export(refined, output / "registry/POSCAR", metadata="json", track_in=project)

    rows = registry.to_rows()
    print("Unrelaxed total energy / area (eV/Å²)")
    print(f"Initial        {rows[0]['objective_value']:.6f}")
    print(f"Best sampled   {registry.best_point.objective_value:.6f}")
    x, y = refined.translation
    print(f"Fractional shift   ({x:.5f}, {y:.5f})")
    print("Results   registry/POSCAR and registry/samples.csv\n")


if __name__ == "__main__":
    try:
        main()
    except (calm.ProjectPersistenceError, calm.UnsupportedOperationError) as error:
        raise SystemExit(f"{error} Check the registry settings and saved build.") from None
