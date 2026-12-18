# Build your first interface

<p class="calm-lede">The two contacts in a LiF/Li₂O crystal can have identical spacings and different chemistry. Build the cell and follow the sequence of atomic planes through its periodic boundary.</p>

The script builds an 88-atom model without a calculator. It exports the coordinates in VASP format and saves the
search and interface in a project. The structure is **constructed but not relaxed**.

<figure class="calm-figure" markdown>

[![Stacking from left to right. LiF touches oxygen in the cell interior. A lithium plane faces the next LiF slab across the periodic boundary. Both gaps are 1.5 Å.](../assets/figures/tutorials/first-interface-contacts.svg)](../assets/figures/tutorials/first-interface-contacts.svg)
  <figcaption>The stacking normal points right. Each symbol projects a column of atoms along the second in-plane vector. The pale LiF plane belongs to the next copy of the cell.</figcaption>
</figure>

## Run the example

Follow the [installation guide](../install.md) for the `science` and `project` dependencies. Check the imports in your active environment.

```bash
python -c "import calm, ase, spglib, sqlalchemy"
```

CALM includes the input structures. The script lives in the source checkout, so run the command from its root.

Choose a fresh work directory for each run. The optional `--reset` flag removes the entire selected directory.

```bash
python examples/01_first_interface.py \
  --work-dir examples/work/first-interface
```

## Load the tutorial structures

The excerpts below come from `examples/01_first_interface.py`. Run the script above for the full file and directory setup.

```python
--8<-- "examples/01_first_interface.py:first-interface-imports"
```

`tutorial_structure()` returns a fresh ASE `Atoms` object on each call. You can modify one copy without affecting the next.

## Choose which planes touch

```python
--8<-- "examples/01_first_interface.py:first-interface-materials-surfaces"
```

`generate_surfaces()` returns a `SurfaceCollection`. Each call to `.one(...)` selects a whole slab, including both of its faces. Periodic stacking creates two interfaces per repeat. The chosen shifts (`0` for LiF and `1` for Li₂O) determine which atomic layers meet.

| Location | Faces that meet |
|---|---|
| Inside the cell | The LiF top face of A meets the oxygen layer on the bottom of B. |
| Across the periodic boundary | The lithium layer on top of B meets the LiF bottom face of the next copy of A. |

Both interfaces have the same initial spacing, but different atoms meet at each one. CALM does not infer which termination is physically correct.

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

Check that `search.candidates` is nonempty before selecting a candidate. In this run, 60 distinct matches pass the limits. The [animated construction](../understand/index.md) follows the selected pair from the cubic crystals to the final cell and explains why five LiF surface cells match four Li₂O cells.

These bounds are deliberately permissive enough for a first run. They are not recommended settings for every material pair.

## Build and export one candidate

```python
--8<-- "examples/01_first_interface.py:first-interface-build-export"
```

Omitting `vacuum` from `generate_surfaces()` adds no padding. The resulting bicrystal has **1.5 Å spacing at both interfaces** because `periodic_gap` defaults to `gap`.

With the default `strain_partition="both"`, `alpha=0.5` selects the geometric midpoint of the strain-partition path. The translation `(0.0, 0.0)` leaves the in-plane registry unshifted.

`search.top(1)[0]` selects a match and `selected.build(...)` constructs
that exact candidate. The script exports the ASE structure, then saves
the search and interface by name. You can build and export without a project.

## Inspect the result

Open `first-interface_0000.vasp` in an atom viewer. Repeat the structure
twice along the third cell vector so you can see the contact at the boundary.
Compare the outermost planes of the two slabs with the side view above.

```text
examples/work/first-interface/
├── first-interface.calm/
└── outputs/
    ├── interfaces.csv
    ├── run-summary.json
    └── first-interface_0000.vasp
```

The output table records the atom count and area. You can also inspect
the same structure from Python without repeating the search.

```python
from calm import open_project

with open_project("examples/work/first-interface/first-interface.calm", read_only=True) as project:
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

[Compare candidates](compare-candidates.md) to investigate how much strain you could save by allowing more atoms.
