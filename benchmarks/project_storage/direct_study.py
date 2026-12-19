"""Compare a full search load and two exact reads of the same scientific member."""

from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from .layouts import Reader, connect_readonly, membership_digest
from .measure import audit, checked_read, describe, direct_read, replay
from .workload import prepare, production_member, target


def reference(root: Path, oracle: dict, name: str, ordinal: int) -> dict:
    """Pin the selected membership page after comparing the complete graph."""
    with closing(connect_readonly(root / "blocks.sqlite")) as db:
        db.execute("BEGIN")
        decoded = audit(
            db, root / "control.calm" / "calm.sqlite", Reader(db, "blocks"), oracle
        )
        start = perf_counter()
        digest = membership_digest(db, name, ordinal)
        return dict(
            sha256=digest.hex(), digest_s=perf_counter() - start, full_decode_s=decoded
        )


def compare(root: Path) -> dict:
    from .__main__ import fresh

    inputs = fresh(prepare, root)["result"]
    oracle, builds = inputs["oracle"], inputs["builds"]
    name, ordinal = target(oracle, builds)
    fixture = describe(root, oracle)
    write = fresh(replay, root, "blocks")
    check = fresh(checked_read, reference, root, oracle, name, ordinal)
    digest = bytes.fromhex(check["result"]["sha256"])
    # All paths use the same scientific oracle. Only the verified path also
    # receives a digest from the completed audit.
    direct = (direct_read, root, "blocks", oracle, builds)
    paths = {
        "production": (production_member, root, oracle, builds),
        "blocks": direct,
        "verified": (*direct, digest),
    }
    keys = list(paths)
    trials = []
    for i in range(len(keys)):
        order = keys[i:] + keys[:i]
        trials.append({key: fresh(checked_read, *paths[key]) for key in order})
    return dict(fixture=fixture, write=write, reference=check, trials=trials)


def main() -> None:
    from .__main__ import environment

    with TemporaryDirectory(prefix="calm-p01-direct-") as folder:
        report = compare(Path(folder))
    print(json.dumps(dict(metadata=environment(), **report), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
