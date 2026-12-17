"""Restrict a result manifest to actual dependencies and relevant study context."""

from __future__ import annotations

from collections import defaultdict
import json

from calm.project.storage import compact, discovery, selections
from calm.project.storage.store import (
    QUERY_KIND,
    RETIRED_KIND,
    SELECTION_KIND,
    SnapshotStore,
    SnapshotSchemaError,
    _strict_object,
)


# A search, selection or campaign encountered as provenance is context, not a
# request to export every member. A directly requested population is complete.
_CLOSURE = """
WITH RECURSIVE chosen(cid) AS (
    VALUES (?)
    UNION SELECT e.dependency_id FROM chosen c JOIN snapshot_edges e ON e.owner_id=c.cid
        JOIN snapshots s ON s.content_id=c.cid
        WHERE s.content_id=? OR s.kind NOT IN
            ('campaign_declaration','selection_snapshot','interface_search_result')
    UNION SELECT e.owner_id FROM chosen c JOIN snapshot_edges e ON e.dependency_id=c.cid
        WHERE e.role LIKE 'output:%' OR e.role='terminal_interface'
    UNION SELECT x.input_content_id FROM chosen c JOIN campaign_checkpoints x
        ON x.output_content_id=c.cid WHERE x.input_content_id IS NOT NULL
    UNION SELECT i.value FROM chosen c JOIN campaign_checkpoints x
        ON x.output_content_id=c.cid JOIN json_each(x.diagnostics,'$.input_content_ids') i
        WHERE i.type='text'
    UNION SELECT r.campaign_id FROM chosen c JOIN campaign_checkpoints x
        ON x.output_content_id=c.cid JOIN campaign_runs r ON x.run_id=r.run_id
)
SELECT chosen.cid, s.kind FROM chosen LEFT JOIN snapshots s ON s.content_id=chosen.cid
"""


def _source_searches(conn, candidates):
    sources = defaultdict(list)
    for start in range(0, len(candidates), 500):
        batch = set(candidates[start : start + 500])
        for member, root, ordinal in discovery._records(
            conn,
            """
            SELECT m.dependency_id,s.owner_id,m.ordinal FROM snapshot_edges m
            JOIN snapshot_edges s ON s.dependency_id=m.owner_id
            WHERE m.role='candidate' AND s.role='candidate_collection' AND m.dependency_id""",
            batch,
        ):
            sources[root].append((member, ordinal))
    return sources


def _context(conn, node, selected, sources):
    cid = node.content_id
    if node.kind == compact.SEARCH:
        _, _, header, _ = compact.membership(conn, None, cid)
        members = sorted(sources.get(cid, ()), key=lambda item: item[1])
        selections._check_members(
            conn,
            "candidates",
            [m for m, _ in members],
            [(cid, None, index) for _, index in members],
        )
        return dict(
            members=members,
            **{
                field: header[field]
                for field in (
                    "settings",
                    "requested_settings",
                    "member_count",
                    "search_request_id",
                    "admitted_population_digest",
                )
            },
        )
    if node.kind == SELECTION_KIND:
        membership = selections.read(conn, cid)
        query = (
            discovery.read_query(conn, membership.query_id).definition()
            if membership.query_id
            else None
        )
        return dict(
            family=membership.family,
            dynamic=membership.dynamic,
            query=query,
            members=[(m, i) for i, m in enumerate(membership.members) if m in selected],
        )
    payload = SnapshotStore._verified_node(conn, cid, node)["payload"]
    indices = {
        index
        for index, output in conn.exec_driver_sql(
            """
        SELECT x.case_ordinal,x.output_content_id FROM campaign_runs r
        JOIN campaign_checkpoints x USING(run_id) WHERE r.campaign_id=?""",
            (cid,),
        )
        if output in selected
    }
    return dict(
        name=payload["name"],
        settings=payload["settings"],
        cases=[(i, payload["cases"][i]) for i in sorted(indices)],
    )


def _rows(conn, selected):
    if selected is None:
        yield from conn.exec_driver_sql("SELECT * FROM snapshots ORDER BY rowid")
    else:
        ids = sorted(selected)
        for start in range(0, len(ids), 500):
            yield from discovery._records(
                conn,
                "SELECT * FROM snapshots WHERE content_id",
                set(ids[start : start + 500]),
            )


def diagnostic_ids(diagnostics):
    for key in ("input_content_ids", "outputs", "result_content_ids"):
        for value in diagnostics.get(key) or ():
            if value is not None:
                yield value


def records(conn, root):
    selected = None
    sources = {}
    if root is not None:
        selected = dict(conn.exec_driver_sql(_CLOSURE, (root, root)).all())
        if None in selected.values():
            raise SnapshotSchemaError("Missing selected dependency.")
        candidates = [
            cid for cid, kind in selected.items() if kind == compact.CANDIDATE
        ]
        sources = _source_searches(conn, candidates)
        selected.update({cid: compact.SEARCH for cid in sources})
    elif conn.exec_driver_sql("PRAGMA foreign_key_check").first():
        raise SnapshotSchemaError("Project has missing dependencies.")
    for node in _rows(conn, selected):
        cid = node.content_id
        if (
            selected is not None
            and cid != root
            and node.kind in (SELECTION_KIND, compact.SEARCH, "campaign_declaration")
        ):
            yield dict(
                record="context",
                content_id=cid,
                kind=node.kind,
                scientific_id=node.scientific_id,
                evidence=_context(conn, node, selected, sources),
            )
            continue
        if node.kind == QUERY_KIND:
            discovery.read_query(conn, cid)
        elif node.kind == SELECTION_KIND:
            selections.read(conn, cid)
        evidence = SnapshotStore._verified_node(conn, cid, node)
        yield dict(record="snapshot", **evidence)
    for row in conn.exec_driver_sql(
        "SELECT name,content_id,kind FROM names JOIN snapshots USING(content_id) ORDER BY name"
    ):
        if selected is not None and row.content_id not in selected:
            continue
        if row.kind != RETIRED_KIND:
            SnapshotStore.resolve_name(conn, row.name)
        yield dict(record="name", name=row.name, content_id=row.content_id)
    runs = set()
    for row in conn.exec_driver_sql(
        "SELECT * FROM campaign_checkpoints ORDER BY rowid"
    ).mappings():
        if selected is not None and row["output_content_id"] not in selected:
            continue
        runs.add(row["run_id"])
        item = dict(row)
        diagnostics = json.loads(item["diagnostics"], object_pairs_hook=_strict_object)
        ids = sorted(set(diagnostic_ids(diagnostics)))
        for start in range(0, len(ids), 500):
            batch = set(ids[start : start + 500])
            matches = discovery._records(
                conn, "SELECT content_id FROM snapshots WHERE content_id", batch
            )
            if batch != {cid for (cid,) in matches}:
                raise SnapshotSchemaError(
                    "Checkpoint diagnostic refers to missing evidence."
                )
        if selected is not None:
            for field in ("outputs", "result_content_ids"):
                if field in diagnostics:
                    diagnostics[field] = [
                        cid if cid in selected else None for cid in diagnostics[field]
                    ]
        item["diagnostics"] = diagnostics
        yield dict(record="checkpoint", **item)
    for row in conn.exec_driver_sql(
        "SELECT * FROM campaign_runs ORDER BY rowid"
    ).mappings():
        if selected is None or row["run_id"] in runs:
            yield dict(record="run", **row)
