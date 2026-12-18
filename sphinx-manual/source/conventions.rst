Definitions and conventions
===========================

Use the definitions below for cell vectors, strain and registry. The :doc:`units reference <units>` gives the complete field and unit list. See :ref:`signed surface axes and Miller indices <sec-units-surface-and-interface-axes>` before cutting slabs and :ref:`energy units, area and contact count <sec-units-raw-and-derived-energy-quantities>` before comparing energies. See :doc:`Interfacial energy and adhesion <energies>` for subtraction signs and reference states.

Cell vectors
------------

The columns of :math:`P=(\mathbf p_1,\mathbf p_2)` are the primitive
surface translations in Cartesian coordinates. For an integer matrix
:math:`K` the supercell basis and index are

.. math::

   S = P K, \qquad k = |\det K|.

The index counts primitive surface cells. The columns of :math:`K`
give the integer coefficients of the two new translations. A Cartesian
rotation acts on the left of :math:`S`.

CALM aligns the signed surface normal with :math:`+z` and the first
paired translation with :math:`+x`. These rotations act on both the
cell and the atomic positions.

ASE stores the cell vectors in rows. For a CALM slab aligned with the
:math:`xy` plane, the corresponding column basis is
``slab.to_ase().cell.array[:2, :2].T``. Lengths are in Å.

.. _mismatch:

Principal mismatch
------------------

Let :math:`S_A` and :math:`S_B` be the unstrained bases after pairing
the columns. The relative deformation gradient and its polar decomposition are

.. math::

   F = S_B S_A^{-1} = R U, \qquad U = (F^\mathsf{T}F)^{1/2}.

The eigenvalues :math:`\lambda_i` of the stretch tensor :math:`U`
are positive. CALM uses the principal Hencky strains
:math:`\varepsilon_i=\ln\lambda_i`. The two measures used in
:doc:`matching` are

.. math::

   \varepsilon_{\max} = \max_i |\varepsilon_i|, \qquad
   d_{\mathrm{cell}} = 2\sqrt{\varepsilon_1^2+\varepsilon_2^2}.

.. list-table::
   :header-rows: 1

   * - Quantity
     - CALM field
     - Units and use
   * - Maximum absolute principal mismatch
     - ``candidate.max_principal_strain``
     - Dimensionless. The search setting of the same name is an inclusive upper bound.
   * - Cell distance
     - ``candidate.d_cell``
     - Dimensionless. Used in the geometric ranking and size–mismatch Pareto comparison.

A rigid rotation gives zero for both measures. The
:doc:`88-atom example <matching>` uses the two quantities in the same search.
See :ref:`the derivation <sec-strain-principal-logarithmic-strains>` for
the relation between the paired cell metrics and principal stretches.

Strain partition
----------------

With the default ``strain_partition="both"``, the applied principal
strains for a mode with mismatch :math:`\varepsilon_i` are

.. math::

   \varepsilon_{A,i}=\alpha\varepsilon_i, \qquad
   \varepsilon_{B,i}=(\alpha-1)\varepsilon_i.

At ``alpha=0``, A retains its in-plane metric. At ``alpha=1``, B retains
its metric. Equal partition gives opposite strains of equal magnitude.
It need not minimize the elastic energy.

.. _registry:

Registry and periodic contacts
------------------------------

A fractional translation :math:`q` moves B by :math:`Xq` in Å, where
:math:`X` is the common in-plane basis. Adding an integer vector to
:math:`q` gives an equivalent registry.

.. list-table::
   :header-rows: 1

   * - Contact
     - Facing planes
     - Initial spacing
   * - Inside the cell
     - Top of A and bottom of B
     - ``gap``
   * - Across the periodic boundary
     - Top of B and bottom of A
     - ``periodic_gap``, defaulting to ``gap``

Both spacings are in Å. Equal spacings can give chemically distinct
contacts, as in the :doc:`LiF/Li₂O example <getting-started>`.

See also
--------

* :doc:`Units and formula units <units>`
* :doc:`Relative deformation <strain>`
* :doc:`Metric interpolation <partition>`
* :doc:`Recovering crystal directions <derivation>`
