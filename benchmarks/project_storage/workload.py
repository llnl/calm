"""Small, real searches and independent expectations for the P01 pilot."""

from __future__ import annotations

import hashlib
from itertools import product
from pathlib import Path
from time import perf_counter
from typing import NamedTuple

import numpy as np

import calm
from calm.project.snapshot_project import open_existing_snapshot_project
from .layouts import flat_reference


def searches(*, reduced: bool = False):
    """Include overlapping populations, a truncated reranking and empty searches."""
    if not reduced:
        a, b = (
            calm.generate_surfaces(
                calm.Material.from_ase(calm.tutorial_structure(name)),
                miller=(1, 0, 0),
                layers=4,
                vacuum=15.0,
            ).one(**choice)
            for name, choice in [
                ("lif", dict(termination_top="LiF", termination_shift=0)),
                ("li2o", dict(termination_bottom="O", termination_shift=1)),
            ]
        )
        for index, atoms, cap, weight in (
            (12, 1000, 500, 0.5),
            (12, 1000, 24, 0.8),
            (20, 1500, 1000, 0.5),
        ):
            name = f"tutorial-{index}" if cap > 24 else "reranked-12"
            yield (
                name,
                calm.search_interfaces(
                    a,
                    b,
                    max_principal_strain=0.15,
                    max_supercell_index=index,
                    max_atoms=atoms,
                    max_candidates=cap,
                    mismatch_weight=weight,
                ),
            )

    millers, surfaces = ordered_surfaces()
    for i, (left, right) in enumerate(product(millers, repeat=2)):
        yield (
            f"b05-{i}",
            calm.search_interfaces(
                surfaces["lif", left],
                surfaces["li2o", right],
                max_principal_strain=0.10,
                max_supercell_index=3,
                max_atoms=1000,
                max_candidates=1_000_000,
                mismatch_weight=0.5,
            ),
        )


def ordered_surfaces():
    # Ordered reduced B05 controls from test_m02d_reduced_b05.py.
    millers = ((1, 0, 0), (1, 1, 0), (1, 1, 1))
    surfaces = {}
    for hkl, top, bottom, shift in zip(
        millers, ("LiF", "LiF", "Li"), ("O", "Li₂O", "O"), (1, 0, 2), strict=True
    ):
        for name, choice in (
            ("lif", dict(termination_top=top, termination_shift=0)),
            ("li2o", dict(termination_bottom=bottom, termination_shift=shift)),
        ):
            surfaces[name, hkl] = calm.generate_surfaces(
                calm.tutorial_structure(name), miller=hkl, layers=3, vacuum=10.0
            ).one(**choice)
    return millers, surfaces


def orientation_searches():
    """Nonempty matches from five ordered pairs of the six B05 surfaces."""
    millers, surfaces = ordered_surfaces()
    for left, right in ((0, 0), (1, 1), (2, 2), (0, 1), (1, 0)):
        yield (
            f"orientation-{left}-{right}",
            calm.search_interfaces(
                surfaces["lif", millers[left]],
                surfaces["li2o", millers[right]],
                max_principal_strain=0.15,
                max_supercell_index=9,
                max_atoms=1500,
                max_candidates=1000,
                mismatch_weight=0.5,
            ),
        )


def geometry(candidate) -> str:
    """Fingerprint the exact coupled maps and detached default bicrystal."""
    interface = candidate.build()
    if interface.candidate.occurrence_id != candidate.occurrence_id:
        raise ValueError("Built interface lost its input occurrence")
    atoms = interface.to_ase()
    digest = hashlib.sha256()
    for array in (
        candidate.supercell_a,
        candidate.supercell_b,
        atoms.numbers,
        atoms.cell.array,
        atoms.positions,
        atoms.pbc,
    ):
        array = np.asarray(array)
        digest.update(str((array.dtype.str, array.shape)).encode())
        digest.update(array.tobytes())
    return digest.hexdigest()


class Evidence(NamedTuple):
    scientific_id: str
    occurrence_id: str
    rank: int
    strain: float
    miller_a: tuple[int, int, int]
    miller_b: tuple[int, int, int]
    is_pareto: bool
    buildable: bool
    score: float
    pareto_rank: int | None
    population_scope: str | None
    population_size: int
    population_digest: str


def evidence(c) -> Evidence:
    return Evidence(
        c.scientific_id,
        c.occurrence_id,
        c.rank,
        c.max_principal_strain,
        tuple(c.miller_a),
        tuple(c.miller_b),
        c.is_pareto,
        c.buildable,
        c.score,
        c.pareto_rank,
        c.pareto_population_scope,
        c.pareto_population_size,
        c.origin["population_digest"],
    )


def expected(search) -> dict:
    rows = [evidence(c) for c in search.candidates]
    return dict(
        rows=rows,
        scientific_id=search.scientific_id,
        admitted=search.n_admitted,
        truncated=search.truncated,
    )


def prepare(root: Path, reduced: bool = False) -> dict:
    """Save through the real API. Keep build checks outside save and search timers."""
    (root / "control.calm").mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    results = dict(searches(reduced=reduced))
    calculation = perf_counter() - start
    oracle = {name: expected(search) for name, search in results.items()}
    builds = {}
    for name, search in results.items():
        valid = [i for i, row in enumerate(oracle[name]["rows"]) if row.buildable]
        if valid:
            for i in dict.fromkeys((valid[-1], valid[0], valid[len(valid) // 2])):
                builds[name, i] = geometry(search.candidates[i])

    if not reduced:
        base = {
            r.scientific_id: (i, r) for i, r in enumerate(oracle["tutorial-12"]["rows"])
        }
        for i, r in enumerate(oracle["reranked-12"]["rows"]):
            if r.scientific_id in base:
                j, original = base[r.scientific_id]
                if (
                    r.rank != original.rank
                    and r.occurrence_id != original.occurrence_id
                    and r.buildable
                    and original.buildable
                ):
                    for name, index in (("tutorial-12", j), ("reranked-12", i)):
                        builds[name, index] = geometry(results[name].candidates[index])
                    break
        else:
            raise ValueError("Fixture has no shared candidate at different ranks")
    start = perf_counter()
    (root / "production.calm").mkdir(exist_ok=False)
    with calm.open_project(root / "production.calm") as project:
        opened = perf_counter() - start
        saves = {}
        for name, search in results.items():
            start = perf_counter()
            project.save(search, name=name)
            saves[name] = perf_counter() - start
        flat_reference(project, root)
    return dict(
        oracle=oracle,
        builds=builds,
        calculation_s=calculation,
        production_open_s=opened,
        production_save_s=saves,
    )


def target(oracle: dict, builds: dict) -> tuple[str, int]:
    name, ordinal = max(builds, key=lambda key: key[1])
    if "tutorial-20" in oracle and (
        name != "tutorial-20" or oracle[name]["rows"][ordinal].is_pareto
    ):
        raise ValueError("Expected a late non-Pareto member of tutorial-20")
    return name, ordinal


def production_member(root: Path, oracle: dict, builds: dict) -> dict:
    name, ordinal = target(oracle, builds)
    start = perf_counter()
    with open_existing_snapshot_project(root / "production.calm") as project:
        opened = perf_counter()
        candidate = project.load(name).candidates[ordinal]
        fetched = perf_counter()
    detached = perf_counter()
    actual = geometry(candidate)
    built = perf_counter()
    if (
        actual != builds[name, ordinal]
        or evidence(candidate) != oracle[name]["rows"][ordinal]
    ):
        raise ValueError("Production detached build changed")
    return dict(
        name=name,
        ordinal=ordinal,
        open_s=opened - start,
        fetch_s=fetched - opened,
        build_s=built - detached,
        total_s=built - start,
    )


def reopen(root: Path, oracle: dict) -> dict:
    start = perf_counter()
    with open_existing_snapshot_project(root / "production.calm") as project:
        opened = perf_counter()
        loads = {}
        for name, reference in oracle.items():
            start = perf_counter()
            search = project.load(name)
            loads[name] = perf_counter() - start
            if expected(search) != reference:
                raise ValueError(f"Production round trip changed {name}")
    return dict(production_reopen_s=opened, production_load_s=loads)
