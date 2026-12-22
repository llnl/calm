"""Choose a correspondence whose repeats follow the surface basis directions."""

from os.path import relpath
from pathlib import Path

import numpy as np

import calm


def main() -> None:
    output = Path(__file__).resolve().parent / "outputs"
    cu_plane, ni_plane = (1, 0, 0), (1, 1, 0)
    layers = 4
    shift = 0
    bounds = calm.SearchSettings(
        max_supercell_index=6, max_principal_strain=0.05, max_atoms=48, max_candidates=25,
    )
    atom_budget = 32
    cu_map = [[1, 0], [0, 4]]
    ni_map = [[-1, 0], [0, -3]]

    if output.is_file() or (output / "matches.csv").exists():
        raise SystemExit(f"Output already exists at {output / 'matches.csv'}. Set output to a fresh directory.")
    output.mkdir(parents=True, exist_ok=True)

    print("02  Choose the supercell maps")
    print(f"    Cu({''.join(map(str, cu_plane))}) / Ni({''.join(map(str, ni_plane))})")
    cu = calm.generate_surfaces(calm.tutorial_structure("cu"), miller=cu_plane, layers=layers).one(
        termination_top="Cu", termination_shift=shift,
    )
    ni = calm.generate_surfaces(calm.tutorial_structure("ni"), miller=ni_plane, layers=layers).one(
        termination_bottom="Ni", termination_shift=shift,
    )
    search = calm.search_interfaces(cu, ni, settings=bounds).require_complete()
    print(f"    Retained {search.n_retained} of {search.n_admitted} admitted matches")
    if not search.n_admitted:
        print("No matches. Review the strain and size limits.\n")
        return
    search.write_table(output / "matches.csv")

    print("\nPareto front")
    print("Rank   Atoms   Lattice distance   Max |strain|")
    for match in search.pareto:
        print(f"{match.rank:4}   {match.n_atoms:5}   {match.d_cell:16.5f}   {match.max_principal_strain:12.5f}")

    print("\nRank   Cu map               Ni map")
    for match in search.pareto:
        print(f"{match.rank:4}   {str(match.supercell_a.tolist()):18}  {match.supercell_b.tolist()}")

    # A scalar score cannot distinguish the two tied arrangements.
    shortlist = search.where(buildable=True, n_atoms=(None, atom_budget))
    matches = [m for m in shortlist
               if np.array_equal(m.supercell_a, cu_map)
               and np.array_equal(m.supercell_b, ni_map)]
    if len(matches) != 1:
        raise SystemExit("Expected one signed diagonal match. Check the bounds and maps in matches.csv.")
    chosen = matches[0]
    print(f"\nSelected rank {chosen.rank} to keep both repeats aligned")
    print("with the surface basis directions.")
    print(f"All matches   {relpath(output / 'matches.csv')}\n")


if __name__ == "__main__":
    main()
