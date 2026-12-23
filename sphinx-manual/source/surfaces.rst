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

   Generate the distinct terminations for one orientation or select one gap.
   Specify either ``layers`` or ``thickness``.

   :param material: Periodic bulk structure as a CALM material or ASE Atoms object.
   :param miller: Three signed Miller indices in the standardized conventional cell.
   :param layers: Number of stacking repeats. A repeat can contain several atomic planes.
   :param thickness: Minimum span between outermost atomic planes in Å.
   :param vacuum: Additional padding in Å on each side of the isolated slab.
   :param cut_phase: Select the gap containing this phase in the standardized conventional cell, in ``[0, 1)``. Omit it to enumerate the automatically grouped cuts.
   :returns: A ``SurfaceCollection``. Its ``one()`` method requires a unique selection.

To choose a cut directly, let :math:`\mathbf f` be a fractional point in
``material.conventional_atoms()`` and :math:`\mathbf h` the signed Miller
indices reduced by their common divisor. The phase of the plane through
that point is :math:`\mathbf h\cdot\mathbf f\bmod 1`. Choose a phase
between occupied planes. Reversing the normal negates the phase modulo one.

.. code-block:: python

   copper = calm.Material.from_ase(calm.tutorial_structure("cu"))
   cu001 = calm.generate_surfaces(
       copper, miller=(0, 0, 1), layers=4, cut_phase=0.125,
   ).one()

Phases in the same gap generate the same surface at the gap midpoint.
Phases within :math:`10^{-8}` Å of an occupied plane are refused, with a
larger roundoff allowance for very large periods. The recorded
``surface.generation["cut_phase"]`` is the canonical conventional phase
of the midpoint modulo the primitive stacking step. The explicit result
uses shift zero within its one-member collection. Use the phase to request
the gap again. Save the surface or pass it as a prepared surface to a
search or project study.

When converting a phase from the submitted cell, use the recorded
standardization :math:`\mathbf f_{\mathrm{std}}=P\mathbf f_{\mathrm{in}}+\mathbf p`.
Transform the input Miller vector by :math:`P^{-\mathsf T}` and use
:math:`q_{\mathrm{std}}=q_{\mathrm{in}}+\mathbf h_{\mathrm{std}}\cdot\mathbf p\bmod 1`
when the transformed Miller vector is already reduced and integral.
Equivalently, transform a fractional point lying in the intended plane
and evaluate the plane equation using the reduced standardized indices.

:download:`Download the surface example <../examples/surfaces.py>`

See also
--------

* :doc:`Thickness and vacuum <thickness>`
* :doc:`Miller planes and stacking sequences <planes>`
* :doc:`Cleavage of molecular groups <molecular>`
* :doc:`Surface settings and signatures <inputs>`
