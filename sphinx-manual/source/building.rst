Interface construction and refinement
=====================================

Build a periodic bicrystal from a selected correspondence. For the
calculator-based steps, :download:`building.py <../examples/building.py>`
runs a Cu/Ni strain scan, registry search, relaxation and adhesion calculation.

.. _sec-building-construct-one-candidate:

Construct one candidate
-----------------------

Set ``candidate = match`` after :doc:`getting-started` or use
``interface.candidate`` to rebuild an :ref:`exact occurrence <sec-selection-inspect-exact-candidate-occurrences>`.
Use ``search.best`` only for the first retained match.

.. code-block:: python

   import calm

   interface = candidate.build(settings=calm.BuildSettings(
       strain_partition="both",
       alpha=0.5,
       gap=1.5,
       periodic_gap=1.5,
       translation=(0.0, 0.0),
   ))

Increase only the interior gap by 0.5 Å and check the occurrence ID.

.. code-block:: python

   wider = candidate.build(alpha=0.5, gap=2.0, periodic_gap=1.5, translation=(0.0, 0.0))
   assert wider.candidate.occurrence_id == interface.candidate.occurrence_id
   print(wider.gap, wider.periodic_gap, wider.n_atoms)

``gap`` sets A-top/B-bottom spacing. Across the periodic boundary,
``periodic_gap`` sets B-top/A-bottom spacing and defaults to ``gap``.
The bicrystal excludes standalone slab vacuum.

.. figure:: _static/figures/use/contact-spacings.svg
   :alt: The two LiF and Li₂O repeats have interior gaps of 1.5 and 2 Å and equal periodic gaps of 1.5 Å. An isolated LiF slab has 10 Å between images.
   :target: _static/figures/use/contact-spacings.svg
   :width: 580px

   Read upward from the lowest LiF plane. The long brackets measure the repeat height c. Opening just the interior contact increases c by 0.5 Å. The unstrained LiF slab has 5 Å of vacuum per side. Its view follows a primitive surface vector. The bicrystal views follow a rotated supercell vector, so different sites overlap in projection.

With :ref:`strain_partition="both" <sec-partition-sharing-the-mismatch>`,
``alpha=0`` leaves A unstretched and ``alpha=1`` leaves B unstretched.
The midpoint need not minimize energy.

:ref:`Registry <sec-registry-registry-coordinates>` is periodic in the common basis.
``translation=(0.25, 0.0)`` moves B by a quarter of the first vector at
fixed strain and gaps, changing both contacts. Use :ref:`BuildSettings <sec-search-api-buildsettings>`
or individual keywords.

.. _sec-building-compare-strain-partitions:

Compare strain partitions
-------------------------

For a geometric comparison, inspect the in-plane lengths and angle at
both endpoints. For the energy scan below, :ref:`prepare Cu and Ni <sec-adhesion-configure-the-calculator-and-prepare-bulk-structures>`
and :ref:`build the Cu/Ni bicrystal <sec-adhesion-build-a-dense-periodic-bicrystal>`
first. Use the resulting ``search`` and ``interface``. EMT is unsuitable for LiF/Li₂O.

Both searches require an unrelaxed candidate build from bulks
:ref:`optimized with the same calculator <sec-materials-optimize-explicitly-when-needed>`.
If necessary, regenerate the slabs, matches and build from those bulks.

.. code-block:: python

   potential = calm.Potential("ase", "EMT")
   scan = calm.scan_strain_partition(
       interface,
       potential=potential,
       settings=calm.StrainPartitionSettings(
           target_metric="total_energy_eV",
           alphas=(0.0, 0.25, 0.5, 0.75, 1.0),
       ),
   )

The minimum is over unrelaxed samples of the same composition and at
the original fractional registry. See the :ref:`strain scan objectives
<sec-sampling-strain-scans>` for the separate strained-bulk excess.

.. _sec-building-refine-in-plane-registry:

Refine in-plane registry
------------------------

.. code-block:: python

   registry = calm.search_registry(
       scan.require_best_interface(),
       potential=potential,
       settings=calm.RegistrySettings(steps=64, translation_step=0.08, seed=2026),
   )
   refined = registry.require_best_interface()

Both ``require_best_interface()`` calls require complete evaluations.
Inspect failures before using a partial result. Registry search varies
only the periodic shift. Neither the cell nor the gaps change.

Standalone vacuum does not affect the seed for the same physical build,
calculator and settings. Changing reference vacuum requires new references
and a new derived energy only.

.. _sec-building-save-optional-snapshots:

Save optional snapshots
-----------------------

To reopen the results, save them together.

.. code-block:: python

   with calm.open_project("cu-ni-emt.calm", potential=potential) as project:
       project.save(search, name="cu-ni-search")
       project.save(interface, name="cu-ni-built")
       project.save(scan, name="cu-ni-strain-scan")
       project.save(registry, name="cu-ni-registry")

Use a fresh name for changed inputs. Keep the :doc:`project <projects>`
for the build recipe. ASE can export geometry and per-atom arrays to
extended XYZ after omitting unsupported nested metadata.

.. code-block:: python

   from pathlib import Path

   Path("exports").mkdir(exist_ok=True)
   interface.to_ase().write("exports/interface.extxyz", write_info=False)

.. _sec-building-interpretation:

Interpretation
--------------

The best sampled geometry need not be a global minimum.

Function reference
------------------

.. py:calm-function:: calm.scan_strain_partition

   Compare trial partitions of the in-plane strain at fixed fractional registry. See :ref:`parameters and return type <sec-search-api-scan-strain-partition>`.

.. py:calm-function:: calm.search_registry

   Search lateral translations at fixed cell and return the best evaluated registry. See :ref:`parameters and return type <sec-search-api-search-registry>`.
