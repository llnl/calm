Geometry and project errors
===========================

Start with the smallest standalone reproduction. Preserve any project directory that CALM rejects; legacy databases are unsupported and are not migrated.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Symptom
     - Check
     - Continue with
   * - A structure cannot be read
     - Confirm ASE supports its file format and inspect cell, coordinates, and periodic flags.
     - :doc:`Materials <materials>`
   * - No surface matches the requested face
     - Inspect ``SurfaceCollection`` choices; specify Miller index, top/bottom face, and shift.
     - :doc:`Surfaces <thickness>`
   * - Empty or incomplete search
     - Compare ``n_admitted`` and ``n_retained`` on a completed search. For ``IncompleteSearchError``, inspect the diagnostic before reducing the domain.
     - :ref:`Search limits and completion <sec-selection-diagnose-an-empty-or-incomplete-search>`
   * - A candidate is absent from CSV
     - Join selections by ``occurrence_id`` and confirm it belongs to the same search.
     - :doc:`Candidate comparison <compare>`
   * - Construction overlaps atoms
     - Inspect selected faces, ``gap``, ``periodic_gap``, and registry. Both contact separations are normal cell gaps; input surface vacuum is not part of the bicrystal.
     - :doc:`Build and refine <building>`

A geometric match or Pareto result is not a prediction of stable chemistry or experimental preference. Legacy project databases are unsupported; rejection does not migrate or change them.
