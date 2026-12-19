from __future__ import annotations

import numpy as np

from calm.slab.oriented.terminations import _cluster_atoms_by_z
from slab_record_fixtures import (
    current_atoms,
    current_slab_payload,
    current_slab_uid,
    current_termination_identity,
)


class _AtomsLike:
    def __init__(self, *, positions, symbols):
        self._positions = np.asarray(positions, dtype=float)
        self._symbols = list(symbols)

    def get_positions(self):
        return self._positions.copy()

    def get_chemical_symbols(self):
        return list(self._symbols)


def test_cluster_atoms_by_z_simple_layers():
    atoms = _AtomsLike(
        positions=[[0.0, 0.0, 0.5], [0.0, 0.0, 6.0]],
        symbols=["Li", "O"],
    )

    layers = _cluster_atoms_by_z(atoms, tolerance=0.3)

    assert len(layers) == 2
    assert layers[0].composition.startswith("Li")
    assert layers[1].composition.startswith("O")


def test_cluster_atoms_by_z_tolerance_effect():
    atoms = _AtomsLike(
        positions=[
            [0.0, 0.0, 0.0],
            [0.0, 0.0, 0.2],
            [0.0, 0.0, 0.8],
        ],
        symbols=["Li", "Li", "O"],
    )

    layers_small_tol = _cluster_atoms_by_z(atoms, tolerance=0.1)
    assert len(layers_small_tol) == 3

    layers_large_tol = _cluster_atoms_by_z(atoms, tolerance=0.3)
    assert len(layers_large_tol) == 2
