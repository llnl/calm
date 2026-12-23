Matching and construction functions
===================================

Run the :doc:`LiF/Li₂O search and build <matching>` for a complete example. See :ref:`Principal mismatch <mismatch>` for the units and definitions of the search measures. Supply either a settings object or its fields as keywords.

.. _sec-search-api-search-interfaces:

search_interfaces
-----------------

Import: ``calm.search_interfaces``. Match the top face of A to the bottom face of B within the requested bounds.

.. calm-signature:: calm.search_interfaces

Pass ``settings`` or standalone keyword controls. Mixing them raises ``TypeError``. The inclusive strain cutoff tests the maximum absolute principal log mismatch of each unstrained pair. See the :ref:`Mg/ZnO comparison <sec-selection-compare-search-limits-on-mg-and-zno>`. Returns a completed search even if no candidates are admitted or retained. CALM raises ``calm.IncompleteSearchError`` if a computational bound or failed surface reduction prevents coverage of the requested domain. For a reduction failure, the exception’s ``diagnostic`` gives the affected ``index_pair`` and the counts of unresolved cells on A and B in ``reduction_failed``. Exclusion by ``cond_max`` is a completed screening decision. Reopening a saved search preserves its original audit. Rerun an earlier search with nonzero ``reduction_failed`` counts to check coverage under the current implementation. ``max_candidates`` limits retention, not the population used to determine the Pareto front.

.. _sec-search-api-search-orientations:

search_orientations
-------------------

Import: ``calm.search_orientations``. Run a serial search for every ordered
pair of orientations. See the :ref:`Cu/Ni example <orientation-comparison>`.

.. calm-signature:: calm.search_orientations

To use prepared surfaces, pass only ``surface_pairs=[(a, b), ...]`` and
``settings``. CALM retains each slab's termination, shift and vacuum per
side. Use one cut per orientation on each side. Results follow the supplied
pair order, including empty searches.

For new cuts, pass bulk materials or ASE bulk structures. Each ``Miller`` value is a
signed integer triple in that material's standardized conventional basis.
Use nonempty ordered sequences without duplicate triples. B varies fastest.
Alternatively, pass ``pairs=[(a1, b1), (a2, b2)]`` for just those ordered
pairs. Omit both Miller lists in this case. Duplicate pairs raise ``ValueError``.
The requested triples remain the pair keys even if the slab normal reduces
to a shorter triple. The contact is A top against B bottom.

Supply one shared ``layers`` count of stacking repeats or a minimum
atom span ``thickness`` in Å. Each orientation is prepared once per side
with zero added vacuum. Inspect :ref:`generate_surfaces <sec-inputs-generate-surfaces>`
for the chosen size. Where several terminations exist, specify the integer
shift for that side and orientation, for example
``shifts_b={(1, 0, 0): 1}`` for Li₂O(100). Unspecified cuts must be unique.
Use separate single searches for different slab sizes or multiple cuts
of one orientation.

The same ``SearchSettings`` bounds apply separately to each pair. Memory
includes every returned search and its retained candidates. Inspect the
:ref:`OrientationSweep <sec-results-orientationsweep>` before interpreting a front.

.. _sec-search-api-searchsettings:

SearchSettings
--------------

Import: ``calm.SearchSettings``. Control deterministic interface-superlattice search and admissibility.

.. calm-signature:: calm.SearchSettings

**Fields**

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Field
     - Meaning
   * - ``max_principal_strain``
     - Inclusive upper bound on the absolute principal Hencky mismatch between the unstrained paired cells, before strain partitioning. Dimensionless. Default: ``0.10``.
   * - ``max_atoms``
     - Inclusive upper bound on the exact interface atom count for the prepared slabs. ``None`` disables the public atom-count gate. See :ref:`the size normalization <sec-ranking-ranking-and-retention>` for its effect on ranking. Default: ``1000``.
   * - ``max_supercell_index``
     - Largest positive surface-supercell index enumerated for each side. Default: ``12``.
   * - ``max_candidates``
     - Maximum number of ranked candidates returned after the complete admitted population is classified. ``None`` uses the default result limit. Default: ``25``.
   * - ``mismatch_weight``
     - Weight in ``[0, 1]`` assigned to cell mismatch in the post-Pareto ranking score. Default: ``0.5``.
   * - ``cond_max``
     - Inclusive upper bound on the spectral condition number of admitted surface supercells. Default: ``1e6``.
   * - ``surface_symmetry_mode``
     - ``"discover"`` validates discovered finite surface-symmetry groups; ``"identity_only"`` uses only the identity operation. Default: ``"discover"``.
   * - ``surface_symprec``
     - Cartesian tolerance supplied to surface-symmetry discovery, in angstrom. Default: ``1e-5``.
   * - ``surface_angle_tolerance``
     - Dimensionless normal-direction mismatch tolerance used to validate discovered operations. Default: ``1e-8``.
   * - ``surface_metric_tolerance``
     - Scale-free Frobenius residual tolerance used to validate surface-metric preservation. Default: ``1e-5``.

**Key attributes:** ``max_principal_strain``, ``max_atoms``, ``max_supercell_index``, ``max_candidates``, ``mismatch_weight``, ``cond_max``, ``surface_symmetry_mode``, ``surface_symprec``, ``surface_angle_tolerance``, ``surface_metric_tolerance``

**Public operations**

* :calm-signature:`SearchSettings.from_dict`
* :calm-signature:`SearchSettings.validate`
* :calm-signature:`SearchSettings.to_dict`

.. _sec-search-api-strainpartitionsettings:

StrainPartitionSettings
-----------------------

Import: ``calm.StrainPartitionSettings``. Control strain-partition scanning and objective selection.

.. calm-signature:: calm.StrainPartitionSettings

**Fields**

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Field
     - Meaning
   * - ``target_metric``
     - Required exact metric name. Use ``"total_energy_eV"`` for fixed-composition selection, ``"gamma_eV_per_A2"`` for strained-bulk excess, or ``"potential_energy_density_eV_per_A2"`` for raw density diagnostics.
   * - ``alphas``
     - Optional finite, non-empty alpha grid in ``[0, 1]``. Values are de-duplicated and sorted. ``None`` selects the default grid. Default: ``None``.

**Key attributes:** ``target_metric``, ``alphas``

**Public operations**

* :calm-signature:`StrainPartitionSettings.resolve_metric`
* :calm-signature:`StrainPartitionSettings.resolve_alphas`
* :calm-signature:`StrainPartitionSettings.validate`
* :calm-signature:`StrainPartitionSettings.to_dict`

.. _sec-search-api-scan-strain-partition:

scan_strain_partition
---------------------

Import: ``calm.scan_strain_partition``. Evaluate total energy, raw density or two-contact strained-bulk excess across geodesic strain partitions of one interface.

Use an unrelaxed interface built from a candidate. Both source bulks must have been optimized with the same identified calculator used for the scan. See :ref:`calculator prerequisites <sec-building-compare-strain-partitions>`.

.. calm-signature:: calm.scan_strain_partition

.. _sec-search-api-buildsettings:

BuildSettings
-------------

Import: ``calm.BuildSettings``. Control periodic bicrystal construction with two normal contact gaps.

.. calm-signature:: calm.BuildSettings

**Fields**

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Field
     - Meaning
   * - ``strain_partition``
     - Which side receives coherent matching strain. Accepted values are ``"both"``, ``"a"``, and ``"b"``; documented case aliases normalize to the same policies. Default: ``"both"``.
   * - ``alpha``
     - Geodesic interpolation coordinate for ``strain_partition="both"``. ``0`` leaves side A unstrained, ``1`` leaves side B unstrained, and ``0.5`` selects the geometric midpoint. Default: ``0.5``.
   * - ``gap``
     - Initial solid--solid separation along the interface normal, in angstrom, between A top and B bottom. Default: ``1.5``.
   * - ``periodic_gap``
     - Separation between B top and A bottom across the periodic boundary, in angstrom. Defaults to ``gap``.
   * - ``translation``
     - Fractional in-plane translation ``(u, v)`` of side B in the matched interface lattice. Values are interpreted periodically. Default: ``(0.0, 0.0)``.

**Key attributes:** ``strain_partition``, ``alpha``, ``gap``, ``periodic_gap``, ``translation``

**Public operations**

* :calm-signature:`BuildSettings.validate`
* :calm-signature:`BuildSettings.to_dict`

.. _sec-search-api-registrysettings:

RegistrySettings
----------------

Import: ``calm.RegistrySettings``. Control deterministic in-plane registry refinement.

.. calm-signature:: calm.RegistrySettings

**Fields**

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Field
     - Meaning
   * - ``steps``
     - Number of Monte Carlo proposal steps attempted on the periodic translation torus. Must be at least one. Default: ``500``.
   * - ``translation_step``
     - Positive proposal scale in fractional lattice coordinates. ``None`` selects the default value ``0.08``. Default: ``None``.
   * - ``seed``
     - Optional non-negative integer combined with the physical build, search controls and calculator to derive the PCG64 seed. Isolated slab vacuum is excluded even when the seed is omitted. Default: ``None``.

**Key attributes:** ``steps``, ``translation_step``, ``seed``, ``operational_translation_step``

**Public operations**

* :calm-signature:`RegistrySettings.validate`
* :calm-signature:`RegistrySettings.to_dict`

.. _sec-search-api-search-registry:

search_registry
---------------

Import: ``calm.search_registry``. Search the periodic fractional registry of one interface.

Use an unrelaxed interface built from a candidate. Both source bulks must have been optimized with the same identified calculator used for the scan. See :ref:`calculator prerequisites <sec-building-compare-strain-partitions>`.

.. calm-signature:: calm.search_registry
