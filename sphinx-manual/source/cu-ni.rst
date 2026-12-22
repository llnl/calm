Choose and follow a Cu/Ni interface
===================================

Choose a Cu(100)/Ni(110) match by its signed maps. Compare orientations
under an atom budget, then follow the original match through ASE EMT
relaxation and energy calculations.

After :doc:`installation <install>`, run each command from its script directory.
The scripts write POSCAR and JSON files without running VASP.

Example gallery
---------------

.. list-table::
   :header-rows: 1

   * - Task
     - Lesson and output
   * - Build the exact match
     - In memory 01–03. Use both signed maps and check both periodic
       contacts in the POSCAR companion.
   * - Compare geometric fronts
     - In memory 04. Inspect the :ref:`one-pair, subset and pooled fronts <cu-ni-budget-fronts>`.
       Saved study 01–04 keeps a fixed pick while the comparison changes.
   * - Refine the fixed pick
     - Saved study 05–07. Inspect strain and registry CSVs, then check
       fixed-cell convergence.
   * - Choose energy references
     - Saved study 08–09. Compare :ref:`adhesion and strained-bulk excess <sec-cu-ni-interfacial-energy>`
       from the same relaxed interface.

Four calculations in memory
----------------------------

Each script runs independently in ``in_memory/``. For a rerun, change
``output`` in ``main()`` or start in a fresh directory.

* :download:`01_choose_surfaces.py <../../examples/in_memory/01_choose_surfaces.py>`
* :download:`02_choose_a_match.py <../../examples/in_memory/02_choose_a_match.py>`
* :download:`03_build_and_export.py <../../examples/in_memory/03_build_and_export.py>`
* :download:`04_compare_orientations.py <../../examples/in_memory/04_compare_orientations.py>`

.. code-block:: bash

   python 01_choose_surfaces.py
   python 02_choose_a_match.py
   python 03_build_and_export.py
   python 04_compare_orientations.py

Inspect the Cu(100) top and Ni(110) bottom at shift zero in ``outputs/``.
Each slab has four stacking repeats. Only the inspection copies have
8 Å of vacuum per side.

Limit each index to 6, the cell to 48 atoms and the maximum absolute
principal Hencky strain to 0.05. Two 28-atom matches tie at the
:doc:`comparison precision <ranking>`.
Choose by both signed maps, Cu ``[[1, 0], [0, 4]]`` and Ni ``[[-1, 0], [0, -3]]``.

Check ``selected/POSCAR`` and its :doc:`JSON companion <exports>` for
16 Cu and 12 Ni atoms at equal partition. The gaps are 2.1 Å inside
the cell and 2.3 Å across the boundary.

.. _cu-ni-budget-fronts:

Compare orientations under a 30-atom budget
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Lesson 04 uses :ref:`nine pairs <orientation-comparison>` and three
stacking repeats per side, changing the atom cost. The limits are index
8, strain 0.15, 1,000 atoms and 250 retained matches per pair. Check
``outputs/orientations/pairs.csv`` for complete retention.

Minimize ``d_cell`` on or left of the dashed 30-atom line.

* ``one.png`` shows eight Cu(100)/Ni(111) matches. The 27-atom choice
  has distance 0.207462. The 33-atom alternative exceeds the budget.
* ``two.png`` adds Ni(110) at fixed Cu(100). Among 36 matches, two
  21-atom correspondences tie at 0.084128.
* ``all.png`` allows (100), (110) and (111) on both sides. Among 189
  matches, four six-atom occurrences tie at 0.071409.

Each front has three distinct points. Compare occurrence IDs in the
``budget_choice`` rows of ``front.csv`` by ``scope``. Budgets of 33 and
39 atoms lower the pooled distance to 0.057010 and 0.051411.

.. list-table:: Lesson 04 plots from the same run

   * - .. image:: _static/figures/tutorials/cu-ni-budget-one.png
          :alt: One pair. The 27-atom point lies inside the 30-atom budget.
          :target: _static/figures/tutorials/cu-ni-budget-one.png
     - .. image:: _static/figures/tutorials/cu-ni-budget-two.png
          :alt: Two pairs. Two 21-atom matches tie for best distance within budget.
          :target: _static/figures/tutorials/cu-ni-budget-two.png
     - .. image:: _static/figures/tutorials/cu-ni-budget-all.png
          :alt: Nine pairs. The best distance within budget occurs at six atoms.
          :target: _static/figures/tutorials/cu-ni-budget-all.png

One study across nine processes
---------------------------------

Keep these files together in ``with_project/``. Use one fresh ``OUTPUT``
directory per study throughout the sequence.

* :download:`_study.py <../../examples/with_project/_study.py>` defines the bounds and checks saved inputs.
* :download:`01_start_study.py <../../examples/with_project/01_start_study.py>`
* :download:`02_reopen_and_select.py <../../examples/with_project/02_reopen_and_select.py>`
* :download:`03_add_orientations.py <../../examples/with_project/03_add_orientations.py>`
* :download:`04_compare_saved_searches.py <../../examples/with_project/04_compare_saved_searches.py>`
* :download:`05_scan_strain_partition.py <../../examples/with_project/05_scan_strain_partition.py>`
* :download:`06_refine_registry.py <../../examples/with_project/06_refine_registry.py>`
* :download:`07_relax_interface.py <../../examples/with_project/07_relax_interface.py>`
* :download:`08_work_of_adhesion.py <../../examples/with_project/08_work_of_adhesion.py>`
* :download:`09_interfacial_energy.py <../../examples/with_project/09_interfacial_energy.py>`

.. code-block:: bash

   python 01_start_study.py
   python 02_reopen_and_select.py
   python 03_add_orientations.py
   python 04_compare_saved_searches.py

In ``outputs/cu-ni.calm``, lesson 01 saves the fixed-cell EMT preparations
``cu-prep`` and ``ni-prep``. Lesson 02 saves the diagonal occurrence as
``pick``. Lesson 03 adds missing Cu(110) pairs. Restart 01 or 03 with
unchanged bounds to reuse verified preparations and complete searches.

Reopen all four searches for lesson 04 without rematching.

.. code-block:: python

   import calm

   with calm.open_project("outputs/cu-ni.calm", read_only=True) as project:
       project.require("pick", "built")
       chosen = project.load("pick").one()
       comparison = project.orientations("").compare(
           millers_a=[(1, 0, 0), (1, 1, 0)], millers_b=[(1, 1, 0), (1, 1, 1)]
       )
   print(len(comparison.pareto()), comparison.is_pareto(chosen))

Set ``make_plots = False`` in either lesson 04 for CSV alone. In
``outputs/comparison/scope-4.csv`` compare ``is_pareto`` with ``pooled_pareto``
and inspect ``scope-4.png``. Pool only complete, fully retained searches.
The counts are 2, 1, 2 and 0. Cu(110)/Ni(111) completed with no match.

The one-, two- and four-pair fronts contain 2, 3 and 2 occurrences.
The 8-atom Cu(110)/Ni(110) cell improves both objectives but changes the
orientation. The saved ``pick`` remains fixed.

Choose a strain partition
-------------------------

After 02, skip 03–05 for the fixed route or sample five partitions with

.. code-block:: bash

   python 05_scan_strain_partition.py

The :doc:`partition scan <partition>` fixes correspondence, shift and gaps.
In ``outputs/partition/samples.csv`` the lowest unrelaxed density is
0.20193843 eV/Å² at α = 0 (Cu unstretched). At α = 1 Ni is unstretched.
The area varies, so a constant energy offset can change the ranking.
One unrelaxed shift including bulk energy cannot determine equilibrium.

Refine the registry and relax
-----------------------------

With ``USE_SCAN = False`` in ``_study.py``, lesson 06 starts from ``built``
at α = 0.5. To use the best complete scan sample, set ``USE_SCAN = True``
for 06–09 after running 05. Results use ``scanned-`` names and
``outputs/scanned/``, preserving the original build.

.. code-block:: bash

   python 06_refine_registry.py
   python 07_relax_interface.py

Compare the 17 rows in ``registry/samples.csv`` with ``registry/POSCAR``.
Lesson 07 relaxes ``registry.require_best_interface()`` at fixed cell.
If unconverged, inspect ``relaxation-attempt-1``, increase ``steps``
and rerun 07. Only convergence at 0.05 eV/Å permits ``relaxed/POSCAR``.

Use ``require_source()`` with ``settings`` and ``calculator_uid`` to check
the calculation, geometry and occurrence. For exact stored evidence compare
``project.lineage(obj).root_content_id`` with the saved name’s content ID.

.. _sec-cu-ni-interfacial-energy:

Compare work of adhesion and interfacial energy
-----------------------------------------------

Run either or both lessons after 07. Registry, relaxation and adhesion in
earlier studies were numbered 05–07. Keep the original output directory
and default fixed route to use their saved results directly in 09.

.. code-block:: bash

   python 08_work_of_adhesion.py
   python 09_interfacial_energy.py

Both lessons use the same converged EMT state. The first saves ``raw``.
The second verifies it with ``project.check_reuse()``.

* For ``adhesion.csv`` subtract the joined energy from the relaxed slab
  totals (8 Å vacuum per face). Positive work favors joining.
* For ``interfacial-energy.csv`` subtract the :ref:`strained bulk energies <sec-energies-strained-bulk-interface-excess-energy>`
  from the joined total. Each periodic parent contains four formula units
  and no vacuum. Scale the energies per formula unit by the joined counts.

Reproduce the fixed-route excess from the script directory after either lesson.

.. code-block:: python

   import calm

   potential = calm.Potential("ase", "EMT")
   with calm.open_project("outputs/cu-ni.calm", potential=potential, read_only=True) as project:
       relaxation = project.load("relaxation")
       relaxed = relaxation.require_converged()
       check = project.check_reuse(relaxed, operation="evaluate_energy", name="raw")
       if check["decision"] != "verified":
           raise ValueError(check["reason"])
       raw = project.load("raw")

   convention = calm.EnergyConvention(formula="interface_excess_strained_bulk", n_interfaces=2)
   refs = calm.evaluate_reference_energies(relaxation, potential=potential, convention=convention)
   result = calm.derive_interfacial_energy(raw, refs, convention=convention)
   print(result.value_J_per_m2)

Lesson 09 saves these references and the result as ``strained-bulks`` and
``interface-excess``. The original ``refs`` and ``adhesion`` remain available.
For α = 0.5, verify the numerator
``E_joined − 16 μ_Cu − 12 μ_Ni = 3.943967 eV``. Divide by twice the
single-contact area of 26.173873 Å². Multiplying 0.07534167 eV/Å² by
16.02176634 gives **1.207107 J/m²**. The mean work of adhesion is
**1.846904 J/m²**. With the sampled α = 0 these become **1.130011** and
**1.939364 J/m²**, respectively.

These means cover the Cu-top/Ni-bottom and Ni-top/Cu-bottom contacts,
which may be inequivalent. Neither energy follows from geometric rank.
EMT illustrates the method. Validate your calculator and check convergence
before interpreting the values quantitatively. The separate
:doc:`adhesion tutorial <adhesion>` uses Cu(100)/Ni(100).
