.. _coherent-solid-solid-interfaces:
.. _coherent-solidsolid-interfaces:

CALM
====

CALM is a Python library for constructing coherent solid–solid interfaces.
It searches for matching surface supercells of two crystals and builds
periodic bicrystals. Use ``to_ase()`` to obtain an
`ASE Atoms <https://docs.ase-lib.org/ase/atoms.html>`_ object.

Lattice matching requires only the crystal structures. After matching,
ASE calculators, including machine-learning interatomic potentials (MLIPs),
can supply energies and forces for registry searches, relaxation, work of
adhesion and interfacial energy. For an energy-based registry search, optimize
both bulk crystals with the same calculator before generating the slabs.

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Introduction

   install
   getting-started
   migration

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Tutorials

   cu-ni
   first-interface
   compare
   adhesion

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Bulk and surfaces

   materials
   surfaces
   thickness

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Matching and selection

   matching
   selection
   plotting

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Construction and refinement

   building

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Relaxation and energies

   relaxation
   references

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Calculators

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
   :caption: Algorithms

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
   :caption: Troubleshooting

   geometry-help
   energy-help

Using CALM
----------

:doc:`cu-ni`
   Choose a signed correspondence, extend a saved search and scan the strain partition.
   Follow the same model through relaxation and :ref:`compare adhesion and interfacial energy <sec-cu-ni-interfacial-energy>`.

:doc:`getting-started`
   Choose surfaces, search, build and export one geometry.
   See :doc:`first-interface` for the route that also saves and reopens a study. Both routes use the same installation.

:doc:`Surfaces <surfaces>` and :doc:`lattice matching <matching>`
   Select terminations, bound the strain and compare candidate supercells.

:doc:`Refinement <building>` and :doc:`relaxation <relaxation>`
   Vary the registry, relax the interface and calculate the :doc:`work of adhesion <adhesion>`.

:doc:`projects`
   Save structures and searches, :doc:`query a study <queries>` or :doc:`export results <exports>`.

:doc:`conventions` and :doc:`algorithms <overview>`
   Check transformation matrices, strain measures and :doc:`energy references <energies>`.

:doc:`api`
   Look up function signatures, parameters, return types and exceptions.

Installation
------------

From the CALM source directory, install the scientific dependencies and
CALM in a Python 3.11–3.12 environment.

.. code-block:: console

   $ python -m pip install -e .

See :doc:`install` for Conda, local wheels and calculator providers. The following example constructs a four-repeat LiF(100) slab and prints
the number of atoms. :download:`Download the script <../examples/quick.py>`.

.. literalinclude:: ../examples/quick.py

.. literalinclude:: ../examples/quick.txt
   :language: text
