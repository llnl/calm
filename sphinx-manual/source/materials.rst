Bulk crystals
=============

**Create a bulk input**
   Import an ASE structure and inspect its cell before cutting a slab. :ref:`Material <sec-inputs-material>`.

**Optimize before an energy scan**
   Use the same identified calculator for both bulks and the scan. :ref:`optimize_bulk <sec-inputs-optimize-bulk>`.

**Choose a coordinate frame**
   Compare the input structure with its standardized conventional and primitive cells. :ref:`Cell layout and units <sec-units-basis-vector-layout>`.

Create validated bulk structures from ASE or files, then optionally optimize them with a suitable calculator before generating surfaces.

The :download:`standalone script <../examples/materials.py>` runs the copper example, including the snapshot project.

.. _sec-materials-create-a-material:

Create a material
-----------------

.. code-block:: python

   import calm

   material = calm.Material.from_ase(calm.tutorial_structure("cu"))
   print(material.formula, material.scientific_id)
   atoms = material.to_ase()  # detached ASE Atoms

For a file, use ``ase.io.read("POSCAR")`` and pass the resulting atoms to ``Material.from_ase()``. An experimentally measured cell, a standardized cell and an optimized cell are distinct scientific inputs. Bulk inputs intended for surface generation should be periodic in all three directions with a valid nonsingular cell.

The bundled Cu crystal illustrates how the choice of repeat affects the atom count. The primitive cell occupies a quarter of the conventional cube. Both describe the same face-centred cubic lattice.

.. figure:: _static/figures/use/cu-cell-choices.svg
   :alt: The same Cu lattice with a cubic outline on the left and a primitive rhombohedron inside the cube on the right.
   :target: _static/figures/use/cu-cell-choices.svg
   :width: 580px

   The solid lines enclose one repeat. The ASE views include periodic images to complete the faces. Each corner contributes one eighth of an atom and each face centre contributes one half.

.. _sec-materials-keep-the-original-ase-input:

Keep the original ASE input
---------------------------

``to_ase()`` returns an independent copy in the original atom order and ASE row-cell convention. Edits to the caller's atoms or a returned copy leave the material unchanged. Attached calculators stay with the caller.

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

The default ``property_policy="map"`` maps scalar site arrays and each ``FixAtoms`` group to the conventional and primitive cells. Each target site lists its zero-based input indices in ``standardization["property_transfer"]``. The mapping uses species, periodic positions, the recorded basis and origin transforms, and the material's ``symprec`` tolerance in Å. Replication copies each property's value. When a reduction merges sites, the values and fixed membership must agree. CALM refuses an ambiguous merge when that cell is requested. It also refuses to guess how to rotate a vector or tensor array.

Slab generation changes periodicity and has no automatic site-property mapping. To retain properties on the original input and use geometry alone in standardized cells and slabs, choose this explicitly.

.. code-block:: python

   parent = calm.Material.from_ase(source, property_policy="original_only")
   slab = calm.generate_surfaces(parent, miller=(1, 0, 0), layers=2).one()
   print(slab.material.to_ase().get_tags())

CALM requires full occupancy by one element at each site. Keep ASE’s fractional occupancy information and site kinds when reading CIFs. CALM rejects mixed sites, vacancies and inconsistent occupancy records under both property policies. Supply an explicit ordered model for a disordered material. Removing the occupancy information can hide a partial site from subsequent checks.

For ordered CIF input, CALM converts ASE’s ``info["spacegroup"]`` object to a descriptive dictionary with the number, setting, symbol, inversion flag, sublattice translations, rotations and translations. CALM determines symmetry from the submitted geometry. When ``spacegroup_kinds`` is the only site array beyond numbers and positions, the CIF indices remain with the original input and occupancy table. Additional site properties and constraints still require an explicit choice for slab generation.

Original inputs support nested finite JSON metadata with string keys, Boolean and integer arrays, 32-bit and 64-bit floating-point arrays, and ``FixAtoms`` groups with nonnegative indices. Metadata stays on the original state. Site properties contribute to material identity. Descriptive metadata is stored separately. Unsupported constraints, object arrays, calculator output arrays and nonzero cell display displacements raise before saving. Bulk optimization uses the original frame and constraints under either policy.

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

Material values use the source cell by default. Compare ``frame="conventional"`` and ``frame="primitive"`` after checking the site mapping. Explicit masses kept only on the source make mass and density unavailable in the standardized frames. Symmetry labels come from the material's standardization.

For a slab, ``slab_thickness_A`` measures the span along the normal before wrapping and ``vacuum_A`` is the total unoccupied height. Matching termination labels alone establish ``symmetric_termination``. This does not prove symmetry of the atomic arrangement. Formula-unit accounting uses the reduced parent composition. A slab with two Li and one F relative to LiF has one complete unit, one excess Li and no exact ``bulk_formula_units`` count. The reservoir flag identifies a missing reference. CALM assigns no chemical potential.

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
   if not result.converged:
       raise RuntimeError(result.termination_reason)
   optimized = result.material

The result records the input, optimizer settings, calculator evidence, terminal energy, steps, force diagnostics, and convergence. ``relax_cell=True`` allows the cell to change; set it to ``False`` when the model calls for a fixed cell. Convergence under that optimizer and threshold is not proof of a global minimum or scientific suitability. EMT is a workflow demonstration, not a general recommendation for physical materials studies.

Calculator specifications are lazy; no provider is initialized until an operation needs it. An identified calculator specification does not capture all external model files, hardware, or environment state. Preserve those inputs separately when reproducibility requires them.

.. _sec-materials-optional-snapshot-persistence:

Optional snapshot persistence
-----------------------------

Save material states only when they should be reopened by name:

.. code-block:: python

   with calm.open_project("material-study.calm", potential=potential) as project:
       project.save(material, name="cu-reference")
       project.save(result, name="cu-optimized-result")
       project.save(optimized, name="cu-optimized")

Then pass ``optimized`` directly to ``calm.generate_surfaces()``. Older project databases are unsupported; CALM rejects them without migration or modification. Create a new snapshot project from retained inputs rather than editing a legacy database.

Function reference
------------------

.. py:calm-function:: calm.optimize_bulk

   Optimize the bulk before cutting the slabs. Check the returned convergence flag before using the optimized material. See :ref:`parameters and return type <sec-inputs-optimize-bulk>`.
