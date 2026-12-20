Work of adhesion of Cu and Ni
=============================

For a coherent Cu(100)/Ni(100) interface, the work of adhesion is the energy released per unit area when two relaxed slabs join at fixed in-plane lattice vectors.

The :download:`standalone script <../examples/adhesion.py>` requires the ``science`` and ``project`` extras. Run ``python adhesion.py`` in an empty directory. It prints the work of adhesion in J/m² and writes a project and a registry table under ``my-cu-ni-calculation/``. The additional energy and convergence tables below come from checkout lesson 03.

Separation breaks **both periodic Cu/Ni contacts**. The joined state is one relaxed bicrystal. The separated state consists of two slabs, each relaxed independently in vacuum with the same in-plane cell as the bicrystal. The script uses ASE EMT for all three calculations.

.. figure:: _static/figures/tutorials/adhesion-structures.svg
   :alt: Joined Cu and Ni layers in one periodic cell beside the isolated Ni and Cu slabs used as relaxed surface references.
   :target: _static/figures/tutorials/adhesion-structures.svg
   :width: 580px

   ASE views of the relaxed coordinates at the same scale. Each view shows a 4 × 3 array of in-plane repeats and omits the vacuum around the isolated slabs. Energies refer to one original cell per calculation.

The joined bar below represents the four-atom cell on the left. The two segments of the separated bar give the energies of the two-atom Cu and Ni slabs on the right.

.. figure:: _static/figures/tutorials/refine-relax-evaluate.svg
   :alt: ASE EMT energy of the relaxed Cu/Ni cell is 0.6922 eV. Relaxed Cu and Ni slabs have energies of 0.8840 and 1.3709 eV, a combined increase of 1.5627 eV.
   :target: _static/figures/tutorials/refine-relax-evaluate.svg
   :width: 580px

   Subtract the joined cell energy from the sum of the two isolated slab energies. The difference covers both contacts. Divide by twice the contact area to get the mean work of adhesion.

.. _sec-adhesion-run-the-example:

Run the example
---------------

Use the ``science`` and ``project`` extras and run from the checkout root. ASE includes EMT. Check that you can create the calculator.

.. code-block:: bash

   python - <<'PY'
   from ase.calculators.emt import EMT

   print(EMT())
   PY

Choose an unused work directory for the script.

.. code-block:: bash

   python examples/with_project/03_refine_relax_evaluate.py \
     --work-dir examples/work/refine-relax-evaluate

The script calls ``calm.set_verbosity("summary")`` before ``run()``. Follow the ``Strain scan``, ``Registry`` and ``Relaxation`` lines on standard error. If you run the excerpts in a notebook, you can turn on the same setting after importing CALM.

.. note::

   What EMT can tell us here EMT is a workflow demonstration. Check a potential against the properties of the bulk crystals, surfaces and contacts you want to study before using it to predict adhesion.

.. _sec-adhesion-configure-the-calculator-and-prepare-bulk-structures:

Configure the calculator and prepare bulk structures
----------------------------------------------------

Follow ``run()`` in ``examples/with_project/03_refine_relax_evaluate.py``. To run the excerpts in a notebook, set up a fresh output directory first.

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
       if not result.converged:
           raise RuntimeError(f"Bulk optimization failed for {name}.")
       surface = calm.generate_surfaces(result.material, miller=(1, 0, 0), layers=2).one()
       surfaces.append(surface)

``calm.Potential`` describes the calculator to use throughout the lesson. ``calm.optimize_bulk`` takes a bulk structure and returns a result. Check ``result.converged`` before passing ``result.material`` to surface generation. The Cu slab becomes A and the Ni slab becomes B.

The script allows up to 100 steps to reach a force threshold of 0.03 eV/Å. Since ``relax_cell=False``, the bulk lattice parameters remain at their input values.

The program prepares two-layer (100) slabs of Cu and Ni. By default CALM adds no padding. You will choose the padding when you calculate the surface references.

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

The search limits the maximum absolute principal strain to 0.05, the supercell index to 2 and the atom count to 100. The script builds the top Pareto candidate with an initial in-plane translation of ``(0.2, 0.35)``.

Setting ``gap=2.4`` and leaving ``periodic_gap`` at its default gives **2.4 Å at both interfaces**. Cu meets Ni inside the cell, and Ni meets the next copy of Cu across the periodic boundary.

.. _sec-adhesion-refine-strain-partition-and-registry:

Refine strain partition and registry
------------------------------------

The example selects the lowest sampled total energy per current area. If area varies, a constant offset in total energy can change which partition wins. This score alone cannot establish an equilibrium partition or an interfacial excess.

.. code-block:: python

   # Choose how to share strain, then vary the in-plane shift at that partition.
   strain = calm.scan_strain_partition(
       interface, potential=potential, alphas=(0.0, 0.5, 1.0),
       target_metric="potential_energy_density_eV_per_A2",
   )
   if strain.status != "completed" or strain.best_interface is None:
       raise RuntimeError(f"Strain scan did not complete: {strain.status}")
   registry = calm.search_registry(
       strain.best_interface, potential=potential, steps=16, translation_step=0.08, seed=20260801,
   )
   if registry.status != "completed" or registry.best_interface is None:
       raise RuntimeError(f"Registry search did not complete: {registry.status}")
   registry.write_table(output / "refinement-registry.csv")

The initial build uses ``alpha=0.4``. The scan compares three other ways of sharing the strain at the same fractional shift.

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

Read the two ``best_interface`` results in order.

#. ``strain.best_interface`` has the :ref:`lowest sampled potential energy per area <sec-sampling-strain-scans>`. For these inputs the scan chooses ``alpha=1``, leaving Ni unstretched.
#. ``registry.best_interface`` holds that partition fixed and uses the :ref:`lowest-energy shift found in the walk <sec-sampling-following-one-walk>`. The 16 proposals use a fractional step of 0.08 and seed ``20260801``. In the spglib 2.8.0 reference run, the chosen shift is near ``(0, 1)``, close to ``(0, 0)`` under in-plane periodicity.

The effective registry seed depends on the requested seed and input identities, which include the spglib version. A fresh run with another version can sample different shifts and give different forces and adhesion.

Check ``refinement-registry.csv``. Compare the row with the lowest ``objective_value`` to the last row. The walk can end away from its best point.

.. _sec-adhesion-relax-the-registry-refined-interface:

Relax the registry-refined interface
------------------------------------

.. code-block:: python

   # Relax the atoms while keeping the matched cell fixed.
   fixed_cell = calm.RelaxSettings(fmax=0.5, steps=100, relax_cell=False)
   relaxation = calm.relax_interface(registry.best_interface, potential=potential, settings=fixed_cell)
   if not relaxation.converged:
       raise RuntimeError(relaxation.termination_reason)

The fixed-cell relaxation starts from ``registry.best_interface``. The optimizer has up to 100 steps to bring the maximum force below 0.5 eV/Å. With ``relax_cell=False``, the coherent cell stays fixed. The atoms can move, so the two gaps can change from their initial 2.4 Å.

Convergence at this threshold does not prove global stability or even establish a local minimum. If relaxation fails, the script stops before it calculates adhesion.

.. _sec-adhesion-evaluate-raw-and-referenced-energies:

Evaluate raw and referenced energies
------------------------------------

.. code-block:: python

   raw = calm.evaluate_energy(relaxation.interface, potential=potential)
   # Separate and relax the slabs with 8 Å per side. Average over both contacts.
   convention = calm.EnergyConvention(formula="work_of_adhesion_relaxed_surfaces", n_interfaces=2)
   references = calm.evaluate_reference_energies(
       relaxation, convention=convention, potential=potential,
       reference_vacuum=8.0, surface_relaxation=fixed_cell,
   )
   adhesion = calm.derive_interfacial_energy(raw, references, convention=convention)

``calm.evaluate_energy`` gives the total energy in eV of the relaxed bicrystal. To calculate work of adhesion, CALM also needs the energies of the separated slabs. The convention ``work_of_adhesion_relaxed_surfaces`` with ``n_interfaces=2`` accounts for both periodic contacts.

For this convention, CALM separates the two slabs from the relaxed bicrystal. The argument ``reference_vacuum=8.0`` adds 8 Å to **each side** of each slab, leaving 16 Å between periodic images at cleavage. CALM then relaxes each isolated slab at fixed cell using the same EMT calculator specification.

To assess sensitivity to the reference vacuum, change only ``reference_vacuum`` to 10.0 (the default per side). Rerun the ``references`` and ``adhesion`` assignments. Compare ``adhesion.value_J_per_m2`` with the 8 Å result. Reuse the same ``relaxation`` and ``raw`` because neither the registry search nor the bicrystal depends on this padding.

The work of adhesion is

.. math::

   W_\mathrm{ad}
   =
   \frac{E_A^\mathrm{rel}+E_B^\mathrm{rel}-E_\mathrm{int}}
        {n_\mathrm{int} A},

where the numerator is the sum of the two relaxed slab totals in eV minus the relaxed bicrystal energy. Each contact has area :math:`A`. Dividing by :math:`2A` gives the average work of adhesion over both contacts.

The raw energies remain separate from the derived result. Changing the reference process, area source, or interface multiplicity changes the scientific meaning of the derived quantity.

.. _sec-adhesion-save-the-calculation:

Save the calculation
--------------------

The calculations above run without an open project. Create the project with the same potential and save the results by name.

.. code-block:: python

   project_dir = root / "refine-relax-evaluate.calm"
   search_name = "cu-ni-100-emt"
   with calm.open_project(project_dir, potential=potential) as project, calm.verbosity("quiet"):
       project.save(search, name=search_name)
       project.save(strain, name="strain")
       project.save(registry, name="registry")
       project.save(relaxation, name="relaxation")
       project.save(adhesion, name="adhesion")

``calm.verbosity("quiet")`` suppresses the five save summaries inside this block. All five results are still saved, and any error still propagates. On exit, CALM restores the previous verbosity.

.. _sec-adhesion-inspect-the-result:

Inspect the checkout run
------------------------

The script creates the following files.

.. code-block:: text

   examples/work/refine-relax-evaluate/
   ├── refine-relax-evaluate.calm/
   └── outputs/
       ├── refinement-registry.csv
       ├── relaxation-results.csv
       ├── reference-energies.csv
       ├── raw-energies.csv
       ├── work-of-adhesion.csv
       └── run-summary.json

Check the result counts and the energy convention in the summary.

.. code-block:: bash

   python -m json.tool \
     examples/work/refine-relax-evaluate/outputs/run-summary.json

For the bundled structures, look for ``3/3 valid`` in the strain scan and ``Converged`` in the interface relaxation summary. The script checks the returned results before evaluating adhesion. The reference run with spglib 2.8.0 printed

.. code-block:: text

   Maximum force = 0.3624 eV/Å
   Contact area A = 6.1952 Å²
   EMT demonstration work of adhesion = 2.0207 J/m²
   Inspect …/outputs/work-of-adhesion.csv

Check your own result using the raw and reference energies in the output directory and the two contact areas.

.. _sec-adhesion-reproduce-the-work-of-adhesion:

Reproduce the work of adhesion
------------------------------

Check the result using the rounded energies in the figure. The two contacts have a combined area of :math:`2 \times 6.1952` Å².

.. math::

   \frac{0.8840 + 1.3709 - 0.6922}{2 \times 6.1952}
     \simeq 0.1261\ \mathrm{eV/\text{\AA}^2}
     \simeq 2.02\ \mathrm{J/m^2}.

For the full precision calculation, take the Cu and Ni totals from ``reference-energies.csv`` and the joined total from ``raw-energies.csv``. Compare the result with both columns in ``work-of-adhesion.csv``.

.. _sec-adhesion-testing-convergence:

Testing convergence
-------------------

Sixteen registry proposals sample a small part of the translation space. Repeat the search with a longer walk and different seeds to see how much the starting registry influences the relaxed energy. Check thickness and vacuum convergence separately. If a required reference calculation fails or does not converge, report the derived result as unavailable.

Compare the :ref:`three energy differences <sec-energies-three-energy-differences>`. For work of separation, which of the three structures would you leave unrelaxed after cleavage? See :doc:`relax and evaluate <relaxation>` for the corresponding calls.
