# Build your first interface

<p class="calm-lede">Build a periodic LiF(100)/Li₂O(100) bicrystal, export it as a VASP POSCAR and inspect its two chemically distinct contacts.</p>

Each slab has two faces. Inside the cell, the top of LiF meets the
bottom of Li₂O. Across the periodic boundary, the top of Li₂O meets
the bottom of the next LiF slab. Choosing a cut fixes which atoms
each face exposes, so the choice affects both contacts.

In this **unrelaxed 88-atom model**, LiF faces oxygen inside the cell
and lithium across the boundary. Both gaps start at 1.5 Å.

<figure class="calm-figure" markdown>

[![Stacking from left to right. LiF touches oxygen in the cell interior. A lithium plane faces the next LiF slab across the periodic boundary. Both gaps are 1.5 Å.](../assets/figures/tutorials/first-interface-contacts.svg)](../assets/figures/tutorials/first-interface-contacts.svg)
  <figcaption>Read from left to right along the stacking normal. Each symbol represents a column of atoms viewed along the second in-plane vector. The pale LiF plane belongs to the next repeat and shows the second contact with the lithium plane.</figcaption>
</figure>

## Run the example

The script builds and exports the structure without a calculator, then
saves the search and the model for later inspection. Follow the
[installation guide](../install.md) for the `science` and `project` dependencies.
Check the imports in your active environment.

```bash
python -c "import calm, ase, spglib, sqlalchemy"
```

CALM includes the input structures. The script lives in the source checkout, so run the command from its root.

Choose a fresh work directory for each run. The optional `--reset` flag removes the entire selected directory.

```bash
python examples/01_first_interface.py \
  --work-dir examples/work/first-interface
```

CALM starts quiet. At the bottom of the script, `calm.set_verbosity("summary")`
turns on feedback for the run. Follow the steps from surface generation
to the two project saves on standard error. Check both gaps on the
`Build` line. Elapsed times vary.

```text
Build        Rank 0 · 88 atoms · 42.49 Å² · initial A/B gap 1.5 Å · periodic B/A gap 1.5 Å · 0.00 s
```

## Load the tutorial structures

Read `run()` in `examples/01_first_interface.py` from top to bottom.
The script uses `import calm`. To try the excerpts in a notebook, start
with an empty directory for your own files.

```python
from pathlib import Path
import calm

root = Path("my-first-interface")
(root / "outputs").mkdir(parents=True)
```

For the same feedback in a notebook, call `calm.set_verbosity("summary")`
after importing CALM. Switch back with `calm.set_verbosity("quiet")` or
[enable progress for a single block](../use/searches.md#follow-a-calculation).

```python
--8<-- "examples/01_first_interface.py:first-interface-inputs"
```

Each call to `calm.tutorial_structure()` returns a fresh ASE `Atoms`
object. Pass these bulk crystals directly to `calm.generate_surfaces()`.

## Choose which planes touch

Choose the oxygen face of Li₂O for the contact inside the cell.
For this slab thickness, that leaves a lithium plane on the opposite face.

```python
--8<-- "examples/01_first_interface.py:first-interface-materials-surfaces"
```

`generate_surfaces()` returns a `SurfaceCollection`. Each call to `.one(...)`
selects a whole slab, including both of its faces. The shifts are `0` for
LiF (A) and `1` for Li₂O (B).

| Location | Faces that meet |
|---|---|
| Inside the cell | The LiF top face of A meets the oxygen layer on the bottom of B. |
| Across the periodic boundary | The lithium layer on top of B meets the LiF bottom face of the next copy of A. |

CALM does not infer which termination is physically correct.

## Search for bounded coherent matches

```python
--8<-- "examples/01_first_interface.py:first-interface-search"
```

A limit on the number of returned candidates does not shorten the enumeration.

| Setting | Role in this tutorial |
|---|---|
| `max_principal_strain=0.15` | Rejects candidates whose largest absolute principal Hencky strain exceeds 0.15. |
| `max_supercell_index=12` | Limits the surface-supercell enumeration. |
| `max_atoms=1000` | Rejects candidate interfaces estimated to exceed 1000 atoms. |
| `max_candidates=500` | Caps the number of retained candidates. |

`search.best` returns the first ranked candidate, or `None` if there are
no matches. Here 60 matches pass the limits. The
[animated construction](../understand/index.md) shows why five LiF
surface cells match four Li₂O cells.

These bounds are deliberately permissive enough for a first run. They are not recommended settings for every material pair.

## Build and export one candidate

```python
--8<-- "examples/01_first_interface.py:first-interface-build-export"
```

Omitting `vacuum` from `generate_surfaces()` adds no padding. The resulting bicrystal has **1.5 Å spacing at both interfaces** because `periodic_gap` defaults to `gap`.

With the default `strain_partition="both"`, `alpha=0.5` selects the geometric midpoint of the strain-partition path. The translation `(0.0, 0.0)` leaves the in-plane registry unshifted.

`calm.export()` writes the unrelaxed structure as a VASP POSCAR.
The writer groups atoms by species. The companion JSON records the
candidate and maps each exported atom back to its index in the interface.

## Save the match and the structure

The search, build and export work without a database. Save both objects
if you want to revisit the other matches or recover the exact structure.

```python
--8<-- "examples/01_first_interface.py:first-interface-save"
```

## Inspect the result

Open `first-interface_0000.vasp` in an atom viewer. Repeat the structure
twice along the third cell vector so you can see the contact at the boundary.
Compare the outermost planes of the two slabs with the side view above.

```text
examples/work/first-interface/
├── first-interface.calm/
└── outputs/
    ├── first-interface_0000.vasp
    ├── first-interface_0000.vasp.json
    ├── interfaces.csv
    └── run-summary.json
```

The final line on standard output gives the stage of the reloaded
structure and the path to its VASP file. Reopen the script's project in
a new Python session to recover the same structure without repeating the search.

```python
import calm

with calm.open_project("examples/work/first-interface/first-interface.calm", read_only=True) as project:
    saved = project.load("first-interface_0000")
    print(saved.stage, saved.n_atoms, round(saved.area_A2, 2))
```

The stage is `built`. Check the atom count and area against `interfaces.csv`.

```text
built 88 42.49
```

The area is in Å². One LiF slab cell has 8 atoms and one Li₂O slab cell
has 12. Check the total by counting the copies in the selected match,
\(5 \times 8 + 4 \times 12 = 88\).

## What the match tells you

Geometric feasibility tells you that both slabs fit in the cell under the
chosen strain limit. To assess stability, compare terminations and registries
with a suitable potential and consistent energy references. In particular,
the two contacts here have different outermost planes, so a cell energy
alone cannot resolve the contribution from each contact.

**Try one change.** Rebuild `search.best` with `gap=2.0` in your notebook.
Check `interface.gap` and `interface.periodic_gap` on the new model. Each
gap grows by 0.5 Å, so the cell height grows by 1 Å. The atom count and
in-plane area stay the same. To investigate a thicker slab instead,
[preview the available thicknesses](../use/surfaces.md#preview-thickness-before-building).

[Compare candidates](compare-candidates.md) to investigate how much strain you could save by allowing more atoms.
