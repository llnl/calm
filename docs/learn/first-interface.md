# Build your first interface

<p class="calm-lede">Build a periodic LiF(100)/Li₂O(100) bicrystal, export it as a VASP POSCAR and inspect its two chemically distinct contacts.</p>

Each slab has two faces. Inside the cell, the top of LiF meets the
bottom of Li₂O. Across the periodic boundary, the top of Li₂O meets
the bottom of the next LiF slab. Choosing a cut fixes which atoms
each face exposes, so the choice affects both contacts.

In this **unrelaxed 88-atom model**, LiF faces oxygen inside the cell
and lithium across the boundary. Both gaps start at 1.5 Å.

<figure class="calm-figure" markdown>

[![A wireframe encloses a 40-atom LiF slab below a 48-atom Li₂O slab. Oxygen faces LiF at the interior contact. Lithium terminates the top of the oxide.](../assets/figures/tutorials/first-interface-cell.svg)](../assets/figures/tutorials/first-interface-cell.svg)
  <figcaption>ASE view of the unrelaxed model. The wireframe outlines one periodic cell. Sphere sizes distinguish the species. The stacking direction points up.</figcaption>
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
python examples/with_project/01_first_interface.py \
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

Read `run()` in `examples/with_project/01_first_interface.py` from top to bottom.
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
--8<-- "examples/with_project/01_first_interface.py:first-interface-inputs"
```

Each call to `calm.tutorial_structure()` returns a fresh ASE `Atoms`
object. Check the cubic cells before cutting. The script prints
`F4Li4` with edge 4.0834 Å and `Li8O4` with edge 4.6537 Å. Each contains
four formula units. These spacings set the mismatch for this example.

## Choose which planes touch

The signed Miller indices refer to the standardized conventional cell.
Here `(1, 0, 0)` points the surface normal along positive [100].
Reversing all signs reverses the normal. The top face is on the
positive side.

CALM turns [100] onto Cartesian +z and a [chosen shortest translation](../understand/surface-models.md#rotate-the-slab-without-straining-it) onto +x. After matching, another crystal direction can lie along +x. Check both faces when comparing [termination shifts](../understand/surface-models.md#distinct-terminations).

Set `layers=4` for four stacking steps in each crystal.
That gives four atomic planes in LiF and eight in Li₂O.

Choose the oxygen face of Li₂O for the contact inside the cell.
For this slab thickness, that leaves a lithium plane on the opposite face.

```python
--8<-- "examples/with_project/01_first_interface.py:first-interface-materials-surfaces"
```

`generate_surfaces()` returns a `SurfaceCollection`. Each call to `.one(...)`
selects a whole slab, including both of its faces. The shifts are `0` for
LiF (A) and `1` for Li₂O (B). These numbers label cuts in the stacking
sequence. Check both faces in the output. The label Li₂ counts the two Li
sites per primitive surface cell in the outermost plane.

```text
(1, 0, 0) bottom LiF top LiF
(1, 0, 0) bottom O top Li₂
```

| Location | Faces that meet |
|---|---|
| Inside the cell | The LiF top face of A meets the oxygen layer on the bottom of B. |
| Across the periodic boundary | The lithium layer on top of B meets the LiF bottom face of the next copy of A. |

<figure class="calm-figure" markdown>

[![Side views at equal scale. O above LiF inside the cell, and the next LiF above Li across the boundary. Both gaps measure 1.5 Å.](../assets/figures/tutorials/first-interface-contacts.svg)](../assets/figures/tutorials/first-interface-contacts.svg)
  <figcaption>The stacking normal points up. Each view shows the two nearest planes on each side of a gap, projected along the second in-plane vector. A symbol can represent several atoms in a column.</figcaption>
</figure>

CALM does not infer which termination is physically correct.

## Search for bounded coherent matches

At this point the cuts and terminations are fixed, but the two slabs
still have different in-plane spacings. The search compares pairs of
integer repeats of those slabs. It does not move the atoms or decide
which termination is preferred.

Set the mismatch limit on the **unstrained** cells. A principal Hencky
strain is the natural logarithm of a principal stretch. CALM tests the
largest absolute value in the plane, a dimensionless measure. In this
example the limits are broad enough to keep a small, strongly mismatched
pair for comparison with the larger model.

```python
--8<-- "examples/with_project/01_first_interface.py:first-interface-search"
```

A limit on the number of returned candidates does not shorten the enumeration.

| Setting | Role in this tutorial |
|---|---|
| `max_principal_strain=0.15` | Rejects candidates whose largest absolute principal Hencky strain exceeds 0.15. |
| `max_supercell_index=12` | Allows at most 12 primitive surface cells per side. |
| `max_atoms=1000` | Rejects candidate interfaces estimated to exceed 1000 atoms. |
| `max_candidates=500` | Caps the number of retained candidates. |
| `mismatch_weight=0.5` | Gives equal weight to the scaled mismatch and size terms. |

Look for `Complete` and `60 admitted, 60 retained`. All 60 matches
within the bounds remain available. If `search.best` is `None`, the
script stops before building. A search that stops before testing every
requested pair raises `calm.IncompleteSearchError`.
[Diagnose an empty or incomplete search](../use/searches.md#diagnose-an-empty-or-incomplete-search)
before changing the strain limit.

### Check the chosen candidate

The search can reach the same match through different repeats. See [how 10∶8 reduces to 5∶4](../understand/index.md#how-the-search-works) and [how CALM ranks the distinct matches](../understand/coherent-matching.md#ranking-and-retention).

The first two lines of the build example inspect the first ranked match, `search.best`. The line
`5 4 surface cells, mismatch 0.01916` gives the indices
(`k_a`, `k_b`) and `max_principal_strain`. Both unstrained cells are
square. Their edge ratio is about 1.0193. The
[side-by-side comparison of the two supercells](../understand/index.md#why-five-cells-match-four)
shows why five LiF surface cells match four Li₂O cells.

These bounds are deliberately permissive enough for a first run. They are not recommended settings for every material pair.

## Build and export one candidate

The selected match tells us which repeats and vectors to pair, not how
much each slab will deform. Here `alpha=0.5` shares the logarithmic
mismatch equally for the two square repeats. Set the normal gap
separately: `gap=1.5` places the two faces at that initial separation.
Neither choice relaxes the atoms.

```python
--8<-- "examples/with_project/01_first_interface.py:first-interface-build-export"
```

Check the **built** cell against the script output. The first two vectors
span the common square. The third includes both slabs and both normal
gaps. The second gap, `periodic_gap`, defaults to `gap`. Neither contact
includes vacuum from an isolated slab.

```text
88 atoms, cell lengths [ 6.5186  6.5186 17.2691] Å
Angles [90. 90. 90.] degrees
Gaps 1.5 1.5 Å
```

The reported 0.01916 compares the unstrained squares. At equal partition
the applied principal logarithmic strains are +0.00958 in LiF and −0.00958 in Li₂O.
The first POSCAR vector points along +x. Before strain it follows LiF [0 1 3]
and Li₂O [0 −1 −1] in their respective conventional crystals.
[Recover both directions from this build](../understand/index.md#recover-crystal-directions).

The default fractional translation `(0.0, 0.0)` leaves the in-plane registry unshifted.

`calm.export()` writes the unrelaxed structure as a VASP POSCAR.
The writer groups atoms by species. The companion JSON records the
candidate and maps each exported atom back to its index in the interface.

## Save the match and the structure

The search, build and export work without a database. Save both objects
if you want to revisit the other matches or recover the exact structure.

```python
--8<-- "examples/with_project/01_first_interface.py:first-interface-save"
```

## Inspect the result

Open `first-interface_0000.vasp` in an atom viewer. Repeat the structure
twice along the third cell vector so you can see the contact at the boundary.
Compare the outermost planes of the two slabs with the side view above.
The script also writes `interfaces.csv` and `run-summary.json`. The notebook
excerpts produce just the project, POSCAR and companion JSON.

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

For notebook runs, open `root / "first-interface.calm"` instead.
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

[Compare candidates](compare-candidates.md) to see how much mismatch a larger
cell can avoid, or [verify the exported files](../use/projects.md#check-a-poscar-against-its-saved-build)
before using the structure in another calculation.
