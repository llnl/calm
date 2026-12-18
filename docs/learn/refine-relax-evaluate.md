# Refine, relax, and evaluate

<p class="calm-lede">How much energy does it take to separate Cu and Ni if the new surfaces can relax? Start with a matched cell, vary its strain and registry, then compare three relaxed structures.</p>

The script uses ASE EMT to compute the work of adhesion from
the periodic Cu/Ni bicrystal and its two isolated slabs. All three share
the same in-plane cell.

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
python examples/03_refine_relax_evaluate.py \
  --work-dir examples/work/refine-relax-evaluate
```

!!! note "What EMT can tell us here"
    EMT is a workflow demonstration. Check a potential against the properties of the bulk crystals, surfaces and contacts you want to study before using it to predict adhesion.

## Configure the calculator and prepare bulk structures

```python
--8<-- "examples/03_refine_relax_evaluate.py:refine-configure-materials"
```

`Potential(family="ase", model="EMT")` is a lazy calculator specification. The script passes it explicitly to each calculation. Opening the new project with `potential=potential` fixes that project to the same EMT specification.

The script allows up to 100 steps to reach a force threshold of 0.03 eV/Å. Since `relax_cell=False`, the bulk lattice parameters remain at their input values.

The program prepares two-layer (100) slabs of Cu and Ni. By default CALM adds no padding. You will choose the padding when you calculate the surface references.

## Build a dense periodic bicrystal

```python
--8<-- "examples/03_refine_relax_evaluate.py:refine-build"
```

The search limits the maximum absolute principal strain to 0.05, the supercell index to 2 and the atom count to 100. The script builds the top Pareto candidate with an initial in-plane translation of `(0.2, 0.35)`.

Setting `gap=2.4` and leaving `periodic_gap` at its default gives **2.4 Å at both interfaces**. Cu meets Ni inside the cell, and Ni meets the next copy of Cu across the periodic boundary.

## Refine strain partition and registry

```python
--8<-- "examples/03_refine_relax_evaluate.py:refine-strain-registry"
```

The strain-partition scan evaluates three allocations:

| `alpha` | Interpretation |
|---:|---|
| `0.0` | Leave A (Cu) unstretched and deform B (Ni). |
| `0.5` | Geometric midpoint of the strain-partition path, not necessarily equal elastic strain. |
| `1.0` | Leave B (Ni) unstretched and deform A (Cu). |

The target metric is raw potential-energy density in eV/Å². CALM then explores periodic in-plane registry translations using 16 steps, a translation step of `0.08`, and explicit seed `20260801`. Changing only the vacuum around the input slabs leaves the sampling seed unchanged.

The script saves the scan and registry results under the project names `strain` and `registry`.

## Relax the registry-refined interface

```python
--8<-- "examples/03_refine_relax_evaluate.py:refine-relaxation"
```

The relaxation starts from `registry.best_interface` and uses:

- a force threshold of `0.5` eV/Å;
- at most 100 optimization steps; and
- `relax_cell=False`.

The cell vectors stay fixed, preserving the coherent in-plane match. The atoms can move, so the two gaps can change from their initial 2.4 Å during relaxation.

A converged relaxation meets the chosen force threshold. This alone cannot establish a local minimum. It does not prove global stability.

## Evaluate raw and referenced energies

```python
--8<-- "examples/03_refine_relax_evaluate.py:refine-energies"
```

The tutorial declares:

```python
EnergyConvention(
    formula="work_of_adhesion_relaxed_surfaces",
    n_interfaces=2,
)
```

For this convention, CALM separates the two slabs from the relaxed bicrystal. The argument `reference_vacuum=8.0` adds 8 Å to **each side** of each slab, leaving 16 Å between periodic images at cleavage. CALM then relaxes each isolated slab at fixed cell using the same EMT calculator specification.

Try changing only `reference_vacuum` and evaluating the references again with the same `relaxation` and `raw` results. The default is 10 Å per side. Check convergence for your own system and calculator.

The work of adhesion is

\[
W_\mathrm{ad}
=
\frac{E_A^\mathrm{rel}+E_B^\mathrm{rel}-E_\mathrm{int}}
     {n_\mathrm{int} A},
\]

where:

- \(E_\mathrm{int}\) is the relaxed interface-cell energy;
- \(E_A^\mathrm{rel}\) and \(E_B^\mathrm{rel}\) are the independently relaxed fixed-cell surface-reference energies;
- \(A\) is the selected interface area; and
- \(n_\mathrm{int}=2\) counts both interfaces in the periodic cell. Dividing by \(2A\) gives the average work of adhesion across the two interfaces.

The raw energies remain separate from the derived result. Changing the reference process, area source, or interface multiplicity changes the scientific meaning of the derived quantity.

## Inspect the result

The program creates:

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

Inspect the summary:

```bash
python -m json.tool \
  examples/work/refine-relax-evaluate/outputs/run-summary.json
```

For the bundled structures, the script prints

```text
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

Use the full precision values from the CSV files to reproduce the last digit.

| Output | What it communicates |
|---|---|
| Refinement results | Which sampled strain allocation and registry minimized the chosen calculator-backed metric. |
| Relaxation results | Whether the selected structures converged under the declared fixed-cell relaxation settings. |
| Raw energies | Calculator total energies for specific saved structures. |
| Work of adhesion | A derived quantity tied to independently relaxed fixed-cell surfaces, area normalization, and two periodic contacts. |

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
