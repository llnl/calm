"""Inspect both faces of four-repeat Cu(100) and Ni(110) slabs."""

from os.path import relpath
from pathlib import Path

# To import your own cell, see README.md and ../recipes/ionic_interface.py.
import calm


def main() -> None:
    output = Path(__file__).resolve().parent / "outputs"
    surfaces = [("cu", (1, 0, 0), "cu-100"), ("ni", (1, 1, 0), "ni-110")]
    layers = 4
    shift = 0
    vacuum = 8.0  # Å per side for inspection only

    if output.is_file() or any((output / folder).exists() for _, _, folder in surfaces):
        raise SystemExit(f"A slab output already exists in {output}. Set output to a fresh directory.")
    output.mkdir(parents=True, exist_ok=True)

    print("01  Inspect the surfaces before matching")
    print(f"    {layers} repeats per slab, {vacuum:g} Å vacuum per side\n")
    print("Surface   Shift   Bottom   Top   Atoms")
    for name, miller, folder in surfaces:
        bulk = calm.tutorial_structure(name)
        # Index the supplied conventional cells. Inspect all cuts before selecting one.
        cuts = calm.generate_surfaces(bulk, miller=miller, layers=layers)
        label = f"{name.title()}({''.join(map(str, miller))})"
        for cut in cuts:
            print(f"{label:9} {cut.termination_shift:5}   {cut.termination_bottom:6}   "
                  f"{cut.termination_top:3}   {cut.n_atoms:5}")
        selected = cuts.one(termination_shift=shift)

        # Prepare a separate slab with extra vacuum on each side for inspection.
        padded = calm.generate_surfaces(bulk, miller=miller, layers=layers, vacuum=vacuum)
        slab = padded.one(termination_shift=selected.termination_shift)
        calm.export(slab, output / folder / "POSCAR", metadata="json")

    print(f"\nUse shift {shift} on both sides, Cu top to Ni bottom.")
    print("Only the inspection copies include vacuum.")
    for _, _, folder in surfaces:
        print(f"  {relpath(output / folder / 'POSCAR')}")
    print()


if __name__ == "__main__":
    main()
