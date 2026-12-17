"""Local 1,000-position recovery scenario. Two real EMT controls supply replay data."""

from datetime import datetime, timezone
import json
from pathlib import Path
import resource
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile

import calm
from calm.project.batch.checkpoints import Writer
from calm.project.batch.plan import Inputs, digest, read_plan
from calm.project.batch.worker import _evidence, output_name
from calm.project.scope import ProjectScope


def scenario(root):
    if not __debug__:
        raise RuntimeError("Recovery checks require assertions enabled.")
    root = Path(root)
    a, b = [
        calm.generate_surfaces(
            calm.tutorial_structure(el), miller=(1, 0, 0), layers=2
        ).one()
        for el in ("cu", "ni")
    ]
    candidate = calm.search_interfaces(
        a, b, max_supercell_index=2, max_principal_strain=0.1, max_candidates=3
    )[-1]
    potential = calm.Potential("ase", "EMT")
    settings = calm.RelaxSettings(steps=1, fmax=1.0)
    easy, hard = [candidate.build(gap=gap) for gap in (1.7, 0.9)]
    plan = calm.prepare_batch(
        root,
        [easy] * 960 + [hard] * 40,
        operation="relax_interface",
        settings=settings,
        potential=potential,
        jobs=10,
    )
    _, work, key = read_plan(plan)
    examples = {}
    with ZipFile(root / "inputs.zip") as z:
        inputs = Inputs(z)
        for cid in work["catalog"]:
            item, ids = inputs.load(cid)
            r = calm.relax_interface(item, settings=settings, potential=potential)
            examples[cid] = _evidence(
                r, "relax_interface", ids, ProjectScope.create(potential)
            )
    inputs_bytes = plan.stat().st_size + (root / "inputs.zip").stat().st_size
    started = perf_counter()
    stamp = datetime.now(timezone.utc).isoformat()
    for j, indices in enumerate(work["jobs"]):
        with (root / output_name(key, j)).open("xb") as stream:
            writer = Writer(stream, key, j, None)
            with writer.buffer:
                if j == 8:
                    continue
                for index in indices:
                    cid = work["catalog"][work["inputs"][index]]
                    outcome = examples[cid]
                    if 900 <= index < 960:
                        outcome = dict(
                            status="failed",
                            failure=dict(
                                type="ValueError", message="synthetic failure"
                            ),
                        )
                    writer.append(
                        dict(
                            input=cid,
                            index=index,
                            attempt_id=digest([key, index]),
                            started_at=stamp,
                            ended_at=stamp,
                            scheduler={},
                            **outcome,
                        )
                    )
                    if writer.count == 20:
                        writer.flush()
    checkpoint_s = perf_counter() - started
    initial_files = list(root.glob("*.calmjob"))
    assert len(initial_files) == len(work["jobs"])
    returned_bytes = sum(p.stat().st_size for p in initial_files)
    expected = {"completed": 800, "interrupted": 100, "failed": 60, "unconverged": 40}
    report = calm.batch_status(plan)
    assert report["counts"] == expected, report["counts"]
    restart = calm.restart_batch(plan)
    assert read_plan(restart)[1]["jobs"] == [list(range(800, 900))]
    retry = calm.restart_batch(
        plan, statuses=["failed"], indices=[901], reason="Retry one failed calculation"
    )
    assert read_plan(retry)[1]["jobs"] == [[901]]
    with calm.open_project(root / "project", potential=potential) as project:
        start = perf_counter()
        first = project.collect_batch(plan, jobs=reversed(range(10)))
        elapsed = perf_counter() - start
        assert first["imported"] == 900 and first["counts"] == expected, (
            first["imported"],
            first["counts"],
            first["issues"][:3],
        )
        initial_db_bytes = (root / "project" / "calm.sqlite").stat().st_size
        start = perf_counter()
        second = project.collect_batch(plan)
        duplicate_time = perf_counter() - start
        assert second["imported"] == 0 and second["duplicates"] == 900
        retried = calm.run_job(retry, 0)
        collected = project.collect_batch(retry)
        assert retried["counts"] == {"completed": 1}
        assert collected["imported"] == 1
        history = project.history()
        pair = [row for row in history if row["index"] == 901]
        assert len(history) == 901 and [r["status"] for r in pair] == [
            "failed",
            "completed",
        ]
        assert pair[-1]["previous"]["attempt_id"] == pair[0]["attempt_id"]
    return dict(
        counts=expected,
        input_bytes=inputs_bytes,
        initial_result_bytes=returned_bytes,
        checkpoint_s=checkpoint_s,
        initial_db_bytes=initial_db_bytes,
        collect_s=elapsed,
        reimport_s=duplicate_time,
        db_bytes=(root / "project" / "calm.sqlite").stat().st_size,
        results_bytes=sum(f.stat().st_size for f in root.glob("*.calmjob")),
        peak_MiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        / (1024**2 if sys.platform == "darwin" else 1024),
    )


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        print(json.dumps(scenario(folder)))
