"""Scientific relationships and immutable operation attempts in a scoped project."""

from __future__ import annotations

import json
from typing import Any

from calm.project.storage.store import (
    SnapshotSchemaError,
    StoredSnapshot,
    _normalize,
    _strict_object,
)

ATTEMPT = "operation_attempt"


def _metadata(conn: Any, row: Any) -> tuple[dict, tuple]:
    """Authenticate the record and its links without decoding scientific populations."""
    edges = tuple(
        tuple(edge)
        for edge in conn.exec_driver_sql(
            "SELECT role,ordinal,dependency_id FROM snapshot_edges "
            "WHERE owner_id=? ORDER BY role,ordinal",
            (row.content_id,),
        )
    )
    try:
        payload = json.loads(row.payload, object_pairs_hook=_strict_object)
        record = StoredSnapshot(
            row.kind, payload, row.scientific_id, row.codec_version, edges
        )
        if _normalize(record)[2] != row.content_id:
            raise ValueError("Content fingerprint mismatch")
    except (ValueError, TypeError) as exc:
        raise SnapshotSchemaError(f"Invalid {row.kind} evidence: {exc}") from exc
    return payload, edges


def attempts(conn: Any, content_id: str | None, direction: str) -> tuple[dict, ...]:
    """Return immediate producers or consumers in commit order, including failures."""
    if direction not in ("upstream", "downstream", "both"):
        raise ValueError("Expected direction 'upstream', 'downstream' or 'both'.")
    sql = "SELECT s.* FROM snapshots s WHERE s.kind='operation_attempt'"
    params = ()
    if content_id is not None:
        sql += """ AND (s.content_id IN (
            SELECT owner_id FROM snapshot_edges WHERE dependency_id=? AND
            (?='both' OR (?='upstream' AND role LIKE 'output:%') OR
             (?='downstream' AND (role LIKE 'input:%' OR role LIKE 'source:%')))
        ) OR json_extract(s.payload,'$.edge_count') != (
            SELECT COUNT(*) FROM snapshot_edges WHERE owner_id=s.content_id
        ))"""
        params = (content_id, direction, direction, direction)
    result = []
    for row in conn.exec_driver_sql(sql + " ORDER BY s.rowid", params):
        payload, edges = _metadata(conn, row)
        if payload.pop("edge_count") != len(edges):
            raise SnapshotSchemaError("Operation attempt link count changed.")
        for prefix in ("input", "output"):
            payload[prefix + "s"] = tuple(
                dict(role=role.split(":", 1)[1], ordinal=ordinal, content_id=cid)
                for role, ordinal, cid in edges
                if role.startswith(prefix + ":")
            )
        result.append(payload)
    campaigns = list(_campaign_stages(conn, content_id, direction))
    if campaigns:
        result.extend(campaigns)
        result.sort(
            key=lambda row: (
                row.get("ended_at") or row.get("run_ended_at") or row["run_started_at"]
            )
        )
    return tuple(result)


def campaign_attempt_sql(direction: str) -> str:
    """Select one (content_id, payload) per related committed campaign stage.

    Mirror _campaign_stages without loading reports. A failure on any item
    applies to the whole stage. Keep the attempt ID so repeated runs with
    identical inputs or outputs remain distinct after deduplicating links.
    """
    if direction == "producer":
        links = """
            SELECT first_id, output_content_id AS content_id FROM items
            UNION
            SELECT i.first_id, e.dependency_id FROM items i
            JOIN snapshot_edges e ON e.owner_id=i.output_content_id
            WHERE e.role='terminal_interface'
        """
    elif direction == "consumer":
        links = """
            SELECT first_id, campaign_id AS content_id FROM stages
            UNION
            SELECT a.first_id, e.dependency_id FROM stages a
            JOIN snapshot_edges e ON e.owner_id=a.campaign_id
            WHERE a.stage='search' AND e.ordinal=a.case_ordinal
                AND e.role IN ('case_surface_a','case_surface_b')
            UNION
            SELECT a.first_id, j.value FROM stages a, json_each(a.sources) j
            WHERE a.stage!='search'
            UNION
            SELECT i.first_id, i.input_content_id FROM items i
            JOIN stages a USING(first_id)
            WHERE a.stage!='search' AND a.sources IS NULL
                AND (a.stage='energy' OR i.item_id=i.first_id)
        """
    else:
        raise ValueError("Expected 'producer' or 'consumer'.")
    return f"""
        WITH items AS (
            SELECT rowid AS item_id, input_content_id, output_content_id,
                   min(rowid) OVER stage_items AS first_id,
                   max(status='failed') OVER stage_items AS failed
            FROM campaign_checkpoints WHERE status!='not_run'
            WINDOW stage_items AS (PARTITION BY run_id, case_ordinal, stage)
        ), stages AS (
            SELECT i.first_id, r.campaign_id, c.stage, c.case_ordinal,
                   json_extract(c.diagnostics,'$.input_content_ids') AS sources,
                   json_object('operation','campaign.' || c.stage,
                       'attempt_id',c.run_id || '/' || c.case_ordinal || '/' || c.stage,
                       'status',CASE WHEN i.failed THEN 'failed' ELSE c.status END) AS payload
            FROM items i JOIN campaign_checkpoints c ON c.rowid=i.first_id
            JOIN campaign_runs r ON r.run_id=c.run_id
            WHERE i.item_id=i.first_id
        ), links AS ({links})
        SELECT links.content_id, stages.payload FROM links JOIN stages USING(first_id)
        WHERE links.content_id IS NOT NULL
    """


def _campaign_stages(conn: Any, content_id: str | None, direction: str):
    """Read each committed stage once, even when it has several output rows."""
    from itertools import groupby

    rows = conn.exec_driver_sql("""
        SELECT r.campaign_id, r.started_at, r.ended_at, c.*,
               t.dependency_id AS terminal_id
        FROM campaign_runs r JOIN campaign_checkpoints c ON c.run_id=r.run_id
        LEFT JOIN snapshot_edges t ON t.owner_id=c.output_content_id AND t.role='terminal_interface'
        WHERE c.status!='not_run'
        ORDER BY r.rowid,c.case_ordinal,c.rowid
    """)
    declarations = {}
    for key, group in groupby(
        rows, lambda row: (row.run_id, row.case_ordinal, row.stage)
    ):
        run, ordinal, stage = key
        items = list(group)
        first = items[0]
        cid = first.campaign_id
        if cid not in declarations:
            declarations[cid] = _metadata(
                conn,
                conn.exec_driver_sql(
                    "SELECT * FROM snapshots WHERE content_id=?", (cid,)
                ).one(),
            )
        declaration, edges = declarations[cid]
        case = declaration["cases"][ordinal]
        diagnostics = json.loads(first.diagnostics, object_pairs_hook=_strict_object)
        inputs = [dict(role="declaration", ordinal=0, content_id=cid)]
        if stage == "search":
            inputs.extend(
                dict(role=role, ordinal=index, content_id=dep)
                for role, index, dep in edges
                if role in ("case_surface_a", "case_surface_b") and index == ordinal
            )
        else:
            sources = diagnostics.get("input_content_ids")
            if sources is None:
                sources = (
                    [item.input_content_id for item in items]
                    if stage == "energy"
                    else [first.input_content_id]
                )
            inputs.extend(
                dict(role="input", ordinal=i, content_id=dep)
                for i, dep in enumerate(sources)
                if dep is not None
            )
        outputs = [
            dict(role=role, ordinal=item.item_ordinal, content_id=dep)
            for item in items
            for role, dep in (
                ("result", item.output_content_id),
                ("terminal_interface", item.terminal_id),
            )
            if dep is not None
        ]
        if content_id is not None:
            produced = direction != "downstream" and any(
                row["content_id"] == content_id for row in outputs
            )
            consumed = direction != "upstream" and any(
                row["content_id"] == content_id for row in inputs
            )
            if not (produced or consumed):
                continue
        yield dict(
            attempt_id=f"{run}/{ordinal}/{stage}",
            operation=f"campaign.{stage}",
            campaign=declaration["name"],
            case=case["name"],
            run_id=run,
            run_started_at=first.started_at,
            run_ended_at=first.ended_at,
            status="failed"
            if any(item.status == "failed" for item in items)
            else first.status,
            settings=case["effective_settings"],
            diagnostics=diagnostics,
            reused_from_run=diagnostics.get("reused_from_run"),
            inputs=tuple(inputs),
            outputs=tuple(outputs),
        )


def scientific_graph(conn: Any, root: str, direction: str) -> dict:
    """Walk each direction independently so a shared input never pulls in siblings."""
    if direction not in ("upstream", "downstream", "both"):
        raise ValueError("Expected direction 'upstream', 'downstream' or 'both'.")
    nodes = {}
    edges = set()
    sources = set()
    for way in ("upstream", "downstream"):
        if direction not in (way, "both"):
            continue
        forward = way == "upstream"
        column = "owner_id" if forward else "dependency_id"
        pending, visited = {root}, set()
        while pending:
            batch = tuple(pending.pop() for _ in range(min(256, len(pending))))
            visited.update(batch)
            marks = ",".join("?" for _ in batch)
            rows = conn.exec_driver_sql(
                f"SELECT e.owner_id,e.role,e.ordinal,e.dependency_id FROM snapshot_edges e "
                f"JOIN snapshots s ON s.content_id=e.owner_id WHERE e.{column} IN ({marks}) "
                "AND s.kind!='operation_attempt'",
                batch,
            )
            links = [tuple(row) for row in rows]
            if forward:
                # Explicitly saved builds need no observed call to identify
                # their exact membership in a retained search.
                for member, ordinal, search in conn.exec_driver_sql(
                    "SELECT m.dependency_id,m.ordinal,s.owner_id FROM snapshot_edges m "
                    "JOIN snapshot_edges s ON s.dependency_id=m.owner_id "
                    "WHERE m.role='candidate' AND s.role='candidate_collection' "
                    f"AND m.dependency_id IN ({marks})",
                    batch,
                ):
                    if search not in visited:
                        links.append((member, "source:search", ordinal, search))
            # Input and terminal structures are siblings in the result codec.
            # Connect them directly without visiting unrelated result inputs.
            endpoint = "o" if forward else "i"
            links.extend(
                (terminal, "relaxed_from", 0, source)
                for terminal, source in conn.exec_driver_sql(
                    "SELECT o.dependency_id,i.dependency_id FROM snapshot_edges i "
                    "JOIN snapshot_edges o ON o.owner_id=i.owner_id "
                    "WHERE i.role='input_interface' AND o.role='terminal_interface' "
                    f"AND {endpoint}.dependency_id IN ({marks}) AND o.dependency_id!=i.dependency_id",
                    batch,
                )
            )
            # An observed operation may connect two scientific objects that
            # are not codec dependencies (for instance the originating search).
            role = "output:%" if forward else "input:%"
            extra = "" if forward else " OR e.role LIKE 'source:%'"
            for event in conn.exec_driver_sql(
                f"SELECT * FROM snapshots WHERE kind='operation_attempt' AND content_id IN "
                f"(SELECT e.owner_id FROM snapshot_edges e WHERE e.dependency_id IN ({marks}) "
                f"AND (e.role LIKE ?{extra}))",
                (*batch, role),
            ):
                _, dependencies = _metadata(conn, event)
                for output_role, _, output in dependencies:
                    if output_role.startswith("output:"):
                        for input_role, ordinal, source in dependencies:
                            if (
                                input_role.startswith(("input:", "source:"))
                                and input_role != "source:reuse"
                                and source != output
                            ):
                                if (output if forward else source) in batch:
                                    links.append((output, input_role, ordinal, source))
            for link in links:
                edges.add(link)
                other = link[3] if forward else link[0]
                if forward and link[1].startswith("source:"):
                    sources.add(other)
                elif (
                    not forward
                    and link[1] == "candidate_collection"
                    and root != link[3]
                ):
                    # Encountering a population via one member must never
                    # follow builds originating from its other members.
                    sources.add(other)
                elif other not in visited:
                    pending.add(other)
            _add_nodes(conn, nodes, batch)
    # A search is context for a selected member. Expanding its entire
    # population here would make every sibling an input to that build.
    missing = tuple(sources - nodes.keys())
    for start in range(0, len(missing), 256):
        _add_nodes(conn, nodes, missing[start : start + 256])
    for owner, role, ordinal, dependency in sorted(edges):
        nodes[owner]["dependencies"].append((role, ordinal, dependency))
    return nodes


def _add_nodes(conn: Any, nodes: dict, batch: tuple) -> None:
    marks = ",".join("?" for _ in batch)
    for row in conn.exec_driver_sql(
        "SELECT s.content_id,s.kind,s.scientific_id,CASE WHEN typeof(s.payload)='text' "
        "THEN json_extract(s.payload,'$.status') END AS status,c.occurrence_id,c.rank "
        "FROM snapshots s LEFT JOIN candidate_occurrences c ON c.content_id=s.content_id "
        f"WHERE s.content_id IN ({marks})",
        batch,
    ):
        nodes[row.content_id] = dict(
            kind=row.kind,
            scientific_id=row.scientific_id,
            status=row.status,
            occurrence_id=row.occurrence_id,
            rank=row.rank,
            dependencies=[],
            names=[],
        )
    if not all(cid in nodes for cid in batch):
        raise SnapshotSchemaError("Scientific lineage contains a missing snapshot.")
    for name, cid in conn.exec_driver_sql(
        f"SELECT name,content_id FROM names WHERE content_id IN ({marks}) ORDER BY name",
        batch,
    ):
        nodes[cid]["names"].append(name)
