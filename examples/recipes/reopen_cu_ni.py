"""Recover the Cu/Ni occurrence from a saved search in a fresh process."""

import json

import calm

if __package__:
    from ._support import recipe_output
else:
    from _support import recipe_output


def main() -> None:
    root = recipe_output("cu-ni", "Cu(100)/Ni(111)   Recover the exact saved match")
    study = root / "cu-ni.calm"
    companion = root / "first-interface.vasp.json"
    recovery = (
        "For a separate study, set OUTPUT in _support.py to a fresh directory. "
        "With save_search = True, run\npython build_without_project.py\npython reopen_cu_ni.py"
    )
    if not study.is_dir() or not companion.is_file():
        raise SystemExit(f"Missing cu-ni.calm or first-interface.vasp.json in {root}. {recovery}")
    try:
        original, = json.loads(companion.read_text(encoding="utf-8"))["members"]
        occurrence = original["occurrence_id"]
        geometry = original["scientific_id"]
    except (ValueError, KeyError, TypeError):
        raise SystemExit(f"Expected one interface with both IDs in {companion}. {recovery}")

    # Filter the saved front, then check the exact atom count for each survivor.
    try:
        project = calm.open_project(study, read_only=True)
    except (FileNotFoundError, calm.ProjectPersistenceError) as error:
        raise SystemExit(f"{error}. {recovery}")
    with project:
        if "cu100-ni111" not in project.names():
            raise SystemExit(f"Missing cu100-ni111 in {study}. {recovery}")
        front = project.candidates(search="cu100-ni111").where("is_pareto", "==", True)
        matches = front.where("strain", "<=", 0.09)
        page = matches.page()
        if page.has_more:
            raise SystemExit("The saved shortlist exceeds one page. Check the selected study.")
        shortlist = [project.load(row) for row in page]
    selected = [m for m in shortlist if m.n_atoms <= 30 and m.occurrence_id == occurrence]
    if len(selected) != 1:
        raise SystemExit(f"Expected exactly one qualifying copy of the original occurrence in {study}. {recovery}")
    chosen = selected[0]

    # Repeat the original build settings and verify the geometry before exporting.
    model = chosen.build(alpha=0.5, gap=2.0, periodic_gap=2.2, translation=(0.0, 0.0))
    if model.scientific_id != geometry:
        raise RuntimeError("Check the build settings against the original geometry.")
    if (root / "reopened.vasp").exists() or (root / "reopened.vasp.json").exists():
        raise SystemExit("Reopened output already exists. Use a fresh directory. " + recovery)
    calm.export(model, root / "reopened.vasp", metadata="json")
    print(f"Verified rank {chosen.rank} and {model.n_atoms}-atom build")
    print("Reopened geometry and identity")
    print("  reopened.vasp")
    print("  reopened.vasp.json")


if __name__ == "__main__":
    main()
