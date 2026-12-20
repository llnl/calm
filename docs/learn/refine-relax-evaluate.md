# Refine, relax, and evaluate

<p class="calm-lede">This example computes the work of adhesion of a coherent Cu/Ni bicrystal. It selects a strain partition and in-plane translation before relaxing the joined cell and its isolated reference slabs.</p>

Separation breaks **both periodic Cu/Ni contacts**. The joined state
is one relaxed bicrystal. The separated state consists of two slabs,
each relaxed independently in vacuum with the same in-plane cell as
the bicrystal. The script uses ASE EMT for all three calculations.

<figure class="calm-figure" markdown>

[![Joined Cu and Ni layers in one periodic cell beside the isolated Ni and Cu slabs used as relaxed surface references.](../assets/figures/tutorials/adhesion-structures.svg)](../assets/figures/tutorials/adhesion-structures.svg)
  <figcaption>ASE views of the relaxed coordinates at the same scale. Each view shows a 4 × 3 array of in-plane repeats and omits the vacuum around the isolated slabs. Energies refer to one original cell per calculation.</figcaption>
</figure>

The joined bar below represents the four-atom cell on the left.
The two segments of the separated bar give the energies of the
two-atom Cu and Ni slabs on the right.

<figure class="calm-figure" markdown>

[![ASE EMT energy of the relaxed Cu/Ni cell is 0.6922 eV. Relaxed Cu and Ni slabs have energies of 0.8840 and 1.3709 eV, a combined increase of 1.5627 eV.](../assets/figures/tutorials/refine-relax-evaluate.svg)](../assets/figures/tutorials/refine-relax-evaluate.svg)
  <figcaption>Subtract the joined cell energy from the sum of the two isolated slab energies. The difference covers both contacts. Divide by twice the contact area to get the mean work of adhesion.</figcaption>
</figure>

## Run the example

Use the `science` and `project` extras and run from the checkout root. ASE includes EMT. Check that you can create the calculator.

```bash
python - <<'PY'
from ase.calculators.emt import EMT

print(EMT())
PY
```

Run the example in a fresh directory.

```bash
python examples/with_project/03_refine_relax_evaluate.py \
  --work-dir examples/work/refine-relax-evaluate
```

The script calls `calm.set_verbosity("summary")` before `run()`. Follow
the `Strain scan`, `Registry` and `Relaxation` lines on standard error.
If you run the excerpts in a notebook, you can turn on the same setting
after importing CALM.

!!! note "What EMT can tell us here"
    EMT is a workflow demonstration. Check a potential against the properties of the bulk crystals, surfaces and contacts you want to study before using it to predict adhesion.

## Configure the calculator and prepare bulk structures

Follow `run()` in `examples/with_project/03_refine_relax_evaluate.py`. To run the excerpts
in a notebook, set up a fresh output directory first.

```python
from pathlib import Path
import calm

root = Path("my-cu-ni-calculation")
output = root / "outputs"
output.mkdir(parents=True)
```

```python
--8<-- "examples/with_project/03_refine_relax_evaluate.py:refine-configure-materials"
```

`calm.Potential` describes the calculator to use throughout the lesson.
`calm.optimize_bulk` takes a bulk structure and returns a result. Check
`result.converged` before passing `result.material` to surface generation.
The Cu slab becomes A and the Ni slab becomes B.

The script allows up to 100 steps to reach a force threshold of 0.03 eV/Å. Since `relax_cell=False`, the bulk lattice parameters remain at their input values.

The program prepares two-layer (100) slabs of Cu and Ni. By default CALM adds no padding. You will choose the padding when you calculate the surface references.

## Build a dense periodic bicrystal

```python
--8<-- "examples/with_project/03_refine_relax_evaluate.py:refine-build"
```

The search limits the maximum absolute principal strain to 0.05, the supercell index to 2 and the atom count to 100. The script builds the top Pareto candidate with an initial in-plane translation of `(0.2, 0.35)`.

Setting `gap=2.4` and leaving `periodic_gap` at its default gives **2.4 Å at both interfaces**. Cu meets Ni inside the cell, and Ni meets the next copy of Cu across the periodic boundary.

## Refine strain partition and registry

The example selects the lowest sampled total energy per current area. If area varies, a constant offset in total energy can change which partition wins. This score alone cannot establish an equilibrium partition or an interfacial excess.

```python
--8<-- "examples/with_project/03_refine_relax_evaluate.py:refine-strain-registry"
```

The initial build uses `alpha=0.4`. The scan compares three other ways of
sharing the strain at the same fractional shift.

| `alpha` | Interpretation |
|---:|---|
| `0.0` | Leave A (Cu) unstretched and deform B (Ni). |
| `0.5` | Before relaxation at α = ½, the in-plane logarithmic strains applied by matching are equal and opposite in corresponding principal modes. Stresses and elastic energies can differ. |
| `1.0` | Leave B (Ni) unstretched and deform A (Cu). |

Read the two `best_interface` results in order.

1. `strain.best_interface` has the [lowest sampled potential energy per area](../understand/strain-registry.md#strain-scans).
   For these inputs the scan chooses `alpha=1`, leaving Ni unstretched.
2. `registry.best_interface` holds that partition fixed and uses the
   [lowest-energy shift found in the walk](../understand/strain-registry.md#following-one-walk). The 16 proposals use a fractional
   step of 0.08 and seed `20260801`. The chosen shift is near `(0, 1)`,
   close to `(0, 0)` under in-plane periodicity.

Check `refinement-registry.csv`. Compare the row with the lowest
`objective_value` to the last row. The walk can end away from its best point.

## Relax the registry-refined interface

```python
--8<-- "examples/with_project/03_refine_relax_evaluate.py:refine-relaxation"
```

The fixed-cell relaxation starts from `registry.best_interface`. The optimizer has up
to 100 steps to bring the maximum force below 0.5 eV/Å.
With `relax_cell=False`, the coherent cell stays fixed. The atoms can move,
so the two gaps can change from their initial 2.4 Å.

Convergence at this threshold does not prove global stability or even
establish a local minimum. If relaxation fails, the script stops before
it calculates adhesion.

## Evaluate raw and referenced energies

```python
--8<-- "examples/with_project/03_refine_relax_evaluate.py:refine-energies"
```

`calm.evaluate_energy` gives the total energy in eV of the relaxed
bicrystal. To calculate work of adhesion, CALM also needs the energies
of the separated slabs. The convention
`work_of_adhesion_relaxed_surfaces` with `n_interfaces=2` accounts for
both periodic contacts.

For this convention, CALM separates the two slabs from the relaxed bicrystal. The argument `reference_vacuum=8.0` adds 8 Å to **each side** of each slab, leaving 16 Å between periodic images at cleavage. CALM then relaxes each isolated slab at fixed cell using the same EMT calculator specification.

To assess sensitivity to the reference vacuum, change only
`reference_vacuum` to 10.0 (the default per side). Rerun the
`references` and `adhesion` assignments. Compare `adhesion.value_J_per_m2`
with the 8 Å result. Reuse the same `relaxation` and `raw` because neither
the registry search nor the bicrystal depends on this padding.

The work of adhesion is

\[
W_\mathrm{ad}
=
\frac{E_A^\mathrm{rel}+E_B^\mathrm{rel}-E_\mathrm{int}}
     {n_\mathrm{int} A},
\]

where the numerator is the sum of the two relaxed slab totals in eV
minus the relaxed bicrystal energy. Each contact has area \(A\).
Dividing by \(2A\) gives the average work of adhesion over both contacts.

The raw energies remain separate from the derived result. Changing the reference process, area source, or interface multiplicity changes the scientific meaning of the derived quantity.

## Save the calculation

The calculations above run without an open project. Create the project
with the same potential and save the results by name.

```python
--8<-- "examples/with_project/03_refine_relax_evaluate.py:refine-save"
```

`calm.verbosity("quiet")` suppresses the five save summaries inside
this block. All five results are still saved, and any error still
propagates. On exit, CALM restores the previous verbosity.

## Inspect the result

The script creates the following files.

```text
examples/work/refine-relax-evaluate/
├── refine-relax-evaluate.calm/
└── outputs/
    ├── refinement-registry.csv
    ├── relaxation-results.csv
    ├── reference-energies.csv
    ├── raw-energies.csv
    ├── work-of-adhesion.csv
    └── run-summary.json
```

Check the result counts and the energy convention in the summary.

```bash
python -m json.tool \
  examples/work/refine-relax-evaluate/outputs/run-summary.json
```

For the bundled structures, look for `3/3 valid` in the strain scan
and `Converged` in the interface relaxation summary. The script checks
the returned results before evaluating adhesion. Its standard output is

```text
Maximum force = 0.3624 eV/Å
Contact area A = 6.1952 Å²
EMT demonstration work of adhesion = 2.0207 J/m²
Inspect …/outputs/work-of-adhesion.csv
```

## Reproduce the work of adhesion

Check the result using the rounded energies in the figure. The two
contacts have a combined area of \(2 \times 6.1952\) Å².

\[
\frac{0.8840 + 1.3709 - 0.6922}{2 \times 6.1952}
  \simeq 0.1261\ \mathrm{eV/Å^2}
  \simeq 2.02\ \mathrm{J/m^2}.
\]

For the full precision calculation, take the Cu and Ni totals from
`reference-energies.csv` and the joined total from `raw-energies.csv`.
Compare the result with both columns in `work-of-adhesion.csv`.

## Testing convergence

Sixteen registry proposals sample a small part of the translation space.
Repeat the search with a longer walk and different seeds to see how much
the starting registry influences the relaxed energy. Check thickness and
vacuum convergence separately. If a required reference calculation fails
or does not converge, report the derived result as unavailable.

Compare the [three energy differences](../understand/energetics.md#three-energy-differences).
For work of separation, which of the three structures would you leave
unrelaxed after cleavage? See [relax and evaluate](../use/relax-evaluate.md)
for the corresponding calls.
