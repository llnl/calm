Slab thickness and surface export
=================================

Changing slab thickness can change the opposite termination. Inspect
:ref:`the attainable cuts <sec-inputs-preview-thickness>` before comparing
energies. The Cu/Ni example keeps the contact chemistry fixed.

The :download:`standalone script <../examples/thickness.py>` runs the slab examples and exports an isolated slab.

.. _sec-thickness-generate-and-select:

Generate and select
-------------------

Use signed Miller indices in the standardized conventional basis.
Reversing the indices reverses the normal. Recheck both terminations.
At fixed orientation,
``termination_shift`` selects the cut. Compare both faces and composition.

.. code-block:: python

   import calm

   material = calm.Material.from_ase(calm.tutorial_structure("lif"))
   surfaces = calm.generate_surfaces(
       material,
       miller=(1, 0, 0),
       layers=4,
   )
   for slab in surfaces:
       print(slab.termination_shift, slab.termination_bottom, slab.termination_top)

   surface_a = surfaces.one(termination_top="LiF", termination_shift=0)
   print(surface_a.miller, surface_a.termination_top)
   print(surface_a.generation["construction"])

Choose either ``layers`` (stacking steps) or ``thickness`` (target span).
Read ``thickness_A`` for the occupied span and ``cut_fractional`` for the
cut within a step. Vacuum defaults to zero.

``parent_normal_repeat_order`` counts steps in the shortest exact normal
translation. The remainder ``parent_phase_steps`` vanishes for whole
repeats. Closure alone establishes neither equivalent contacts nor
thickness convergence.

.. code-block:: python

   li2o = calm.Material.from_ase(calm.tutorial_structure("li2o"))
   surface_b = calm.generate_surfaces(
       li2o, miller=(1, 0, 0), layers=4
   ).one(termination_bottom="O", termination_shift=1)

For ``LookupError``, remove conflicting face criteria. For
``calm.AmbiguousSelectionError``, specify the opposite face or shift.
Enumeration order does not rank stability. Check :doc:`molecular` for bond preservation.

Classification requires a periodic stacking translation within 96 repeats
at fractional tolerance 10⁻⁸. On failure, check the reported closest repeat
and indices against ``material.conventional_atoms().cell``. A finite slab
may still exist. Thickness and vacuum cannot extend the search.

.. _sec-thickness-preview-thickness-before-building:

Preview thickness before building
---------------------------------

Li₂O(111) cuts can have different occupied spans at the same step count.

.. code-block:: python

   import calm

   oxide = calm.tutorial_structure("li2o")
   rows = calm.preview_thickness(oxide, miller=(1, 1, 1), thickness=7.0)
   for row in rows:
       print(row["termination_shift"], row["minimum"]["layers"],
             row["exact"]["layers"], row["generation"]["layers"])

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Shift
     - Top / bottom
     - Minimum steps
     - Exactly closing steps
     - Current generation steps
   * - 0
     - O / Li
     - 3
     - 3
     - 4
   * - 1
     - Li / Li
     - 4
     - 6
     - 4
   * - 2
     - Li / O
     - 3
     - 3
     - 4

* ``minimum`` uses the fewest steps spanning at least the target minus 0.0001 Å.
* ``exact`` also completes parent repeats. Shift 1 needs 18 atoms spanning 14.778 Å.
* ``generation`` predicts the shared count from conventional plane spacing,
  increasing it until every cut meets the target.

.. figure:: _static/figures/use/oxide-thickness.svg
   :alt: Three four-step Li₂O(111) cuts aligned on their bottom planes. The two Li faces of shift 1 are closer together than the outer planes of shifts 0 and 2.
   :target: _static/figures/use/oxide-thickness.svg
   :width: 580px

   The three slabs generated for the 7 Å target each contain twelve atoms per primitive surface cell. Each side view shows two in-plane repeats. The brackets measure the occupied span. The dashed line marks the requested minimum above the bottom plane.

Compare ``thickness_A``, ``overshoot_A`` and ``n_atoms`` per primitive cell.
Small stacking offsets can give large exact repeats. Automatic generation
rejects ``within_layer_limit=False``. For the six-step Li/Li model, use
``calm.generate_surfaces(oxide, miller=(1, 1, 1), layers=6).one(termination_shift=1)``.

.. _sec-thickness-use-surfaces-directly-or-save-them:

Use surfaces directly or save them
----------------------------------

Standalone surfaces are ready for matching:

.. code-block:: python

   search = calm.search_interfaces(surface_a, surface_b)

For a study that must be reopened, save the exact inputs:

.. code-block:: python

   with calm.open_project("interface-study.calm") as project:
       project.save(material, name="lif")
       project.save(surface_a, name="lif-100-top-lif")
       project.save(li2o, name="li2o")
       project.save(surface_b, name="li2o-100-bottom-o")

.. _sec-thickness-build-a-dense-periodic-bicrystal:

Build a dense periodic bicrystal
--------------------------------

The **c** vector stays normal to the possibly oblique **a–b** plane.

.. code-block:: python

   import calm

   cu = calm.generate_surfaces(calm.tutorial_structure("cu"), miller=(1, 1, 1), layers=2).one()
   ni = calm.generate_surfaces(calm.tutorial_structure("ni"), miller=(1, 1, 1), layers=2).one()
   matches = calm.search_interfaces(cu, ni, max_principal_strain=0.07, max_supercell_index=3)
   bicrystal = matches.best.build(alpha=0.5, gap=2.4, translation=(0.2, 0.35))
   print(bicrystal.to_ase().cell)

Both gaps are 2.4 Å. Set ``periodic_gap`` to vary the boundary gap.
Despite the normal **c** axis, two Cu steps leave the three-step FCC (111)
stacking sequence incomplete.

.. _sec-thickness-grow-cu-without-changing-either-contact:

Grow Cu without changing either contact
---------------------------------------

Hold Ni(111) at three steps and add whole Cu(111) ABC repeats to preserve
both faces. Fix the primitive cells, strain partition, registry and gaps.

.. code-block:: python

   import calm

   cu_bulk = calm.tutorial_structure("cu")
   ni = calm.generate_surfaces(calm.tutorial_structure("ni"), miller=(1, 1, 1), layers=3).one()
   series = []
   for steps in (3, 6, 9):
       cu = calm.generate_surfaces(cu_bulk, miller=(1, 1, 1), layers=steps).one()
       matches = calm.search_interfaces(
           cu, ni, max_supercell_index=1, max_principal_strain=0.05,
           surface_symmetry_mode="identity_only",
       )
       (match,) = [
           candidate for candidate in matches.candidates
           if candidate.supercell_a.tolist() == [[1, 1], [0, 1]]
           and candidate.supercell_b.tolist() == [[-1, 0], [-1, -1]]
       ]
       model = match.build(alpha=0.5, gap=2.4, translation=(0.0, 0.0))
       series.append(model)
       phase = cu.generation["construction"]["parent_phase_steps"]
       print(steps, phase, round(cu.thickness, 3), len(model.to_ase()))

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Cu steps
     - Cu phase
     - Cu atom span (Å)
     - Bicrystal atoms
   * - 3
     - 0
     - 4.168
     - 6
   * - 6
     - 0
     - 10.421
     - 9
   * - 9
     - 0
     - 16.674
     - 12

All six matches share the Cu map. Select both maps and unpack ``(match,)``
to require a unique Ni orientation. Check rotations and compare both
contacts in a common frame before comparing energies.

Adding one Cu plane and realigning Ni restores the interior registry but
changes the periodic contact. In the four-plane model the next Cu plane
sits above the last Ni plane despite unchanged gaps.

.. figure:: _static/figures/use/cu-stacking.svg
   :alt: With three or six Cu planes the next Cu image occupies site A above Ni at C. With four Cu planes both occupy site C.
   :target: _static/figures/use/cu-stacking.svg
   :width: 580px

   A, B and C label lateral positions in the close-packed stacking sequence. The dashed lines mark the two 2.4 Å contacts. Ni has three planes in every model. The extra Cu row above Ni belongs to the next repeat.

.. _sec-thickness-understand-a-rejected-thickness-request:

Understand a rejected thickness request
---------------------------------------

The ``thickness`` target measures the distance between the outermost atomic planes. CALM allows up to ten steps for this sizing mode.

.. code-block:: python

   import calm

   cu_bulk = calm.tutorial_structure("cu")
   try:
       calm.generate_surfaces(cu_bulk, miller=(2, 1, 0), thickness=7.5)
   except ValueError as error:
       print(error)

Ten Cu(210) steps span 7.265 Å. Shift 0 needs 11, exceeding ``max_n_layers=10``.
Replacing ``thickness`` with ``layers=11`` changes the stacking phase.
The next whole repeat needs 20 steps (15.337 Å). Check its atom cost.

.. _sec-thickness-export-an-isolated-slab:

Export an isolated slab
-----------------------

Request padding explicitly for a separate surface calculation.

.. code-block:: python

   isolated = calm.generate_surfaces(
       calm.tutorial_structure("cu"), miller=(1, 1, 1), layers=2, vacuum=8.0
   ).one()
   calm.export(isolated, "Cu111.POSCAR", metadata="json")

The POSCAR has 8 Å padding per side (16 Å between images).
Even without padding, ``surface.vacuum`` can include a natural interlayer
spacing. Bicrystal gaps and :ref:`reference_vacuum <sec-relaxation-choose-and-calculate-references>`
(default 10 Å per side) are independent.

Function reference
------------------

.. py:calm-function:: calm.preview_thickness

   List the attainable slab thicknesses for each termination before generating atomic coordinates. See :ref:`parameters and return type <sec-inputs-preview-thickness>`.
