# Choose a Cu/Ni cell without a project

From `examples/in_memory/` with [CALM installed](../README.md#install-once), run

```bash
python 01_choose_surfaces.py
python 02_choose_a_match.py
python 03_build_and_export.py
python 04_compare_orientations.py
```

Run 01–03 to choose and verify a correspondence, or 04 alone to compare
Pareto fronts. Each script recreates its inputs and writes to a local
`outputs/` directory. For another run, change `output` in `main()` to
`"outputs-2"` or copy the script to a fresh folder. Keep it with the results
as a record of the settings.

## 01 · Which planes meet?

Index Cu(100) on side A and Ni(110) on side B in the supplied conventional
cells. Inspect both faces before choosing shift zero and four stacking
repeats. Only the inspection files (`cu-100/POSCAR`, `ni-110/POSCAR` and
their JSON companions) include 8 Å of vacuum per side. Matching uses
unpadded slabs.

## 02 · Which repeats follow the surface basis?

Inspect `matches.csv` and compare the signed maps printed by the script.
The maximum supercell index is 6 per side. Allow 48 atoms and maximum
absolute principal Hencky strain 0.05. The effective retention cap is 25.
Both admitted matches are retained.

| Observed rank | Atoms | Maximum absolute strain | Lattice distance | Repeats |
| ---: | ---: | ---: | ---: | --- |
| 0 | 28 | 0.03364 | 0.08413 | Mixed basis directions |
| 1 | 28 | 0.03364 | 0.08413 | Signed diagonal |

For this model keep the repeats along the surface basis directions.
Require Cu `[[1, 0], [0, 4]]` and Ni `[[-1, 0], [0, -3]]` after
shortlisting buildable cells of at most 32 atoms. A rank or an overlapping
point on a plot alone cannot identify the correspondence.

## 03 · What is in the periodic cell?

The absolute determinants give four Cu cells and three Ni cells.
Each contains four atoms. Check the 16 Cu and 12 Ni sites in
`selected/POSCAR`. At `alpha=0.5` the two sides share the strain equally.
Translate Ni by (0.2, 0.35) in fractional in-plane coordinates.
The script measures 2.1 Å from Cu top to Ni bottom and 2.3 Å from
Ni top to the next Cu bottom. These are initial separations.

The companion `selected/POSCAR.json` records the exact occurrence and the
zero-based `output_to_source` site permutation. CALM writes geometry only.
It does not run VASP. The [POSCAR readback recipe](../recipes/README.md#verify-a-poscar-after-species-grouping)
demonstrates the mapping on a LiF/Li₂O model where the site order changes.

## 04 · Which planes give the lowest lattice distance within 30 atoms?

Open `outputs/orientations/`. For identical CSV tables without figures,
set `make_plots = False` in lesson 04 before running it.
Each plot shows all retained matches in
its scope. Read the front from left to right to see how much lattice
distance `d_cell` falls as the atom count rises. The dashed line marks
the 30-atom budget. Choose the lowest point on or left of that line.

| Plot | Allowed orientations | Matches | Front occurrences | Choice (atoms, distance) |
| --- | --- | ---: | ---: | --- |
| `one.png` | Cu(100) with Ni(111) | 8 | 3 | 27, 0.207462 |
| `two.png` | Cu(100) with Ni(111) or Ni(110) | 36 | 4 | 21, 0.084128 |
| `all.png` | (100), (110) and (111) on each side | 189 | 6 | 6, 0.071409 |

Each front has three distinct points. The script applies the atom limit
before calling `top(1, by="d_cell", include_ties=True)`. In `front.csv`, filter by `scope`
and `budget_choice`. The first choice is unique. Adding Ni(110) gives
two tied 21-atom correspondences. Allowing all nine ordered pairs gives
four tied six-atom occurrences. Use the Miller indices and occurrence IDs
to distinguish them. Raising the budget to 33 atoms would admit
Cu(100)/Ni(111) at 0.057010. At 39 atoms, Cu(111)/Ni(110) reaches 0.051411.

This separate screen uses three stacking repeats per side. Changing the
repeat count changes the atom cost. The wider limits of index 8 and
maximum absolute principal Hencky strain 0.15 expose more correspondences.
The search allows 1,000 atoms and retains up to 250 matches per pair
before applying the 30-atom decision. Each cut has one termination at
shift zero. Cu stays on side A. The plots describe geometry. Stability
requires separate energy and convergence calculations.

Compare admitted and retained counts in `pairs.csv`. Incomplete or
truncated results stop the comparison. To see a completed search with
zero matches, copy lesson 04 to a fresh folder, change `max_atoms=1000`
to `max_atoms=1` in `bounds` and run `python 04_compare_orientations.py`.
Leave the 30-atom decision budget in place.

The [saved study](../with_project/README.md) follows the four-repeat
28-atom model from lesson 03. See the [manual and downloads](../../sphinx-manual/source/cu-ni.rst).

## Import a bulk and check its axes

Use ASE to read your bulk. Compare the supplied cell with the standardized
conventional and primitive cells before choosing Miller indices.

```python
from ase.io import read
import calm

material = calm.Material.from_ase(read("POSCAR"))
print(material.to_ase().cell, material.conventional_atoms().cell, material.primitive_atoms().cell)
cuts = calm.generate_surfaces(material, miller=(1, 0, 0), layers=4)
for slab in cuts:
    print(slab.termination_shift, slab.termination_bottom, slab.termination_top)
```

ASE stores cell vectors as rows. CALM mathematics uses columns and indexes
the signed normal in the standardized conventional reciprocal basis. Inspect
both terminations and both periodic contacts after changing the sign or
thickness. Equal gaps can have different contact chemistry. Check site
properties separately after generating surfaces. See the [material guide](../../sphinx-manual/source/materials.rst)
and [ionic interface recipe](../recipes/ionic_interface.py).

## Filter first and verify the handoff

In 04, `sweep.candidates().where(k_b=(None, 5))` retains 65 of 189 matches.
Calling `.pareto(scope="collection")` on those 65 yields six occurrences.
Applying the same filter to the original front leaves five.

For two built structures, keep the original order even if a model repeats.

```python
models = [first, second, first]
calm.export(models, "batch", metadata="json")
calm.verify_export("batch", source=models)
```

The zero-based `output_to_source` array maps species-grouped POSCAR rows
to original sites. Changing the filename extension still writes POSCAR.
For Quantum ESPRESSO use ASE's `espresso-in` writer with your own
pseudopotentials, input settings and k-point grid. Check that writer's
atom order independently.
