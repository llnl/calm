Getting started
===============

After :doc:`install`, run the :download:`standalone script <../examples/interface.py>`
with ``python interface.py`` in an empty directory. It builds an unrelaxed
periodic LiF(100)/Li₂O(100) interface and writes ``POSCAR`` with ASE.
For a reusable project with occurrence metadata, see :doc:`first-interface`.

Surface slabs
-------------

Four stacking repeats along [100] give four atomic planes in LiF
(lattice constant 4.0834 Å) and eight in Li₂O (4.6537 Å).
The :doc:`termination indices <surfaces>` select the facing planes.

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
