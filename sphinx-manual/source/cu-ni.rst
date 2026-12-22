Choose and follow a Cu/Ni interface
===================================

Choose and build a Cu(100)/Ni(110) cell whose repeats follow the surface
bases. In a separate comparison, vary both orientations and choose a
cell under an atom budget. The project lessons follow the original build
through optional registry sampling, relaxation and adhesion with ASE EMT.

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

One study across seven processes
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
* :download:`05_refine_registry.py <../../examples/with_project/05_refine_registry.py>`
* :download:`06_relax_interface.py <../../examples/with_project/06_relax_interface.py>`
* :download:`07_work_of_adhesion.py <../../examples/with_project/07_work_of_adhesion.py>`

.. code-block:: bash

   python 01_start_study.py
   python 02_reopen_and_select.py
   python 03_add_orientations.py
   python 04_compare_saved_searches.py

The first process prepares both bulks at fixed cell with EMT so that
subsequent calculations have calculator provenance. The project at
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

Optional registry, relaxation and adhesion
-------------------------------------------

.. code-block:: bash

   python 05_refine_registry.py
   python 06_relax_interface.py
   python 07_work_of_adhesion.py

Compare the initial geometry with ``registry/POSCAR``, the best sampled
fractional shift, and ``relaxed/POSCAR``, the converged fixed-cell result.
Inspect the maximum force against 0.05 eV/Å. If 06 stops before convergence,
it saves the terminal evidence as ``relaxation-attempt-1``, then uses a new
number for each further unsuccessful attempt. Increase ``steps`` and rerun
``python 06_relax_interface.py`` from the saved registry. Continue to 07
once the fixed-cell relaxation converges.

The registry and reference calls run inside ``project.record()`` so their
attempts carry software evidence. To verify the input, call
``registry.require_source(built)`` or ``relaxation.require_source(refined)``.
Both check geometry and occurrence. Pass ``settings`` and ``calculator_uid``
to check those values too. A mismatch raises ``calm.UnsupportedOperationError``.
For exact stored evidence compare ``project.lineage(obj).root_content_id``
with the corresponding saved name's content ID.

In ``adhesion.csv``, subtract the
joined energy from the sum of the two relaxed slab energies and divide
by twice the contact area. Multiplying eV/Å² by 16.02176634 gives J/m².
The mean over the two contacts is about 1.85 J/m² in this demonstration.
Quantitative interpretation requires a validated potential and convergence
checks. The separate :doc:`partition scan <adhesion>` uses different cuts
and build settings.
