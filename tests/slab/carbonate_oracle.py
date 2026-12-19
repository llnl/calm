"""Independent Cartesian ligand-vector checks for the synthetic P1 input."""

import numpy as np

from tests.slab.crystal_inputs import BONDS

# The five open intervals between consecutive layers have these midpoints
# in Å. Which ligand image lies outside a finite cut follows from its z.
CUTS = ((.84, "C", "O"), (2.32, "O", "Li"), (4.53, "Li", "Li"),
        (6.73, "Li", "O₂"), (7.88, "O₂", "C"))
ATOL = 2e-8  # Å, well below any image separation and the 1.28 Å bond


def ligand_edges(atoms, *, finite):
    """Match each labeled vector, allowing lateral images but no vacuum repair."""
    cell = atoms.cell.array
    inverse = np.linalg.inv(cell)
    oxygens = np.flatnonzero(atoms.numbers == 8)
    used = set()
    edges = {}
    for c in np.flatnonzero(atoms.numbers == 6):
        for label, vector in enumerate(BONDS):
            delta = atoms.positions[oxygens] - atoms.positions[c] - vector
            images = -np.rint(delta @ inverse).astype(int)
            if finite:
                images[:, 2] = 0
            matches = np.flatnonzero(np.linalg.norm(delta + images @ cell, axis=1) < ATOL)
            assert len(matches) <= 1
            if len(matches):
                j = matches[0]
                assert oxygens[j] not in used
                used.add(oxygens[j])
                edges[c, label] = (oxygens[j], tuple(images[j]))
    return edges
