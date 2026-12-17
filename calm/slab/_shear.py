"""Private, explicitly requested construction of one sheared bulk derivative.

The parent cut is classified before deformation. Build thicker slabs from
whole copies of that same derivative, never by fitting a new shear to each
requested thickness. Ordinary surface generation does not import this module.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import asinh, hypot
from typing import Any

import numpy as np
from ase import Atoms

from calm.bulk.material import Material
from calm.slab.oriented._lattice import (
    _check_signed_range,
    _integer_rows,
    _integer_triplet,
    _nonnegative_finite_float,
    _nonnegative_integer,
    _positive_integer,
)
from calm.slab.oriented._thickness import SlabThicknessLimitError, _CutSize
from calm.slab.oriented.builder import (
    OrientedSlabTransforms,
    _orthogonalize_c_by_shear,
)
from calm.slab.oriented.cell_contract import require_interface_ready_slab_cell
from calm.slab.oriented.model import _kernel_transforms_to_payload, build_oriented_slab
from calm.slab.oriented.terminations import (
    _add_boundary_vacuum,
    _analyze_terminations,
    _candidate_for_shift,
    _shift_periodic_cut,
    _verify_cut_images,
)
from calm.slab.oriented.transforms import put_transforms_payload_in_atoms_info
from calm.slab.surface import (
    Surface,
    _generation_settings,
    _surface_bulk,
    _surface_material,
    _termination_record,
)


def _certify_residual(
    primitive: np.ndarray, transforms: OrientedSlabTransforms, cell: np.ndarray
) -> None:
    """Certify the builder's bounded integer choice in the source metric.

    Choose the sign of b so a,b,-a-b form an obtuse superbase. Each lattice
    translation is a sum of vectors from ±{a,b,a+b} with pairwise nonnegative
    dot products. The three bisector tests therefore imply 2|c·v| <= v·v
    for every in-plane v. The normal part of c cancels in these tests.
    """
    rows = transforms.U_inplane_col.T @ transforms.P_supercell_row.astype(object)
    rows = transforms.L_c_tilt_row @ rows
    if transforms.canonical_sign_fix:
        rows = transforms.canonical_sign_fix["L_diag"] @ rows
    a, b, c = rows @ _integer_rows(primitive)
    if a @ b > 0:
        b = -b
    if -(a @ b) > min(a @ a, b @ b) or any(
        2 * abs(c @ v) > v @ v for v in (a, b, a + b)
    ):
        raise ValueError("Cannot certify the shortest lateral residual.")
    # Bind the integer proof to the actual unpadded cell in its slab frame.
    expected = np.asarray(rows, dtype=float) @ primitive @ transforms.R_conv_to_slab.T
    if not np.allclose(expected, cell, atol=2e-8, rtol=0):
        raise ValueError("The oriented cell disagrees with its primitive translations.")


def _deform_cut(
    selected: Atoms, transforms: OrientedSlabTransforms, max_shear: float
) -> tuple[Atoms, OrientedSlabTransforms]:
    """Apply and verify F = I - r ⊗ n / H on the selected Cartesian images."""
    cell = selected.cell.array
    x, y, height = cell[2]
    gamma = hypot(x, y) / height
    if not 0 < gamma <= max_shear:
        raise ValueError(
            f"Construction shear {gamma:.12g} must be positive and at most "
            f"max_shear={max_shear:.12g}."
        )
    block, info = _orthogonalize_c_by_shear(selected, wrap=False)
    expected = np.eye(3)
    expected[:2, 2] = -cell[2, :2] / height
    deformation = info["F_shear_cart"]
    require_interface_ready_slab_cell(block.cell.array, name="Derivative repeat")
    if not (
        np.allclose(deformation, expected, atol=1e-12, rtol=0)
        and abs(np.linalg.det(deformation) - 1) <= 1e-12
        and np.allclose(block.cell.array, cell @ expected.T, atol=1e-10, rtol=0)
        and np.array_equal(block.numbers, selected.numbers)
        and np.allclose(block.positions, selected.positions @ expected.T, atol=2e-8, rtol=0)
    ):
        raise ValueError("The construction shear changed the lattice or selected site images.")
    # Singular values of simple shear are exp(±asinh(gamma/2)) and 1.
    strain = asinh(gamma / 2)
    info.update(
        repeat_layers=transforms.layers,
        repeat_height_A=float(height),
        repeat_residual_xy_A=[float(x), float(y)],
        shear_magnitude=gamma,
        principal_log_strains=[-strain, 0.0, strain],
        max_shear=max_shear,
    )
    return block, replace(transforms, shear_info=info)


def _repeat_transforms(
    base: OrientedSlabTransforms, repeats: int
) -> OrientedSlabTransforms:
    """Scale extensive lattice coefficients only. F and its strains stay fixed."""
    if repeats == 1:
        return base
    m, n = (repeats * int(k) for k in base.c_tilt_mn)
    _check_signed_range("Repeated tilt", (m, n))
    conventional = base.S_conv_to_surface_col.copy()
    primitive = base.P_supercell_row.copy()
    for vector in (conventional[:, 2], primitive[2]):
        scaled = [int(k) * repeats for k in vector]
        _check_signed_range("Repeated stacking vector", scaled)
        vector[:] = scaled
    shear = dict(base.shear_info)
    for field in ("alpha", "beta", "c_xy_norm_before", "c_xy_norm_after"):
        shear[field] *= repeats
    lattice = shear["U_shear_lattice"].copy()
    lattice[:2, 2] *= repeats
    shear["U_shear_lattice"] = lattice
    return replace(
        base,
        layers=base.layers * repeats,
        S_conv_to_surface_col=conventional,
        P_supercell_row=primitive,
        c_tilt_mn=(m, n),
        L_c_tilt_row=np.array([[1, 0, 0], [0, 1, 0], [m, n, 1]]),
        shear_info=shear,
    )


@dataclass(frozen=True, slots=True)
class ShearSeries:
    """One owned unpadded repeat. Each build returns a detached surface."""

    _material: Material
    _miller: tuple[int, int, int]
    _cut: dict[str, Any]
    _settings: dict[str, Any]
    _block: Atoms
    _transforms: OrientedSlabTransforms
    max_n_layers: int

    def build(self, *, repeats: int = 1, vacuum: float = 0.0) -> Surface:
        """Repeat the derivative along its normal, then pad each side in Å."""
        count = _positive_integer("repeats", repeats)
        padding = _nonnegative_finite_float("vacuum", vacuum)
        layers = self._transforms.layers * count
        if layers > self.max_n_layers:
            raise SlabThicknessLimitError(
                f"{layers} steps exceed max_n_layers={self.max_n_layers}."
            )
        transforms = _repeat_transforms(self._transforms, count)
        block = self._block.copy() if count == 1 else self._block.repeat((1, 1, count))
        put_transforms_payload_in_atoms_info(block, _kernel_transforms_to_payload(transforms))
        slab = _add_boundary_vacuum(block, vacuum=padding, center_slab=True)
        return Surface._from_generated(
            material=self._material,
            atoms=slab,
            miller=transforms.hkl_reduced,
            layers=layers,
            vacuum_per_side=padding,
            size_mode="layers",
            requested_layers=layers,
            target_thickness=None,
            requested_miller=self._miller,
            termination=_termination_record(slab, self._cut),
            generation_common={
                **self._settings,
                "enumerate_all_terminations": False,
                "termination_reference": "classified_parent",
                "sheared_repeat_layers": self._transforms.layers,
                "max_n_layers": self.max_n_layers,
                "parent_stacking_translation_order": self._cut["stacking_translation_order"],
                # The exact binary metric can give orders far beyond int64.
                "parent_normal_repeat_order": str(self._cut["normal_repeat_order"]),
            },
        )


def prepare_shear_series(
    material: Material | Atoms,
    *,
    miller: tuple[int, int, int],
    termination_shift: int,
    layers: int,
    max_n_layers: int,
    max_shear: float,
) -> ShearSeries:
    """Explicitly request a derivative for one registered cut and step count.

    The inclusive step cap applies to the whole series. Reject requests if
    the next exact parent repeat at or above the starting size would fit.
    The independent, dimensionless cap limits ‖r‖/H before padding.
    """
    count = _positive_integer("layers", layers)
    cap = _positive_integer("max_n_layers", max_n_layers)
    limit = _nonnegative_finite_float("max_shear", max_shear)
    shift = _nonnegative_integer("termination_shift", termination_shift)
    hkl = _integer_triplet("miller", miller)
    if count > cap:
        raise SlabThicknessLimitError(f"{count} steps exceed max_n_layers={cap}.")
    source, standardization = _surface_material(material)
    bulk = _surface_bulk(source, standardization)
    symmetry, settings = _generation_settings(bulk.symprec, None)
    one, candidates = _analyze_terminations(
        bulk, hkl,
        tolerance=settings["layer_tolerance_A"],
        position_tolerance_frac=settings["position_tolerance_frac"],
        stacking_tolerance_frac=settings["stacking_tolerance_frac"],
        max_stacking_order=settings["max_stacking_order"],
        **symmetry,
    )
    cut = _candidate_for_shift(candidates, shift)
    order = _positive_integer("normal_repeat_order", cut.get("normal_repeat_order"))
    _positive_integer("stacking_translation_order", cut.get("stacking_translation_order"))
    exact = ((count + order - 1) // order) * order
    if exact <= cap:
        raise ValueError(
            f"An exact parent repeat at {exact} steps fits max_n_layers={cap}."
        )
    result = one if count == 1 else build_oriented_slab(
        bulk, hkl=hkl, layers=count, vacuum=None, center_slab=False
    )
    _certify_residual(bulk.prim_cell, result.transforms, result.block.cell.array)
    phase = cut["cut_fractional"]
    selected = _shift_periodic_cut(result.block, phase, repeat_count=count)
    size = _CutSize(count, float(np.ptp(selected.positions[:, 2])), count * len(one.block), 0)
    _verify_cut_images(one, result, selected, phase, size)
    block, transforms = _deform_cut(selected, result.transforms, limit)
    return ShearSeries(source, hkl, cut, settings, block, transforms, cap)
