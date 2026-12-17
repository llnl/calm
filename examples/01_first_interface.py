"""Lesson 1. Build a periodic LiF/Li2O interface without a calculator.

Run python examples/01_first_interface.py from the checkout root.
Read run() from top to bottom. You will select two faces, match their
in-plane cells, then save the search and export one unrelaxed geometry.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

from ase.io import write

# --8<-- [start:first-interface-imports]
from calm import (
    BuildSettings,
    Material,
    SearchSettings,
    generate_surfaces,
    open_project,
    search_interfaces,
    tutorial_structure,
)
# --8<-- [end:first-interface-imports]

from _support import (
    default_work_dir,
    expectation,
    prepare_directory,
    write_run_summary,
)

SEARCH_NAME = "lif-li2o-100"
INTERFACE_PREFIX = "first-interface"


def run(work_dir: Path, *, reset: bool = False) -> dict[str, object]:
    root = prepare_directory(work_dir, reset=reset)
    project_dir = root / "first-interface.calm"
    output_dir = root / "outputs"

    # --8<-- [start:first-interface-materials-surfaces]
    # Start with packaged ASE Atoms. Material.from_ase gives each bulk a CALM identity.
    lif = Material.from_ase(tutorial_structure("lif"))
    li2o = Material.from_ase(tutorial_structure("li2o"))

    # generate_surfaces returns registered terminations. Choose one per side.
    # A-top meets B-bottom here. B-top meets A-bottom across the periodic boundary.
    lif_surface = generate_surfaces(lif, miller=(1, 0, 0), layers=4, vacuum=15.0).one(
        termination_top="LiF", termination_shift=0)
    li2o_surface = generate_surfaces(li2o, miller=(1, 0, 0), layers=4, vacuum=15.0).one(
        termination_bottom="O", termination_shift=1)
    # --8<-- [end:first-interface-materials-surfaces]

    # --8<-- [start:first-interface-search]
    # Match the ordered surfaces. Limit the absolute principal Hencky strains to 0.15.
    # Each returned candidate describes a match you can build.
    search = search_interfaces(
        lif_surface,
        li2o_surface,
        settings=SearchSettings(
            max_principal_strain=0.15,
            max_supercell_index=12,
            max_atoms=1000,
            max_candidates=500,
            mismatch_weight=0.5,
        ),
    )
    if not search.candidates:
        raise RuntimeError(search.summary())
    # --8<-- [end:first-interface-search]

    # --8<-- [start:first-interface-build-export]
    # Keep the highest-ranked match. Building turns that exact match into atoms.
    # The second periodic gap defaults to the same 1.5 Å as the first.
    selected = search.top(1)[0]
    interface = selected.build(
        settings=BuildSettings(
            strain_partition="both",
            alpha=0.5,
            gap=1.5,
            translation=(0.0, 0.0),
        ),
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    name = f"{INTERFACE_PREFIX}_0000"
    # ASE writes the built coordinates. All the science above works without a project.
    write(output_dir / f"{name}.vasp", interface.to_ase(), format="vasp")
    # Save both objects by name. Load the saved interface to report its identity
    # and area in Å² alongside the structure file.
    with open_project(project_dir) as project:
        project.save(search, name=SEARCH_NAME)
        project.save(interface, name=name)
        saved_interface = project.load(name)
    with (output_dir / "interfaces.csv").open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("scientific_id", "stage", "area_A2", "n_atoms"))
        writer.writerow((saved_interface.scientific_id, saved_interface.stage,
                         saved_interface.area_A2, saved_interface.n_atoms))
    # --8<-- [end:first-interface-build-export]

    summary: dict[str, object] = {
        "schema_version": "calm.tutorial_run.v1",
        "tutorial": "first-interface",
        "calculator_required": False,
        "structures": ["lif", "li2o"],
        "project": project_dir.name,
        "search": SEARCH_NAME,
        "candidate_count": len(search.candidates),
        "interface": saved_interface.scientific_id,
        "interface_stage": saved_interface.stage,
        "artifacts": sorted(
            {path.name for path in output_dir.iterdir()} | {"run-summary.json"}
        ),
    }
    write_run_summary(output_dir, summary)

    expected = expectation("first-interface")
    print(f"[tutorial] outcome: {expected['outcome']}")
    print(f"[tutorial] project: {project_dir}")
    print(f"[tutorial] search candidates: {summary['candidate_count']}")
    print(
        f"[tutorial] interface: {summary['interface']} "
        f"({summary['interface_stage']})"
    )
    print(f"Inspect {output_dir / 'first-interface_0000.vasp'}")
    print("Next, compare matches with examples/02_compare_candidates.py")
    return summary


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=default_work_dir("first-interface"),
        help="directory in which CALM creates the tutorial project and outputs",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="delete the chosen work directory and its contents before running",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    run(args.work_dir, reset=args.reset)


if __name__ == "__main__":
    main()
