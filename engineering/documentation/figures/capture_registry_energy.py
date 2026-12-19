"""Run explicitly with GRACE installed. Store only rigid single-point energies."""

from __future__ import annotations

import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path

import numpy as np

import calm
from oblique import _match, _square_match
from registry_energy import GRID, MODEL, geometry_key, representatives


def scan(pair: calm.InterfaceCandidate, calculator) -> dict:
    """Evaluate one representative of each translational and half-turn orbit."""

    def build(q):
        model = pair.build(alpha=0.5, gap=1.5, periodic_gap=1.5, translation=q)
        if model.candidate.occurrence_id != pair.occurrence_id:
            raise ValueError("The selected correspondence changed.")
        return model

    def evaluate(i, j):
        model = build((i / GRID, j / GRID))
        return calm.evaluate_energy(model, calculator=calculator).total_energy_eV

    reference = build((0.0, 0.0))
    indices = representatives(pair)
    keys = np.unique(indices)
    totals = {}
    for count, k in enumerate(keys, 1):
        totals[int(k)] = evaluate(int(k % GRID), int(k // GRID))
        if count % 50 == 0 or count == len(keys):
            print(f"{reference.n_atoms} atoms: {count}/{len(keys)}", flush=True)
    # Rebuild nonrepresentative points, including both seams and mixed shifts.
    checks = []
    for i, j in (
        (0, 25),
        (0, 50),
        (50, 0),
        (37, 81),
        (99, 93),
        (100, 73),
        (21, 100),
        (100, 100),
    ):
        value = evaluate(i, j)
        expected = totals[indices[j % GRID, i % GRID]]
        if abs(value - expected) > 1e-7:
            raise ValueError(
                f"Registry symmetry failed at {(i, j)}: {value} vs {expected}"
            )
        checks.append([i, j, value])
    # Probe a half grid step on either side of the first minimum. These
    # values are independent of the 100-by-100 raster and its energy zero.
    k = min(totals, key=totals.get)
    i, j = k % GRID, k // GRID
    fine = []
    for dj in (-0.5, 0, 0.5):
        for di in (-0.5, 0, 0.5):
            x, y = (i + di) % GRID, (j + dj) % GRID
            fine.append([x / GRID, y / GRID, evaluate(x, y)])
    return dict(
        candidate=pair.scientific_id,
        occurrence=pair.occurrence_id,
        supercell_a=pair.supercell_a.tolist(),
        supercell_b=pair.supercell_b.tolist(),
        geometry_sha256=geometry_key(reference),
        area_A2=reference.area_A2,
        atoms=reference.n_atoms,
        samples_eV=[[k % GRID, k // GRID, e] for k, e in totals.items()],
        checks_eV=checks,
        minimum_patch_q1_q2_eV=fine,
    )


def capture() -> dict:
    from tensorpotential.calculator.foundation_models import get_or_download_model
    import tensorflow as tf

    directory = Path(get_or_download_model(MODEL))
    hashes = {
        str(path.relative_to(directory)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in [
            directory / "saved_model.pb",
            *sorted((directory / "variables").glob("variables.*")),
        ]
    }
    with tf.device("/CPU:0"):
        calculator = calm.Potential.grace(MODEL, device="cpu").calculator()
        return dict(
            model=MODEL,
            model_sha256=hashes,
            device="CPU",
            precision="fp64",
            versions={
                p: version(p)
                for p in ("tensorpotential", "tensorflow", "ase", "numpy", "spglib")
            },
            grid=GRID,
            alpha=0.5,
            gap_A=1.5,
            periodic_gap_A=1.5,
            square=scan(_square_match(), calculator),
            oblique=scan(_match(), calculator),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    record = capture()
    args.output.write_text(
        json.dumps(record, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
