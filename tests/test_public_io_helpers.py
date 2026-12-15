from __future__ import annotations

from pathlib import Path

import numpy as np


def test_load_and_write_structure_roundtrip(tmp_path: Path) -> None:
    """Use ASE for file I/O and CALM for the resulting scientific snapshot."""

    from ase import Atoms

    from ase.io import read, write
    from calm import Material

    atoms = Atoms("Al", positions=[[0.0, 0.0, 0.0]], cell=np.eye(3) * 4.05, pbc=True)

    path = tmp_path / "POSCAR"
    write(path, atoms, format="vasp")
    loaded = Material.from_ase(read(path, format="vasp")).to_ase()

    assert len(loaded) == len(atoms)
    assert loaded.get_chemical_symbols() == atoms.get_chemical_symbols()
    assert np.allclose(loaded.cell.array, atoms.cell.array)


def test_public_api_does_not_export_stage() -> None:
    import calm as sg

    assert not hasattr(sg, "stage")
