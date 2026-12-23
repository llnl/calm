Read an interface result
========================

The :doc:`LiF/Li₂O tutorial <first-interface>` gives an asymmetric
periodic bicrystal. Use its two contacts to orient yourself, then use
the :ref:`Mg/ZnO comparison <sec-selection-compare-search-limits-on-mg-and-zno>`
to distinguish the search mismatch from the strain in a build.

Read the frame and both contacts
--------------------------------

Miller indices refer to each material's standardized conventional cell.
CALM aligns the signed normal with +z and the first paired in-plane
translation with +x. Reversing the indices reverses the normal, so
check the terminations again. A common basis change can alter the map
entries while preserving the physical pairing. Use both signed maps
from the same candidate. ASE stores the resulting cell vectors in rows.
See :doc:`conventions` for the basis and strain equations.

Side A is below B. In the LiF/Li₂O tutorial, A-top meets the oxygen
face of B at ``gap``. The lithium face at B-top meets A-bottom in
the next repeat at ``periodic_gap``. A fractional translation moves
B relative to A in the common in-plane cell and can affect both contacts.
A whole lattice translation restores both. Equal gaps can have different
chemistry. Divide the cell energy difference for the chosen reference
cycle by :math:`2A`, where :math:`A` is the area of one contact, to
obtain a mean per unit area. Separate contact energies require
additional evidence. See :doc:`energies` for the reference states.

Read the mismatch and the search population
-------------------------------------------

``max_principal_strain`` screens the maximum absolute principal log
mismatch of the **unstrained** paired cells. The realized strain on
each slab depends on ``alpha``. At the shared midpoint, each side takes
half the mismatch in magnitude. Under the 80-atom budget in the Mg/ZnO
example, the two index-one, 12-atom matches have 1.269563% mismatch.
Their midpoint principal log strains are +0.634782% in Mg and
−0.634782% in ZnO. A 1% search cutoff excludes both. At this partition,
a 1% per-side limit corresponds to a 2% mismatch cutoff.
To check a build, take the logarithms of the singular values of the
in-plane blocks of ``interface.strain_state["F_A"]`` and
``interface.strain_state["F_B"]``.

The admitted count covers distinct matches within the search bounds
after :ref:`equivalent descriptions are grouped <sec-enumeration-which-matches-count-once>`.
The retained count covers the rows returned under ``max_candidates``.
A completed empty search has zero admitted matches. A retention cap
can instead hide admitted rows, even when it retains none. An
``IncompleteSearchError`` means enumeration could not cover the requested
domain. Use ``search.require_complete()`` before comparing the whole
population. Tied Pareto rows can represent different crystal pairings,
as they do for Mg/ZnO. Inspect the contacts and select an occurrence
by its maps and the intended registry. Geometric rank alone cannot
establish thermodynamic stability.

Preserve the chosen occurrence
------------------------------

Two structures can agree within a numerical tolerance or differ only
by periodic images. The same geometry can appear in different searches.
Keep the chosen ``occurrence_id`` with the built geometry and use
``search.by_occurrence_id()`` to recover the row. Export and verify
against that exact build.

.. code-block:: python

   poscar, companion = calm.export(interface, "POSCAR", metadata="json")
   calm.verify_export(poscar, source=interface)

POSCAR groups sites by species. Entry ``i`` of ``output_to_source`` in
the companion gives the zero-based source site of exported row ``i``.
Verification checks the file, occurrence, permutation and geometry,
using an absolute tolerance of 10⁻¹⁰ Å for the cell and positions.
Check Selective Dynamics constraints separately. See :doc:`exports` for
reopened projects and ordered batches.
