"""Atomistic matrix for interface-ready slab cells across crystal systems."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import gcd

import numpy as np
import pytest

pytest.importorskip("ase")
pytest.importorskip("spglib")

from ase import Atoms  # noqa: E402
from ase.geometry import cellpar_to_cell  # noqa: E402

import calm  # noqa: E402
from calm.bulk.bulk import Bulk  # noqa: E402
from calm.interface.building._kernel import build_interface_atoms  # noqa: E402
from calm.slab.oriented.builder import build_oriented_slab  # noqa: E402
from calm.slab.oriented.cell_contract import (  # noqa: E402
    assess_oriented_surface_cell,
    require_interface_ready_slab_cell,
)
from calm.slab.oriented.termination_identity import StackingOrderExhausted  # noqa: E402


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


ORIENTATIONS = [
    pytest.param(case, hkl, id=f"{case.name}-{hkl[0]}{hkl[1]}{hkl[2]}")
    for case in CASES
    for hkl in case.millers
]


def _source(case: CrystalSystemCase) -> Atoms:
    return Atoms(
        "Si",
        scaled_positions=[[0.0, 0.0, 0.0]],
        cell=cellpar_to_cell(case.cell_parameters),
        pbc=True,
    )


def _bulk(case: CrystalSystemCase) -> Bulk:
    return Bulk(
        _source(case),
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


def _check_exact_repeat(surface, primitive, indices):
    # An integer vector with coprime components is the shortest translation
    # along its line. Test normality in the stored metric without rounding
    # a nearly commensurate stacking translation to an exact one.
    record = surface.generation["construction"]
    translation = record["parent_translation_primitive"]
    assert gcd(*translation) == 1
    basis = np.vectorize(Fraction, otypes=[object])(primitive)
    dual = basis @ (basis.T @ translation)
    axis = np.argmax(abs(indices))
    for h, component in zip(indices, dual, strict=True):
        assert component * int(indices[axis]) == int(h) * dual[axis]
    order = sum(int(h) * n for h, n in zip(indices, translation, strict=True))
    assert order > 0
    assert record["parent_normal_repeat_order"] == order
    assert record["parent_phase_steps"] == 3 % order
    assert record["parent_bulk_closes"] == (3 % order == 0)


def _check_gaps(atoms, lower_indices, upper_indices, expected):
    lower = atoms.positions[lower_indices, 2]
    upper = atoms.positions[upper_indices, 2]
    gaps = [upper.min() - lower.max(), lower.min() + atoms.cell[2, 2] - upper.max()]
    np.testing.assert_allclose(gaps, expected, rtol=0, atol=1e-10)


@pytest.mark.parametrize(("case", "hkl"), ORIENTATIONS)
def test_public_three_step_cut_against_normal_translations(case, hkl):
    material = calm.Material.from_ase(_source(case))
    conventional = material.conventional_atoms()
    primitive = material.primitive_atoms().cell.array
    # One site per primitive cell. Clear any centering denominator before
    # reducing the conventional plane normal to a primitive covector.
    normal = np.linalg.solve(conventional.cell.array, hkl)
    scaled = len(conventional) * (primitive @ normal)
    indices = np.rint(scaled).astype(int)
    np.testing.assert_allclose(scaled, indices, atol=1e-10, rtol=0)
    indices //= np.gcd.reduce(indices)
    reciprocal = np.linalg.solve(primitive, indices)
    step = reciprocal / (reciprocal @ reciprocal)
    # A normal advance returns to a lattice site iff all three primitive
    # coordinates are integers. These fixtures are far from the tolerance.
    advances = np.arange(1, 97)[:, None] * np.linalg.solve(primitive.T, step)
    distance = np.max(abs(advances - np.rint(advances)), axis=1).min()
    if distance > 1e-8:
        assert distance > 1e-3
        with pytest.raises(StackingOrderExhausted, match="max_order=96"):
            calm.generate_surfaces(material, miller=hkl, layers=3)
        return

    assert distance < 1e-10
    surface = calm.generate_surfaces(material, miller=hkl, layers=3).one()
    _check_exact_repeat(surface, primitive, indices)
    spacing = np.linalg.norm(step)
    assert surface.area == pytest.approx(abs(np.linalg.det(primitive)) / spacing, abs=1e-10)
    _check_three_step_build(surface, spacing)


def test_public_triclinic_cut_with_a_short_stacking_period():
    # The other three triclinic cuts exhaust classification. Here c has
    # lateral offset (a+b)/4, so stacking returns within four steps even
    # if standardization slightly perturbs the exact stored metric.
    source = Atoms("Si", cell=[[3, 0, 0], [0.5, 4, 0], [0.875, 1, 5]], pbc=True)
    surface = calm.generate_surfaces(source, miller=(0, 0, 1), layers=3).one()
    assert surface.area == pytest.approx(12.0, abs=1e-10)
    assert not surface.generation["construction"]["parent_bulk_closes"]
    _check_three_step_build(surface, spacing=5.0)


def _check_three_step_build(surface, spacing):
    assert surface.n_atoms == 3
    assert surface.thickness == pytest.approx(2 * spacing, abs=1e-10)
    match = calm.search_interfaces(surface, surface, max_supercell_index=1).best
    interface = match.build(alpha=0.5, gap=2.4)
    atoms = interface.to_ase()
    assert len(atoms) == 6
    assert atoms.pbc.all()
    np.testing.assert_allclose(atoms.cell[2], [0, 0, 4 * spacing + 4.8], atol=1e-10, rtol=0)
    _check_gaps(atoms, interface.side_a_indices, interface.side_b_indices, (2.4, 2.4))


@pytest.mark.parametrize("vacuum", [0.0, 6.0])
@pytest.mark.parametrize(("case", "hkl"), ORIENTATIONS)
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
    for gap, external in ((2.0, 4.0), (2.4, None)):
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
            z_padding=gap,
            vacuum_padding=external,
        )
        cell = built.atoms.cell.array
        assert require_interface_ready_slab_cell(cell).signed_volume > 0.0
        assert len(built.lower_indices) == 2 * len(result.slab)
        assert len(built.upper_indices) == 2 * len(result.slab)
        expected = [gap, gap if external is None else external]
        _check_gaps(built.atoms, built.lower_indices, built.upper_indices, expected)
