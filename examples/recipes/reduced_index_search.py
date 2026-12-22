"""Run one reduced-index standalone LiF/Li2O matching example.

Run python reduced_index_search.py from this directory.
Limit the (110) search to index three and inspect the best Pareto matches.
"""

from __future__ import annotations

from calm import SearchSettings, generate_surfaces, search_interfaces, tutorial_structure


def main() -> None:
    print("LiF(110) / Li₂O(110)   Compare maps up to index 3\n")
    lif = generate_surfaces(
        tutorial_structure("lif"), miller=(1, 1, 0), layers=3, vacuum=10.0
    ).one(termination_top="LiF", termination_shift=0)
    li2o = generate_surfaces(
        tutorial_structure("li2o"), miller=(1, 1, 0), layers=3, vacuum=10.0
    ).one(termination_bottom="Li₂O", termination_shift=0)

    result = search_interfaces(
        lif,
        li2o,
        settings=SearchSettings(
            max_principal_strain=0.10,
            max_supercell_index=3,
            max_atoms=1000,
            max_candidates=1_000_000,
            mismatch_weight=0.5,
        ),
    )
    print(f"Admitted {result.n_admitted}   retained {result.n_retained}")
    print(f"Complete {result.complete}   truncated {result.truncated}")
    if not result:
        print("No retained matches. Check the strain and index limits.")
        return

    selected = result.candidates.where(is_pareto=True).top(3, by="score")
    print("\nInteger maps for the first Pareto matches")
    for candidate in selected:
        print(f"Rank {candidate.rank}   {candidate.n_atoms} atoms   d_cell {candidate.d_cell:.5f}")
        print("LiF ", candidate.supercell_a.tolist())
        print("Li₂O", candidate.supercell_b.tolist())


if __name__ == "__main__":
    main()
