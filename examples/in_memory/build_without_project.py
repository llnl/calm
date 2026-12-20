"""Build and export a LiF/Li2O interface without a Project or calculator.

Run in a fresh directory after installing CALM with its science extra.
Use the path to this script from your checkout.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from calm import export, generate_surfaces, search_interfaces, tutorial_structure


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", type=Path, default=Path.cwd())
    output = parser.parse_args().work_dir
    output.mkdir(parents=True, exist_ok=True)

    # Generate slabs from ASE bulk structures and explicitly choose the ordered
    # contact faces of LiF(100) and Li2O(100).
    surface_a = generate_surfaces(
        tutorial_structure("lif"),
        miller=(1, 0, 0),
        layers=4,
    ).one(termination_top="LiF", termination_shift=0)
    surface_b = generate_surfaces(
        tutorial_structure("li2o"),
        miller=(1, 0, 0),
        layers=4,
    ).one(termination_bottom="O", termination_shift=1)

    # Bound the search by strain, supercell size and estimated atom count.
    search = search_interfaces(
        surface_a,
        surface_b,
        max_principal_strain=0.15,
        max_supercell_index=12,
        max_atoms=1000,
        max_candidates=500,
        mismatch_weight=0.5,
    )
    print(search)
    candidate = search.best
    if candidate is None:
        raise RuntimeError(search.summary())
    print("First candidate:", candidate)

    # Set both contact gaps explicitly in the periodic cell.
    interface = candidate.build(
        alpha=0.5,
        gap=1.5,
        periodic_gap=1.5,
        translation=(0.0, 0.0),
    )
    print(interface)
    structure, companion = export(interface, output / "first-interface.vasp", metadata="json")
    print(f"Wrote {structure} and {companion}")


if __name__ == "__main__":
    main()
