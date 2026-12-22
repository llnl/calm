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

Keep the complete 1.0 project and the environment that created it. Use that
environment to recover input structures, surface choices, search bounds,
integer maps, build settings and reference calculations. Export any structures
needed for comparison. A structure file alone cannot recover the search
that produced it.

CALM rejects incompatible databases without modifying them. There is no
in-place migration. Start a new :doc:`snapshot project <projects>` in a
separate directory and rerun from the retained inputs. Earlier development
formats also have :doc:`compatibility limits <maintenance>`.

Move calculations out of the project
-------------------------------------

The candidate uses one :doc:`standard installation <install>` for
in-memory calculations, saved projects, tables and plots. SQLAlchemy is
installed but no database is created unless you open a project. The source
environment file is ``environments/calm.yml``.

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

Use :doc:`getting-started` for a single geometry. Follow :doc:`first-interface`
to verify a saved build against its export. In :doc:`compare`, a saved
search supports a new selection without repeating the enumeration.

For a saved project, the :doc:`command-line tools <batch>` provide summaries,
inspection, validation and export. After the ionic interface recipe, run
``calm summary examples/recipes/outputs/first-interface/first-interface.calm``.
The summary should show one search, 60 candidate occurrences and one
built structure. Scheduling jobs and provisioning potential files remain
external to CALM.

Reconsider the periodic boundary
--------------------------------

The 1.0 build defaults placed 1.5 Å between A and B and 15 Å of vacuum
at the periodic boundary. The candidate constructs a dense bicrystal.
``gap`` sets the A-top/B-bottom separation. ``periodic_gap`` sets the
B-top/A-bottom separation and defaults to ``gap``. Both start at 1.5 Å
with default settings. Inspect the two terminations independently even
when the gaps are equal. Copying the old vacuum thickness into the second
gap would change the physical interpretation of the model.

For shared strain, ``alpha=0`` leaves A unstretched and ``alpha=1`` leaves B
unstretched. The midpoint splits the logarithmic mismatch equally.
Check the :doc:`reference states <energies>` before comparing energies.
The :doc:`Cu/Ni example <adhesion>` uses vacuum on separated reference
slabs and divides the energy difference by twice the contact area.
That average cannot resolve the contributions of two distinct contacts.

Compare selections across runs
------------------------------

The search bounds the maximum absolute principal logarithmic mismatch
before strain partitioning. Geometric rank and Pareto membership describe
the tradeoff between mismatch and model size. Neither establishes stability.

Within one primitive pair class, the :doc:`selection rule <ranking>`
compares scores near the minimum, then cell distances near the surviving
minimum, then atom counts and integer maps. A different representative
can have a mirror-related arrangement. Compare both contacts before
accepting it. Rank and membership of a truncated list can also change.

A rank identifies a position in one ordering. To recover an exact match,
load its recorded occurrence from the saved search. Independent calculations
near numerical boundaries can give different selections or identifiers
even with the same nominal inputs. Preserve the saved build when its
coordinates matter. See :doc:`scope` for the limits of coherent matching
and finite registry searches.
