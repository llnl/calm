"""Sample relative shifts of the frozen occurrence using ASE EMT."""

import calm
from _study import (
    REGISTRY, SELECT, START, USE_SCAN, check_alias, checked_scan,
    refinement_directory, require, selected_build, stage,
)


def main() -> None:
    root, output = refinement_directory("06  Sample translations at fixed strain with EMT", "registry")
    require(root, START, SELECT)
    with calm.open_project(root / "cu-ni.calm", create=False) as project:
        built = selected_build(project)
        # Running 05 alone never changes the input. Select its minimum explicitly.
        source = checked_scan(project, built).require_best_interface() if USE_SCAN else built
        print(f"Starting partition   α = {source.alpha:g}")
        # Keep the cell and strain partition fixed. Fractional shifts wrap modulo one.
        registry = project.calculate(source, operation="search_registry", settings=REGISTRY,
                                     name=stage("registry"), reuse=True)
        refined = registry.require_source(source, settings=REGISTRY).require_best_interface()
        if stage("refined") in project.names():
            check_alias(project, stage("refined"), refined)
        else:
            project.save(refined, name=stage("refined"))
        (output / "registry").mkdir(parents=True)
        registry.write_table(output / "registry/samples.csv")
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
