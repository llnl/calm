"""Build and export a LiF/Li2O interface without a Project or calculator.

Run from the repository root (after installing CALM's scientific dependencies):

    SPGLIB_OLD_ERROR_HANDLING=False python -m examples.standalone_first_interface
"""

from __future__ import annotations

from ase.io import write

from calm.interface.search import search_interfaces
from calm.slab.surface import generate_surfaces
from calm.structure.tutorials import tutorial_structure


def main() -> None:
    # Generate slabs from ASE bulk structures and explicitly choose the ordered
    # contact faces used by the B01 LiF(100)/Li2O(100) calculation.
    surface_a = generate_surfaces(
        tutorial_structure("lif"),
        miller=(1, 0, 0),
        layers=4,
        vacuum=15.0,
    ).one(termination_top="LiF", termination_shift=0)
    surface_b = generate_surfaces(
        tutorial_structure("li2o"),
        miller=(1, 0, 0),
        layers=4,
        vacuum=15.0,
    ).one(termination_bottom="O", termination_shift=1)

    # These limits and weighting reproduce the B01 standalone match search.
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
    print("First candidate:", search.candidates[0])

    # Build the selected first candidate with the B01 construction coordinates.
    interface = search.candidates[0].build(
        alpha=0.5,
        gap=1.5,
        periodic_gap=1.5,
        translation=(0.0, 0.0),
    )
    print(interface)
    write("first-interface.vasp", interface.to_ase(), format="vasp")
    print("Wrote first-interface.vasp")


if __name__ == "__main__":
    main()
