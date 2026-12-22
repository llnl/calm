"""Sample relative shifts of the frozen occurrence using ASE EMT."""

import calm
from _study import SELECT, START, require, work_directory


def main() -> None:
    root = work_directory("05  Sample translations at fixed strain with EMT", "registry")
    steps, translation_step, seed = 16, 0.08, 20260801
    require(root, START, SELECT)
    with calm.open_project(root / "cu-ni.calm", create=False) as project:
        chosen = project.load("pick").one()
        built = project.load("built")
        if chosen.occurrence_id != built.candidate.occurrence_id:
            raise SystemExit("The saved selection and initial geometry disagree.")

        # Keep the cell and strain partition fixed. Fractional shifts wrap modulo one.
        with project.record():
            registry = calm.search_registry(built, potential=project.potential, steps=steps,
                                            translation_step=translation_step, seed=seed)
        refined = registry.require_best_interface()
        project.save(registry, name="registry")
        project.save(refined, name="refined")
        (root / "registry").mkdir()
        registry.write_table(root / "registry/samples.csv")
        calm.export(refined, root / "registry/POSCAR", metadata="json", track_in=project)

    rows = registry.to_rows()
    print("Unrelaxed total energy / area (eV/Å²)")
    print(f"Initial        {rows[0]['objective_value']:.6f}")
    print(f"Best sampled   {registry.best_point.objective_value:.6f}")
    x, y = refined.translation
    print(f"Fractional shift   ({x:.5f}, {y:.5f})")
    print("Results   registry/POSCAR and registry/samples.csv\n")


if __name__ == "__main__":
    main()
