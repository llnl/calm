# Interfacial energies

<p class="calm-lede">Slide Li₂O across LiF without changing either cell. How much does the energy change, and which shifts bring it back to its starting value?</p>

## Registry energy landscapes

Move the oxygen rings with \(q_1\) and \(q_2\), or select a point on
either map. Both markers follow the same [fractional translation](oblique-matching.md#move-the-oxide-across-both-cells).
Each number gives the energy above **that cell’s lowest grid value**,
averaged over the two contacts.

<figure class="calm-figure calm-registry-pair calm-landscapes" markdown>

[![The square and oblique LiF and Li₂O contact planes above two periodic energy maps. At a quarter step along both vectors the square reaches its grid maximum, 9.518 meV/Å² above its minimum. The oblique cell reads 2.874 meV/Å² above its own minimum.](../assets/figures/understand/registry-energy-landscapes.svg)](../assets/figures/understand/registry-energy-landscapes.svg)
  <figcaption>GRACE-1L-OMAT single-point energies at α = 0.5 and two fixed 1.5 Å gaps. The projection shows the LiF–oxygen contact. The energy includes the full periodic bicrystal. Each map has its own colour scale, from purple at the minimum to yellow at the maximum. Compare the numbers across panels.</figcaption>
</figure>

Hold \(q_2=0.25\) and move \(q_1\) from 0 to 0.25. Both energies fall
at first. Watch the markers cross the purple regions. The square
reaches a low point at \(q_1=0.10\) and begins to climb. The oblique
cell keeps falling until \(q_1=0.14\). By the end of the move the
square is above its starting energy and the oblique cell is below it.

| \(q_1\) | \(q_2\) | Square (meV/Å²) | Oblique (meV/Å²) |
|---:|---:|---:|---:|
| 0.00 | 0.00 | 0.000 | 2.874 |
| 0.00 | 0.25 | 6.841 | 3.539 |
| 0.10 | 0.25 | 2.694 | 1.100 |
| 0.14 | 0.25 | 4.058 | 0.499 |
| 0.25 | 0.25 | 9.518 | 2.874 |
| 0.40 | 0.02 | 6.899 | 0.000 |
| 0.00 | 0.50 | 0.000 | 2.874 |

### Which energy changes?

For each match, keep the strained cell and all internal coordinates
within each slab fixed. Translate the whole oxide slab by \(Xq\).
Write \(E(q)\) for the raw GRACE energy of the 88- or 136-atom repeat
in eV and \(A\) for its in-plane area in Å². In meV/Å², the maps show

\[
\Delta\bar\gamma(q)
= 1000\,\frac{E(q)-\min_{p\in Q} E(p)}{2A}.
\]

At fixed strain and composition, the bulk references cancel in this
difference. The factor of two counts [both contacts](#area-and-multiplicity).
The [Metropolis search](strain-registry.md#metropolis-registry-search)
uses \(E/A\) in eV/Å², so a change of 1 meV/Å² on the map corresponds
to a change of 0.002 eV/Å² in that objective.

The square spans 9.518 meV/Å² and the oblique cell spans 3.539 meV/Å².
That tells us how sensitive each rigid structure is to sliding.
The separate zeros prevent a stability ranking between the two cells.

### Why do the energies repeat?

Compare \(q=(0,0)\) with \((0,1/2)\). The [oxygen sites](oblique-matching.md#move-the-oxide-across-both-cells)
change in the oblique cell, yet its energy returns to the starting value.
Translate the whole structure to see why. A primitive translation of
**either** slab leaves the energy unchanged. For the oblique pair,

\[
\begin{aligned}
(0,1/2)&=(1/2,1/2)+(-1/2,0),\\
K_A(1/2,1/2)^{\mathsf T}&=(-1,2)^{\mathsf T},\\
K_B(-1/2,0)^{\mathsf T}&=(1,0)^{\mathsf T}.
\end{aligned}
\]

The second term just permutes oxide sites. Undo the first term by
shifting the entire bicrystal. This permutes equivalent LiF sites and
restores the original arrangement relative to them.

### Sampling and precision

The grid \(Q\) contains \(100\times100\) distinct coordinate pairs
\((i/100,j/100)\) for \(0\le i,j<100\). The far edges repeat zero.
Primitive translations and the common half-turn \(q\mapsto -q\)
reduce the calculation to 252 square and 626 oblique single points.
Every slider position uses a calculated value or a symmetry copy.
There is no interpolation between grid points.

A grid minimum depends on the spacing. In the oblique cell, a half-step
check at \((0.395,0.020)\) lies **0.011 meV/Å² below** the grid value at
\((0.40,0.02)\). The displayed zero stays on the original grid.

### Reproduce one point

With [GRACE installed](../reference/calculator-support.md#registered-provider-families),
use the [square and oblique candidates](oblique-matching.md#select-the-oblique-pair)
from the worked example. Reuse one calculator for both evaluations.
The maps used TensorPotential 0.6.2.2 on CPU in double precision.
The first call can download the model.

```python
calculator = calm.Potential.grace("GRACE-1L-OMAT").calculator()
for pair in (match, oblique):
    cell = pair.build(alpha=0.5, gap=1.5, periodic_gap=1.5,
                      translation=(0.25, 0.25))
    result = calm.evaluate_energy(cell, calculator=calculator)
    print(cell.n_atoms, round(result.total_energy_eV, 6))
```

For this shift the raw totals are −388.044477 eV and −599.239771 eV.
For the square, subtract its grid minimum of −388.853329 eV and
divide by 84.9844 Å². The resulting 9.518 meV/Å² is the value above
the left map.

These are predictions from the [GRACE-1L-OMAT model](https://gracemaker.readthedocs.io/en/latest/gracemaker/foundation/)
on the original tutorial structures. The atoms, gaps and bulk lattice
parameters have not been relaxed with this potential. The short fixed
separations can impose strong repulsion. The map alone cannot establish
a relaxed sliding barrier or the accuracy of the model for this contact.

## Choose a reference state

A raw total energy is not an interface energy. Start with the
[unrelaxed square](index.md#share-the-strain-and-stack-the-slabs) at
\(\alpha=0.5\) and zero translation. Sliding at fixed strain allowed us to cancel
the bulk terms. To compare different cells we need explicit references.
First work out the composition, strain and area for each one. The
[Cu/Ni example](#a-calculated-energy-cycle) evaluates three complete
reference cycles for a different system.

| Question | Reference for the same atoms | Difference |
| --- | --- | --- |
| What does a joined repeat cost relative to its constituents? | Two coherently strained bulks | Joined minus bulk |
| What work opens both contacts with the atoms frozen? | Two freshly cleaved slabs | Cleaved minus joined |
| What if the isolated surfaces also relax? | Two independently relaxed slabs | Relaxed slabs minus relaxed joined cell |

### Count formula units on each side

Use the atom membership of `interface`. Lithium occurs on both sides,
so the total lithium count alone cannot assign atoms to a reference.

```python
atoms = interface.to_ase()
for indices in (interface.side_a_indices, interface.side_b_indices):
    counts = atoms[list(indices)].symbols.formula.count()
    print(sorted(counts.items()))
print(f"{interface.area_A2:.4f}", f"{2 * interface.area_A2:.4f}")
```

```text
[('F', 20), ('Li', 20)]
[('Li', 32), ('O', 16)]
42.4922 84.9844
```

Side A contains 20 LiF formula units and side B contains 16 Li₂O.
These account for all \(20+2(16)=52\) Li atoms. The conventional cells
from the [surface construction](surface-models.md#the-100-square-in-both-crystals)
contain four formula units each. Their strained total energies must
therefore enter the subtraction with coefficients \(20/4=5\) and
\(16/4=4\). These numbers happen to equal the surface indices because
we chose four stacking steps. Doubling the slab thickness at the same
indices would double the formula-unit counts.

## Relaxation and convergence

The built square has an in-plane edge of 6.5186 Å and two initial gaps
of 1.5 Å. In a fixed-cell relaxation, the cell \(C_0\) stays fixed
while the atoms move. The two gaps can therefore evolve independently
of their initial equality. The force on site \(i\) and one common
convergence diagnostic are

\[
\begin{aligned}
\mathbf F_i&=-\nabla_{\mathbf r_i} E(\mathbf R,C_0),\\
f_{\max}&=\max_i\|\mathbf F_i\|_2.
\end{aligned}
\]

A small energy change between steps can coexist with a large force on
one contact atom. Check the declared stopping rule, final forces in
eV/Å and termination reason. Reaching an iteration limit alone gives
no evidence of force convergence. Use the actual converged coordinates
for both the joined energy and any subsequent cleavage.

## Area and multiplicity

Use the same calculator protocol for the joined cell and the
references. Total energies depend on the elements, the number of atoms,
strain, cell and electronic or magnetic state.

Let the single-interface area be

\[
A=\|\mathbf a\times\mathbf b\|,
\]

where the vectors come from the realized interface. The standalone
two-contact calculations require `area_source="authoritative_interface_area"`
and `n_interfaces=2`. Thus \(n_{\mathrm{int}}A=2A\).
This yields a mean over the two contacts. In the LiF/Li₂O cell one contact
exposes oxygen and the other lithium, so the mean cannot be assigned to
either individual contact.

For the square, \(2A=84.9844\) Å². If two noninteracting contacts had
excesses \(\gamma_{\rm O}\) and \(\gamma_{\rm Li}\), the cell excess
would be \(A\gamma_{\rm O}+A\gamma_{\rm Li}\). A single total supplies
one equation for two unknowns. At finite thickness the two contacts can
also interact. Equal gaps do not resolve either ambiguity.

## Three energy differences

### Strained-bulk interface excess energy

For compatible strained-bulk reference energies per formula unit \(\mu_A\) and \(\mu_B\) and formula-unit counts \(n_A\) and \(n_B\),

\[
\gamma_{\mathrm{sb}}
=
\frac{
E_{\mathrm{int}}-n_A\mu_A-n_B\mu_B
}{n_{\mathrm{int}}A}.
\]

The reference deformation must include the strain already present in
the target. If \(Q_i\) takes the aligned slab axes back to conventional
Cartesian axes, the deformation in those axes is
\(Q_i F_i^{\rm total} Q_i^{\mathsf T}\). CALM applies it to the
conventional bulk cell and holds the fractional coordinates fixed.

For the [midpoint square](strain-registry.md#why-the-midpoint-is-geometric)
the normal is the first conventional axis. Its length is unchanged.
Both in-plane lengths scale by \(e^{+0.009578}\) for LiF and
\(e^{-0.009578}\) for Li₂O. Write \(E_A^{c},E_B^{c}\) for the resulting
**whole conventional cell** totals in eV. In this example,

\[
\gamma_{\mathrm{sb}}=
\frac{E_{\mathrm{int}}-5E_A^c-4E_B^c}{84.9844\ \mathrm{\mathring A}^2}.
\]

Use the full precision of `interface.area_A2` in calculations. A 1 eV
change in the numerator corresponds to 0.18853 J/m² here. This conversion
factor says nothing about the actual sign or magnitude of the excess.

The [rectangle](strain-registry.md#same-area-different-atomic-arrangements)
has the same counts and denominator, but different directional strains.
Reusing the square's bulk totals would include a change in bulk strain
energy in the comparison. By contrast, translating the square at fixed
strain leaves the bulk references unchanged. For two such registries
the difference in mean excess is simply
\([E_{\mathrm{int}}(q')-E_{\mathrm{int}}(q)]/(2A)\).

### Unrelaxed work of separation

For surfaces cleaved from the interface reference while retaining the compatible unrelaxed coordinates,

\[
W_{\mathrm{sep}}^{\mathrm{unrel}}
=
\frac{
E_A^{\mathrm{surf,unrel}}
+E_B^{\mathrm{surf,unrel}}
-E_{\mathrm{int}}
}{n_{\mathrm{int}}A}.
\]

Cleavage breaks both contacts and exposes four faces. The two isolated
slab totals already include all four. The area opened is \(2A\).
With 10 Å padding on each side, the **as-built** LiF and Li₂O blocks
would occupy isolated cells of heights 26.1251 and 28.1440 Å.
For a relaxed target, recompute the two spans at cleavage.

### Relaxed work of adhesion

For independently relaxed fixed-cell surface references derived from the final relaxed interface,

\[
W_{\mathrm{ad}}^{\mathrm{rel}}
=
\frac{
E_A^{\mathrm{surf,rel}}
+E_B^{\mathrm{surf,rel}}
-E_{\mathrm{int}}^{\mathrm{rel}}
}{n_{\mathrm{int}}A}.
\]

Here both isolated slabs relax in their own fixed cells. If we start
both separation and adhesion from the **same relaxed joined cell**,
its energy cancels in the difference,

\[
\begin{aligned}
W_{\mathrm{sep}}^{\mathrm{unrel}}-W_{\mathrm{ad}}^{\mathrm{rel}}
&=\frac{\Delta E_A+\Delta E_B}{2A},\\
\Delta E_i&=E_i^u-E_i^r,
\end{aligned}
\]

where \(u\) and \(r\) denote freshly cleaved and relaxed slabs.
This isolates the energy released by relaxing the two free slabs.

CALM reports energy densities in eV/Å² and, where provided, J/m² using

\[
1\ \mathrm{eV/\mathring A^2}
=
16.02176634\ \mathrm{J/m^2}.
\]

### A calculated energy cycle

For actual energies we use the [Cu/Ni tutorial](../learn/refine-relax-evaluate.md)
with ASE EMT. It evaluates adhesion. We also evaluated strained bulk
and frozen cleavage on the same relaxed Cu/Ni target with that calculator.
The following totals and areas apply only to Cu/Ni.

<figure class="calm-figure" markdown>

[![On a common energy scale, strained bulk lies below the joined Cu/Ni cell. Cleaved and relaxed slabs lie above it. The mean excess, separation and adhesion are 0.9187, 2.2273 and 2.0207 J/m².](../assets/figures/understand/interface-energy-reference-cycles.svg)](../assets/figures/understand/interface-energy-reference-cycles.svg)
  <figcaption>Each arrow runs from the energy being subtracted to the other energy. Divide its interval by twice the contact area, then convert to J/m². The dashed line marks the same relaxed Cu/Ni cell in every row.</figcaption>
</figure>

The bulk energies cover two Cu and two Ni atoms. Each cleaved slab
has 8 Å of vacuum per side at cleavage. Relaxation lowers their combined
energy by 0.1598 eV. Dividing by \(2(6.1952)\) Å² and converting units
gives \(0.2066\) J/m², the difference between 2.2273 and 2.0207 J/m².
The thin slabs illustrate the arithmetic. Converged material predictions
would require separate tests.

## Calculating compatible references

The standalone `evaluate_reference_energies()` and
`derive_interfacial_energy()` operations support strained-bulk excess, work of
separation, and work of adhesion. Strained-bulk references use the target
deformation and unrelaxed scaled positions. Surface references use the exact
target A/B atom blocks and preserve their in-plane cells and intrablock geometry
at cleavage. Adhesion also requires converged
fixed-cell relaxation of the target interface and each isolated slab.

Each isolated reference cell starts with height \(h + 2v\), where \(h\) is
the atomic span projected onto the interface normal and \(v\) is
`reference_vacuum` in Å. The default is 10 Å per side, independent of the
original surface padding and the interface gaps. For manually supplied
surface references, declare the actual padding for A and B in that order
in `ManualReferenceEvidence.vacuum_padding_A`.

A positive work of separation means the cleaved slabs have a higher
combined energy than the joined cell. For the strained-bulk excess the
subtraction runs in the other direction. Keep the same calculator,
composition and cell constraints throughout each comparison.

`calm.relax_interface()` returns the starting model, settings, calculator
evidence, terminal structure, status, and convergence diagnostics. Use
`calm.evaluate_energy()` for a raw total energy. Reference evaluation and
`calm.derive_interfacial_energy()` combine raw results with an explicit
`EnergyConvention` and compatible references. The formula identifiers select the following quantities.

| Formula identifier | Quantity |
| --- | --- |
| `interface_excess_strained_bulk` | interface excess energy |
| `work_of_separation_unrelaxed_surfaces` | unrelaxed work of separation |
| `work_of_adhesion_relaxed_surfaces` | relaxed-surface work of adhesion |

`EnergyConvention.reference_capability()` describes the required reference kinds, calculated-reference support, and current limitations for the selected formula.

For `work_of_adhesion_relaxed_surfaces`, CALM constructs two isolated blocks
from the selected fixed-cell relaxed interface and relaxes each at fixed
cell. CALM verifies calculator identity, atom membership, cell and area
compatibility before deriving the quantity. The recorded
`vacuum_padding_A` is the per-side padding applied at cleavage. The cell
height stays fixed as the ions move. Slab thickness and the space between
periodic images may change during relaxation.

## Limits of the comparison

The standalone surface workflows require a fixed cell. If a calculation
fails, a required relaxation does not converge or a reference is
incompatible, report the derived result as unavailable. For manual inputs,
supply the target, actual reference geometries and calculator details with
`ManualReferenceEvidence`.

Convergence of one local relaxation does not prove global stability.
Check slab thickness, lateral size, vacuum and interactions between the
two contacts. The strained-bulk subtraction requires integer formula-unit
counts. The formulas omit chemical-potential reservoirs and
finite-temperature free-energy contributions.

See [relaxation and energy evaluation](../use/relax-evaluate.md) for
the calculation sequence and [calculator support](../reference/calculator-support.md)
for model requirements.

## References

- Y. Lysogorskiy, A. Bochkarev, and R. Drautz, “Graph atomic cluster expansion for foundational machine learning interatomic potentials,” *npj Computational Materials* **12**, 114 (2026), [doi:10.1038/s41524-026-01979-1](https://doi.org/10.1038/s41524-026-01979-1).
- M. W. Finnis, “The theory of metal–ceramic interfaces,” *Journal of Physics: Condensed Matter* **8**, 5811–5836 (1996), [doi:10.1088/0953-8984/8/32/003](https://doi.org/10.1088/0953-8984/8/32/003).
- I. G. Batyrev, A. Alavi, and M. W. Finnis, “Equilibrium and adhesion of Nb/sapphire: The effect of oxygen partial pressure,” *Physical Review B* **62**, 4698 (2000), [doi:10.1103/PhysRevB.62.4698](https://doi.org/10.1103/PhysRevB.62.4698).
- A. H. Larsen *et al.*, “The Atomic Simulation Environment—A Python library for working with atoms,” *Journal of Physics: Condensed Matter* **29**, 273002 (2017), [doi:10.1088/1361-648X/aa680e](https://doi.org/10.1088/1361-648X/aa680e).
