Moving from 1.0 to 2.0
======================

These notes compare the 1.0.0 release with the 2.0 candidate. The candidate
is unreleased and requires Python 3.11–3.12. Current builds carry version 2.0.0.
When reporting results, record the source revision and the artifact checksum
alongside the version, calculator and input structures. Keep the tagged 1.0
installation separate. See :doc:`install` for the target platforms and current
qualification status.

Preserve the original study
---------------------------

The standard installation now requires ``spglib==2.8.0``. The spglib version is
part of a material's standardization record and scientific identity.
Projects saved with a different version may fail to reopen, even when the
atomic coordinates match. CALM does not migrate these projects. Reopen
them in the environment that created them. The pin alone does not guarantee
identical numerical results across platforms or dependency stacks.

Keep the complete 1.0 project and reopen it with the original CALM version.
Recover the input structures, surface choices, search bounds, integer maps,
build settings and reference calculations there. Export structures for
comparison as needed. A structure file cannot recover its search.

The 2.0 candidate rejects 1.0 projects without modifying them. The
``v2.0.0`` marker in a 1.0 database identifies the old schema, independently
of the software version. Start a new :doc:`snapshot project <projects>` in a
separate directory and rerun from the retained inputs. Earlier snapshot
formats have their own :doc:`compatibility limits <maintenance>`.

Move calculations out of the project
-------------------------------------

The 1.0 ``science``, ``dataframe`` and ``plot`` extras are part of the
2.0 :doc:`standard installation <install>`. A database is only needed
when you open a project.

.. list-table::
   :header-rows: 1

   * - 1.0 workflow
     - Candidate workflow
   * - Register inputs with ``project.add_material``.
     - Pass ASE structures directly or create a ``calm.Material`` with ``from_ase``.
   * - Generate and retrieve surfaces through the project.
     - Call ``calm.generate_surfaces`` and select the intended termination with ``.one(...)``.
   * - Call ``project.search_interfaces`` and ``project.build_interfaces``.
     - Call ``calm.search_interfaces``, inspect the retained matches and call ``.build(...)`` on the selected candidate.
   * - Retrieve a named model with ``project.interface``.
     - Save the search and build explicitly with ``project.save``. Reopen read-only and use ``project.load``.
   * - Pass ``SearchSettings`` and ``BuildSettings`` to project methods.
     - Pass search bounds and build options as keywords or through ``settings=`` on the respective functions.
   * - Use ``load_structure``, ``write_structure`` and ``write_json``, or catch ``CalmPublicAPIError``.
     - Use ASE I/O for general formats, ``calm.export`` for POSCAR with CALM metadata, and Python's ``json`` module for general JSON. See :doc:`exceptions` for ``calm.WorkflowError``.
   * - Use ``CampaignCase`` and ``CampaignSettings`` for campaigns, or ``DatasetSettings`` and related types for datasets.
     - Use :ref:`ordered orientation sweeps <sec-search-api-search-orientations>` and saved selections for matching studies. The 1.0 campaign calls and dataset validation, splitting and export APIs have been removed. Use the tagged version to export those datasets.

Port the `tagged LiF/Li₂O tutorial <https://github.com/llnl/calm/blob/v1.0.0/examples/tutorials/first_interface.py>`__
by preparing the same signed surfaces in memory. This example selects the
first ranked candidate and writes a new periodic model. Run it in a fresh
working directory.

.. code-block:: python

   import calm

   a = calm.generate_surfaces(calm.tutorial_structure("lif"), miller=(1, 0, 0), layers=4)
   b = calm.generate_surfaces(calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4)
   search = calm.search_interfaces(
       a.one(termination_top="LiF", termination_shift=0),
       b.one(termination_bottom="O", termination_shift=1),
       max_supercell_index=12, max_principal_strain=0.15, max_atoms=1000,
       max_candidates=500, mismatch_weight=0.5,
   ).require_complete()
   model = search.require_best().build(alpha=0.5, gap=1.5, periodic_gap=1.5)

   with calm.open_project("lif-li2o-v2.calm") as project:
       project.save(search, name="lif-li2o-100")
       project.save(model, name="selected")
   with calm.open_project("lif-li2o-v2.calm", read_only=True) as project:
       saved = project.load("selected")
   path, _ = calm.export(saved, "POSCAR", metadata="json")
   calm.verify_export(path, source=saved)

The 1.0 tutorial ran as a Python script. The new :doc:`calm command <batch>`
reads existing projects and reports JSON. Run ``calm summary lif-li2o-v2.calm``
to inspect the saved search and model. Use the Python API for construction.

Reconsider the periodic boundary
--------------------------------

The tagged tutorial gives ``generate_surfaces`` 15 Å of isolated-slab
padding. The 2.0 default is zero padding per side. Set it explicitly
when exporting isolated slabs for a separate calculation.

The 1.0 build defaults placed 1.5 Å between A and B and 15 Å of vacuum
at the periodic boundary. The candidate constructs a dense bicrystal.
``gap`` sets the A-top/B-bottom separation. ``periodic_gap`` sets the
B-top/A-bottom separation and defaults to ``gap``. Both start at 1.5 Å
with default settings. Inspect the two terminations independently even
when the gaps are equal. Copying the old vacuum thickness into the second
gap would change the physical interpretation of the model.

For shared strain, ``alpha=0`` leaves A unstretched and ``alpha=1`` leaves B
unstretched. The midpoint splits the logarithmic mismatch equally.
To port a 1.0 ``strain_partition="a"`` or ``"b"`` build, use ``alpha=1``
or ``alpha=0``, respectively. For a strain scan, :doc:`sampling`
explains the 2.0 fixed-composition total-energy objective and the
legacy raw-energy-density option.
Check the :doc:`reference states <energies>` before comparing energies.
The :doc:`Cu/Ni example <adhesion>` uses vacuum on separated reference
slabs and divides the energy difference by twice the contact area.
That average cannot resolve the contributions of two distinct contacts.

Compare selections across runs
------------------------------

The search bounds the maximum absolute principal logarithmic mismatch
before strain partitioning. Geometric rank and Pareto membership describe
the tradeoff between mismatch and model size. Neither establishes stability.

A representative can have a different arrangement at either contact.
Review the :doc:`selection rule <ranking>` and compare both contacts.
Retaining only part of the population can change the reported front.

A rank identifies a position in one ordering. To recover an exact match,
load its recorded occurrence from the saved search. Independent calculations
near numerical boundaries can give different selections or identifiers
even with the same nominal inputs. Preserve the saved build when its
coordinates matter. See :doc:`scope` for the limits of coherent matching
and finite registry searches.
