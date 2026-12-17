"""Atomistic matrix for interface-ready slab cells across crystal systems."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pytest

pytest.importorskip("ase")
pytest.importorskip("spglib")

from ase import Atoms  # noqa: E402
from ase.geometry import cellpar_to_cell  # noqa: E402

from calm.bulk.bulk import Bulk  # noqa: E402
from calm.interface.building._kernel import build_interface_atoms  # noqa: E402
from calm.slab.oriented.builder import build_oriented_slab  # noqa: E402
from calm.slab.oriented.cell_contract import (  # noqa: E402
    assess_oriented_surface_cell,
    require_interface_ready_slab_cell,
)


@dataclass(frozen=True)
class CrystalSystemCase:
    name: str
    cell_parameters: tuple[float, float, float, float, float, float]
    millers: tuple[tuple[int, int, int], ...]


CASES = (
    CrystalSystemCase(
        "cubic",
        (3.6, 3.6, 3.6, 90.0, 90.0, 90.0),
        ((1, 0, 0), (1, 1, 0), (1, 1, 1)),
    ),
    CrystalSystemCase(
        "tetragonal",
        (3.2, 3.2, 5.1, 90.0, 90.0, 90.0),
        ((1, 0, 0), (0, 0, 1), (1, 0, 1)),
    ),
    CrystalSystemCase(
        "orthorhombic",
        (3.1, 4.2, 5.3, 90.0, 90.0, 90.0),
        ((1, 0, 0), (0, 1, 0), (1, 1, 1)),
    ),
    CrystalSystemCase(
        "hexagonal",
        (3.0, 3.0, 5.2, 90.0, 90.0, 120.0),
        ((0, 0, 1), (1, 0, 0), (1, 0, 1)),
    ),
    CrystalSystemCase(
        "trigonal",
        (3.4, 3.4, 3.4, 75.0, 75.0, 75.0),
        ((0, 0, 1), (1, 0, 0), (1, 1, 1)),
    ),
    CrystalSystemCase(
        "monoclinic",
        (3.1, 4.2, 5.3, 90.0, 104.0, 90.0),
        ((1, 0, 0), (0, 1, 0), (1, 0, 1)),
    ),
    CrystalSystemCase(
        "triclinic",
        (3.1, 4.2, 5.3, 78.0, 83.0, 74.0),
        ((1, 0, 0), (0, 1, 0), (1, 1, 1)),
    ),
)


def _bulk(case: CrystalSystemCase) -> Bulk:
    atoms = Atoms(
        "Si",
        scaled_positions=[[0.0, 0.0, 0.0]],
        cell=cellpar_to_cell(case.cell_parameters),
        pbc=True,
    )
    return Bulk(
        atoms,
        label=f"{case.name}_matrix_fixture",
        symprec=1.0e-6,
        no_idealize=True,
    )


def test_zero_padding_resolves_near_seam_images_in_the_periodic_block():
    from calm.slab.oriented.model import build_oriented_slab as build_with_provenance
    from calm.slab.oriented.transforms import ORIENTED_SLAB_TRANSFORMS_INFO_KEY

    # The two sites straddle ASE's wrap epsilon. Moving the last layer
    # through c after dropping its lateral component would lose (0.5, 0.4) Å.
    atoms = Atoms(
        "SiO",
        cell=[[3, 0, 0], [0.3, 4, 0], [0.5, 0.4, 5]],
        scaled_positions=[[0.1, 0.1, 0.999989], [0.6, 0.25, 0.999998]],
        pbc=True,
    )
    bulk = Bulk(atoms, label="near_seam", symprec=1e-7, no_idealize=True)
    result = build_with_provenance(bulk, hkl=(0, 0, 1), layers=1, vacuum=0)
    np.testing.assert_allclose(result.block.cell[2], [0.5, 0.4, 5], atol=1e-11, rtol=0)
    np.testing.assert_allclose(result.slab.cell[2], [0, 0, 5], atol=1e-11, rtol=0)
    np.testing.assert_allclose(result.slab.positions, result.block.positions, atol=1e-11, rtol=0)
    assert result.transforms.vacuum_info["slab_thickness_z"] == pytest.approx(4.999955, abs=1e-11)
    assert "vacuum_info" not in result.block.info[ORIENTED_SLAB_TRANSFORMS_INFO_KEY]
    provenance = result.slab.info[ORIENTED_SLAB_TRANSFORMS_INFO_KEY]["vacuum_info"]
    assert provenance["canonicalization_mode"] == "boundary_reembedding"
    assert provenance["interface_ready"] is True


@pytest.mark.parametrize("vacuum", [0.0, 6.0])
@pytest.mark.parametrize(
    ("case", "hkl"),
    [
        pytest.param(case, hkl, id=f"{case.name}-{hkl[0]}{hkl[1]}{hkl[2]}")
        for case in CASES
        for hkl in case.millers
    ],
)
def test_surface_and_supercell_pipeline_remains_interface_ready(
    case: CrystalSystemCase,
    hkl: tuple[int, int, int],
    vacuum: float,
) -> None:
    result = build_oriented_slab(
        _bulk(case),
        hkl=hkl,
        layers=3,
        reduce_inplane=True,
        orthogonalize_c=False,
        vacuum=vacuum,
    )

    block_cell = np.asarray(result.block.cell.array, dtype=float)
    slab_cell = np.asarray(result.slab.cell.array, dtype=float)
    block_assessment = assess_oriented_surface_cell(block_cell)
    slab_assessment = require_interface_ready_slab_cell(slab_cell)

    assert block_assessment.signed_volume > 0.0
    assert slab_assessment.signed_volume > 0.0
    assert np.allclose(block_cell[:2], slab_cell[:2], atol=2.0e-11, rtol=0.0)
    assert np.allclose(slab_cell[2, :2], 0.0, atol=2.0e-11, rtol=0.0)
    assert result.transforms.shear_info is None
    assert np.allclose(result.transforms.F_ideal_to_slab, np.eye(3), atol=2.0e-12)

    vacuum_info = result.transforms.vacuum_info
    assert vacuum_info is not None
    assert vacuum_info["interface_ready"] is True
    assert vacuum_info["canonicalization_applies_physical_strain"] is False
    assert vacuum_info["canonicalization_mode"] in {
        "already_orthogonal",
        "boundary_reembedding",
    }
    if vacuum == 0.0:
        # Compare each atom to the original stacking repeat, allowing only
        # integer translations in the surface plane.
        assert slab_cell[2, 2] == pytest.approx(block_cell[2, 2], abs=1e-11)
        delta = result.slab.positions - result.block.positions
        images = np.linalg.solve(slab_cell.T, delta.T).T
        images[:, 2] = 0.0
        np.testing.assert_allclose(delta, np.rint(images) @ slab_cell, atol=2e-11, rtol=0)
        assert vacuum_info["translation_applied_z"] == 0.0
        assert vacuum_info["unwrap_first"] is False

    inplane_supercell = np.array(
        [[2, 0, 0], [1, 1, 0], [0, 0, 1]],
        dtype=int,
    )
    built = build_interface_atoms(
        result.slab,
        result.slab,
        N_A3=inplane_supercell,
        N_B3=inplane_supercell,
        R_A3=np.eye(3),
        R_B3=np.eye(3),
        F_A=np.eye(3),
        F_B=np.eye(3),
        translation_frac=(0.25, 0.75),
        z_padding=2.0,
        vacuum_padding=4.0,
    )

    interface_assessment = require_interface_ready_slab_cell(
        np.asarray(built.atoms.cell.array, dtype=float)
    )
    assert interface_assessment.signed_volume > 0.0
    assert len(built.lower_indices) == 2 * len(result.slab)
    assert len(built.upper_indices) == 2 * len(result.slab)
