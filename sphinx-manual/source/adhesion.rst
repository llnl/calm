Work of adhesion of Cu and Ni
=============================

Joining relaxed Cu(100) and Ni(100) slabs at fixed in-plane vectors releases
energy at **two periodic contacts**. Use ASE EMT to compare the relaxed
bicrystal with the separated slabs.

Run :download:`adhesion.py <../examples/adhesion.py>` in an empty directory
with ``python adhesion.py``. The project and registry table appear in
``my-cu-ni-calculation/``. The checkout recipe adds the tables below.

.. figure:: _static/figures/tutorials/adhesion-structures.svg
   :alt: Joined Cu and Ni layers in one periodic cell beside the isolated Ni and Cu slabs used as relaxed surface references.
   :target: _static/figures/tutorials/adhesion-structures.svg
   :width: 580px

   ASE views of the relaxed coordinates at the same scale. Each view shows a 4 × 3 array of in-plane repeats and omits the vacuum around the isolated slabs. Energies refer to one original cell per calculation.

The bars compare the four-atom cell with two isolated two-atom slabs.

.. figure:: _static/figures/tutorials/refine-relax-evaluate.svg
   :alt: ASE EMT energy of the relaxed Cu/Ni cell is 0.6922 eV. Relaxed Cu and Ni slabs have energies of 0.8840 and 1.3709 eV, a combined increase of 1.5627 eV.
   :target: _static/figures/tutorials/refine-relax-evaluate.svg
   :width: 580px

   Subtract the joined cell energy from the sum of the two isolated slab energies. The difference covers both contacts. Divide by twice the contact area to get the mean work of adhesion.

.. _sec-adhesion-run-the-example:

Run the example
---------------

ASE supplies EMT. From the checkout root, check the calculator and run the recipe.

.. code-block:: bash

   python - <<'PY'
   from ase.calculators.emt import EMT

   print(EMT())
   PY

To repeat the checkout recipe, set ``OUTPUT`` in ``examples/recipes/_support.py`` to a fresh directory.

.. code-block:: bash

   python examples/recipes/scan_partition.py

The :ref:`summary <sec-selection-follow-a-calculation>` goes to standard error.

.. note::

   What EMT can tell us here EMT is a workflow demonstration. Check a potential against the properties of the bulk crystals, surfaces and contacts you want to study before using it to predict adhesion.

.. _sec-adhesion-configure-the-calculator-and-prepare-bulk-structures:

Configure the calculator and prepare bulk structures
----------------------------------------------------

Start the notebook excerpts in a fresh directory.

.. code-block:: python

   from pathlib import Path
   import calm

   root = Path("my-cu-ni-calculation")
   output = root / "outputs"
   output.mkdir(parents=True)

.. code-block:: python

   # Use one demonstration potential for both bulks, the interface and the references.
   potential = calm.Potential(family="ase", model="EMT")
   surfaces = []
   for name in ("cu", "ni"):
       bulk = calm.tutorial_structure(name)
       result = calm.optimize_bulk(bulk, potential=potential, relax_cell=False, steps=100)
       surface = calm.generate_surfaces(result.require_converged(), miller=(1, 0, 0), layers=2).one()
       surfaces.append(surface)

Use the same potential throughout. Relax Cu (A) and Ni (B) at fixed cell
to 0.03 eV/Å within 100 steps. Require convergence before cutting the
two-layer slabs. Only the isolated references need vacuum.

.. _sec-adhesion-build-a-dense-periodic-bicrystal:

Build a dense periodic bicrystal
--------------------------------

.. code-block:: python

   search = calm.search_interfaces(
       *surfaces, max_principal_strain=0.05, max_supercell_index=2,
       max_atoms=100, max_candidates=1, surface_symmetry_mode="identity_only",
   )
   shortlist = search.pareto.top(1)
   if not shortlist:
       raise RuntimeError(search.summary())
   # Start both periodic contacts at 2.4 Å.
   interface = shortlist[0].build(alpha=0.4, gap=2.4, translation=(0.2, 0.35))

Build the top Pareto match at fractional shift (0.2, 0.35).
The default ``periodic_gap`` gives 2.4 Å at both contacts.

.. _sec-adhesion-refine-strain-partition-and-registry:

Refine strain partition and registry
------------------------------------

Rank the samples by total energy per current area. When area varies, an
energy offset can change the ranking. This scan determines neither the
equilibrium partition nor an interfacial excess.

.. code-block:: python

   # Choose how to share strain, then vary the in-plane shift at that partition.
   strain = calm.scan_strain_partition(
       interface, potential=potential, alphas=(0.0, 0.5, 1.0),
       target_metric="potential_energy_density_eV_per_A2",
   )
   registry = calm.search_registry(
       strain.require_best_interface(), potential=potential, steps=16, translation_step=0.08, seed=20260801,
   )
   refined = registry.require_best_interface()
   registry.write_table(output / "refinement-registry.csv")

The initial build has ``alpha=0.4``. The scan tests three other partitions
at the same fractional shift.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - ``alpha``
     - Interpretation
   * - ``0.0``
     - Leave A (Cu) unstretched and deform B (Ni).
   * - ``0.5``
     - Before relaxation at α = ½, the in-plane logarithmic strains applied by matching are equal and opposite in corresponding principal modes. Stresses and elastic energies can differ.
   * - ``1.0``
     - Leave B (Ni) unstretched and deform A (Cu).

The :ref:`scan <sec-sampling-strain-scans>` selects ``alpha=1``.
At that partition the :ref:`registry walk <sec-sampling-following-one-walk>`
finds a shift near (0, 1), equivalent to a shift near (0, 0). In
``refinement-registry.csv``, use the lowest ``objective_value``, which
may precede the last row. The effective seed depends on the input
identities, including the spglib version (2.8.0 here).

.. _sec-adhesion-relax-the-registry-refined-interface:

Relax the registry-refined interface
------------------------------------

.. code-block:: python

   # Relax the atoms while keeping the matched cell fixed.
   fixed_cell = calm.RelaxSettings(fmax=0.5, steps=100, relax_cell=False)
   relaxation = calm.relax_interface(refined, potential=potential, settings=fixed_cell)
   relaxed = relaxation.require_converged()

Atomic relaxation at fixed cell can change both gaps. Require convergence
within 100 steps at 0.5 eV/Å before calculating adhesion. This force
threshold alone cannot establish a minimum.

.. _sec-adhesion-evaluate-raw-and-referenced-energies:

Evaluate raw and referenced energies
------------------------------------

.. code-block:: python

   raw = calm.evaluate_energy(relaxed, potential=potential)
   # Separate and relax the slabs with 8 Å per side. Average over both contacts.
   convention = calm.EnergyConvention(formula="work_of_adhesion_relaxed_surfaces", n_interfaces=2)
   references = calm.evaluate_reference_energies(
       relaxation, convention=convention, potential=potential,
       reference_vacuum=8.0, surface_relaxation=fixed_cell,
   )
   adhesion = calm.derive_interfacial_energy(raw, references, convention=convention)

The raw energy is the relaxed bicrystal total in eV. To form the
:doc:`references <references>`, separate the slabs from this relaxed cell.
Relax each independently at fixed cell with the same EMT potential.
Adding 8 Å on each side leaves
16 Å between images at cleavage.

When reopening saved references, call ``require_source()`` before deriving
adhesion. This check performs no new surface relaxation.

.. code-block:: python

   references.require_source(
       relaxation, convention=convention, calculator_uid=potential.identity()["calculator_uid"],
       reference_vacuum=8.0, surface_relaxation=fixed_cell,
   )

Verify the provider separately and check ``raw`` against the joined state.
For strained bulk, omit
both surface controls. To test vacuum sensitivity, recompute only the
references and adhesion with 10 Å per side (the default). The 8 Å and
10 Å results can agree after rounding despite different reference cells.

The mean work of adhesion is

.. math::

   W_\mathrm{ad}
   =
   \frac{E_A^\mathrm{rel}+E_B^\mathrm{rel}-E_\mathrm{int}}
        {n_\mathrm{int} A},

where :math:`A` is one contact area and :math:`n_\mathrm{int}=2`.
The relaxed slab totals and joined energy are in eV.

.. _sec-adhesion-save-the-calculation:

Save the calculation
--------------------

Save the five results in a project created with the same potential.

.. code-block:: python

   project_dir = root / "refine-relax-evaluate.calm"
   search_name = "cu-ni-100-emt"
   with calm.open_project(project_dir, potential=potential) as project, calm.verbosity("quiet"):
       project.save(search, name=search_name)
       project.save(strain, name="strain")
       project.save(registry, name="registry")
       project.save(relaxation, name="relaxation")
       project.save(adhesion, name="adhesion")

.. _sec-adhesion-inspect-the-result:

Inspect the checkout run
------------------------

.. code-block:: text

   examples/recipes/outputs/refine-relax-evaluate/
   ├── refine-relax-evaluate.calm/
   ├── refinement-registry.csv
   ├── relaxation-results.csv
   ├── reference-energies.csv
   ├── raw-energies.csv
   ├── work-of-adhesion.csv
   └── run-summary.json

Check the counts and convention.

.. code-block:: bash

   python -m json.tool \
     examples/recipes/outputs/refine-relax-evaluate/run-summary.json

Look for ``3/3 valid`` and ``Converged``. With spglib 2.8.0 the recipe reports

.. code-block:: text

   Maximum force = 0.3624 eV/Å
   Contact area A = 6.1952 Å²
   EMT demonstration work of adhesion = 2.0207 J/m²
   Inspect …/refine-relax-evaluate/work-of-adhesion.csv

.. _sec-adhesion-reproduce-the-work-of-adhesion:

Reproduce the work of adhesion
------------------------------

Check the result using the rounded energies in the figure. The two contacts have a combined area of :math:`2 \times 6.1952` Å².

.. math::

   \frac{0.8840 + 1.3709 - 0.6922}{2 \times 6.1952}
     \simeq 0.1261\ \mathrm{eV/\text{\AA}^2}
     \simeq 2.02\ \mathrm{J/m^2}.

For full precision use ``reference-energies.csv`` and ``raw-energies.csv``.
Check both units in ``work-of-adhesion.csv``.

.. _sec-adhesion-testing-convergence:

Testing convergence
-------------------

Repeat the 16-proposal walk with longer runs and different seeds. Test
slab thickness and vacuum separately. If a reference fails to converge,
adhesion is unavailable.

For :ref:`work of separation <sec-energies-three-energy-differences>`,
which structures stay unrelaxed after cleavage? See :doc:`relaxation`.
