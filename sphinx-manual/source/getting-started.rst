Getting started
===============

This example constructs a periodic LiF(100)/Li₂O(100) interface and writes
the unrelaxed structure to a POSCAR. Install the science extra as described
in :doc:`install`, then run the :download:`complete script <../examples/interface.py>`
from an empty directory with ``python interface.py``. It writes ``POSCAR``
there using ASE. For occurrence metadata and a project you can reopen,
follow :doc:`first-interface` with the science and project extras.

Surface slabs
-------------

The two cubic crystals supplied with CALM have lattice constants of
4.0834 Å (LiF) and 4.6537 Å (Li₂O). Use four stacking repeats of each
crystal along the [100] direction. This gives four atomic planes in LiF
and eight in Li₂O. The :doc:`termination indices <surfaces>` select the
planes that meet inside the cell.

.. literalinclude:: ../examples/interface.py
   :lines: 1-10

The top of slab A meets the bottom of slab B. Selecting the oxygen
termination of Li₂O puts oxygen next to LiF at this contact.

In-plane lattice match
----------------------

Allow supercells of index up to 12 on each side and a maximum absolute
principal logarithmic mismatch of 0.15. Here the search gives equal
weight to the normalized mismatch and size terms.

.. literalinclude:: ../examples/interface.py
   :lines: 12-17

.. literalinclude:: ../examples/interface.txt
   :lines: 1
   :language: text

The first :doc:`match <matching>` pairs five primitive surface cells of
LiF with four of Li₂O. Its maximum mismatch is 0.01916 before strain
partitioning.

Periodic interface
------------------

Set ``alpha=0.5`` to share the logarithmic mismatch equally.
The initial gap is 1.5 Å at both contacts.

.. literalinclude:: ../examples/interface.py
   :lines: 19-

.. literalinclude:: ../examples/interface.txt
   :lines: 2
   :language: text

.. figure:: _static/bicrystal.svg
   :width: 365px
   :alt: Stacked slabs with oxygen facing LiF inside the cell and lithium facing the next LiF slab.

   One periodic repeat. The 40 LiF atoms and 48 Li₂O atoms share a
   square in-plane cell of side 6.5186 Å.

The second contact lies across the periodic boundary. Here the lithium
plane at the top of Li₂O faces the next LiF slab. The contacts have
different compositions despite their equal gaps.

See also
--------

* :doc:`Saving and inspecting the same match <first-interface>`
* :doc:`Comparison with larger supercells <compare>`
* :doc:`Cu/Ni relaxation with ASE EMT <adhesion>`
