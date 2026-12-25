"""Which Cu/Ni orientations minimize lattice distance within a 30-atom budget?"""

from os.path import relpath
from pathlib import Path
from textwrap import fill

import calm


def main() -> None:
    make_plots = True
    if make_plots:
        from matplotlib import pyplot as plt

    output = Path(__file__).resolve().parent / "outputs" / "orientations"
    hkl = [(1, 0, 0), (1, 1, 0), (1, 1, 1)]
    layers = 3
    bounds = calm.SearchSettings(
        max_supercell_index=8, max_principal_strain=0.15, max_atoms=1000, max_candidates=250,
    )
    budget = 30  # Apply after the search to show the cost of larger cells.
    first = (hkl[0], hkl[2])
    fixed_cu = [first, (hkl[0], hkl[1])]

    if output.parent.is_file() or output.exists():
        raise SystemExit(f"Output already exists at {output}. Set output to a fresh directory.")

    print("04  Compare Cu/Ni orientations")
    print(f"    New search with {layers} stacking repeats per side", flush=True)

    # Index the supplied conventional cells. Each cut has one termination at shift zero.
    cu, ni = calm.tutorial_structure("cu"), calm.tutorial_structure("ni")
    sweep = calm.search_orientations(cu, ni, millers_a=hkl, millers_b=hkl, layers=layers, settings=bounds)

    # CALM checks all requested pairs before returning a pooled front.
    rows = sweep.to_rows()
    for row in rows:
        if row["status"] not in ("complete", "empty"):
            print(row)
    pooled = sweep.pareto()
    # A repeat-index limit can exclude a dominating match. Filter before ranking.
    eligible = sweep.candidates().where(k_b=(None, 5))
    print(f"    Ni index ≤ 5: {len(eligible)} matches, {len(eligible.pareto(scope='collection'))} on front")
    output.mkdir(parents=True)
    calm.export(rows, output / "pairs.csv")
    retained = sum(row["n_retained"] for row in rows)
    print(f"    {len(rows)} pairs complete, {retained} matches retained")
    if not pooled:
        print("No matches within bounds. Review the strain")
        print("and atom limits before repeating the search.")
        print(f"Pair counts   {relpath(output / 'pairs.csv')}\n")
        return

    # Name the allowed cuts in each plot. Cu stays on side A.
    planes = {cut: "(" + "".join(map(str, cut)) + ")" for cut in hkl}
    one = f"Cu{planes[first[0]]} / Ni{planes[first[1]]}"
    two = f"Cu{planes[first[0]]} / Ni" + ", ".join(planes[b] for _, b in fixed_cu)
    scopes = [("one", first, one), ("two", fixed_cu, two), ("all", None, f"All {len(rows)} pairs")]
    records = []
    plots = []
    print(f"\nLowest lattice distance within {budget} atoms")
    print("Allowed planes           Atoms     d_cell   Count")
    for name, pairs, label in scopes:
        front = pooled if pairs is None else sweep.pareto(pairs)
        if not front:
            print(f"{label:24} No matches within bounds")
            continue

        # Keep every occurrence at a coincident point, including distinct integer maps.
        choices = front.where(n_atoms=(None, budget)).top(1, by="d_cell", include_ties=True)
        chosen_ids = {match.occurrence_id for match in choices}
        if choices:
            point = choices[0]
            print(f"{label:24} {point.n_atoms:5}   {point.d_cell:8.6f}   {len(choices):4}")
        else:
            print(f"{label:24} Over budget")
        for m in front:
            records.append({
                "scope": name, "cu": m.miller_a, "ni": m.miller_b, "n_atoms": m.n_atoms,
                "d_cell": m.d_cell, "budget_choice": m.occurrence_id in chosen_ids,
                "rank": m.rank, "occurrence_id": m.occurrence_id,
            })

        if make_plots:
            view = sweep.plot(pairs)
            view.axes.axvline(budget, color="0.35", linestyle="--", linewidth=1)
            view.axes.set_xlabel(f"Atom count (dashed line at {budget})")
            # Keep the budget line and custom axis label in the exported view.
            with plt.rc_context({"savefig.dpi": 300}):
                view.export(output / f"{name}.png", full=False)
            plots.append(f"{name}.png")
            plt.close(view.figure)

    calm.export(records, output / "front.csv")
    points = {(m.n_atoms, m.pareto_d_cell_key) for m in pooled}
    print(f"\nPooled front   {len(pooled)} matches at {len(points)} distinct points")
    print("Count includes all matches at the chosen point.")
    print(f"\nResults   {relpath(output)}")
    if plots:
        print(f"  {', '.join(plots)}   in table order")
    print("  front.csv   exact matches and budget choices")
    print("  pairs.csv   search counts by orientation\n")


if __name__ == "__main__":
    try:
        main()
    except calm.UnsupportedOperationError as error:
        raise SystemExit(fill(str(error), width=52)) from None
