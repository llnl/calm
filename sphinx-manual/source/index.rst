.. _coherent-solid-solid-interfaces:
.. _coherent-solidsolid-interfaces:

CALM
====

CALM matches the surface lattices of two crystals and builds coherent,
periodic solid–solid interfaces. Call ``interface.to_ase()`` to obtain an
`ASE Atoms <https://docs.ase-lib.org/ase/atoms.html>`_ object.

After :doc:`installation <install>`, try this four-repeat LiF(100) slab.
The :doc:`quick start <getting-started>` pairs it with Li₂O and exports a bicrystal.

.. literalinclude:: ../examples/quick.py

.. literalinclude:: ../examples/quick.txt
   :language: text

:download:`Download quick.py <../examples/quick.py>`

Using CALM
----------

Tutorials
   :doc:`Recover a saved match <first-interface>`, :doc:`compare candidates <compare>`
   or :doc:`calculate adhesion <adhesion>`. In the :doc:`Cu/Ni series <cu-ni>`,
   follow one match through relaxation and :ref:`compare two energy measures <sec-cu-ni-interfacial-energy>`.

:doc:`User guide <materials>`
   Choose :doc:`terminations <surfaces>`, :doc:`match lattices <matching>`
   and :doc:`build an interface <building>` from geometry alone.
   For energy-based refinement, optimize both bulks with the same
   :doc:`calculator <calculators>` before cutting slabs.

:doc:`Projects <projects>`
   Save calculations, :doc:`query a study <queries>` and :doc:`verify exports <exports>`.

:doc:`Definitions <conventions>` and :doc:`methods <overview>`
   Check the signed basis, :doc:`strain measures <strain>` and :doc:`energy references <energies>`.

:doc:`Python API <api>`
   Find functions, parameters, return types and exceptions.

Installation
------------

From a source checkout with Python 3.11 or 3.12, run

.. code-block:: console

   $ python -m pip install -e .

See :doc:`install` for Conda, local wheels and calculator providers.

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Introduction

   install
   getting-started

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Tutorials

   first-interface
   compare
   adhesion
   cu-ni

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: User guide

   materials
   surfaces
   thickness
   matching
   selection
   read-results
   plotting
   building
   relaxation
   references
   calculators
   workers

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Projects and files

   projects
   queries
   exports
   maintenance
   batch

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Definitions and conventions

   conventions
   units
   terms
   scope

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Methods

   overview
   planes
   molecular
   supercells
   strain
   enumeration
   ranking
   partition
   registry
   sampling
   energies
   landscapes

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Worked examples

   derivation
   oblique

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Python API

   api
   inputs
   search-api
   energy-api
   results
   evidence
   project-api
   methods
   exceptions

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Help

   geometry-help
   energy-help
   migration
