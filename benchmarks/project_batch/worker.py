"""Local worker qualification. Execute with python -m benchmarks.project_batch.worker."""

from collections import Counter
import json
import resource
import sqlite3
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import calm


def measure():
    material = calm.Material.from_ase(calm.tutorial_structure("cu"))
    with (
        TemporaryDirectory() as root,
        patch.object(
            sqlite3,
            "connect",
            side_effect=AssertionError("workers cannot access SQLite"),
        ),
    ):
        start = perf_counter()
        plan = calm.prepare_batch(
            root, [material] * 10000, operation="characterize", jobs=100
        )
        preparation = perf_counter() - start
        counts = Counter()
        sizes = []
        start = perf_counter()
        for job in range(100):
            result = calm.run_job(plan, job)
            counts.update(result["counts"])
            sizes.extend(result["checkpoint_bytes"])
        elapsed = perf_counter() - start
        files = list(plan.parent.glob("*.calmjob"))
        assert (
            counts == {"completed": 10000} and len(files) == 100 and len(sizes) == 500
        )
        return dict(
            preparation_s=preparation,
            execution_s=elapsed,
            inputs_bytes=plan.stat().st_size
            + (plan.parent / "inputs.zip").stat().st_size,
            jobs=len(files),
            counts=counts,
            checkpoints=len(sizes),
            mean_frame_bytes=sum(sizes) / len(sizes),
            output_bytes=sum(f.stat().st_size for f in files),
            peak_MiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            / (1024**2 if sys.platform == "darwin" else 1024),
        )


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
