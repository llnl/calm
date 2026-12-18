"""Distinguish no admissible match from an admitted match not retained."""

from pathlib import Path

from ase.build import bulk

import calm
from examples._support import parse_args, prepare_directory


def run(work_dir: Path, *, reset: bool = False) -> None:
    output = prepare_directory(work_dir, reset=reset) / "outputs"
    # Illustrative lattice parameters in Å. These are geometric models,
    # not a calculation of the stability of Mg on polar ZnO.
    magnesium = bulk("Mg", "hcp", a=3.209, c=5.211)
    zinc_oxide = bulk("ZnO", "wurtzite", a=3.250, c=5.207, u=0.382)
    surface_a = calm.generate_surfaces(magnesium, miller=(0, 0, 1), layers=2).one()
    surface_b = calm.generate_surfaces(zinc_oxide, miller=(0, 0, 1), layers=2).one(
        termination_bottom="O", termination_shift=0,
    )
    cases = (
        ("Tight strain", 0.01, 5),
        ("No retention", 0.035, 0),
        ("One retained", 0.035, 1),
        ("All retained", 0.035, 5),
    )
    print(f"{'Case':<16}  {'Strain':>6}  {'Cap':>3}  "
          f"{'Admitted':>8}  {'Retained':>8}  {'Complete':>8}")
    for name, strain, cap in cases:
        settings = calm.SearchSettings(
            max_supercell_index=1, max_principal_strain=strain, max_candidates=cap,
        )
        try:
            search = calm.search_interfaces(surface_a, surface_b, settings=settings)
        except calm.IncompleteSearchError as exc:
            print(f"{name:<16}  incomplete: {exc}")
            raise
        print(f"{name:<16}  {strain:>6.3f}  {cap:>3}  "
              f"{search.n_admitted:>8}  {search.n_retained:>8}  {str(search.complete):>8}")

    # Rank and Pareto membership come from the last completed search,
    # not a new calculation on a subset of rows.
    rows = search.top(5).to_rows()
    print(f"\n{'Rank':>4}  {'Atoms':>5}  {'Max strain':>10}  {'Pareto':>6}")
    for row in rows:
        print(f"{row['rank']:>4}  {row['n_atoms_estimate']:>5}  "
              f"{row['max_principal_strain']:>10.5f}  {str(row['is_pareto']):>6}")
    destination = output / "retained-matches.csv"
    search.write_table(destination)
    print(f"\nWrote {destination}")


if __name__ == "__main__":
    args = parse_args("diagnose-search-bounds", __doc__)
    run(args.work_dir, reset=args.reset)
