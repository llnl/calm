"""Bind ordered bulk declarations to a selected slab without regenerating it."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from numbers import Integral
from typing import TYPE_CHECKING, Any

import numpy as np
from ase import Atoms

from calm.slab._molecular import severed_edges
from calm.structure._molecular import ImageEdge, check_shared_sites, validate_group
from calm.structure.input_properties import _sources, validate_occupancy

if TYPE_CHECKING:
    from calm.slab.surface import Surface


def _source_images(surface: Surface, source: Atoms):
    """Return the primitive index and lattice image of each ordered source site."""
    if not isinstance(source, Atoms):
        raise TypeError("Pass the original ordered ASE bulk as source.")
    validate_occupancy(source)
    material = surface.material
    original = material.to_ase()
    if not all(np.array_equal(getattr(source, key), getattr(original, key))
               for key in ("numbers", "positions", "cell", "pbc")):
        raise ValueError("The source must match the original bulk order, images, cell and periodicity.")

    primitive = material.primitive_atoms()
    record = material.standardization
    reduction = np.array(record["conventional_to_primitive_col"])
    transform = np.linalg.solve(reduction, record["transformation_matrix_input_from_standardized"])
    origin = np.linalg.solve(reduction, record["origin_shift_standardized_frac"])
    rotation = np.array(record["rigid_rotation_standardized_cart"])
    cell = primitive.cell.array
    basis = np.rint(transform.T)
    if (np.any(abs(basis) >= 2**53)
            or not np.allclose(basis @ cell, source.cell.array @ rotation.T, atol=2e-8, rtol=0)):
        raise ValueError("Cannot verify source lattice translations in the standardized primitive cell.")
    # Standardization can idealize the raw sites within symprec. Use the
    # material's own property mapping criterion here. The resulting primitive
    # motif must still reconstruct the actual slab to 2e-8 Å.
    tolerance = record["symprec"]
    try:
        matches = _sources(source, primitive, transform, origin, 1, tolerance)
    except ValueError as error:
        raise ValueError("Cannot verify a unique source mapping to the primitive motif.") from error
    indices = np.empty(len(source), dtype=int)
    for j, sites in enumerate(matches):
        indices[sites] = j
    delta = source.positions @ rotation.T + origin @ cell - primitive.positions[indices]
    images = np.rint(delta @ np.linalg.inv(cell))
    residual = float(np.linalg.norm(images @ cell - delta, axis=1).max())
    if np.any(abs(images) >= 2**53) or not residual <= tolerance:
        raise ValueError("Cannot verify source site images after standardization.")
    ids = tuple(map(str, range(len(primitive))))
    mapping = dict(symprec_A=tolerance, max_site_residual_A=residual)
    return ids, indices.tolist(), images.astype(np.int64).tolist(), basis.astype(np.int64).tolist(), mapping


def _bond(entry, size):
    if not isinstance(entry, (tuple, list)) or len(entry) != 3:
        raise TypeError("Each bond must give (source index, target index, integer image shift).")
    i, j, shift = entry
    for index in (i, j):
        if isinstance(index, bool) or not isinstance(index, Integral) or not 0 <= index < size:
            raise ValueError("Bond indices must be zero-based integers in the source bulk.")
    if not isinstance(shift, (tuple, list, np.ndarray)):
        raise TypeError("Each bond needs a sequence of three signed image integers.")
    return int(i), int(j), ImageEdge(str(i), str(j), shift).shift


def _bind(surface, source, groups):
    if not isinstance(groups, Mapping) or not groups:
        raise ValueError("Supply a nonempty mapping of group names to directed bonds.")
    ids, indices, images, basis, mapping = _source_images(surface, source)
    entered = {}
    verified = []
    for name, bonds in groups.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Each group needs a nonempty name.")
        if not isinstance(bonds, Sequence) or not bonds:
            raise ValueError(f"Group {name!r} needs a nonempty sequence of directed bonds.")
        original = []
        sites = {}
        edges = []
        for index, entry in enumerate(bonds):
            try:
                i, j, t = _bond(entry, len(source))
            except (ValueError, TypeError) as error:
                raise type(error)(f"Group {name!r}, bond {index}. {error}") from error
            original.append((i, j, t))
            sites[i], sites[j] = ids[indices[i]], ids[indices[j]]
            # x_i R^T + origin = p_i + image_i P. Use Python integers
            # for the entire shift, even for large input image labels.
            shift = tuple(
                images[j][k] - images[i][k] + sum(t[axis]*basis[axis][k] for axis in range(3))
                for k in range(3)
            )
            edges.append(ImageEdge(sites[i], sites[j], shift))
        entered[name] = tuple(original)
        if len(set(sites.values())) != len(sites):
            raise ValueError(f"Group {name!r} folds distinct sites onto one primitive site.")
        try:
            verified.append(validate_group(sites.values(), edges))
        except ValueError as error:
            raise ValueError(f"Group {name!r}. {error}") from error
    try:
        check_shared_sites(verified)
    except ValueError as error:
        raise ValueError(f"Conflicting declarations across groups. {error}") from error
    return ids, entered, verified, mapping


def _declarations(pair, names, entered):
    for item in pair.declarations:
        name = names[item.group_index]
        i, j, shift = entered[name][item.edge_index]
        forward = item.edge == pair.edge
        yield dict(group=name, bond_index=item.edge_index, source=i, target=j, shift=shift,
                   source_face=pair.source_face if forward else pair.target_face,
                   target_face=pair.target_face if forward else pair.source_face)


def diagnose(
    surface: Surface, source: Atoms, groups: Mapping, include_poscar_indices: bool
) -> dict[str, Any]:
    if type(include_poscar_indices) is not bool:
        raise TypeError("include_poscar_indices must be a boolean.")
    ids, entered, verified, mapping = _bind(surface, source, groups)
    pairs = severed_edges(surface, primitive_site_ids=ids, groups=verified)
    if include_poscar_indices and pairs:
        from calm.structure.io import _ordered_poscar

        _, order = _ordered_poscar(surface.to_ase())
        poscar = [0]*len(order)
        for out, index in enumerate(order):
            poscar[index] = out

    names = tuple(entered)
    breaks = []
    # The kernel emits consecutive occurrences of a bond with the same
    # directed evidence. Avoid expanding all declarations for every layer.
    previous = None
    for pair in pairs:
        if pair.declarations is not previous:
            declarations = tuple(_declarations(pair, names, entered))
            previous = pair.declarations
        top, bottom = pair.source_index, pair.target_index
        if pair.source_face == "bottom":
            top, bottom = bottom, top
        row = dict(top_index=top, bottom_index=bottom, declarations=declarations)
        if include_poscar_indices:
            row.update(top_poscar_index=poscar[top], bottom_poscar_index=poscar[bottom])
        breaks.append(row)
    return dict(surface_id=surface.scientific_id, miller=surface.miller, layers=surface.layers,
                termination_shift=surface.termination_shift, termination_top=surface.termination_top,
                termination_bottom=surface.termination_bottom, groups=entered, source_mapping=mapping,
                declared_bonds_intact=not pairs, counts=dict(top=len(pairs), bottom=len(pairs)),
                breaks=tuple(breaks))
