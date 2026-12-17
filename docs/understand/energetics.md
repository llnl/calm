# Relaxation, energy, and reference conventions

<p class="calm-lede">
Separate local structural relaxation from thermodynamic interpretation, distinguish raw total energies from interfacial quantities, and understand how explicit reference processes define interface excess energy, work of separation, and work of adhesion.
</p>

## Scientific question

Calculator-backed interface studies answer two different questions:

1. What nearby structure is obtained under a declared relaxation space and stopping rule?
2. What energetic quantity is defined when that structure is compared with explicit compatible references?

A converged relaxation does not define a thermodynamic reference automatically. A raw total energy is not an interface energy until a subtraction and normalization are declared.

## Physical interpretation

Relaxation explores a local region of the calculator’s potential-energy surface. The allowed atomic and cell degrees of freedom define the physical boundary condition.

For a fixed-cell coherent interface, the in-plane periodic constraint established by matching and strain partitioning is preserved while atoms move. Allowing the cell to relax changes that coherent constraint and requires reference states constructed consistently with the final cell.

Interfacial quantities differ because they represent different reference processes.

<figure class="calm-figure calm-figure--wide" markdown>
  <span class="calm-figure__scroll-hint">Scroll horizontally to inspect the complete figure.</span>

[![A coherent interface state branches to compatible strained bulk references, cleaved unrelaxed surface references, and independently relaxed fixed-cell surface references, defining three different interfacial quantities.](../assets/figures/understand/interface-energy-reference-cycles.svg)](../assets/figures/understand/interface-energy-reference-cycles.svg)
  <figcaption>Interface excess energy, work of separation, and work of adhesion use different reference states. The same interface total energy can therefore enter several scientifically distinct quantities.</figcaption>
</figure>

## Definition

### Relaxation and convergence

Let the initial structure be \((\mathbf R_0,\mathbf C_0)\), where \(\mathbf R\) denotes atomic coordinates and \(\mathbf C\) the cell. A fixed-cell relaxation seeks a nearby state

\[
(\mathbf R_\star,\mathbf C_0)
\]

that satisfies the declared force stopping rule. A common diagnostic is

\[
f_{\max}
=
\max_i\|\mathbf F_i\|_2.
\]

Meeting the selected threshold establishes optimizer convergence under that protocol. It does not prove uniqueness, global stability, dynamical stability, or finite-size convergence.

### Raw total energy

For structure \(X\) and calculator protocol \(\mathcal C\), the raw potential energy is

\[
E(X;\mathcal C).
\]

It is extensive and depends on composition, atom count, strain, cell, magnetic or electronic state, and calculator settings.

Let the single-interface area be

\[
A=\|\mathbf a\times\mathbf b\|,
\]

and let \(n_{\mathrm{int}}\) be the explicit number of equivalent interfaces represented by the periodic cell. CALM normalizes interfacial quantities by

\[
n_{\mathrm{int}}A.
\]

### Strained-bulk interface excess energy

For compatible strained-bulk reference energies \(\mu_A\) and \(\mu_B\) and formula-unit counts \(n_A\) and \(n_B\),

\[
\gamma_{\mathrm{sb}}
=
\frac{
E_{\mathrm{int}}-n_A\mu_A-n_B\mu_B
}{n_{\mathrm{int}}A}.
\]

This quantity asks what excess remains relative to coherently strained bulk constituents. It is not a work of adhesion.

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

This process measures the energy required to separate the interface without independently relaxing the new surfaces.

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

This reference process includes local surface relaxation while preserving the compatible in-plane cell.

CALM reports energy densities in eV/Å² and, where provided, J/m² using

\[
1\ \mathrm{eV/\mathring A^2}
=
16.02176634\ \mathrm{J/m^2}.
\]

## How CALM uses it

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

The supported standalone interface is a periodic bicrystal with two contact
junctions. `n_interfaces` enters the normalization explicitly; setting it to two
defines a mean per junction and does not prove that the two contacts are
equivalent. Manual values, where permitted, require typed evidence and remain
distinct from calculated references.

`calm.relax_interface()` returns the starting model, settings, calculator
evidence, terminal structure, status, and convergence diagnostics. Use
`calm.evaluate_energy()` for a raw total energy. Reference evaluation and
`calm.derive_interfacial_energy()` combine raw results with an explicit
`EnergyConvention` and compatible references. The supported formulas are:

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

When required references are missing, failed, or incompatible, CALM should report the derived result as unavailable rather than silently combine unrelated values.

## What the user controls

### Calculator and model

Choose a calculator validated for the elements, bonding environments, electronic or magnetic state, and accuracy required by the study. Technical availability is not scientific suitability.

### Relaxation space

Choose whether atoms alone or cell degrees of freedom may change. Fixed-cell relaxation is the natural default for preserving a selected coherent strain state. Variable-cell calculations define a different model and require rebuilt references.

### Stopping rule

Set `fmax`, maximum steps, and any optimizer controls. Inspect the final force and status rather than assuming that a returned structure is converged.

### Reference process

Select the formula before calculating references. The formula determines what structures and energies are scientifically compatible.

### Interface multiplicity and area

Declare `n_interfaces` explicitly. A periodic bicrystal can contain one or more interfaces, and the normalization cannot be inferred safely from atom count alone.

Choose the area source consistently. Using the realized interface area and using a prototype search area are different conventions when the final cell has changed.

### Manual versus calculated references

Calculated references provide a reproducible supported workflow when available. Manual references are valid only when their origin, units, calculator, cell, composition, and relaxation protocol are compatible and documented.

## Assumptions and limitations

- A relaxation is a local optimization from one starting structure; it does not prove global stability.
- Energy differences are meaningful only for compatible calculator identities, settings, compositions, cells, and scientific protocols.
- Two interfaces in one periodic cell may interact or be inequivalent; a normalized result can then be an average rather than an isolated interface property.
- Finite isolated-surface slabs, lateral cells, and their vacuum must be converged for the quantity of interest. A constructed standalone interface is instead a fully periodic bicrystal with two specified contact junctions.
- The current reference workflows do not supply general chemical-potential reservoirs for nonstoichiometric interfaces.
- Vibrational, configurational, electronic-entropy, pressure, and finite-temperature free-energy contributions are absent unless modeled separately.
- Relaxed surface references are local fixed-cell minima, not guaranteed equilibrium surfaces.
- A favorable work of adhesion does not establish kinetic accessibility, phase stability, or experimental prevalence.

## Related workflow

- [Relax and evaluate](../use/relax-evaluate.md) gives the operational workflow and failure recovery.
- [Refine, relax, and evaluate](../learn/refine-relax-evaluate.md) demonstrates the relaxed-surface adhesion convention with ASE EMT.
- [Strain partitioning and registry](strain-registry.md) explains the coherent state held fixed during normal relaxation.
- [Calculator support](../reference/calculator-support.md) lists provider and reference-workflow boundaries.
- [Energy settings and conventions](../reference/api/inputs-settings.md) gives exact signatures and defaults.

## References

- M. W. Finnis, “The theory of metal–ceramic interfaces,” *Journal of Physics: Condensed Matter* **8**, 5811–5836 (1996), [doi:10.1088/0953-8984/8/32/003](https://doi.org/10.1088/0953-8984/8/32/003).
- I. G. Batyrev, A. Alavi, and M. W. Finnis, “Equilibrium and adhesion of Nb/sapphire: The effect of oxygen partial pressure,” *Physical Review B* **62**, 4698 (2000), [doi:10.1103/PhysRevB.62.4698](https://doi.org/10.1103/PhysRevB.62.4698).
- A. H. Larsen *et al.*, “The Atomic Simulation Environment—A Python library for working with atoms,” *Journal of Physics: Condensed Matter* **29**, 273002 (2017), [doi:10.1088/1361-648X/aa680e](https://doi.org/10.1088/1361-648X/aa680e).
