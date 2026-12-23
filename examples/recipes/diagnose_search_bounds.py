"""Compare admission and retention for the hexagonal Mg and ZnO basal nets."""

from pathlib import Path
import sys

from ase.build import bulk
from ase.geometry import find_mic

import calm

if __package__:
    from ._support import display_path, prepare_directory, recipe_output
else:
    from _support import display_path, prepare_directory, recipe_output


def run(work_dir: Path) -> None:
    output = prepare_directory(work_dir)
    # Illustrative lattice parameters in Å. These are geometric models,
    # not a calculation of the stability of Mg on polar ZnO.
    magnesium = bulk("Mg", "hcp", a=3.209, c=5.211)
    zinc_oxide = bulk("ZnO", "wurtzite", a=3.250, c=5.207, u=0.382)
    surface_a = calm.generate_surfaces(magnesium, miller=(0, 0, 1), layers=2).one()
    surface_b = calm.generate_surfaces(zinc_oxide, miller=(0, 0, 1), layers=2).one(
        termination_bottom="O", termination_shift=0,
    )
    cases = (
        ("Tight mismatch", 0.01, 5),
        ("No retention", 0.035, 0),
        ("One retained", 0.035, 1),
        ("All retained", 0.035, 5),
    )
    terminal = sys.stdout.isatty()
    print("Log mismatch precedes strain partition.")
    if terminal:
        print(f"{'Case':<15} {'Log max':>7} {'Ret cap':>7} {'Admit':>5} {'Keep':>4}")
    else:
        print(f"{'Case':<16}  {'Log max':>7}  {'Ret cap':>7}  "
              f"{'Admitted':>8}  {'Retained':>8}  {'Complete':>8}")
    for name, mismatch, cap in cases:
        settings = calm.SearchSettings(
            max_supercell_index=1, max_principal_strain=mismatch, max_candidates=cap,
        )
        try:
            search = calm.search_interfaces(surface_a, surface_b, settings=settings)
        except calm.IncompleteSearchError as exc:
            print(f"{name:<16}  incomplete: {exc}")
            raise
        if terminal:
            print(f"{name:<15} {mismatch:7.3f} {cap:7} {search.n_admitted:5} {search.n_retained:4}")
        else:
            print(f"{name:<16}  {mismatch:>7.3f}  {cap:>7}  "
                  f"{search.n_admitted:>8}  {search.n_retained:>8}  {str(search.complete):>8}")

    # Rank and Pareto membership come from the last completed search,
    # not a new calculation on a subset of rows.
    rows = search.top(5).to_rows()
    print(f"\n{'Rank':>4}  {'Atoms':>5}  {'Max log mismatch':>16}  {'Pareto':>6}")
    for row in rows:
        print(f"{row['rank']:>4}  {row['n_atoms_estimate']:>5}  "
              f"{row['max_principal_strain']:>16.5f}  {str(row['is_pareto']):>6}")
    for label, slab in (("Mg", surface_a), ("ZnO", surface_b)):
        a, b, _, _, _, angle = slab.to_ase().cell.cellpar()
        print(f"{label}  {a:.3f} × {b:.3f} Å  {angle:.1f}°  {slab.n_atoms} atoms")
    for match in search:
        print(f"Rank {match.rank}  ZnO columns {match.supercell_b.T.tolist()}")

    # Widen the index bound while keeping the mismatch limit and retention cap fixed.
    # Preserve the original two-row table for comparing the tied correspondences.
    for budget in (1000, 80):
        wider = calm.search_interfaces(
            surface_a, surface_b, max_supercell_index=8, max_principal_strain=0.035,
            max_candidates=5, max_atoms=budget,
        )
        print(f"Index 8, at most {budget} atoms, {wider.n_admitted} admitted")
        if terminal:
            print(f"{'A × B':>6}  {'Atoms':>5}  {'Max log mismatch':>16}  {'Pareto':>6}")
        for match in wider:
            if terminal:
                print(f" {match.k_a} × {match.k_b}  {match.n_atoms:5}  {match.max_principal_strain:16.5f}  "
                      f"{str(match.is_pareto):>6}")
            else:
                print(f"  {match.k_a} × {match.k_b} indices, {match.n_atoms_estimate} atoms, "
                      f"max log mismatch {match.max_principal_strain:.5f}, Pareto {match.is_pareto}")

    destination = output / "retained-matches.csv"
    search.write_table(destination)
    print(f"\nWrote {display_path(destination)}")
    compare_contacts(search, output)


def compare_contacts(search: calm.InterfaceSearchResult, output: Path) -> None:
    """Compare the two index-one geometries at one common build setting."""
    pairings = []
    for candidate in search:
        interface = candidate.build(alpha=0.5, gap=2.0, periodic_gap=2.0, translation=(0, 0))
        atoms = interface.to_ase()
        magnesium = atoms[interface.side_a_indices]
        zinc_oxide = atoms[interface.side_b_indices]
        # Each outer plane has one atom in this index-one example.
        mg_top = max(magnesium, key=lambda site: site.z)
        mg_bottom = min(magnesium, key=lambda site: site.z)
        oxygen = min(zinc_oxide, key=lambda site: site.z)
        zinc = max(zinc_oxide, key=lambda site: site.z)
        inside_offset = oxygen.position - mg_top.position
        boundary_offset = mg_bottom.position + atoms.cell[2] - zinc.position
        _, inside_xy = find_mic([*inside_offset[:2], 0.0], atoms.cell, pbc=(True, True, False))
        _, boundary_xy = find_mic([*boundary_offset[:2], 0.0], atoms.cell, pbc=(True, True, False))
        if sys.stdout.isatty():
            print(f"\nRank {candidate.rank}   gap / lateral offset")
            print(f"  Mg to O   {inside_offset[2]:.3f} / {inside_xy:.3f} Å")
            print(f"  Zn to Mg  {boundary_offset[2]:.3f} / {boundary_xy:.3f} Å")
        else:
            print(f"\n{candidate.occurrence_id}")
            print(f"  Mg top to O bottom: gap {inside_offset[2]:.3f} Å, lateral offset {inside_xy:.3f} Å")
            print(f"  Zn top to next Mg bottom: gap {boundary_offset[2]:.3f} Å, "
                  f"lateral offset {boundary_xy:.3f} Å")
        pairings.append((inside_xy < 1e-6, interface))

    # Choose the stated geometric target, oxygen atop Mg at the inner contact.
    # Keep the hollow pairing for comparison at these same build settings.
    if sorted(atop for atop, _ in pairings) != [False, True]:
        raise RuntimeError("Expected one atop and one alternative pairing.")
    for atop, interface in pairings:
        label = "selected-atop" if atop else "alternative-hollow"
        structure, companion = calm.export(interface, output / f"{label}.vasp", metadata="json")
        if sys.stdout.isatty():
            print(f"Wrote {structure.name} + JSON")
        else:
            print(f"Wrote {structure} and {companion}")


if __name__ == "__main__":
    directory = recipe_output("diagnose-search-bounds", "Mg/ZnO   Compare admission and retention")
    run(directory)
