"""Independent bounded search witness for synthetic surface Bravais nets.

All five 2D Bravais types enter through public bulk-to-surface generation.
The oracle neither invokes CALM's matching internals nor takes its input
from CALM's reduction. Compare attainable index pairs and lowest maximum absolute
principal strain, not an equivalence-class count (the oracle does not deduplicate).
"""

from __future__ import annotations

from itertools import product
from math import exp, sqrt

import numpy as np
import pytest

pytest.importorskip("ase")
pytest.importorskip("spglib")

from ase import Atoms

import calm

NETS = {
    "square": ((2, 0), (0, 2)),
    "thin_rectangle": ((1, 0), (0, 4)),
    "square_rectangle": ((2, 0), (0, 4)),
    "rectangle": ((2, 0), (0, 3.2)),
    "hexagonal": ((2, 0), (-1, sqrt(3))),
    "hexagonal_rectangle": ((2, 0), (0, 2 * sqrt(3))),
    "centered_rectangle": ((2, 0), (1, 2)),
    "oblique": ((2, 0), (0.75, 2.25)),
}
NUMERICAL_TOL = 1e-10

CASES = [
    ("square", "thin_rectangle", 1, 0.40),
    ("square", "thin_rectangle", 1, 0.70),
    ("square", "thin_rectangle", 2, 0.03),
    ("square", "square_rectangle", 1, 0.32),
    ("square", "square_rectangle", 2, 1e-7),
    ("square", "square_rectangle", 4, 1e-7),
    ("hexagonal", "hexagonal_rectangle", 1, 0.32),
    ("hexagonal", "hexagonal_rectangle", 2, 1e-7),
    ("square", "hexagonal", 1, 0.24),
    ("square", "hexagonal", 1, 0.36),
    ("square", "hexagonal", 3, 0.24),
    ("square", "hexagonal", 3, 0.08),
    ("square", "centered_rectangle", 1, 0.15),
    ("square", "centered_rectangle", 1, 0.30),
    ("square", "centered_rectangle", 2, 1e-7),
    ("square", "oblique", 3, 0.18),
    ("rectangle", "oblique", 3, 0.18),
    ("hexagonal", "oblique", 3, 0.18),
    ("oblique", "hexagonal", 3, 0.18),
    ("centered_rectangle", "hexagonal", 3, 0.19),
    ("centered_rectangle", "oblique", 3, 0.19),
    ("rectangle", "centered_rectangle", 3, 0.19),
]


def _surface(name: str):
    cell = np.diag([1.0, 1.0, 10.0])
    cell[:2, :2] = NETS[name]
    original = Atoms("Si", cell=cell, pbc=True)
    # In this oblique fixture standardization puts the stacking normal along
    # the monoclinic unique b axis, not along conventional c.
    hkl = (0, 1, 0) if name == "oblique" else (0, 0, 1)
    surface = calm.generate_surfaces(original, miller=hkl, layers=2).one()
    assert surface.n_atoms == 2
    assert surface.area == pytest.approx(
        abs(np.linalg.det(NETS[name])), abs=NUMERICAL_TOL, rel=0
    )
    return surface


def _integer_cells(max_index: int):
    # In a column convention every sublattice has a unique upper triangular
    # integer basis of this form. We subsequently try arbitrary correspondences.
    for d, e in product(range(1, max_index + 1), repeat=2):
        if d * e <= max_index:
            for r in range(d):
                yield d * e, np.array([[d, r], [0, e]])


def _oracle(a: np.ndarray, b: np.ndarray, cap: int, eta: float):
    best_by_pair: dict[tuple[int, int], float] = {}
    for (ia, ha), (ib, hb) in product(_integer_cells(cap), repeat=2):
        x, y = a @ ha, b @ hb
        # A deformation satisfying the strain cap has log area change in
        # [-2 eta, 2 eta]. This necessary prefilter saves unnecessary SVDs.
        log_area_ratio = np.log(np.linalg.det(y) / np.linalg.det(x))
        if abs(log_area_ratio) > 2 * eta + NUMERICAL_TOL:
            continue
        inv_x = np.linalg.inv(x)
        # If F = Y U X^-1 has singular values at most exp(eta), the length
        # of each column u_i of U = Y^-1 F X is bounded above by
        # ||Y^-1||_2 exp(eta) ||x_i||_2. Enumerate that entire integer box.
        bounds = np.floor(
            np.linalg.norm(np.linalg.inv(y), 2) * exp(eta) * np.linalg.norm(x, axis=0)
            + NUMERICAL_TOL
        ).astype(int)
        p, q = (range(-n, n + 1) for n in bounds.tolist())
        for u, v, w, z in product(p, p, q, q):
            if u * z - v * w != 1:
                continue
            deformation = y @ [[u, w], [v, z]] @ inv_x
            principal = np.log(np.linalg.svd(deformation, compute_uv=False))
            mismatch = float(np.max(abs(principal)))
            pair = (ia, ib)
            if mismatch <= eta + NUMERICAL_TOL:
                best_by_pair[pair] = min(best_by_pair.get(pair, np.inf), mismatch)
    return best_by_pair


@pytest.mark.parametrize("mode", ("discover", "identity_only"))
@pytest.mark.parametrize(
    ("net_a", "net_b", "cap", "eta"),
    [pytest.param(a, b, k, e, id=f"{a}-{b}-k{k}-eps{e:g}") for a, b, k, e in CASES],
)
def test_bounded_public_search_matches_independent_bravais_oracle(
    net_a, net_b, cap, eta, mode
):
    expected = _oracle(
        np.array(NETS[net_a]).T,
        np.array(NETS[net_b]).T,
        cap,
        eta,
    )
    a, b = _surface(net_a), _surface(net_b)
    result = calm.search_interfaces(
        a,
        b,
        max_supercell_index=cap,
        max_principal_strain=eta,
        max_atoms=100,
        max_candidates=1_000,
        surface_symmetry_mode=mode,
    )
    assert result.complete
    assert result.n_admitted == result.n_retained
    observed: dict[tuple[int, int], float] = {}
    for candidate in result:
        assert candidate.max_principal_strain <= eta + NUMERICAL_TOL
        for pair in candidate.source_provenance["source_index_pairs"]:
            key = tuple(pair)
            observed[key] = min(
                observed.get(key, np.inf),
                candidate.max_principal_strain,
            )
    assert observed == pytest.approx(expected, rel=0, abs=NUMERICAL_TOL)
    if not expected:
        assert result.n_admitted == 0
        return

    match = min(result, key=lambda candidate: candidate.max_principal_strain)
    ia = round(abs(np.linalg.det(match.supercell_a)))
    ib = round(abs(np.linalg.det(match.supercell_b)))
    np.testing.assert_allclose(
        np.sum(match.principal_strains),
        np.log(ib * b.area / (ia * a.area)),
        atol=NUMERICAL_TOL,
        rtol=0,
    )
    # Independent observables for the minimum-strain result, regardless of
    # CALM's composite size/mismatch rank. Alpha=1/2 means geometric mean area.
    interface = match.build(alpha=0.5, gap=1.8, periodic_gap=2.3)
    assert interface.area_A2 == pytest.approx(
        sqrt(ia * a.area * ib * b.area),
        abs=NUMERICAL_TOL,
        rel=0,
    )
    assert interface.n_atoms == ia * a.n_atoms + ib * b.n_atoms
    assert len(interface.side_a_indices) == ia * a.n_atoms
    assert len(interface.side_b_indices) == ib * b.n_atoms


@pytest.mark.parametrize("offset", [0.0, -7.5e-13, -2e-12, 7.5e-13])
def test_index_one_self_match_survives_half_shear(offset):
    """The identity correspondence has zero mismatch for every input shear."""
    for shear in (0, -1):
        # A common integer basis change leaves all Cartesian sites fixed.
        atoms = Atoms(
            "LiON",
            positions=[[0.11, 0.31, 0.21], [0.41, 0.1, 2.21], [0.55, 0.5, 4.7]],
            cell=[[1, 0, 0], [0.5 + offset + shear, 1, 0], [0, 0, 8]],
            pbc=True,
        )
        slab = calm.generate_surfaces(atoms, miller=(0, 0, 1), layers=2)[0]
        result = calm.search_interfaces(
            slab, slab, max_supercell_index=1, max_principal_strain=0.01
        )
        assert result.complete and result.n_admitted == result.n_retained > 0
        for side in ("surface_A", "surface_B"):
            assert result.audit[side][0]["reduction_failed"] == 0
        identity, = [c for c in result if np.array_equal(c.supercell_a, c.supercell_b)]
        assert identity.max_principal_strain < NUMERICAL_TOL
        assert identity.build().n_atoms == 2 * slab.n_atoms
