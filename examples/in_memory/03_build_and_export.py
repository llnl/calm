"""Build the signed diagonal Cu/Ni match and measure both contacts."""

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
    alpha = 0.5
    gap, periodic_gap = 2.1, 2.3  # Å
    translation = (0.2, 0.35)  # fractional in-plane coordinates

    if output.is_file() or (output / "selected").exists():
        raise SystemExit(f"Output already exists at {output / 'selected'}. Set output to a fresh directory.")
    output.mkdir(parents=True, exist_ok=True)

    print("03  Check the periodic interface")
    print(f"    Cu({''.join(map(str, cu_plane))}) / Ni({''.join(map(str, ni_plane))})")
    cu = calm.generate_surfaces(calm.tutorial_structure("cu"), miller=cu_plane, layers=layers).one(
        termination_top="Cu", termination_shift=shift,
    )
    ni = calm.generate_surfaces(calm.tutorial_structure("ni"), miller=ni_plane, layers=layers).one(
        termination_bottom="Ni", termination_shift=shift,
    )
    search = calm.search_interfaces(cu, ni, settings=bounds).require_complete()
    if not search.n_admitted:
        print("No matches. Review the strain and size limits.\n")
        return
    matches = [m for m in search.where(buildable=True, n_atoms=(None, atom_budget))
               if np.array_equal(m.supercell_a, cu_map)
               and np.array_equal(m.supercell_b, ni_map)]
    if len(matches) != 1:
        raise SystemExit("Expected one signed diagonal match. Inspect the maps with python 02_choose_a_match.py")
    chosen = matches[0]

    model = chosen.build(alpha=alpha, gap=gap, periodic_gap=periodic_gap, translation=translation)
    strain = model.strain_state
    if alpha == 0.5 and not np.isclose(strain["E_A_rms"], strain["E_B_rms"], rtol=0, atol=1e-10):
        raise RuntimeError("Check the strain partition between Cu and Ni.")
    atoms = model.to_ase()
    expected = chosen.k_a * cu.n_atoms + chosen.k_b * ni.n_atoms
    if len(atoms) != expected or expected != chosen.n_atoms or not atoms.pbc.all():
        raise RuntimeError("Check the surface repeats and periodic cell.")

    # For these slabs the cell normal is +z. ASE stores the cell vectors as rows.
    a = atoms.positions[model.side_a_indices, 2]
    b = atoms.positions[model.side_b_indices, 2]
    inside = b.min() - a.max()
    boundary = atoms.cell[2, 2] + a.min() - b.max()
    if not np.allclose([inside, boundary], [gap, periodic_gap], atol=1e-10, rtol=0):
        raise RuntimeError("The two measured gaps differ from the build settings.")
    print(f"    Rank {chosen.rank} with the signed diagonal maps")
    print(f"    {len(a)} Cu + {len(b)} Ni = {len(atoms)} atoms")
    print(f"\nRMS Hencky strain at alpha = {model.alpha:g}")
    print(f"  Cu   {strain['E_A_rms']:.5f}      Ni   {strain['E_B_rms']:.5f}")
    print("\nMeasured gaps before relaxation")
    print(f"  Cu top to Ni bottom        {inside:5.2f} Å")
    print(f"  Ni top to next Cu bottom   {boundary:5.2f} Å")
    calm.export(model, output / "selected/POSCAR", metadata="json")
    print(f"\nGeometry   {relpath(output / 'selected/POSCAR')}")
    print(f"Metadata   {relpath(output / 'selected/POSCAR.json')}\n")


if __name__ == "__main__":
    main()
