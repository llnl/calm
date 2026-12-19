Interface construction and refinement
=====================================

**Build one candidate**
   Check which faces meet and choose both gaps and a fractional translation. :ref:`BuildSettings <sec-search-api-buildsettings>`.

**Share strain**
   Set α from the lattice constraint. Use a scan to compare trial partitions with a calculator. :doc:`Strain partitioning <partition>`.

**Change registry**
   Translate B in the common cell at fixed gaps and strain. :ref:`Registry coordinates <registry>`.

Build an exact interface candidate into a periodic bicrystal, then optionally compare strain partitions and in-plane registries with a suitable calculator.

The :download:`standalone script <../examples/building.py>` runs the Cu/Ni scan, registry search, relaxation and adhesion calculation.

.. _sec-building-construct-one-candidate:

Construct one candidate
-----------------------

For the :doc:`getting-started` example, set ``candidate = match``. Otherwise keep the :ref:`candidate you selected <sec-selection-inspect-exact-candidate-occurrences>`, even if it lies off the Pareto front. To return to a previous build, use ``candidate = interface.candidate``. Use ``search.best`` only if you want the first ranked match and the search retained at least one.

.. code-block:: python

   import calm

   interface = candidate.build(settings=calm.BuildSettings(
       strain_partition="both",
       alpha=0.5,
       gap=1.5,
       periodic_gap=1.5,
       translation=(0.0, 0.0),
   ))

To open only the internal contact by 0.5 Å, hold the other gap fixed. Keep the partition and translation from the build above. Check that both structures use the same match in the original search.

.. code-block:: python

   wider = candidate.build(alpha=0.5, gap=2.0, periodic_gap=1.5, translation=(0.0, 0.0))
   assert wider.candidate.occurrence_id == interface.candidate.occurrence_id
   print(wider.gap, wider.periodic_gap, wider.n_atoms)

``gap`` separates side A's selected top face from side B's selected bottom face. ``periodic_gap`` specifies the second contact, between side B's top and side A's bottom across the stacking-cell boundary; it defaults to ``gap``. A built interface is fully periodic and contains no external vacuum. The vacuum on the input surfaces is only for their isolated-slab representation.

.. figure:: _static/figures/use/contact-spacings.svg
   :alt: The two LiF and Li₂O repeats have interior gaps of 1.5 and 2 Å and equal periodic gaps of 1.5 Å. An isolated LiF slab has 10 Å between images.
   :target: _static/figures/use/contact-spacings.svg
   :width: 580px

   Read upward from the lowest LiF plane. The long brackets measure the repeat height c. Opening just the interior contact increases c by 0.5 Å. The unstrained LiF slab has 5 Å of vacuum per side. Its view follows a primitive surface vector. The bicrystal views follow a rotated supercell vector, so different sites overlap in projection.

For :ref:`strain sharing <sec-partition-sharing-the-mismatch>` with ``strain_partition="both"``, ``alpha=0`` leaves side A unstrained and ``alpha=1`` leaves side B unstrained. The midpoint is a geometric partition, not automatically the energy minimum. :ref:`Translation <sec-registry-registry-coordinates>` is fractional in the common in-plane cell and periodic modulo integer shifts.

For example, ``translation=(0.25, 0.0)`` moves B along one quarter of the first common vector. This changes the registry at both contacts without changing either gap or the in-plane strain. Supply the :ref:`build settings <sec-search-api-buildsettings>` together as above or use individual keywords as in the second build.

.. _sec-building-compare-strain-partitions:

Compare strain partitions
-------------------------

For a geometric comparison, rebuild the same candidate at each endpoint and inspect the two in-plane lengths and included angle. To compare energies, use the **Cu/Ni** setup in :ref:`the adhesion example <sec-adhesion-configure-the-calculator-and-prepare-bulk-structures>` through the initial build. ASE EMT in the following examples is unsuitable for the LiF/Li₂O calculation.

Both the strain scan and the registry search rebuild the selected correspondence. Start from an **unrelaxed interface built from a candidate**. Before generating the slabs, :ref:`optimize both source bulks <sec-materials-optimize-explicitly-when-needed>` with the same calculator you will use for both scans. CALM checks the recorded calculator identity on each bulk. If you started with unoptimized crystals, repeat surface generation, matching and construction using the optimized materials.

.. code-block:: python

   potential = calm.Potential("ase", "EMT")
   scan = calm.scan_strain_partition(
       interface,
       potential=potential,
       settings=calm.StrainPartitionSettings(
           target_metric="potential_energy_density_eV_per_A2",
           alphas=(0.0, 0.25, 0.5, 0.75, 1.0),
       ),
   )
   if scan.status != "completed" or scan.best_interface is None:
       raise RuntimeError(f"Strain scan did not complete: {scan.status}")

An energy-density objective is raw calculator total energy divided by the interface area. To select by strained-bulk interface excess instead, provide an explicit :ref:`energy convention <sec-energies-choose-a-reference-state>`; that reference calculation is a different quantity and requires compatible calculator and structure evidence.

.. _sec-building-refine-in-plane-registry:

Refine in-plane registry
------------------------

.. code-block:: python

   registry = calm.search_registry(
       scan.best_interface,
       potential=potential,
       settings=calm.RegistrySettings(steps=64, translation_step=0.08, seed=2026),
   )
   if registry.status != "completed" or registry.best_interface is None:
       raise RuntimeError(f"Registry search did not complete: {registry.status}")

The search varies only periodic in-plane translation. It keeps the common cell, strain partition, terminations, and both contact gaps fixed. Its objective is raw total potential energy per area, not an interfacial excess energy.

With the same physical build, calculator and search settings, the sampling seed is independent of the vacuum on the standalone slabs. Changing the vacuum used later for surface energies requires only new references and a new derived energy.

.. _sec-building-save-optional-snapshots:

Save optional snapshots
-----------------------

Use a project when the results should be named and reopened:

.. code-block:: python

   with calm.open_project("cu-ni-emt.calm", potential=potential) as project:
       project.save(search, name="cu-ni-search")
       project.save(interface, name="cu-ni-built")
       project.save(scan, name="cu-ni-strain-scan")
       project.save(registry, name="cu-ni-registry")

Names are immutable bindings: use a new name when the scientific declaration changes. Existing legacy project databases are unsupported; CALM rejects them without modifying them. Create a new snapshot project and rerun from retained scientific inputs instead of attempting an in-place conversion.

Export the geometry and per-atom arrays with ASE. The example omits nested construction metadata that extended XYZ cannot represent. Keep the project snapshot for the exact build recipe.

.. code-block:: python

   from pathlib import Path

   Path("exports").mkdir(exist_ok=True)
   interface.to_ase().write("exports/interface.extxyz", write_info=False)

.. _sec-building-interpretation:

Interpretation
--------------

Construction is geometric and does not require a calculator. Strain scans and registry searches that use energy require an identified compatible calculator. A converged scan or finite registry search reports the selected member of the evaluated population; neither certifies a global minimum or physical stability.

Function reference
------------------

.. py:calm-function:: calm.scan_strain_partition

   Compare trial partitions of the in-plane strain at fixed fractional registry. See :ref:`parameters and return type <sec-search-api-scan-strain-partition>`.

.. py:calm-function:: calm.search_registry

   Search lateral translations at fixed cell and return the best evaluated registry. See :ref:`parameters and return type <sec-search-api-search-registry>`.
