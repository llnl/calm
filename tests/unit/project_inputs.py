"""Shared scientific inputs for retained calculation and export tests."""

import pytest

import calm


EMT = calm.Potential("ase", "EMT")


@pytest.fixture(scope="module")
def material():
    return calm.Material.from_ase(calm.tutorial_structure("cu"))


@pytest.fixture(scope="module")
def candidate():
    a, b = [
        calm.generate_surfaces(
            calm.tutorial_structure(element), miller=(1, 0, 0), layers=2
        ).one()
        for element in ("cu", "ni")
    ]
    return calm.search_interfaces(
        a, b, max_supercell_index=2, max_principal_strain=0.1, max_candidates=3
    )[-1]
