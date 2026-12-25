Exceptions and utilities
========================

* :doc:`Geometry troubleshooting <geometry-help>` for cut and search errors.
* :doc:`Calculation troubleshooting <energy-help>` for calculator and data errors.

.. _sec-exceptions-workflowerror:

WorkflowError
-------------

Use ``calm.WorkflowError`` to catch the documented workflow failures in the
table at an application boundary. Most scripts can let CALM raise the error
at the step that needs a usable result. Catch a specific subclass when
the next action depends on the failure.

.. code-block:: python

   search = calm.search_interfaces(surface_a, surface_b, settings=bounds)
   match = search.require_best()
   interface = match.build(gap=2.1, periodic_gap=2.3)

Here the first ranked match is the intended choice. For a comparison,
``search.require_complete()`` accepts a completed empty search and rejects
discarded matches. For a particular correspondence, select the exact
occurrence. CALM never substitutes the first rank for a missing selection.

Invalid arguments, missing names and filesystem problems can still raise
standard Python exceptions such as ``TypeError``, ``ValueError``, ``KeyError``
and ``FileExistsError``. A workflow failure can include a project write
failure. Check project history before repeating a calculation.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Exception
     - Meaning
     - Recovery guidance
     - Other supported catches
   * - ``calm.AmbiguousSelectionError``
     - Raised when the requested surface selectors match multiple slabs.
     - :doc:`Geometry troubleshooting <geometry-help>`
     - ``LookupError``
   * - ``calm.IncompleteSearchError``
     - A finite matching domain could not be fully enumerated under the limits.
     - :ref:`Search outcomes <sec-selection-diagnose-an-empty-or-incomplete-search>`
     - ``RuntimeError``
   * - ``calm.CalculationError``
     - Raised when a constructed calculator fails during scientific execution.
     - :doc:`Calculation troubleshooting <energy-help>`
     - ``RuntimeError``
   * - ``calm.IncompatibleReferenceError``
     - Reference evidence does not match the target or convention.
     - :doc:`Energy and reference conventions <energies>`
     - ``ValueError``
   * - ``calm.UnsupportedOperationError``
     - The operation does not support the requested scientific state or capability.
     - :doc:`Build and refine interfaces <building>`
     - ``ValueError``
   * - ``calm.ProjectPersistenceError``
     - Report that a directory-backed project cannot be opened or persisted safely.
     - :doc:`Projects <projects>`; :doc:`Geometry troubleshooting <geometry-help>`
     - —
   * - ``calm.UnsupportedReferenceWorkflowError``
     - Report a thermodynamic reference workflow that CALM does not implement.
     - :doc:`Relax and evaluate <relaxation>`; :doc:`Energy and reference conventions <energies>`
     - ``calm.UnsupportedOperationError``, ``ValueError``

.. _sec-exceptions---version--:

__version__
-----------

Import: ``calm.__version__``. Installed CALM version.

.. _sec-exceptions-ambiguousselectionerror:

AmbiguousSelectionError
-----------------------

Import: ``calm.AmbiguousSelectionError``. Raised when the requested surface selectors match multiple slabs.

.. _sec-exceptions-incompletesearcherror:

IncompleteSearchError
---------------------

Import: ``calm.IncompleteSearchError``. A finite matching domain could not be fully enumerated under the limits.

Read ``settings`` and ``diagnostic`` on the exception. No partial candidate set is returned.

.. _sec-exceptions-providerunavailableerror:

ProviderUnavailableError
------------------------

Catch ``calm.ProviderUnavailableError`` when the requested calculator provider
is missing. You can still inspect saved geometry without constructing a calculator.

.. _sec-exceptions-calculationerror:

CalculationError
----------------

Import: ``calm.CalculationError``. Raised when a constructed calculator fails during scientific execution.

A failed calculator call or malformed energy from either reference slab
raises ``calm.CalculationError``. Isolated-surface execution errors also
retain the existing ``ValueError`` catch. Check the exception's
``__cause__`` for the original calculator error. If recording the failure
also failed, CALM keeps the original cause and attaches the secondary
exception as ``recording_error``. No automatic retry occurs.

.. _sec-exceptions-incompatiblereferenceerror:

IncompatibleReferenceError
--------------------------

Import: ``calm.IncompatibleReferenceError``. Reference evidence does not match the target or convention.

.. _sec-exceptions-unsupportedoperationerror:

UnsupportedOperationError
-------------------------

Import: ``calm.UnsupportedOperationError``. The operation does not support the requested scientific state or capability.

.. _sec-exceptions-projectpersistenceerror:

ProjectPersistenceError
-----------------------

Import: ``calm.ProjectPersistenceError``. Report that a project cannot be opened or saved safely.

.. _sec-exceptions-unsupportedreferenceworkflowerror:

UnsupportedReferenceWorkflowError
---------------------------------

Import: ``calm.UnsupportedReferenceWorkflowError``. Report a thermodynamic reference workflow that CALM does not implement.

.. _sec-exceptions-tutorial-structure:

tutorial_structure
------------------

Import: ``calm.tutorial_structure``. Load one package-owned structure used by the public tutorials.

.. calm-signature:: calm.tutorial_structure

**Related workflow:** :doc:`Build your first interface <first-interface>`

.. _sec-exceptions-export:

export
------

Import: ``calm.export``. Write structures, figures and CSV tables with optional metadata and project tracking.

.. calm-signature:: calm.export

**Related workflow:** :ref:`Export files <sec-exports-export-files>`

Returns absolute paths in output order, followed by companions. Existing destinations raise ``FileExistsError``. Use ``metadata="json"`` to :ref:`verify file checksums and atom order <sec-exports-check-a-poscar-against-its-saved-build>`.

.. _sec-exceptions-read-export-metadata:

read_export_metadata
--------------------

.. calm-signature:: calm.read_export_metadata

Read the JSON or YAML companion written by CALM. The returned dictionary
contains the schema and ordered members. Reading alone does not verify the files.

.. _sec-exceptions-verify-export:

verify_export
-------------

.. calm-signature:: calm.verify_export

Supply one POSCAR and its original material, surface or interface, or a
directory and the ordered sequence of exported structures. Agreement returns
``True``. A missing single-file companion raises ``FileNotFoundError``.
Inconsistent evidence or an incomplete batch raises ``ValueError``.
See :ref:`POSCAR verification <sec-exports-check-a-poscar-against-its-saved-build>`.

.. _sec-exceptions-verify-manifest:

verify_manifest
---------------

Import: ``calm.verify_manifest``. Check a manifest against local software, calculator settings and file checksums.

.. calm-signature:: calm.verify_manifest

**Related workflow:** :ref:`Check reproducibility <sec-exports-check-reproducibility>`

.. _sec-exceptions-set-verbosity:

set_verbosity
-------------

Import: ``calm.set_verbosity``. Set the default console feedback for subsequent CALM operations.

.. calm-signature:: calm.set_verbosity

**Related workflow:** :ref:`Follow a calculation <sec-selection-follow-a-calculation>`

Choose ``"quiet"`` (initial default), ``"summary"`` (one outcome per outer operation) or ``"progress"`` (also show starts and sparse updates). Feedback goes to standard error. Returns ``None``. Invalid modes raise ``ValueError``. Python logging, warnings and project settings are independent.

.. _sec-exceptions-verbosity:

verbosity
---------

Import: ``calm.verbosity``. Temporarily change console feedback in the current thread and task.

.. calm-signature:: calm.verbosity

**Related workflow:** :ref:`Follow a calculation <sec-selection-follow-a-calculation>`

Use ``with calm.verbosity("progress"):`` to override the current setting within one block. Accepts the same three modes as ``set_verbosity``. Invalid modes raise ``ValueError``. Nested scopes restore the previous mode on exit, including exceptional exit. The override stays in the calling thread and task.
