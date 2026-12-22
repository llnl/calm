Surfaces and terminations
=========================

**Choose the normal and the cut**
   :doc:`Surface lattices and stacking <planes>` explains Miller indices, signed normals and termination shifts. :ref:`Surface generation signature <sec-inputs-generate-surfaces>`.

**Set thickness or isolate a slab**
   Use :doc:`Slab thickness and surface export <thickness>` to preview attainable cuts and choose vacuum. :ref:`SurfaceCollection <sec-results-surfacecollection>`.

:func:`calm.generate_surfaces` cuts slabs parallel to a specified lattice
plane. Translating the cut along the surface normal can expose different
atomic planes without changing the two-dimensional lattice.

Li₂O(100)
---------

There are two cuts for the four-repeat slab. The following example lists
the shift index, bottom termination and top termination for each cut.

.. literalinclude:: ../examples/surfaces.py
   :lines: 1-7

.. literalinclude:: ../examples/surfaces.txt
   :language: text

.. figure:: _static/cuts.svg
   :width: 530px
   :alt: Two side views of Li₂O showing reversed terminal plane species for shifts zero and one.

   Li₂O(100) viewed edge-on with the positive surface normal pointing
   upwards. Each slab is repeated three times horizontally. Li₂ denotes
   two lithium atoms per primitive surface cell in the exposed plane.

Select the oxygen-terminated bottom face for use as slab B in
:func:`calm.search_interfaces`.

.. literalinclude:: ../examples/surfaces.py
   :lines: 9-

The shift is an index into the sequence of cuts. It is distinct from
the fractional in-plane translation used to set the :ref:`registry`.

Surface generation
------------------

.. py:calm-function:: calm.generate_surfaces

   Generate the distinct terminations for one orientation.
   Specify either ``layers`` or ``thickness``.

   :param material: Periodic bulk structure as a CALM material or ASE Atoms object.
   :param miller: Three signed Miller indices in the standardized conventional cell.
   :param layers: Number of stacking repeats. A repeat can contain several atomic planes.
   :param thickness: Minimum span between outermost atomic planes in Å.
   :param vacuum: Additional padding in Å on each side of the isolated slab.
   :returns: A ``SurfaceCollection``. Its ``one()`` method requires a unique selection.

:download:`Download the surface example <../examples/surfaces.py>`

See also
--------

* :doc:`Thickness and vacuum <thickness>`
* :doc:`Miller planes and stacking sequences <planes>`
* :doc:`Cleavage of molecular groups <molecular>`
* :doc:`Surface settings and signatures <inputs>`
