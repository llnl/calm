"""Compare finite and exactly closing Li₂O(111) slabs without a calculator."""

from pathlib import Path
import sys

import calm

if __package__:
    from ._support import parse_args, prepare_directory
else:
    from _support import parse_args, prepare_directory


def run(work_dir: Path, *, reset: bool = False) -> None:
    output = prepare_directory(work_dir, reset=reset) / "outputs"
    material = calm.Material.from_ase(calm.tutorial_structure("li2o"))
    miller, thickness = (1, 1, 1), 7.0
    preview = calm.preview_thickness(material, miller=miller, thickness=thickness)
    terminal = sys.stdout.isatty()
    if terminal:
        print(f"Li₂O(111)   minimum span {thickness:.1f} Å")
    else:
        print(f"Li₂O(111) at a minimum atomic span of {thickness:.1f} Å")
    minimum = "Min" if terminal else "Min steps"
    print(f"{'Shift':>5}  {'Top':>5}  {'Bottom':>6}  {minimum}  {'Closing':>7}  {'Shared':>6}")
    for row in preview:
        print(f"{row['termination_shift']:>5}  {row['termination_top']:>5}  "
              f"{row['termination_bottom']:>6}  {row['minimum']['layers']:>{len(minimum)}}  "
              f"{row['exact']['layers']:>7}  {row['generation']['layers']:>6}")

    # Compare the automatic shared size with a deliberate closing size for Li/Li.
    automatic = calm.generate_surfaces(material, miller=miller, thickness=thickness).one(
        termination_shift=1,
    )
    exact = next(row["exact"] for row in preview if row["termination_shift"] == 1)
    if not exact["within_layer_limit"]:
        raise ValueError("The exact parent repeat is too large for this demonstration.")
    closing = calm.generate_surfaces(material, miller=miller, layers=exact["layers"]).one(
        termination_shift=1,
    )
    if not closing.generation["construction"]["parent_bulk_closes"]:
        raise RuntimeError("The explicit closing cut did not close.")
    for name, slab in (("shared", automatic), ("closing", closing)):
        path, = calm.export(slab, output / f"{name}.vasp")
        if terminal:
            print(f"\n{name.capitalize()}   {slab.layers} steps   {slab.n_atoms} atoms")
            print(f"  {slab.thickness:.3f} Å span   {path.name}")
        else:
            print(f"\n{name.capitalize()}: {slab.layers} steps, {slab.n_atoms} atoms, "
                  f"{slab.thickness:.3f} Å atomic span\n  {path}")


if __name__ == "__main__":
    args = parse_args("choose-slab-thickness", __doc__)
    run(args.work_dir, reset=args.reset)
