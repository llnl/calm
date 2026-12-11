"""Construct and export a calculator-free LiF/Li2O interface.

Install CALM with its scientific extras, then run from the repository root
(no Project or database is used):

    SPGLIB_OLD_ERROR_HANDLING=False python -m examples.standalone_first_interface \
        --output first-interface.vasp
"""

from __future__ import annotations

import argparse
from pathlib import Path

from ase.io import write

from calm.bulk.material import Material
from calm.interface.search import search_interfaces
from calm.public.inputs.settings import BuildSettings, SearchSettings
from calm.slab.surface import generate_surfaces
from calm.structure.tutorials import tutorial_structure


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("first-interface.vasp"),
        help="path for the exported ASE structure (default: ./first-interface.vasp)",
    )
    args = parser.parse_args()

    # Package-provided bulk geometries become detached, validated Material values.
    lif = Material.from_ase(tutorial_structure("lif"))
    li2o = Material.from_ase(tutorial_structure("li2o"))

    # Choose the ordered contact faces explicitly: A top LiF, B bottom O.
    surface_a = generate_surfaces(
        lif, miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_top="LiF", termination_shift=0)
    surface_b = generate_surfaces(
        li2o, miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_bottom="O", termination_shift=1)

    search = search_interfaces(
        surface_a,
        surface_b,
        settings=SearchSettings(
            max_principal_strain=0.15,
            max_supercell_index=12,
            max_atoms=1000,
            max_candidates=500,
            mismatch_weight=0.5,
        ),
    )
    if not search.candidates:
        raise RuntimeError("No admitted interface correspondence was found.")

    # Inspect exact stored recipes. Ordinary Python filtering/iteration keeps the
    # user's chosen rank-0 and rank-2 candidates; build() does not reselect them.
    for candidate in search.candidates[:5]:
        print(
            f"rank={candidate.rank} pareto={candidate.is_pareto} "
            f"atoms={candidate.n_atoms_estimate} "
            f"A={candidate.supercell_a.tolist()} "
            f"B={candidate.supercell_b.tolist()}"
        )
    selected_by_rank = {
        candidate.rank: candidate
        for candidate in search.candidates
        if candidate.rank in (0, 2)
    }
    if set(selected_by_rank) != {0, 2}:
        raise RuntimeError("Both requested candidate ranks must be retained.")
    selected = [selected_by_rank[rank] for rank in (0, 2)]

    settings = BuildSettings(alpha=0.5, gap=1.5, vacuum=15.0, translation=(0.0, 0.0))
    built = [candidate.build(settings=settings) for candidate in selected]
    for candidate, interface in zip(selected, built, strict=True):
        assert interface.candidate is candidate
        print(interface)

    # Export one detached ASE structure; all other scientific state remains in
    # memory and no calculator, persistence layer, or project is involved.
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write(args.output, built[0].to_ase(), format="vasp")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
