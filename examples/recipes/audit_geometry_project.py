"""Freeze a candidate selection, reopen its build, and verify its tracked export."""

from pathlib import Path

from ase.build import bulk

import calm

if __package__:
    from ._support import display_path, parse_args, prepare_directory
else:
    from _support import display_path, parse_args, prepare_directory


def run(work_dir: Path, *, reset: bool = False) -> None:
    root = prepare_directory(work_dir, reset=reset)
    output = root / "outputs"
    project_path = root / "geometry.calm"

    surfaces = [
        calm.generate_surfaces(bulk(symbol, "fcc", a=lattice, cubic=True),
                               miller=(1, 0, 0), layers=2).one()
        for symbol, lattice in (("Ag", 4.09), ("Au", 4.08))
    ]
    search = calm.search_interfaces(*surfaces, max_supercell_index=1)
    with calm.open_project(project_path) as project:
        project.save(search, name="ag-au-search")
        query = (
            project.candidates(search="ag-au-search")
            .where("strain", "<=", 5, unit="%")
            .order_by("strain")
            .limit(1)
        )
        if not query.count():
            raise RuntimeError("No retained match satisfies the five-percent strain limit.")
        picked = project.create_selection("build-order", query)
        row, = picked.page()
        candidate = project.load(row)
        chosen_occurrence = candidate.occurrence_id
        geometry = candidate.build(
            settings=calm.BuildSettings(alpha=0.5, gap=2.4, periodic_gap=3.0),
        )
        project.save(geometry, name="as-built")
        poscar, companion = calm.export(geometry, output / "POSCAR", metadata="json", track_in=project)

    with calm.open_project(project_path, read_only=True) as reader:
        saved = reader.load("as-built")
        fixed = reader.load("build-order")
        original, = fixed.page()
        if (saved.candidate.occurrence_id != chosen_occurrence
                or reader.load(original).occurrence_id != chosen_occurrence):
            raise RuntimeError("Reopened geometry did not use the saved occurrence.")
        lineage = reader.lineage("as-built", direction="upstream")
        # A full manifest includes the tracked external export.
        manifest = reader.export_manifest(output / "study.jsonl.gz")

    report = calm.verify_manifest(manifest)
    print(f"Reopened {saved.n_atoms} atoms · {len(lineage.nodes)} lineage nodes")
    print(f"Manifest: {report['status']}")
    print(f"\nTracked files\n  {display_path(poscar)}\n  {display_path(companion)}\n  {display_path(manifest)}")
    if report["status"] != "match":
        raise RuntimeError("Inspect the manifest's per-item verification checks.")


if __name__ == "__main__":
    args = parse_args("audit-geometry-project", __doc__)
    run(args.work_dir, reset=args.reset)
