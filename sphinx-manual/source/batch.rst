Shell and batch jobs
====================

**Run from a study directory**
   Create the geometry project in :doc:`Snapshot projects <projects>` before running the commands. :doc:`Project API <project-api>`.

.. _sec-batch-run-calm-from-a-shell:

Run CALM from a shell
---------------------

An installation with the science and project extras provides ``calm``. Use ``calm --help`` or ``calm inspect --help`` for arguments. Commands print JSON on standard output. Exit status 0 indicates success. Status 1 means a manifest check did not match. Inspect the report even when the command returns 1. A usage, data or execution error returns 2 with details on standard error. Use trusted manifests.

.. _sec-batch-local-example:

Local example
^^^^^^^^^^^^^

Start in the directory containing ``geometry.calm`` from :doc:`projects`. Keep outputs outside the project directory. New files are protected against overwriting.

.. code-block:: bash

   set -eu
   mkdir batch-output
   calm summary geometry.calm
   calm inspect geometry.calm candidates --search cu-search --limit 5
   calm validate geometry.calm
   calm export geometry.calm batch-output/POSCAR --name cu-interface --metadata json
   calm export geometry.calm batch-output/evidence.jsonl.gz --manifest
   calm validate --manifest batch-output/evidence.jsonl.gz
