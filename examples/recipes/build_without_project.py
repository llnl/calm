"""Which Cu(100)/Ni(111) match fits 30 atoms and 0.09 maximum strain?"""

import argparse
from os.path import relpath
from pathlib import Path

import calm


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", type=Path, default=Path(__file__).resolve().parents[1] / "work/cu-ni")
    parser.add_argument("--save", action="store_true", help="also save the search for reopening")
    args = parser.parse_args()
    output = args.work_dir
    if output.exists() and any(output.iterdir()):
        parser.error("Choose a fresh --work-dir, for example --work-dir ../work/cu-ni-2")
    output.mkdir(parents=True, exist_ok=True)

    # Index the supplied bulk cells. Use three stacking repeats on each side.
    cu = calm.generate_surfaces(calm.tutorial_structure("cu"), miller=(1, 0, 0), layers=3).one(
        termination_top="Cu", termination_shift=0,
    )
    ni = calm.generate_surfaces(calm.tutorial_structure("ni"), miller=(1, 1, 1), layers=3).one(
        termination_bottom="Ni", termination_shift=0,
    )

    # Search more widely than the build budget so we can see the trade-off.
    search = calm.search_interfaces(
        cu, ni, max_supercell_index=8, max_principal_strain=0.15, max_atoms=1000, max_candidates=250,
    ).require_complete()
    print(f"Cu(100) / Ni(111)   {len(search)} matches")
    print("Rank  Atoms   d_cell  Max |strain|")
    for match in search.pareto:
        print(f"{match.rank:4}  {match.n_atoms:5}  {match.d_cell:7.4f}  {match.max_principal_strain:12.4f}")

    # Apply both budgets to the original front. Keep the exact occurrence.
    shortlist = [m for m in search.pareto if m.n_atoms <= 30 and m.max_principal_strain <= 0.09]
    if len(shortlist) != 1:
        raise RuntimeError(f"Inspect the front before choosing among {len(shortlist)} qualifying matches.")
    chosen = shortlist[0]
    model = chosen.build(alpha=0.5, gap=2.0, periodic_gap=2.2, translation=(0.0, 0.0))
    inside, boundary = model.characterize()["contacts"]
    print(f"\nBuilt rank {chosen.rank}   {model.n_atoms} atoms")
    print(f"Inside    {inside[0]} top / {inside[1]} bottom  {model.gap} Å")
    print(f"Periodic  {boundary[0]} top / {boundary[1]} bottom  {model.periodic_gap} Å")
    calm.export(model, output / "first-interface.vasp", metadata="json")
    print(f"\nOutput   {relpath(output)}")
    print("  first-interface.vasp")
    print("  first-interface.vasp.json")

    if args.save:
        with calm.open_project(output / "cu-ni.calm") as project:
            project.save(search, name="cu100-ni111")
        print("  cu-ni.calm   search cu100-ni111")


if __name__ == "__main__":
    main()
