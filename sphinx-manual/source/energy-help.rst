Calculation and data errors
===========================

A relaxation retains its terminal structure even when it reaches the step
limit. Request a converged interface before using it in the next calculation.

.. code-block:: python

   relaxed = relaxation.require_converged()

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Symptom
     - Check
     - Continue with
   * - Calculator cannot be created
     - Provider installation, model name, device, supported elements, and external model files.
     - :doc:`Calculator support <calculators>`
   * - Bulk optimization fails or is unconverged
     - Starting cell, optimizer space, force/stress support, and ``BulkOptimizationResult.termination_reason``.
     - :doc:`Materials <materials>`
   * - Interface relaxation is unconverged
     - Read ``termination_reason`` and inspect ``terminal_interface``. Do not use a nonconverged result as a relaxed reference.
     - :ref:`Relax at fixed cell <sec-relaxation-relax-at-fixed-cell>`
   * - Raw energy is unavailable
     - Confirm a completed evaluation for the exact structure and calculator. Raw total energy is not an interfacial quantity.
     - :doc:`Energetics <energies>`
   * - Reference calculation is rejected
     - Compare calculator identity, interface target, area, contact geometry, relaxation, and convention.
     - :doc:`Energy references <energies>`

Technical calculator availability does not establish scientific suitability. Preserve external potential files and environment information needed to repeat calculations. Snapshot identities bind CALM's declared inputs and evidence, not unavailable external files.
