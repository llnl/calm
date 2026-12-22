"""Run one reduced-index standalone LiF/Li2O matching example.

Run python reduced_index_search.py from this directory.
Limit the (110) search to index three and inspect the best Pareto matches.
"""

from __future__ import annotations

import sys

from calm import SearchSettings, generate_surfaces, search_interfaces, tutorial_structure


def main() -> None:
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
    if sys.stdout.isatty():
        print(f"Admitted {result.n_admitted}   retained {result.n_retained}")
        print(f"Complete {result.complete}   truncated {result.truncated}")
    else:
        print(result)
        print(
            f"Accepted descriptions={result.n_accepted_correspondences}; "
            f"admitted={result.n_admitted}; retained={result.n_retained}; "
            f"complete={result.complete}; truncated={result.truncated}"
        )

    selected = result.candidates.where(is_pareto=True).top(3, by="score")
    for candidate in selected:
        if sys.stdout.isatty():
            print(f"\nRank {candidate.rank}   {candidate.n_atoms} atoms   d_cell {candidate.d_cell:.5f}")
            print("A", candidate.supercell_a.tolist())
            print("B", candidate.supercell_b.tolist())
            continue
        print(
            f"rank={candidate.rank}, maps=({candidate.supercell_a.tolist()}, "
            f"{candidate.supercell_b.tolist()}), score={candidate.score:.12g}, "
            f"d_cell={candidate.d_cell:.12g}, atoms={candidate.n_atoms_estimate}, "
            f"Pareto={candidate.is_pareto}, id={candidate.scientific_id}"
        )


if __name__ == "__main__":
    main()
