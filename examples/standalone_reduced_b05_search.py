"""Run one reduced-index standalone LiF/Li2O matching example.

The six explicit termination selections used for the nine-pair M02d reduced
qualification are recorded in ``tests/fixtures/material/m02d_reduced_b05.json``.
This example demonstrates one ordered pair; it does not run the full B05 bounds.
"""

from __future__ import annotations

from calm.interface.search import search_interfaces
from calm.public.inputs.settings import SearchSettings
from calm.structure.tutorials import tutorial_structure
from calm.slab.surface import generate_surfaces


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
    print(result)
    print(
        f"Accepted descriptions={result.n_accepted_correspondences}; "
        f"admitted={result.n_admitted}; retained={result.n_retained}; "
        f"complete={result.complete}; truncated={result.truncated}"
    )

    selected = result.candidates.where(is_pareto=True).top(3, by="score")
    for candidate in selected:
        print(
            f"rank={candidate.rank}, maps=({candidate.supercell_a.tolist()}, "
            f"{candidate.supercell_b.tolist()}), score={candidate.score:.12g}, "
            f"d_cell={candidate.d_cell:.12g}, atoms={candidate.n_atoms_estimate}, "
            f"Pareto={candidate.is_pareto}, id={candidate.scientific_id}"
        )


if __name__ == "__main__":
    main()
