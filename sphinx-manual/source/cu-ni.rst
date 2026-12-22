Choose and follow a Cu/Ni interface
===================================

Choose and build a Cu(100)/Ni(110) cell whose repeats follow the surface
bases. In a separate comparison, vary both orientations and choose a
cell under an atom budget. The project lessons follow the original build
through strain partitioning, registry sampling, relaxation and two energy
calculations with ASE EMT.

Use the :doc:`standard installation <install>`. Run each command from the
folder containing its script. The scripts write POSCAR geometries and
JSON metadata.
They do not run VASP.

Four calculations in memory
----------------------------

Download any one script or save all four together in ``in_memory/``.
For the Pareto comparison alone, run lesson 04. The inputs and output path
are set at the start of each script's ``main()``. To repeat a calculation,
copy the script to a fresh directory or edit its ``output`` path.

* :download:`01_choose_surfaces.py <../../examples/in_memory/01_choose_surfaces.py>`
* :download:`02_choose_a_match.py <../../examples/in_memory/02_choose_a_match.py>`
* :download:`03_build_and_export.py <../../examples/in_memory/03_build_and_export.py>`
* :download:`04_compare_orientations.py <../../examples/in_memory/04_compare_orientations.py>`

.. code-block:: bash

   python 01_choose_surfaces.py
   python 02_choose_a_match.py
   python 03_build_and_export.py
   python 04_compare_orientations.py

Each script recreates its inputs independently. Inspect the results in
``outputs/`` beside the scripts. The Cu(100) top meets the Ni(110) bottom. Use
the supplied conventional cells, four stacking repeats on each side and
termination shift zero. Only the inspection slabs receive 8 Å of extra
vacuum per side.

Lessons 02 and 03 limit each supercell index to 6, the cell to 48 atoms and the
largest absolute principal Hencky strain to 0.05. Both matches have 28
atoms and the same lattice distance at the :doc:`comparison precision <ranking>`.
Read both signed maps in the terminal. Select the diagonal maps
``[[1, 0], [0, 4]]`` for Cu and ``[[-1, 0], [0, -3]]`` for Ni.
Rank is a property of the search. It does not specify this correspondence.

Inspect ``selected/POSCAR`` and ``selected/POSCAR.json``. At equal strain
partition the cell contains 16 Cu and 12 Ni atoms. The initial separations
are 2.1 Å inside and 2.3 Å across the periodic boundary.
For an example where species grouping changes the POSCAR site order,
see the :ref:`LiF/Li₂O readback recipe <sec-first-interface-inspect-the-result>`.

Compare orientations under a 30-atom budget
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Lesson 04 uses the :ref:`nine-pair sweep <orientation-comparison>` with
three stacking repeats per side. This changes the atom cost relative to
the four-repeat build. The limits of index 8 and maximum absolute
principal Hencky strain 0.15 allow a wider range of correspondences.
The search admits cells up to 1,000 atoms and retains up to 250 matches
per pair. Check ``outputs/orientations/pairs.csv`` for complete retention.

In each plot, find the point with the lowest ``d_cell`` on or to the left
of the dashed 30-atom line.

* ``one.png`` shows eight Cu(100)/Ni(111) matches. The 27-atom choice
  has distance 0.207462. The 33-atom alternative exceeds the budget.
* ``two.png`` adds Ni(110) at fixed Cu(100). Among 36 matches, two
  21-atom correspondences tie at 0.084128.
* ``all.png`` allows (100), (110) and (111) on both sides. Among 189
  matches, four six-atom occurrences tie at 0.071409.

Each front has three distinct points. In ``front.csv``, inspect the
``budget_choice`` rows for each ``scope``. The occurrence IDs distinguish
coincident matches. Increasing the budget to 33 or 39 atoms lowers the
pooled distance to 0.057010 or 0.051411. These are geometric trade-offs.

One study across nine processes
---------------------------------

Return to the four-repeat model from lesson 03. Save these files together
in ``with_project/``, including the helper. Run each command from that folder.
The layers, search bounds and output path are shared in ``_study.py``.
For a new study, set ``OUTPUT`` there to a fresh directory before starting
at 01. Keep it unchanged throughout the sequence.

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

The first process prepares both bulks at fixed cell with EMT so that
subsequent calculations have calculator provenance. It saves ``cu-prep`` and
``ni-prep`` before matching. If interrupted, rerun 01 with unchanged settings
to reuse verified calculations and search the missing pairs. The project at
``outputs/cu-ni.calm`` stores each named search separately.
The second process freezes the signed diagonal occurrence as ``pick``.
The third adds only missing Cu(110) pairs. A repeat adds zero searches.
If a pair fails in 01 or 03, the project keeps each completed search
with full retention. Correct the failed input and repeat that lesson
with the same bounds. Lesson 04 waits for all four searches.

To check the fourth lesson from the same directory, reopen the original
selection and declare all four pairs. This reads the saved searches without
running the matcher.

.. code-block:: python

   import calm

   with calm.open_project("outputs/cu-ni.calm", read_only=True) as project:
       project.require("pick", "built")
       chosen = project.load("pick").one()
       comparison = project.orientations("").compare(
           millers_a=[(1, 0, 0), (1, 1, 0)], millers_b=[(1, 1, 0), (1, 1, 1)]
       )
   print(len(comparison.pareto()), comparison.is_pareto(chosen))

Both versions of lesson 04 write PNGs by default. Set ``make_plots = False``
in the script before running it to write only the same CSV tables.

The four ordered pairs retain 2, 1, 2 and 0 matches. Cu(110)/Ni(111)
completed with no match. An incomplete or truncated population cannot
support this comparison. Under ``outputs/``, open ``comparison/scope-4.png`` to see the pooled
front. In ``comparison/scope-4.csv``, compare the
original ``is_pareto`` column to ``pooled_pareto``. The one-, two- and
four-pair fronts contain 2, 3 and 2 occurrences. The 8-atom Cu(110)/Ni(110)
cell dominates the diagonal pick on size and distance. It does not meet the
original orientation constraint. The saved pick remains unchanged.
These objectives cannot establish thermodynamic stability.

Choose a strain partition
-------------------------

After 02 you can skip the comparison in 03–04. The default route also
skips 05. To inspect five partitions of the 28-atom model, run

.. code-block:: bash

   python 05_scan_strain_partition.py

Both slabs share a coherent in-plane cell. At α = 0 Cu is unstretched in
plane. At α = 1 Ni is unstretched. At α = 0.5 the magnitudes of their
principal log strains are equal. The :doc:`partition scan <partition>`
holds the correspondence, translation and initial gaps fixed.

Inspect ``partition/samples.csv`` under ``outputs/``. The smallest unrelaxed
total energy per area on this grid is 0.20193843 eV/Å² at α = 0. The area
changes with α, so even adding a constant to all five total energies can
change their ordering after division by area. This comparison includes
bulk energy, samples one translation and omits relaxation. It cannot
establish an equilibrium strain partition.

Refine the registry and relax
-----------------------------

Leave ``USE_SCAN = False`` in ``_study.py`` to start from ``built`` at α = 0.5,
even after running 05. To use the lowest sampled density instead, run 05
and set ``USE_SCAN = True`` for 06–09. That route prefixes names with
``scanned-`` and writes to ``outputs/scanned/``. Both routes preserve the
original pick and geometry in the same project.

.. code-block:: bash

   python 06_refine_registry.py
   python 07_relax_interface.py

Lesson 06 takes either the initial build or the complete scan's
``scan.require_best_interface()``. It saves a named registry search.
Compare the 17 rows in ``registry/samples.csv`` with ``registry/POSCAR``.
Lesson 07 takes ``registry.require_best_interface()`` and relaxes the atoms
at fixed cell. If it stops before convergence, inspect the saved
``relaxation-attempt-1``, increase ``steps`` and rerun 07. The script saves
``relaxed/POSCAR`` only after meeting the 0.05 eV/Å force target.

For each handoff, ``require_source()`` checks geometry and occurrence.
Pass ``settings`` and ``calculator_uid`` to check those values too.
A mismatch raises ``calm.UnsupportedOperationError``. To check the exact stored
evidence, compare ``project.lineage(obj).root_content_id`` with the saved
name's content ID.

.. _sec-cu-ni-interfacial-energy:

Compare work of adhesion and interfacial energy
-----------------------------------------------

Run either or both lessons after 07. Registry, relaxation and adhesion in
earlier studies were numbered 05–07. Keep the original output directory
and default fixed route to use their saved results directly in 09.

.. code-block:: bash

   python 08_work_of_adhesion.py
   python 09_interfacial_energy.py

Both use the same converged joined state and identified ASE EMT calculator.
The first energy lesson saves ``raw``. The other reuses it only after
``project.check_reuse()`` verifies the exact calculation.

* In ``adhesion.csv``, subtract the joined energy from the sum of the two
  relaxed slab energies. The isolated slabs have 8 Å of extra vacuum per
  face. Positive work means joining lowers the energy.
* In ``interfacial-energy.csv``, subtract the strained bulk energy from the
  joined energy. Positive excess puts the joined cell above its
  :ref:`coherently strained bulks <sec-energies-strained-bulk-interface-excess-energy>`.
  Each periodic parent cell has four formula units. Use the energy per
  formula unit μ and the counts in the joined cell, 16 Cu and 12 Ni.
  These references have no free surfaces or vacuum.

For example, to reproduce the fixed-route excess after either energy
lesson, reopen the calculation from the script directory.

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
