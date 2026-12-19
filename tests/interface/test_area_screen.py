"""Small independent index-two oracle for the area prefilter."""

from itertools import product
import math

import numpy as np
import pytest
from ase import Atoms

import calm
from calm.interface.matching._utils import compute_valid_hnf_index_pairs


def rectangle(symbols, lengths):
    atoms = Atoms(symbols, scaled_positions=[[.17, .41, .09], [.72, .34, .43], [.51, .86, .73]],
                  cell=lengths, pbc=True)
    return calm.generate_surfaces(atoms, miller=(0, 0, 1), layers=1, vacuum=10)[0]


def admissible_maps(a, b, limit):
    # Area ratio near two and indices <= 2 force (2, 1), so B's map
    # is unimodular. M = N_A inv(N_B) is integral of determinant two.
    # ||diag(a) M diag(1/b)|| <= exp(limit) bounds every |Mij| below 3.
    assert math.exp(limit) * max(b) / min(a) < 3
    for i, j, k, n in product(range(-2, 3), repeat=4):
        if i*n - j*k != 2:
            continue
        transform = a[:, None] * [[i, j], [k, n]] / b
        if max(abs(np.log(np.linalg.svd(transform, compute_uv=False)))) <= limit:
            yield (i, j, k, n)


@pytest.mark.parametrize("scale", [.25, 1., 3.25, 16.])
def test_exact_pair_at_sub_ulp_strain(scale):
    a = np.array([32, 64.1875, 400]) * scale
    b = np.array([64, 64.1875, 400]) * scale
    check_matches(a, b, 1e-17)


@pytest.mark.parametrize("sign", [-1, 1])
@pytest.mark.parametrize("margin", [-1e-10, 1e-10])
def test_area_bound_on_each_side_of_dilation(sign, margin):
    a = np.array([32, 64.1875, 400])
    b = np.array([64, 64.1875, 400]) * math.exp(sign * 1e-5)
    check_matches(a, b, 1e-5 + margin)


def check_matches(a, b, limit):
    expected = sorted(admissible_maps(a[:2], b[:2], limit))
    result = calm.search_interfaces(
        rectangle("LiON", a), rectangle("MgFC", b),
        settings=calm.SearchSettings(max_supercell_index=2, max_principal_strain=limit,
                                     surface_symmetry_mode="identity_only"),
    )
    observed = []
    for candidate in result:
        (i, j), (k, n) = candidate.supercell_b
        assert i*n - j*k == 1
        matrix = candidate.supercell_a @ [[n, -j], [-k, i]]
        observed.append(tuple(matrix.flat))
    assert sorted(observed) == expected


@pytest.mark.parametrize("exponent", [-900, 0, 900])
def test_zero_width_area_screen_keeps_integer_equalities(exponent):
    area = math.ldexp(2054., exponent)
    pairs = compute_valid_hnf_index_pairs(area, 2*area, 8, 8, 0., rtol=0.)
    assert pairs.tolist() == [[2, 1], [4, 2], [6, 3], [8, 4]]
