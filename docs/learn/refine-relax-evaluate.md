# Refine, relax, and evaluate

<p class="calm-lede">
Use ASE EMT to demonstrate strain-partition refinement, registry refinement, fixed-cell interface relaxation, raw energy evaluation, and work-of-adhesion reference bookkeeping for a Cu/Ni interface.
</p>

<div class="calm-page-facts" markdown>
- **Outcome:** one refined and relaxed Cu/Ni interface with work-of-adhesion results
- **Calculator:** ASE EMT
- **Inputs:** package-owned Cu and Ni tutorial structures
- **Canonical program:** `examples/03_refine_relax_evaluate.py`
</div>

## Outcome

This tutorial introduces the calculator-backed half of the CALM workflow. It creates an independent Cu/Ni study and then:

1. configures ASE EMT;
2. optimizes the two bulk tutorial structures;
3. constructs a coherent (100) interface;
4. compares three strain-partition choices;
5. refines the in-plane registry;
6. relaxes the refined interface at fixed cell;
7. evaluates independently relaxed fixed-cell surface references; and
8. derives a work of adhesion using an explicit reference convention.

<figure class="calm-figure calm-figure--wide" markdown>

[![Workflow from a built Cu/Ni interface through strain-partition and registry refinement, fixed-cell relaxation, raw interface and relaxed-surface energy calculations, and a work-of-adhesion result normalized by interface area and multiplicity.](../assets/figures/tutorials/refine-relax-evaluate.svg)](../assets/figures/tutorials/refine-relax-evaluate.svg)
  <figcaption>Calculator-backed refinement and relaxation produce local optimized structures and raw energies. A derived interfacial quantity exists only after CALM applies the explicitly selected reference process and normalization.</figcaption>
</figure>

## Prerequisites

Use the `science` and `project` extras and run from the checkout root. ASE includes EMT. Check that you can create the calculator.

```bash
python - <<'PY'
from ase.calculators.emt import EMT

print(EMT())
PY
```

Run the canonical program:

```bash
python examples/03_refine_relax_evaluate.py \
  --work-dir examples/work/refine-relax-evaluate
```

The focused automated test for this tutorial is opt-in because it performs real calculator-backed optimization and relaxation:

```bash
CALM_RUN_CALCULATOR_TUTORIAL=1 \
python -m pytest -q tests/examples/test_greenfield_tutorials.py
```

!!! warning "EMT is a workflow demonstration, not a general interface model"
    This tutorial demonstrates CALM's calculator integration and reference bookkeeping for an EMT-compatible Cu/Ni example. It does not establish that EMT is accurate for a user's target material, interface, defect chemistry, magnetic state, or thermodynamic question.

## Workflow

### 1. Configure the calculator and prepare bulk structures

```python
--8<-- "examples/03_refine_relax_evaluate.py:refine-configure-materials"
```

`Potential(family="ase", model="EMT")` is a lazy calculator specification. The script passes it explicitly to each calculation. Opening the new project with `potential=potential` fixes that project to the same EMT specification.

The tutorial optimizes Cu and Ni with `relax_cell=False` and `steps=100`; the implemented bulk-force threshold is `fmax=0.03` eV/Å. It checks convergence before generating surfaces. This fixed-cell EMT preparation is a demonstration input, not evidence of converged lattice parameters or suitability for another material.

The program prepares two-layer (100) slabs of Cu and Ni. Leave `vacuum` at its default here. You will choose the padding for the energy references in step 5.

### 2. Build a dense periodic bicrystal

```python
--8<-- "examples/03_refine_relax_evaluate.py:refine-build"
```

The search limits the maximum absolute principal strain to 0.05, the supercell index to 2 and the atom count to 100. The script builds the top Pareto candidate with an initial in-plane translation of `(0.2, 0.35)`.

The build removes the isolated-slab vacuum. Setting `gap=2.4` and leaving `periodic_gap` at its default gives **2.4 Å at both interfaces**. Cu meets Ni inside the cell, and Ni meets the next copy of Cu across the periodic boundary.

### 3. Refine strain partition and registry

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

### 4. Relax the registry-refined interface

```python
--8<-- "examples/03_refine_relax_evaluate.py:refine-relaxation"
```

The relaxation starts from `registry.best_interface` and uses:

- a force threshold of `0.5` eV/Å;
- at most 100 optimization steps; and
- `relax_cell=False`.

The cell vectors stay fixed, preserving the coherent in-plane match. The atoms can move, so the two gaps can change from their initial 2.4 Å during relaxation.

A converged relaxation meets the chosen force threshold. This alone cannot establish a local minimum. It does not prove global stability.

### 5. Evaluate raw and referenced energies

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

## Expected output

The stable success conditions are:

- refinement completes successfully;
- at least one relaxation result exists;
- at least one raw interface-energy result exists;
- at least one thermodynamic result exists;
- the declared convention is `work_of_adhesion_relaxed_surfaces`;
- the required CSV files and `run-summary.json` are written.

The outcome is one refined and relaxed Cu/Ni interface with work-of-adhesion results. The following values come from the EMT demonstration.

```text
Contact area A = 6.1952 Å²
EMT demonstration work of adhesion = 2.0207 J/m²
Inspect …/outputs/work-of-adhesion.csv
```

## Interpretation

Read the four outputs together.

| Output | What it communicates |
|---|---|
| Refinement results | Which sampled strain allocation and registry minimized the chosen calculator-backed metric. |
| Relaxation results | Whether the selected structures converged under the declared fixed-cell relaxation settings. |
| Raw energies | Calculator total energies for specific saved structures. |
| Work of adhesion | A derived quantity tied to independently relaxed fixed-cell surfaces, area normalization, and two periodic contacts. |

The work of adhesion is not an intrinsic property independent of modeling choices. It depends on the terminations, coherent cell, strain state, registry, relaxation protocol, calculator, surface references, area, and interface multiplicity.

## Limitations

This tutorial does not establish that:

- EMT is quantitatively reliable for Cu/Ni interfaces;
- the sampled `alpha` values contain the globally optimal strain allocation;
- 16 registry steps resolve the global registry minimum;
- the relaxation reaches the global structural minimum;
- the finite coherent cell admits all relevant reconstructions;
- the selected surface-reference process matches an experimental thermodynamic path.

If a required reference calculation is missing, incompatible, or unconverged, CALM should report the derived result as unavailable rather than silently combining unrelated energies.

## Next step

The three Learn tutorials establish the full progression. Use the workflow chapters for task-focused work:

- [Searches and candidates](../use/searches.md)
- [Build and refine interfaces](../use/build-refine.md)
- [Relax and evaluate](../use/relax-evaluate.md)

The mathematical interpretation will be developed in:

- [Coherent matching, strain, and Pareto selection](../understand/coherent-matching.md)
- [Strain partitioning and registry](../understand/strain-registry.md)
- [Relaxation, energy, and reference conventions](../understand/energetics.md)
