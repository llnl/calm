"""Bind ordered bulk declarations to a selected slab without regenerating it."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from numbers import Integral
from typing import TYPE_CHECKING, Any

import numpy as np
from ase import Atoms

from calm.slab._molecular import severed_edges
from calm.structure._molecular import ImageEdge, check_shared_sites, validate_group
from calm.structure.input_properties import PrimitiveImages, primitive_images, validate_occupancy

if TYPE_CHECKING:
    from calm.slab.surface import Surface


def _source_images(surface: Surface, source: Atoms) -> PrimitiveImages:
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
    return primitive_images(source, primitive, record)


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
    mapping = _source_images(surface, source)
    ids = tuple(map(str, range(mapping.primitive_count)))
    indices = mapping.primitive_indices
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
            shift = mapping.relative_image(i, j, t)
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
    evidence = dict(symprec_A=mapping.symprec_A, max_site_residual_A=mapping.max_site_residual_A)
    return ids, entered, verified, evidence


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
