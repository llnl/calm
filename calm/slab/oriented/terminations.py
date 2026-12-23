"""Decorated ideal-bulk surface termination enumeration.

The automatic path classifies ideal truncations of the periodic bulk motif. A
termination identity includes the complete species-labelled layer sequence,
relative layer heights, in-plane fractional coordinates, and admitted surface
point-group operations. Stoichiometry alone is not a scientific identity.

This is not a reconstruction, stability, surface-energy, dipole, or polarity
calculation. CALM does not infer polarity without an explicit electrostatic
model.
"""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from math import ulp
from typing import TYPE_CHECKING, Any, Iterable, NamedTuple

import numpy as np

from calm.slab.oriented._finite_cut import (
    _add_boundary_vacuum,
    _cut_depth,
    _measure_cut,
    _repeated_block,
)
from calm.slab.oriented._layer_partition import (
    LayerPartitionError,
    certify_equivalent_partitions,
    layer_roundoff_A,
    periodic_layer_partitions,
)
from calm.slab.oriented._primitive import PrimitiveNormalRepeat, primitive_normal_repeat
from calm.slab.oriented._thickness import (
    _CutSize, _SlabSizing, _minimum_steps, _span_roundoff, interplanar_spacing_A,
)
from calm.slab.oriented.termination_identity import (
    DecoratedLayerAtom,
    DecoratedPeriodicLayer,
    DecoratedTerminationClass,
    StackingOrderExhausted,
    enumerate_decorated_termination_classes,
    stacking_translation_order,
)

if TYPE_CHECKING:
    from ase import Atoms
    from calm.bulk.bulk import Bulk
    from calm.slab.oriented.model import OrientedSlabResult


class LayerInfo(NamedTuple):
    """One finite-slab atomic layer, ordered from bottom to top."""

    z_position: float
    atom_indices: list[int]
    composition: str
    stoichiometry: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class EnumeratedTermination:
    """One built slab plus versioned termination metadata."""

    slab: Any
    label: str
    shift: int
    metadata: dict[str, Any]

    def __iter__(self):
        yield self.slab
        yield self.label
        yield self.shift

    def __len__(self) -> int:
        return 3

    def __getitem__(self, index: int):
        return (self.slab, self.label, self.shift)[index]


def _to_subscript(formula: str) -> str:
    subscript_map = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
    return formula.translate(subscript_map)


def _format_layer_composition(composition_counter: Counter) -> str:
    """Format a layer composition deterministically for display."""

    symbols: list[str] = []
    for element, count in sorted(composition_counter.items()):
        symbols.extend([element] * int(count))
    if not symbols:
        return ""
    try:
        from ase import Atoms
    except ImportError:
        formula = "".join(
            f"{element}{count if count > 1 else ''}"
            for element, count in sorted(composition_counter.items())
        )
    else:
        formula = Atoms(symbols=symbols).get_chemical_formula(
            mode="metal",
            empirical=False,
        )
    return _to_subscript(formula)


def _layer_info(
    *,
    z_position: float,
    atom_indices: Iterable[int],
    symbols: list[str],
) -> LayerInfo:
    indices = [int(index) for index in atom_indices]
    counts = Counter(symbols[index] for index in indices)
    return LayerInfo(
        z_position=float(z_position),
        atom_indices=indices,
        composition=_format_layer_composition(counts),
        stoichiometry=tuple(sorted(counts.items())),
    )


def _cluster_atoms_by_z(
    atoms: Atoms,
    tolerance: float = 0.3,
) -> list[LayerInfo]:
    """Cluster a finite slab into Cartesian-z layers, bottom to top."""

    tol = float(tolerance)
    if not np.isfinite(tol) or tol <= 0.0:
        raise ValueError("tolerance must be a positive finite length")
    positions = np.asarray(atoms.get_positions(), dtype=float)
    if positions.ndim != 2 or positions.shape[1] != 3:
        raise ValueError("atoms positions must have shape (N, 3)")
    if positions.shape[0] == 0:
        return []
    symbols = list(atoms.get_chemical_symbols())
    z_coords = positions[:, 2]
    order = np.argsort(z_coords, kind="mergesort")
    groups: list[list[int]] = []
    current = [int(order[0])]
    start = float(z_coords[order[0]])
    for index in order[1:]:
        idx = int(index)
        if float(z_coords[idx]) - start < tol:
            current.append(idx)
        else:
            groups.append(current)
            current = [idx]
            start = float(z_coords[idx])
    groups.append(current)
    return [
        _layer_info(
            z_position=float(np.mean(z_coords[group])),
            atom_indices=group,
            symbols=symbols,
        )
        for group in groups
    ]


def _surface_frame(cell: np.ndarray) -> tuple[np.ndarray, float, np.ndarray]:
    cell_array = np.asarray(cell, dtype=float)
    if cell_array.shape != (3, 3) or not np.all(np.isfinite(cell_array)):
        raise ValueError("periodic block cell must be a finite 3x3 matrix")
    a, b, c = cell_array
    normal = np.cross(a, b)
    norm = float(np.linalg.norm(normal))
    if norm <= np.finfo(float).tiny:
        raise ValueError("surface cell vectors must be linearly independent")
    normal /= norm
    normal_period = float(np.dot(c, normal))
    if abs(normal_period) <= np.finfo(float).tiny:
        raise ValueError("stacking vector must advance along the surface normal")
    if normal_period < 0.0:
        normal = -normal
        normal_period = -normal_period
    surface_columns = np.column_stack([a, b])
    c_parallel = c - normal_period * normal
    translation, _residuals, rank, _singular = np.linalg.lstsq(
        surface_columns,
        c_parallel,
        rcond=None,
    )
    if rank != 2:
        raise ValueError("surface basis is rank deficient")
    reconstruction = surface_columns @ translation
    scale = max(1.0, float(np.linalg.norm(c_parallel)))
    if float(np.linalg.norm(reconstruction - c_parallel)) > 1e-10 * scale:
        raise ValueError("unable to resolve stacking translation in surface basis")
    return normal, normal_period, np.asarray(translation, dtype=float)


def _periodic_layer_images(
    normal_coordinates: np.ndarray,
) -> tuple[float, np.ndarray, tuple[float, float]]:
    """Choose site images in the layer whose mean phase is in [0, 1)."""
    periods = np.floor(normal_coordinates)
    values = normal_coordinates % 1.0
    # Group sites arrive in cyclic order along their selected arc. Follow
    # that arc even when it spans more than half a short stacking period.
    offsets = (values < values[0]).astype(int)
    unwrapped = values + offsets
    mean = float(np.mean(unwrapped))
    phase = mean % 1.0
    layer_period = np.floor(mean)
    if phase == 1.0:
        phase = 0.0
        layer_period += 1
    bounds = (float(unwrapped[0] - mean), float(unwrapped[-1] - mean))
    return phase, offsets - layer_period - periods, bounds


def _extract_decorated_periodic_layers(
    block: Atoms,
    *,
    layer_tolerance_A: float,
    stacking_tolerance_frac: float = 1e-8,
    symmetry_operations: Iterable[np.ndarray] | None = None,
) -> tuple[tuple[DecoratedPeriodicLayer, ...], float, np.ndarray]:
    """Extract decorated layers from one exact periodic stacking repeat."""

    tolerance = float(layer_tolerance_A)
    if not np.isfinite(tolerance) or tolerance <= 0.0:
        raise ValueError("layer_tolerance_A must be a positive finite length")
    cell = np.asarray(block.get_cell(), dtype=float)
    positions = np.asarray(block.get_positions(), dtype=float)
    symbols = list(block.get_chemical_symbols())
    if positions.ndim != 2 or positions.shape[1] != 3:
        raise ValueError("periodic block positions must have shape (N, 3)")
    if len(symbols) != positions.shape[0] or not symbols:
        raise ValueError("periodic block must contain labelled atoms")
    normal, normal_period, stacking_translation = _surface_frame(cell)
    normal_coordinates = (positions @ normal) / normal_period
    phases = np.mod(normal_coordinates, 1.0)
    partitions = periodic_layer_partitions(
        phases,
        period_A=normal_period,
        tolerance_A=tolerance,
    )
    if len(partitions) > 1 and not certify_equivalent_partitions(
        partitions, cell=cell, positions=positions, symbols=symbols,
        normal=normal,
        operations=(np.eye(2, dtype=int),) if symmetry_operations is None else symmetry_operations,
    ):
        raise LayerPartitionError(
            f"Ambiguous termination layers at Cartesian tolerance {tolerance:g} Å. "
            f"{len(partitions)} optimal cyclic partitions have no certified equivalence "
            "of the ordered decorated faces."
        )
    groups = partitions[0]
    surface_columns = np.column_stack([cell[0], cell[1]])
    lateral_image_step = stacking_translation - np.rint(stacking_translation)
    # The declared stacking tolerance treats an order-one step as a surface
    # lattice translation. Its lateral contribution is zero modulo that lattice.
    if np.max(np.abs(lateral_image_step)) <= stacking_tolerance_frac:
        lateral_image_step = np.zeros(2)
    decorated: list[DecoratedPeriodicLayer] = []
    for group in groups:
        phase, image_offsets, bounds = _periodic_layer_images(normal_coordinates[list(group)])
        counts = Counter(symbols[index] for index in group)
        atoms: list[DecoratedLayerAtom] = []
        for index, image_offset in zip(group, image_offsets, strict=True):
            position = positions[index]
            parallel = position - float(np.dot(position, normal)) * normal
            uv, _residuals, rank, _singular = np.linalg.lstsq(
                surface_columns,
                parallel,
                rcond=None,
            )
            if rank != 2:
                raise ValueError("surface basis is rank deficient")
            # Apply the projection of the same full stacking vector used to
            # unwrap the height. Its integer in-plane part vanishes modulo one.
            uv += image_offset * lateral_image_step
            atoms.append(
                DecoratedLayerAtom(
                    symbol=str(symbols[index]),
                    uv=(float(uv[0] % 1.0), float(uv[1] % 1.0)),
                )
            )
        decorated.append(
            DecoratedPeriodicLayer(
                phase=phase,
                height_A=phase * normal_period,
                atom_indices=tuple(sorted(int(index) for index in group)),
                composition=_format_layer_composition(counts),
                stoichiometry=tuple(sorted(counts.items())),
                normal_bounds_frac=bounds,
                atoms=tuple(
                    sorted(
                        atoms,
                        key=lambda atom: (atom.symbol, atom.uv[0], atom.uv[1]),
                    )
                ),
            )
        )
    decorated.sort(
        key=lambda layer: (
            layer.phase,
            layer.stoichiometry,
            tuple((atom.symbol, atom.uv) for atom in layer.atoms),
        )
    )
    return tuple(decorated), normal_period, stacking_translation


def _surface_symmetry_operations(
    block: Atoms,
    *,
    symprec: float,
    mode: str,
    angle_tolerance: float,
    metric_tolerance: float,
):
    from calm.symmetry.surface_resolver import resolve_surface_pointgroup_2d

    return resolve_surface_pointgroup_2d(
        block,
        mode=mode,
        symprec=symprec,
        angle_tolerance=angle_tolerance,
        metric_tolerance=metric_tolerance,
    )


def _identity_metadata(
    termination_class: DecoratedTerminationClass,
    *,
    layers: tuple[DecoratedPeriodicLayer, ...],
    normal_period_A: float,
    stacking_translation: np.ndarray,
    stacking_order: int,
    normal_repeat: PrimitiveNormalRepeat,
    layer_tolerance_A: float,
    position_tolerance_frac: float,
    stacking_tolerance_frac: float,
    surface_symmetry_provenance: dict[str, Any],
) -> dict[str, Any]:
    top_index = termination_class.representative_layer_index
    bottom_index = (top_index - (len(layers) - 1)) % len(layers)
    top_layer = layers[top_index]
    bottom_layer = layers[bottom_index]
    return {
        "shift": int(top_index),
        "label": top_layer.composition,
        "top_composition": top_layer.composition,
        "bottom_composition": bottom_layer.composition,
        "top_stoichiometry": top_layer.stoichiometry,
        "bottom_stoichiometry": bottom_layer.stoichiometry,
        "termination_identity_version": termination_class.top_identity["version"],
        "termination_identity_scheme": termination_class.top_identity["scheme"],
        "termination_identity": termination_class.top_identity,
        "termination_top_identity": termination_class.top_identity,
        "termination_bottom_identity": termination_class.bottom_identity,
        "termination_pair_identity": termination_class.pair_identity,
        "equivalent_layer_indices": list(termination_class.equivalent_layer_indices),
        "cut_fractional": float(termination_class.cut_fractional),
        "layers_per_stacking_translation": len(layers),
        "decorated_stacking_period_layers": len(layers) * stacking_order,
        "stacking_translation_order": int(stacking_order),
        "stacking_translation_status": (
            "exact" if stacking_order == normal_repeat.order else "near"
        ),
        "normal_repeat_order": normal_repeat.order,
        "normal_repeat_translation_primitive": normal_repeat.translation_primitive,
        "stacking_translation_frac": [float(value) for value in stacking_translation],
        "normal_period_A": float(normal_period_A),
        "layer_tolerance_A": float(layer_tolerance_A),
        "position_tolerance_frac": float(position_tolerance_frac),
        "stacking_tolerance_frac": float(stacking_tolerance_frac),
        "surface_symmetry": dict(surface_symmetry_provenance),
        "top_signature": termination_class.top_signature,
        "bottom_signature": termination_class.bottom_signature,
    }


def identify_unique_terminations(
    bulk: Bulk,
    hkl: tuple[int, int, int],
    layers: int = 10,
    tolerance: float = 0.3,
    *,
    position_tolerance_frac: float = 1e-6,
    stacking_tolerance_frac: float = 1e-8,
    max_stacking_order: int = 96,
    surface_symmetry_mode: str = "discover",
    surface_symprec: float | None = None,
    surface_angle_tolerance: float = 1e-8,
    surface_metric_tolerance: float = 1e-5,
) -> list[dict[str, Any]]:
    """Identify version-2 decorated termination classes.

    The bounded stacking order controls enumeration and identity. The
    separate normal repeat certifies the standardized primitive lattice,
    independently of the slab frame, cut, number of steps and vacuum.
    """

    if int(layers) <= 0:
        raise ValueError("layers must be a positive integer")
    _, candidates = _analyze_terminations(
        bulk,
        hkl,
        tolerance=tolerance,
        position_tolerance_frac=position_tolerance_frac,
        stacking_tolerance_frac=stacking_tolerance_frac,
        max_stacking_order=max_stacking_order,
        surface_symmetry_mode=surface_symmetry_mode,
        surface_symprec=surface_symprec,
        surface_angle_tolerance=surface_angle_tolerance,
        surface_metric_tolerance=surface_metric_tolerance,
    )
    return candidates


def _explicit_gap(
    bulk: Bulk,
    result: OrientedSlabResult,
    hkl: tuple[int, int, int],
    cut_phase: float,
) -> tuple[float, float, float]:
    """Resolve a conventional phase to the representative of one empty gap."""
    cell = result.block.get_cell().array
    normal, period, _ = _surface_frame(cell)
    spacing = interplanar_spacing_A(bulk.conv_cell, hkl)
    offset = result.normal_origin_A
    requested = ((cut_phase * spacing - offset) / period) % 1.0
    occupied = ((result.block.positions @ normal) / period) % 1.0
    distance = (occupied - requested) % 1.0
    after = int(np.argmin(distance))
    before = int(np.argmax(distance))
    tolerance = max(1e-8, layer_roundoff_A(period))
    if min(distance[after], 1.0 - distance[before]) * period <= tolerance:
        raise ValueError(
            f"cut_phase is within {tolerance:g} Å of an occupied plane. "
            "Choose a phase inside an empty gap."
        )
    start = float(occupied[before])
    width = (float(occupied[after]) - start) % 1.0 or 1.0
    mid = (start + 0.5 * width) % 1.0
    conventional_mid = (((offset + mid * period) % period) / spacing) % 1.0
    return mid, conventional_mid, tolerance


def _analyze_terminations(
    bulk: Bulk,
    hkl: tuple[int, int, int],
    tolerance: float = 0.3,
    *,
    position_tolerance_frac: float = 1e-6,
    stacking_tolerance_frac: float = 1e-8,
    max_stacking_order: int = 96,
    surface_symmetry_mode: str = "discover",
    surface_symprec: float | None = None,
    surface_angle_tolerance: float = 1e-8,
    surface_metric_tolerance: float = 1e-5,
    cut_phase: float | None = None,
) -> tuple[OrientedSlabResult, list[dict[str, Any]]]:
    """One periodic step and all registered cuts, independent of size."""
    result = _repeated_block(bulk, hkl, None, 1, reduce_inplane=True)
    resolved_symprec = (
        getattr(bulk, "symprec", 1e-5) if surface_symprec is None else surface_symprec
    )
    symmetry_resolution = _surface_symmetry_operations(
        result.block,
        symprec=resolved_symprec,
        mode=surface_symmetry_mode,
        angle_tolerance=surface_angle_tolerance,
        metric_tolerance=surface_metric_tolerance,
    )
    symmetry_operations = symmetry_resolution.operations
    explicit = None if cut_phase is None else _explicit_gap(bulk, result, hkl, cut_phase)
    if explicit is not None:
        # An explicit gap needs only to distinguish occupied planes at
        # numerical precision. It does not depend on a thicker layer grouping.
        tolerance = explicit[2]
    try:
        periodic_layers, normal_period, stacking_translation = _extract_decorated_periodic_layers(
            result.block,
            layer_tolerance_A=tolerance,
            stacking_tolerance_frac=stacking_tolerance_frac,
            symmetry_operations=symmetry_operations,
        )
    except LayerPartitionError as exc:
        raise LayerPartitionError(f"Miller indices {tuple(hkl)}. {exc}") from exc
    try:
        stacking_order = stacking_translation_order(
            stacking_translation,
            tolerance=stacking_tolerance_frac,
            max_order=max_stacking_order,
        )
    except StackingOrderExhausted as exc:
        raise StackingOrderExhausted(
            f"Termination classification exhausted the stacking search for Miller indices {tuple(hkl)}. "
            f"{exc} This limit concerns repeat classification. It does not rule out finite slab geometry."
        ) from exc
    normal_repeat = primitive_normal_repeat(
        bulk.prim_cell.T, result.transforms.miller_primitive,
    )
    root_layer_index = None
    if explicit is not None:
        root_layer_index = max(
            range(len(periodic_layers)),
            key=lambda i: (periodic_layers[i].phase - explicit[0]) % 1.0,
        )
    classes = enumerate_decorated_termination_classes(
        periodic_layers,
        stacking_translation_frac=stacking_translation,
        normal_period_A=normal_period,
        # A whole number of steps always puts the next layer after
        # the top layer on the bottom, modulo the one-step motif.
        slab_repeat_count=1,
        symmetry_operations=symmetry_operations,
        layer_tolerance_A=tolerance,
        position_tolerance_frac=position_tolerance_frac,
        stacking_tolerance_frac=stacking_tolerance_frac,
        max_stacking_order=max_stacking_order,
        root_layer_index=root_layer_index,
    )
    candidates = [
        _identity_metadata(
            item,
            layers=periodic_layers,
            normal_period_A=normal_period,
            stacking_translation=stacking_translation,
            stacking_order=stacking_order,
            normal_repeat=normal_repeat,
            layer_tolerance_A=tolerance,
            position_tolerance_frac=position_tolerance_frac,
            stacking_tolerance_frac=stacking_tolerance_frac,
            surface_symmetry_provenance=(symmetry_resolution.provenance.to_dict()),
        )
        for item in classes
    ]
    if explicit is not None:
        (candidate,) = candidates
        candidate.update(shift=0, cut_fractional=explicit[0], cut_phase=explicit[1])
    return result, candidates


def _candidate_for_shift(
    candidates: Iterable[dict[str, Any]],
    shift: int,
) -> dict[str, Any]:
    for candidate in candidates:
        if int(candidate.get("shift", -1)) == int(shift):
            return candidate
    available = sorted(int(item.get("shift", -1)) for item in candidates)
    raise ValueError(
        f"termination_shift={shift} is not a canonical termination "
        f"representative; available shifts are {available}."
    )


def build_slab_with_termination(
    bulk: Bulk,
    hkl: tuple[int, int, int],
    layers: int,
    termination_shift: int = 0,
    *,
    termination_label: str | None = None,
    vacuum: float = 10.0,
    reduce_inplane: bool = True,
    center_slab: bool = True,
    tolerance: float = 0.3,
    position_tolerance_frac: float = 1e-6,
    stacking_tolerance_frac: float = 1e-8,
    max_stacking_order: int = 96,
    surface_symmetry_mode: str = "discover",
    surface_symprec: float | None = None,
    surface_angle_tolerance: float = 1e-8,
    surface_metric_tolerance: float = 1e-5,
) -> tuple[Atoms, str]:
    """Build a finite slab by selecting a canonical cleavage phase."""

    (item,) = _build_terminations(
        bulk,
        hkl,
        _SlabSizing(layers=layers),
        termination_shift=termination_shift,
        vacuum=vacuum,
        reduce_inplane=reduce_inplane,
        center_slab=center_slab,
        tolerance=tolerance,
        position_tolerance_frac=position_tolerance_frac,
        stacking_tolerance_frac=stacking_tolerance_frac,
        max_stacking_order=max_stacking_order,
        surface_symmetry_mode=surface_symmetry_mode,
        surface_symprec=surface_symprec,
        surface_angle_tolerance=surface_angle_tolerance,
        surface_metric_tolerance=surface_metric_tolerance,
    )
    return item.slab, str(termination_label or item.label)


def enumerate_all_terminations(
    bulk: Bulk,
    hkl: tuple[int, int, int],
    layers: int,
    *,
    vacuum: float = 10.0,
    reduce_inplane: bool = True,
    center_slab: bool = True,
    tolerance: float = 0.3,
    position_tolerance_frac: float = 1e-6,
    stacking_tolerance_frac: float = 1e-8,
    max_stacking_order: int = 96,
    surface_symmetry_mode: str = "discover",
    surface_symprec: float | None = None,
    surface_angle_tolerance: float = 1e-8,
    surface_metric_tolerance: float = 1e-5,
) -> list[EnumeratedTermination]:
    """Build every canonical decorated termination class."""

    return _build_terminations(
        bulk,
        hkl,
        _SlabSizing(layers=layers),
        vacuum=vacuum,
        reduce_inplane=reduce_inplane,
        center_slab=center_slab,
        tolerance=tolerance,
        position_tolerance_frac=position_tolerance_frac,
        stacking_tolerance_frac=stacking_tolerance_frac,
        max_stacking_order=max_stacking_order,
        surface_symmetry_mode=surface_symmetry_mode,
        surface_symprec=surface_symprec,
        surface_angle_tolerance=surface_angle_tolerance,
        surface_metric_tolerance=surface_metric_tolerance,
    )


def _cut_spans(
    one: OrientedSlabResult, candidates: list[dict[str, Any]]
) -> dict[int, float]:
    """Measure the single-step site extrema, including corrugated faces."""
    step = candidates[0]["normal_period_A"]
    z = one.block.positions[:, 2]
    return {
        item["shift"]: float(np.ptp(_cut_depth(z - item["cut_fractional"] * step, step)))
        for item in candidates
    }


def _minimum_cut_sizes(
    bulk: Bulk,
    hkl: tuple[int, int, int],
    one: OrientedSlabResult,
    candidates: list[dict[str, Any]],
    sizing: _SlabSizing,
) -> dict[int, _CutSize]:
    """Preview independent finite cuts, measuring only in-budget rounding ties."""
    step = candidates[0]["normal_period_A"]
    spans = _cut_spans(one, candidates)
    atoms = len(one.block)
    target = sizing.target_width_A
    assert target is not None
    if ulp(target) >= step:
        raise ValueError("Requested thickness is too large to distinguish adjacent stacking steps.")
    tol = sizing.width_tolerance_A
    uncertainty = _span_roundoff(sizing.max_n_layers, step)
    sizes = {}
    ties: dict[int, list[dict[str, Any]]] = {}
    for item in candidates:
        shift = item["shift"]
        count = _minimum_steps(spans[shift], step, target, tol + uncertainty)
        span = spans[shift] + (count - 1) * step
        if count <= sizing.max_n_layers and span + tol <= target + uncertainty:
            ties.setdefault(count, []).append(item)
        elif span + tol < target:
            # Never allocate an over-budget slab to resolve a numerical tie.
            count += 1
            span = spans[shift] + (count - 1) * step
        sizes[shift] = _CutSize(count, span, count * atoms, max(0.0, span - target))

    # At a tolerance boundary use the same rounded ASE images and final
    # acceptance test as generation. Share one block for all tied cuts.
    for count, group in ties.items():
        repeated = _repeated_block(bulk, hkl, one, count, reduce_inplane=True)
        for item in group:
            shift, cut = item["shift"], item["cut_fractional"]
            _, span = _measure_cut(one, repeated, cut, repeat_count=count)
            n = count
            if not sizing.accepts(sizes[shift], span, shift=shift):
                n += 1
                span = spans[shift] + count * step
            sizes[shift] = _CutSize(n, span, n * atoms, max(0.0, span - target))
    return sizes


def _build_terminations(
    bulk: Bulk,
    hkl: tuple[int, int, int],
    sizing: _SlabSizing,
    *,
    termination_shift: int | None = None,
    cut_phase: float | None = None,
    vacuum: float = 10.0,
    reduce_inplane: bool = True,
    center_slab: bool = True,
    **classification: Any,
) -> list[EnumeratedTermination]:
    """Build one periodic block per distinct count and retain canonical order."""
    if cut_phase is not None and termination_shift is not None:
        raise ValueError("Choose an explicit cut_phase or an automatic termination_shift.")
    one, candidates = _analyze_terminations(bulk, hkl, cut_phase=cut_phase, **classification)
    if termination_shift is not None:
        candidates = [_candidate_for_shift(candidates, termination_shift)]
    step = candidates[0]["normal_period_A"]
    spans = _cut_spans(one, candidates)
    order = candidates[0]["normal_repeat_order"]
    sizes = sizing.plan(
        spans,
        step_A=step,
        atoms_per_step=len(one.block),
        normal_order=order,
    )
    groups: dict[int, list[dict[str, Any]]] = {}
    for item in candidates:
        groups.setdefault(sizes[item["shift"]].layers, []).append(item)
    built = {}
    while groups:
        # Ascending counts let a borderline cut join a later group without
        # rebuilding its block or retaining earlier blocks in memory.
        count = min(groups)
        group = groups.pop(count)
        result = _repeated_block(bulk, hkl, one, count, reduce_inplane=reduce_inplane)
        missed = []
        if not sizing.exact_closure:
            group.sort(key=lambda item: sizes[item["shift"]].span_A)
        for item in group:
            shift = item["shift"]
            cut = item["cut_fractional"]
            size = sizes[shift]
            shifted, measured = _measure_cut(
                one, result, cut, repeat_count=count, require_empty_gap=cut_phase is not None,
            )
            if not sizing.accepts(size, measured, shift=shift):
                if not sizing.exact_closure:
                    missed = group
                    built.clear()
                    break
                missed.append(item)
                continue
            slab = _add_boundary_vacuum(shifted, vacuum=vacuum, center_slab=center_slab)
            # ASE copies the info mapping shallowly. Sibling cuts must not
            # share mutable transform payloads when they use the same block.
            slab.info = deepcopy(slab.info)
            excess = (
                max(0.0, measured - sizing.target_width_A)
                if sizing.target_width_A
                else 0.0
            )
            built[shift] = EnumeratedTermination(
                slab=slab,
                label=item["label"],
                shift=shift,
                metadata={**item, "layers": count, "overshoot_A": excess},
            )
        if missed:
            remaining = {item["shift"]: spans[item["shift"]] for item in missed}
            sizes.update(
                sizing.after_undershoot(count).plan(
                    remaining,
                    step_A=step,
                    atoms_per_step=len(one.block),
                    normal_order=order,
                )
            )
            for item in missed:
                groups.setdefault(sizes[item["shift"]].layers, []).append(item)
    return [built[item["shift"]] for item in candidates]


def has_multiple_enumerated_terminations(
    bulk: Bulk,
    hkl: tuple[int, int, int],
    tolerance: float = 0.3,
    *,
    surface_symmetry_mode: str = "discover",
    surface_symprec: float | None = None,
    surface_angle_tolerance: float = 1e-8,
    surface_metric_tolerance: float = 1e-5,
) -> bool:
    """Return whether decorated ideal-truncation enumeration finds many classes."""

    return (
        len(
            identify_unique_terminations(
                bulk,
                hkl,
                layers=10,
                tolerance=tolerance,
                surface_symmetry_mode=surface_symmetry_mode,
                surface_symprec=surface_symprec,
                surface_angle_tolerance=surface_angle_tolerance,
                surface_metric_tolerance=surface_metric_tolerance,
            )
        )
        > 1
    )
