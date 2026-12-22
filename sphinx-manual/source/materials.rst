Bulk crystals
=============

Import an ordered periodic :ref:`crystal <sec-inputs-material>` from ASE or a file. The
:download:`copper example <../examples/materials.py>` also optimizes the
bulk and saves both states.

.. _sec-materials-create-a-material:

Create a material
-----------------

.. code-block:: python

   import calm

   material = calm.Material.from_ase(calm.tutorial_structure("cu"))
   print(material.formula, material.scientific_id)
   atoms = material.to_ase()  # detached ASE Atoms

For a POSCAR, use ``calm.Material.from_ase(ase.io.read("POSCAR"))`` after
importing ``ase.io``. Surface generation requires a nonsingular cell
periodic in all three directions.

For fcc Cu the primitive cell occupies a quarter of the conventional cube.
Keep measured, standardized and optimized states distinct.

.. figure:: _static/figures/use/cu-cell-choices.svg
   :alt: The same Cu lattice with a cubic outline on the left and a primitive rhombohedron inside the cube on the right.
   :target: _static/figures/use/cu-cell-choices.svg
   :width: 580px

   The solid lines enclose one repeat. The ASE views include periodic images to complete the faces. Each corner contributes one eighth of an atom and each face centre contributes one half.

.. _sec-materials-keep-the-original-ase-input:

Keep the original ASE input
---------------------------

``to_ase()`` returns an independent copy in input order with :ref:`cell vectors as rows <sec-units-basis-vector-layout>`. Attached calculators stay with the caller.

.. code-block:: python

   from ase.constraints import FixAtoms

   source = calm.tutorial_structure("cu")
   source.set_tags([7] * len(source))
   source.info["sample"] = {"runs": [1, 2]}
   source.set_constraint(FixAtoms(indices=list(range(len(source)))))
   tagged = calm.Material.from_ase(source)
   print(tagged.to_ase().info["sample"])
   print(tagged.primitive_atoms().get_tags())
   print(tagged.standardization["property_transfer"])

By default ``property_policy="map"`` transfers scalar arrays and ``FixAtoms``
groups to standardized cells. ``standardization["property_transfer"]`` lists
zero-based source indices by species and periodic position, using the
basis and origin transforms and ``symprec`` in Å. Replicas inherit values.
Merged sites must agree on values and fixed membership. Ambiguous merges
and unspecified vector or tensor rotations fail when requesting the cell.

For slabs, keep properties on the input and explicitly request geometry
alone on the standardized cells.

.. code-block:: python

   parent = calm.Material.from_ase(source, property_policy="original_only")
   slab = calm.generate_surfaces(parent, miller=(1, 0, 0), layers=2).one()
   print(slab.material.to_ase().get_tags())

Keep CIF occupancies and site kinds. Both policies require one fully
occupied element per site. Supply an ordered model for disordered inputs.

CALM stores ASE’s ``info["spacegroup"]`` as a descriptive dictionary
(number, setting, symbol, inversion, sublattice translations, rotations
and translations) and determines symmetry from geometry.
``spacegroup_kinds`` alone stays with the original occupancy table.
Additional arrays or constraints require a policy for cutting slabs.

Originals accept nested finite JSON with string keys, Boolean, integer and
32- or 64-bit floating arrays, and ``FixAtoms`` with nonnegative indices.
Site properties affect identity. Descriptive metadata stays separate.
Unsupported constraints, object or calculator output arrays and nonzero
cell display displacements fail before saving. Optimization uses the
original frame and constraints under either policy.

.. _sec-materials-characterize-a-material-or-slab:

Characterize a material or slab
-------------------------------

``characterize()`` returns a detached dictionary. Inspect ``units``, ``definitions``, ``source_state``, ``method_version`` and ``provenance`` alongside the values. An unavailable scalar has value ``None`` and an entry in ``missing_reasons``.

.. code-block:: python

   bulk = material.characterize()
   primitive = material.characterize(frame="primitive")
   print(bulk["composition"], bulk["mass_density_g_cm3"], bulk["units"])
   print(primitive["n_atoms"], primitive["cell_volume_A3"])

   faces = calm.generate_surfaces(
       calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4
   )
   for face in faces.characterize():
       print(face["termination_top"], face["termination_bottom"], face["area_A2"])
       print(face["bulk_formula_units"], face["excess_composition"])

Compare ``frame="conventional"`` and ``frame="primitive"`` with the default
source frame after checking the site map. Source-only explicit masses
leave standardized mass and density unavailable.

For slabs, ``slab_thickness_A`` measures the unwrapped normal span and
``vacuum_A`` the total empty height. ``symmetric_termination`` compares
labels alone. Relative to LiF, two Li and one F give one complete unit
and an excess Li, so ``bulk_formula_units`` is undefined. A reservoir flag
indicates a missing reference without assigning a chemical potential.

.. _sec-materials-optimize-explicitly-when-needed:

Optimize explicitly when needed
-------------------------------

.. code-block:: python

   potential = calm.Potential(family="ase", model="EMT")
   result = calm.optimize_bulk(
       material,
       potential=potential,
       settings=calm.BulkOptimizationSettings(
           fmax=0.03,
           steps=500,
           relax_cell=True,
       ),
   )
   optimized = result.require_converged()

Use ``relax_cell=False`` to keep the cell fixed. Inspect the input, settings,
calculator evidence, terminal energy, forces, steps and convergence.
Convergence alone cannot establish a global minimum. EMT illustrates the workflow.

Providers load on demand. Keep external model files and environment details
alongside the :doc:`calculator specification <calculators>`.

.. _sec-materials-optional-snapshot-persistence:

Optional snapshot persistence
-----------------------------

Save material states only when they should be reopened by name:

.. code-block:: python

   with calm.open_project("material-study.calm", potential=potential) as project:
       project.save(material, name="cu-reference")
       project.save(result, name="cu-optimized-result")
       project.save(optimized, name="cu-optimized")

Pass ``optimized`` directly to ``calm.generate_surfaces()``.
See :doc:`migration` for older projects.

Function reference
------------------

.. py:calm-function:: calm.optimize_bulk

   Optimize the bulk before cutting the slabs. Check the returned convergence flag before using the optimized material. See :ref:`parameters and return type <sec-inputs-optimize-bulk>`.
