"""Link a user-requested export to existing project evidence only."""

from datetime import datetime, timezone
from uuid import uuid4

from calm.project.storage.history import ATTEMPT
from calm.project.storage.store import StoredSnapshot, _normalize


def record_export(project, started, directory, files, companions, sources, confirm):
    links = []
    ids = []
    for index, source in enumerate(sources):
        origin = project._origins.get(source) or {}
        cid = origin.get("content_id") if "ordinal" not in origin else None
        ids.append(cid or project._stored_content_id(source))
        if "selection_id" in origin:
            files[index].update(
                selection_id=origin["selection_id"],
                selection_position=origin["selection_position"],
            )
            links.append(("source:selection", index, origin["selection_id"]))
    existing = set()
    with project._store._reader() as conn:
        for start in range(0, len(ids), 500):
            batch = tuple(ids[start : start + 500])
            marks = ",".join("?" for _ in batch)
            existing.update(
                conn.exec_driver_sql(
                    f"SELECT content_id FROM snapshots WHERE content_id IN ({marks})",
                    batch,
                ).scalars()
            )
    for index, cid in enumerate(ids):
        if cid in existing:
            links.append(("input:structure", index, cid))
    payload = dict(
        attempt_id=uuid4().hex,
        parent_attempt_id=None,
        operation="export",
        started_at=started,
        ended_at=datetime.now(timezone.utc).isoformat(),
        status="completed",
        edge_count=len(links),
        directory=str(directory),
        files=files,
        companions=companions,
    )
    record = StoredSnapshot(ATTEMPT, payload, dependencies=tuple(links))
    try:
        project._store.write_snapshot(record)
        confirm()
    except BaseException:
        # An interruption may reach Python just after SQLite committed. Keep
        # the files if the event is durable or its outcome cannot be checked.
        try:
            committed = project._store.contains_snapshot(_normalize(record)[2])
        except Exception:
            confirm()
            raise
        if committed:
            confirm()
        raise
