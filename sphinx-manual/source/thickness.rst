Slab thickness and surface export
=================================

**Count occupied planes**
   Choose a stacking repeat count or a minimum occupied span. Four repeats can expose different numbers of planes in different crystals. :ref:`Slab thickness and vacuum <sec-planes-slab-thickness-and-vacuum>`.

**Preview a cut**
   Inspect attainable thicknesses before constructing or exporting the slab. :ref:`preview_thickness <sec-inputs-preview-thickness>`.

Changing the thickness can change the termination on the far side of a slab. The examples below use LiF and Li₂O to inspect the cuts, then Cu and Ni to construct a series with fixed contact chemistry.

The :download:`standalone script <../examples/thickness.py>` runs the slab examples and exports an isolated slab.

.. _sec-thickness-generate-and-select:

Generate and select
-------------------

Choose the signed Miller indices in the standardized conventional cell. Changing orientation changes which translations lie in the plane. Reversing all signs reverses the normal, so check the face order again. At fixed orientation, the cut (``termination_shift``) selects the stacking sequence at the boundary. Changing the thickness can change the opposite face and the number of atoms in every candidate. Compare **both** faces and composition before attributing a change in energy to thickness alone.

Start with :ref:`the LiF slab <sec-first-interface-choose-which-planes-touch>`. The :ref:`surface generation reference <sec-inputs-generate-surfaces>` gives the sizing options.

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

``layers`` selects the finite slab repeat count. ``thickness`` can be used instead when a target normal span is preferable. They are alternative sizing modes. By default CALM adds no vacuum. Read ``thickness_A`` for the actual atom span and ``cut_fractional`` for the cut within one stacking step. ``parent_normal_repeat_order`` counts the steps in the shortest exact normal translation of the parent lattice. ``parent_phase_steps`` is the remainder after dividing the slab's step count by that order. A zero remainder means the parent lattice closes. It does not establish equivalent interface chemistry or convergence with thickness.

For an A/B interface, CALM uses the selected **top face of A** and the selected **bottom face of B** as one contact. Choose both faces explicitly:

.. code-block:: python

   li2o = calm.Material.from_ase(calm.tutorial_structure("li2o"))
   surface_b = calm.generate_surfaces(
       li2o, miller=(1, 0, 0), layers=4
   ).one(termination_bottom="O", termination_shift=1)

If ``SurfaceCollection.one()`` raises ``LookupError``, compare the available faces with the request and correct or remove a conflicting criterion. For ``calm.AmbiguousSelectionError``, narrow the choices by specifying the other face or ``termination_shift``. Enumeration order is not a surface-stability ranking. CALM does not infer the physically preferred cleavage or termination.

For a molecular crystal, :doc:`check which bonds the selected cut preserves <molecular>`.

If termination classification exhausts the stacking search, CALM could not establish a periodic stacking translation within 96 repeats at a fractional tolerance of 10⁻⁸. The error identifies the Miller indices and the closest repeat, which still exceeds the tolerance. A finite slab may still be geometrically possible. Check ``miller`` against the standardized conventional basis in ``material.conventional_atoms().cell`` before considering another orientation. Increasing the slab thickness or vacuum does not change the classification bound.

.. _sec-thickness-preview-thickness-before-building:

Preview thickness before building
---------------------------------

Use ``calm.preview_thickness`` to compare slab sizes for every registered cut. For example, the outermost atoms of Li₂O(111) can be closer together on one termination than on another, even at the same step count.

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

* ``minimum`` gives the smallest count meeting the target for that cut, allowing 0.0001 Å of numerical tolerance.
* ``exact`` gives the first compatible count that also completes a whole number of parent lattice repeats. For shift 1 this means 18 atoms spanning 14.778 Å, well above the 7 Å request.
* ``generation`` predicts the shared count used by ``generate_surfaces(..., thickness=7.0)``. CALM starts with an estimate from conventional plane spacing and requires every cut to meet the target.

.. figure:: _static/figures/use/oxide-thickness.svg
   :alt: Three four-step Li₂O(111) cuts aligned on their bottom planes. The two Li faces of shift 1 are closer together than the outer planes of shifts 0 and 2.
   :target: _static/figures/use/oxide-thickness.svg
   :width: 580px

   The three slabs generated for the 7 Å target each contain twelve atoms per primitive surface cell. Each side view shows two in-plane repeats. The brackets measure the occupied span. The dashed line marks the requested minimum above the bottom plane.

Inspect ``thickness_A``, ``overshoot_A`` and ``n_atoms`` in each size before choosing. Counts are for one primitive surface cell. If ``row["generation"]["within_layer_limit"]`` is false, automatic generation would reject the request. A small stacking shift within tolerance can still give an enormous exact repeat in the stored lattice. Check the size before using an explicit count.

To build the six-step Li/Li model deliberately, use ``calm.generate_surfaces(oxide, miller=(1, 1, 1), layers=6).one(termination_shift=1)``. Previewing leaves the input unchanged and requires no project or calculator.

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

CALM keeps **c** perpendicular to the **a–b** plane even for (111) layers that stack with a lateral offset. The in-plane vectors **a** and **b** can meet at an oblique angle.

.. code-block:: python

   import calm

   cu = calm.generate_surfaces(calm.tutorial_structure("cu"), miller=(1, 1, 1), layers=2).one()
   ni = calm.generate_surfaces(calm.tutorial_structure("ni"), miller=(1, 1, 1), layers=2).one()
   matches = calm.search_interfaces(cu, ni, max_principal_strain=0.07, max_supercell_index=3)
   bicrystal = matches.best.build(alpha=0.5, gap=2.4, translation=(0.2, 0.35))
   print(bicrystal.to_ase().cell)

Here the Cu top and Ni bottom are 2.4 Å apart. The Ni top and Cu bottom are also 2.4 Å apart across the periodic boundary. Set ``periodic_gap`` only to change the second spacing. For example, ``cu`` has two of the three steps in an FCC (111) repeat. Its **c** axis is normal to the surface, yet the parent stacking has not returned to its starting position.

.. _sec-thickness-grow-cu-without-changing-either-contact:

Grow Cu without changing either contact
---------------------------------------

Keep Ni(111) at three steps. Add one full ABC repeat of Cu(111) at a time so that both Cu faces return to the same stacking phase. Here we use a single in-plane cell on each side and hold the strain partition, registry and gaps fixed.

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

All six matches share the same Cu map but differ in how they orient Ni.
Geometric ranking alone cannot guarantee the registry shown here.
Selecting both maps and unpacking ``(match,)`` requires exactly one match.

Before comparing energies, verify the maps and rotations and compare
the species and positions at **both** contacts in a common frame.
If you add just one Cu step and realign the first contact, the registry
across the periodic boundary can change even when both gaps still
measure 2.4 Å.

The four-plane comparison below adjusts the Ni translation to restore the interior registry of the three-plane model. Follow the top two rows across the periodic contact. The first Cu plane of the next repeat now sits directly above the last Ni plane.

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

Ten Cu(210) steps span only 7.265 Å. The error reports that shift 0 needs 11 steps, exceeding ``max_n_layers=10``. If you want exactly 11 steps, use ``layers=11`` **instead of** ``thickness``. This satisfies the span but changes the stacking phase. For whole repeats of this Cu(210) lattice the next choice is 20 steps, spanning 15.337 Å. Check the resulting atom count before committing to the larger model.

.. _sec-thickness-export-an-isolated-slab:

Export an isolated slab
-----------------------

Request padding explicitly for a separate surface calculation.

.. code-block:: python

   isolated = calm.generate_surfaces(
       calm.tutorial_structure("cu"), miller=(1, 1, 1), layers=2, vacuum=8.0
   ).one()
   calm.export(isolated, "Cu111.POSCAR", metadata="json")

The POSCAR retains 8 Å on each side, giving 16 Å between periodic images. The companion records the construction and exported atom order. With no added padding, ``surface.vacuum`` can still include a natural interlayer spacing across the cell boundary. Neither spacing sets the bicrystal gaps.

For work of separation or adhesion, CALM isolates the actual interface blocks. :ref:`Set reference_vacuum when evaluating the references <sec-relaxation-choose-and-calculate-references>`. It defaults to 10 Å per side, independent of surface generation.

Function reference
------------------

.. py:calm-function:: calm.preview_thickness

   List the attainable slab thicknesses for each termination before generating atomic coordinates. See :ref:`parameters and return type <sec-inputs-preview-thickness>`.
