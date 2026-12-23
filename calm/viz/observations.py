"""Read scientific evidence without reranking, interpolation or calculation."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from calm.serialization.json import canonical_json


@dataclass(frozen=True)
class Observations:
    kind: str
    rows: tuple[dict, ...]
    sources: tuple[Any, ...]
    x: str
    y: str
    title: str
    units: dict
    labels: dict
    note: str = ""
    origins: tuple[Any, ...] = ()


def _data(kind, rows, sources, x, y, title, *, note="", units=None, labels=None):
    rows = tuple(rows)
    if not rows and kind != "pareto":
        raise ValueError(f"No observations for {kind}.")
    fields = set(rows[0]) if rows else {x, y}
    if x not in fields or y not in fields:
        raise ValueError(f"Unavailable plot field. Choose from {sorted(fields)}.")
    return Observations(
        kind, rows, tuple(sources), x, y, title, units or {}, labels or {}, note
    )


def _pair(a, b):
    return f"{a} / {b}"


def matching(items, kind, x, y, scope=None):
    from calm.interface.model import InterfaceCandidate

    rows = []
    pairs = {}
    for c in items:
        if not isinstance(c, InterfaceCandidate):
            raise TypeError("Matching plots require interface candidates.")
        row = dict(
            occurrence_id=c.occurrence_id,
            rank=c.rank,
            score=c.score,
            is_pareto=c.is_pareto,
            n_atoms_estimate=c.n_atoms,
            strain=c.max_principal_strain,
            d_cell=c.d_cell,
            miller_a=c.miller_a,
            miller_b=c.miller_b,
            search=c.source_search_request_id,
        )
        if kind in ("terminations", "systems", "orientations"):
            pair = c._surface_a_identity, c._surface_b_identity
            if pair not in pairs:
                a, b = c.surface_a, c.surface_b
                pairs[pair] = dict(
                    system=_pair(a.material.formula, b.material.formula),
                    formula_a=a.material.formula,
                    formula_b=b.material.formula,
                    termination=_pair(a.termination_top, b.termination_bottom),
                )
            row.update(pairs[pair])
        rows.append(row)
    return matching_rows(items, rows, kind, x, y, scope)


def matching_rows(items, rows, kind, x, y, scope=None):
    defaults = {
        "pareto": ("n_atoms_estimate", "d_cell", "Search Pareto membership"),
        "tradeoff": ("n_atoms_estimate", "strain", "Size and matching strain"),
        "strain": ("strain", "strain", "Matching strain distribution"),
        "mismatch": ("d_cell", "d_cell", "Lattice mismatch distribution"),
        "orientations": ("miller_a", "miller_b", "Ordered orientations"),
        "terminations": ("termination", "strain", "Ordered contact terminations"),
        "systems": ("system", "strain", "Material systems"),
    }
    if kind not in defaults:
        raise ValueError(f"Choose a matching plot from {tuple(defaults)}.")
    horizontal, vertical, title = defaults[kind]
    # Keep the existing observation keys for in-memory and project plots.
    x = "n_atoms_estimate" if x == "n_atoms" else x
    y = "n_atoms_estimate" if y == "n_atoms" else y
    if kind != "tradeoff" and (x is not None or y is not None):
        raise ValueError("Use tradeoff for custom matching axes.")
    if any(
        v is not None
        and v not in {"n_atoms_estimate", "strain", "d_cell", "score", "rank"}
        for v in (x, y)
    ):
        raise ValueError("Choose n_atoms, strain, d_cell, score or rank.")
    groups = {}
    for row in rows:
        key = row["search"]
        row["group"] = groups.setdefault(key, f"Search {len(groups) + 1}")
    if kind == "orientations" and len({r["system"] for r in rows}) > 1:
        for row in rows:
            for side in ("a", "b"):
                row[f"face_{side}"] = (
                    f"{row['formula_' + side]} {row['miller_' + side]}"
                )
        horizontal, vertical = "face_a", "face_b"
    note = ""
    if kind == "pareto":
        from calm.analysis.pareto import canonical_d_cell_key, strain_size_pareto

        if scope == "collection":
            title = f"Pareto front · {len(rows)} supplied occurrences"
            note = "Recomputed for supplied occurrences only"
            result = strain_size_pareto(
                rows,
                atom_count="n_atoms_estimate",
                d_cell="d_cell",
                ids="occurrence_id",
            )
            for row, keep, key in zip(
                rows, result.mask, result.d_cell_keys, strict=True
            ):
                row.update(in_front=bool(keep), pareto_d_cell_key=key)
        else:
            if len(groups) > 1:
                raise ValueError(
                    "Choose one search or set scope='collection' for the supplied population."
                )
            note = "Stored membership in the admitted search population"
            for row in rows:
                row.update(
                    in_front=row["is_pareto"],
                    pareto_d_cell_key=canonical_d_cell_key(row["d_cell"]),
                )
    return _data(
        kind,
        rows,
        items,
        x or horizontal,
        y or vertical,
        title,
        note=note if rows else "No supplied occurrences",
        units={"n_atoms_estimate": "atoms", "strain": "1", "d_cell": "1", "score": "1"},
        labels={
            "n_atoms_estimate": "Atom count",
            "strain": "Maximum absolute Hencky strain",
            "d_cell": "Lattice distance d_cell (dimensionless)",
            "miller_a": "Side A (hkl)",
            "miller_b": "Side B (hkl)",
            "face_a": "Side A · material and (hkl)",
            "face_b": "Side B · material and (hkl)",
            "termination": "A top / B bottom",
            "system": "A / B",
        },
    )


def _energy(items, kind, x):
    from calm.interface.energy.standalone import InterfacialEnergyResult
    from calm.interface.refinement.relaxation import EnergyResult

    rows = []
    groups = {}
    quantities = set()
    for index, result in enumerate(items):
        derived = isinstance(result, InterfacialEnergyResult)
        raw = result.energy if derived else result
        if not isinstance(raw, EnergyResult):
            raise TypeError("Energy comparisons require raw or derived energy results.")
        interface = raw.interface
        quantity = result.quantity if derived else "total_energy"
        quantities.add((quantity, derived))
        system = _pair(
            interface.surface_a.material.formula, interface.surface_b.material.formula
        )
        atoms = interface.to_ase()
        relaxation = atoms.info.get("calm:relaxation_calculator_uid", {})
        protocol = {
            k: relaxation.get(k)
            for k in ("protocol", "settings", "converged", "calculator_uid")
        }
        geometry = {}
        if x == "thickness_A":
            normal = np.cross(atoms.cell[0], atoms.cell[1])
            heights = atoms.positions @ (normal / np.linalg.norm(normal))
            geometry["thickness_A"] = sum(
                float(np.ptp(heights[indices]))
                for indices in (interface.side_a_indices, interface.side_b_indices)
            )
        evidence = raw.calculator_evidence
        calculator = evidence.get("calculator_uid")
        key = (
            system,
            atoms.get_chemical_formula(),
            canonical_json(protocol),
            interface.stage,
            calculator,
            canonical_json(dict(evidence.get("resource_sha256", {}))),
            canonical_json(raw.settings.to_dict()),
            index if not calculator else None,
        )
        if derived:
            key += (
                canonical_json(result.convention.to_dict()),
                result.references.origin,
                result.normalization_area_A2,
                result.n_interfaces,
                tuple(
                    (
                        r.structure_fingerprint,
                        r.total_energy_eV,
                        canonical_json(getattr(r, "relaxation_settings", None)),
                        canonical_json(getattr(r, "convergence_evidence", None)),
                    )
                    for r in result.references.references
                ),
            )
        method = evidence.get("model") or "unidentified"
        tolerance = (protocol["settings"] or {}).get("fmax")
        detail = f" · fmax {tolerance:g} eV/Å" if tolerance is not None else ""
        label = groups.setdefault(
            key,
            f"{system} · {method} · {interface.stage}{detail} · group {len(groups) + 1}",
        )
        rows.append(
            dict(
                group=label,
                system=system,
                quantity=quantity,
                energy=result.value_J_per_m2 if derived else raw.total_energy_eV,
                area_A2=interface.area_A2,
                strain=interface.candidate.max_principal_strain,
                relaxation=protocol,
                **geometry,
                scientific_id=interface.scientific_id,
            )
        )
    if len(quantities) > 1:
        raise ValueError(
            "Choose one scientific quantity. Raw totals and derived energies require separate axes."
        )
    if x not in ("strain", "area_A2", "thickness_A", "system"):
        raise ValueError("Choose strain, area_A2, thickness_A or system.")
    title = rows[0]["quantity"].replace("_", " ").capitalize() if rows else "Energy"
    return _data(
        kind,
        rows,
        items,
        x,
        "energy",
        title,
        units={
            "energy": "J/m²" if rows and derived else "eV",
            "strain": "1",
            "area_A2": "Å²",
            "thickness_A": "Å",
        },
        labels={
            "strain": "Maximum absolute matching strain",
            "energy": title,
            "area_A2": "Interface area",
            "thickness_A": "Combined slab thickness",
            "system": "A / B",
        },
    )


def observations(source, kind, x, y, scope=None):
    # Detached provenance is drawable without opening a project.
    if (
        hasattr(source, "nodes")
        and hasattr(source, "edges")
        and kind in (None, "provenance")
    ):
        return _lineage(source)

    from calm.bulk.optimization import BulkOptimizationResult
    from calm.interface.refinement.scan import StrainPartitionScan
    from calm.interface.refinement.registry_search import RegistrySearchResult
    from calm.interface.refinement.relaxation import EnergyResult, RelaxationResult
    from calm.interface.energy.standalone import InterfacialEnergyResult
    from calm.interface.model import InterfaceCandidate, CandidateCollection
    from calm.interface.results import InterfaceSearchResult
    from calm.slab.surface import SurfaceCollection

    if hasattr(source, "_plot_candidates"):
        items = source._plot_candidates()
        rows = []
        for entry in items:
            row = dict(entry.details)
            row.update(
                search=(row["search_request_id"], row["population_digest"]),
                ordinal=entry.ordinal,
                system=_pair(row["formula_a"], row["formula_b"]),
                termination=_pair(row["termination_a"], row["termination_b"]),
            )
            rows.append(row)
        return matching_rows(items, rows, kind or "tradeoff", x, y, scope)
    if isinstance(
        source, (InterfaceSearchResult, CandidateCollection, InterfaceCandidate)
    ):
        items = (source,) if isinstance(source, InterfaceCandidate) else tuple(source)
        data = matching(items, kind or "pareto", x, y, scope)
        if isinstance(source, InterfaceSearchResult) and data.kind == "pareto" and not items:
            note = (
                f"Retained 0 of {source.n_admitted} admitted matches. Increase max_candidates."
                if source.truncated else "No matches met the search bounds."
            )
            return replace(data, note=note)
        return data
    if isinstance(source, (tuple, list)):
        if source and isinstance(source[0], InterfaceCandidate):
            return matching(source, kind or "tradeoff", x, y, scope)
        if kind in (None, "energy") and y is None:
            return _energy(source, "energy", x or "strain")
    if (
        isinstance(source, (InterfacialEnergyResult, EnergyResult))
        and kind in (None, "energy")
        and y is None
    ):
        return _energy((source,), "energy", x or "strain")
    if (
        isinstance(source, (RelaxationResult, BulkOptimizationResult))
        and kind in (None, "convergence")
        and x is None
    ):
        if source.retained is None or not source.retained.history:
            raise ValueError(
                "No convergence trace. Request retention='history' or 'trajectory' at calculation time."
            )
        if y not in (None, "energy_eV", "max_force_eV_per_A"):
            raise ValueError("Choose energy_eV or max_force_eV_per_A.")
        steps = source.retained.history
        return _data(
            "convergence",
            [
                dict(
                    step=s.step,
                    energy_eV=s.energy_eV,
                    max_force_eV_per_A=s.max_force_eV_per_A,
                )
                for s in steps
            ],
            steps,
            "step",
            y or "max_force_eV_per_A",
            "Optimization history",
            units={"energy_eV": "eV", "max_force_eV_per_A": "eV/Å"},
            labels={
                "energy_eV": "Total energy",
                "max_force_eV_per_A": "Maximum atomic force",
            },
        )
    if x or y:
        raise ValueError("Unsupported axes for this plot.")
    if isinstance(source, RegistrySearchResult):
        if kind in (None, "registry"):
            rows = [
                dict(
                    u=s.translation[0],
                    v=s.translation[1],
                    density=s.objective_value,
                    status=s.status,
                )
                for s in source.samples
            ]
            return _data(
                "registry",
                rows,
                source.samples,
                "u",
                "v",
                "Sampled registry energies",
                note="Sampled points only",
                units={"u": "fractional", "v": "fractional", "density": "eV/Å²"},
                labels={
                    "u": "Registry u",
                    "v": "Registry v",
                    "density": "Raw energy / area",
                },
            )
        if kind == "registry_history":
            return _data(
                kind,
                [dict(step=t, current=v, best=b) for t, v, b in source.score_trace],
                source.score_trace,
                "step",
                "current",
                "Registry optimization",
                units={"current": "eV/Å²", "best": "eV/Å²"},
                labels={"current": "Raw energy / area"},
            )
    if isinstance(source, StrainPartitionScan) and kind in (None, "partition"):
        from calm.interface.refinement.contract import strain_objective_units

        rows = [
            dict(alpha=pt.alpha, objective=pt.objective_value, status=pt.status)
            for pt in source.points
        ]
        unit = next(
            (pt.objective_units for pt in source.points if pt.objective_units),
            strain_objective_units(source.objective),
        )
        return _data(
            "partition",
            rows,
            source.points,
            "alpha",
            "objective",
            "Strain partition",
            units={"alpha": "1", "objective": unit.replace("angstrom^2", "Å²")},
            labels={
                "alpha": "Partition α",
                "objective": {
                    "total_energy_eV": "Total energy",
                    "potential_energy_density_eV_per_A2": "Raw energy / area",
                    "gamma_eV_per_A2": "Strained-bulk excess",
                }[source.objective],
            },
        )
    if isinstance(source, SurfaceCollection) and kind in (None, "terminations"):
        rows = [
            dict(
                termination=_pair(s.termination_top, s.termination_bottom),
                thickness=s.characterize()["slab_thickness_A"],
                group=s.material.formula,
            )
            for s in source
        ]
        return _data(
            "terminations",
            rows,
            source,
            "termination",
            "thickness",
            "Surface terminations",
            units={"thickness": "Å"},
            labels={"termination": "Top / bottom", "thickness": "Slab thickness"},
        )
    if hasattr(source, "to_ase") and kind in (None, "structure"):
        atoms = source.to_ase()
        rows = [
            dict(x=float(p[0]), z=float(p[2]), group=symbol, atom_index=i)
            for i, (p, symbol) in enumerate(
                zip(atoms.positions, atoms.get_chemical_symbols(), strict=True)
            )
        ]
        return _data(
            "structure",
            rows,
            range(len(atoms)),
            "x",
            "z",
            "Atomic structure · xz projection",
            units={"x": "Å", "z": "Å"},
            labels={"x": "x", "z": "z"},
        )
    raise ValueError(
        "Unsupported plot kind or source. Supply a CALM scientific object or an ordered sequence of results."
    )


def _lineage(source):
    rows = {r["content_id"]: dict(r) for r in source.nodes}
    parents = {key: set() for key in rows}
    context = {key: set() for key in rows}
    for edge in source.edges:
        collection = context if edge["role"].startswith("source:") else parents
        collection[edge["owner_id"]].add(edge["dependency_id"])
    remaining = set(rows)
    layer = 0
    while remaining:
        ready = sorted(k for k in remaining if not parents[k] & remaining)
        if not ready:
            raise ValueError("Cyclic provenance graph.")
        for i, key in enumerate(ready):
            rows[key].update(
                layer=layer,
                position=(len(ready) - 1) / 2 - i,
                parents=sorted(parents[key]),
                context=sorted(context[key]),
                group=rows[key]["kind"],
            )
        layer += 1
        remaining.difference_update(ready)
    return _data(
        "provenance",
        rows.values(),
        source.nodes,
        "layer",
        "position",
        "Scientific provenance",
    )
