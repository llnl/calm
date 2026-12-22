"""Ordered membership snapshots and their provenance in a v3 project."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from itertools import islice
import zlib

from calm.project.storage import compact, discovery, history
from calm.project.storage.store import (
    SELECTION_KIND,
    SnapshotSchemaError,
    SnapshotStore,
    StoredSnapshot,
    _normalize,
)

# The alias may be absent for an unnamed search or one with several names.
Origin = tuple[str, str | None, int]


@dataclass(frozen=True, slots=True)
class Membership:
    family: str
    members: tuple[str, ...]
    origins: tuple[Origin | None, ...]
    dynamic: bool
    query_id: str | None = None
    previous_id: str | None = None

    def snapshot(self) -> StoredSnapshot:
        # A search can supply many members. Keep one edge per distinct
        # search binding and only two integers per position in the payload.
        searches = {}
        locations = []
        for origin in self.origins:
            if origin is None:
                locations.append(None)
            else:
                root, name, ordinal = origin
                locations.append(
                    (searches.setdefault((root, name), len(searches)), ordinal)
                )
        edges = [("member", i, cid) for i, cid in enumerate(self.members)]
        if self.previous_id is not None:
            edges.append(("source:previous", 0, self.previous_id))
        if self.query_id is not None:
            edges.append(("source:query", 0, self.query_id))
        edges.extend(("source:search", i, root) for (root, _), i in searches.items())
        return StoredSnapshot(
            SELECTION_KIND,
            dict(
                version=1,
                family=self.family,
                count=len(self.members),
                dynamic=self.dynamic,
                search_names=[name for _, name in searches],
                locations=locations,
            ),
            dependencies=tuple(edges),
        )


def read(conn, cid: str) -> Membership:
    """Check the ordered links without decoding members, searches or prior revisions."""
    row = conn.exec_driver_sql(
        "SELECT * FROM snapshots WHERE content_id=? AND kind=?", (cid, SELECTION_KIND)
    ).first()
    if row is None or row.scientific_id is not None:
        raise SnapshotSchemaError("Missing or invalid selection snapshot.")
    return decode_membership(*history._metadata(conn, row))


def decode_membership(payload: dict, edges: tuple) -> Membership:
    """Validate authenticated membership before display or export."""
    try:
        if (
            set(payload)
            != {"version", "family", "count", "dynamic", "search_names", "locations"}
            or type(payload["version"]) is not int
            or payload["version"] != 1
            or type(payload["count"]) is not int
            or payload["count"] < 0
            or type(payload["dynamic"]) is not bool
            or payload["family"] not in discovery.KINDS
        ):
            raise ValueError("Invalid selection metadata or version.")
        n = payload["count"]
        members = tuple(child for role, _, child in edges if role == "member")
        if len(members) != n:
            raise ValueError("Invalid selection length.")
        refs = {(role, i): child for role, i, child in edges if role != "member"}
        previous = refs.get(("source:previous", 0))
        query = refs.get(("source:query", 0))
        if (payload["dynamic"] and not query) or (previous and not payload["dynamic"]):
            raise ValueError("Invalid selection history.")
        locations, names = payload["locations"], payload["search_names"]
        if (
            not isinstance(locations, list)
            or not isinstance(names, list)
            or len(locations) != (n if payload["family"] == "candidates" else 0)
        ):
            raise ValueError("Invalid selection locations.")
        origins = []
        for loc in locations:
            if loc is None:
                origins.append(None)
            else:
                idx, ordinal = loc
                if (
                    type(idx) is not int
                    or type(ordinal) is not int
                    or min(idx, ordinal) < 0
                ):
                    raise ValueError("Invalid selection position.")
                origins.append((refs["source:search", idx], names[idx], ordinal))
        result = Membership(
            payload["family"],
            members,
            tuple(origins),
            payload["dynamic"],
            query,
            previous,
        )
        canonical = result.snapshot()
        if (
            canonical.dependencies != edges
            or canonical.payload["search_names"] != names
        ):
            raise ValueError("Invalid selection dependencies.")
        return result
    except (IndexError, KeyError, TypeError, ValueError) as exc:
        raise SnapshotSchemaError(f"Invalid selection: {exc}") from exc


def _origins(conn, ids):
    """Look up retained search contexts for a batch of exact candidate IDs."""
    sources = {}
    for cid, root, ordinal, name in discovery._records(
        conn,
        """
        SELECT m.dependency_id,h.owner_id,m.ordinal,
            (SELECT CASE WHEN count(*)=1 THEN min(name) END FROM names WHERE content_id=h.owner_id)
        FROM snapshot_edges m
        JOIN snapshot_edges h ON h.dependency_id=m.owner_id
        WHERE h.role='candidate_collection' AND m.role='candidate' AND m.dependency_id""",
        set(ids),
    ):
        if cid in sources:
            raise ValueError(
                "Multiple search sources. Scope the selection to one search."
            )
        sources[cid] = (root, name, ordinal)
    return sources


def _check_members(conn, family, members, origins):
    """Check local evidence in batches, including each touched search membership block."""

    @lru_cache(maxsize=16)
    def header(root, name):
        if (
            name is not None
            and SnapshotStore.resolve_name(conn, name, verify=False)["content_id"]
            != root
        ):
            raise ValueError("Selected search has changed.")
        return compact.membership(conn, name, root)

    @lru_cache(maxsize=32)
    def page(root, name, index):
        return compact.member_page(conn, root, header(root, name), index)

    for start in range(0, len(members), compact.WIDTH):
        ids = members[start : start + compact.WIDTH]
        found = {
            cid: (kind, sid)
            for cid, kind, sid in discovery._records(
                conn,
                "SELECT content_id, kind, scientific_id FROM snapshots WHERE content_id",
                set(ids),
            )
        }
        for position, cid in enumerate(ids, start):
            if cid not in found or found[cid][0] not in discovery.KINDS[family]:
                raise SnapshotSchemaError(
                    f"Missing or incompatible member at position {position}."
                )
            if not origins or origins[position] is None:
                continue
            root, name, ordinal = origins[position]
            try:
                block, offset = divmod(ordinal, compact.WIDTH)
                if ordinal < 0 or page(root, name, block)[offset] != (
                    cid,
                    found[cid][1],
                ):
                    raise ValueError("Selected occurrence changed.")
            except (ValueError, TypeError, KeyError, IndexError, zlib.error) as exc:
                raise SnapshotSchemaError(
                    f"Invalid search membership at position {position}: {exc}"
                ) from exc


def _verify_filter_inputs(conn, query: discovery.Query, root: str | None) -> None:
    """Verify only projected columns that can affect candidate membership or order."""

    def predicate_fields(term):
        if term[0] in ("and", "or", "not"):
            for child in term[1:]:
                yield from predicate_fields(child)
        else:
            yield term[0]

    fields = set(query.groups)
    fields.update(key for key, _ in query.ordering)
    fields.update(key for term in query.predicates for key in predicate_fields(term))
    if query.aggregate:
        fields.add(query.aggregate[0])
    strain = bool(fields.intersection(("strain", "max_principal_strain")))
    context = bool(fields.intersection(("rank", "score", "occurrence_id", "buildable")))
    if strain or context:
        try:
            compact.verify_candidate_index(conn, root, strain=strain, context=context)
        except (ValueError, TypeError, KeyError, IndexError, zlib.error) as exc:
            raise SnapshotSchemaError(f"Invalid selection inputs: {exc}") from exc


def from_query(conn, query: discovery.Query, dynamic: bool, previous_id=None):
    """Evaluate the entire ordered query once. Keep only exact references."""
    record = query.snapshot(conn)
    rows, root = query.select(conn, stream=True)
    members = []
    origins = []
    with rows:
        if query.family == "candidates":
            _verify_filter_inputs(conn, query, root)
        while batch := list(islice(rows, compact.WIDTH)):
            for row in batch:
                if row.content_id is None or row.variants != 1:
                    raise ValueError(
                        f"Multiple saved variants at position {len(members)}. Use inventory.expand(entry) to choose one or request occurrences=True."
                    )
                members.append(row.content_id)
            if query.family == "candidates":
                if root:
                    origins.extend((root, query.search, row.ordinal) for row in batch)
                else:
                    sources = _origins(conn, (row.content_id for row in batch))
                    origins.extend(sources.get(row.content_id) for row in batch)
    _check_members(conn, query.family, members, origins)
    return Membership(
        query.family,
        tuple(members),
        tuple(origins),
        dynamic,
        _normalize(record)[2],
        previous_id,
    ), record


def from_rows(conn, family, rows):
    """Freeze only supplied positions. An exact choice can predate later appends."""
    members = []
    origins = []
    for position, row in enumerate(rows):
        if row.kind not in discovery.KINDS[family]:
            raise ValueError("Choose rows from one inventory family.")
        if row.content_id is None or row.variants != 1:
            raise ValueError(
                f"Multiple saved variants at position {position}. Use inventory.expand(entry) to choose an exact row."
            )
        members.append(row.content_id)
        if family == "candidates":
            origins.append(
                None
                if row._search_id is None
                else (row._search_id, row.search, row.ordinal)
            )
    _check_members(conn, family, members, origins)
    return Membership(family, tuple(members), tuple(origins), False)


def write(
    store: SnapshotStore,
    name: str,
    membership: Membership,
    query: StoredSnapshot | None,
    generation: tuple,
) -> str:
    """Commit the definition, frozen positions and immutable name together."""
    record = membership.snapshot()
    prepared = _normalize(record)
    with store._writer() as conn:
        if discovery.generation(conn) != generation:
            raise SnapshotSchemaError(
                "Stale inventory. Refresh the inventory before saving the selection."
            )
        with store._publication(conn) as publish:
            if query is not None:
                publish(query, *_normalize(query))
            publish(record, *prepared)
        store._bind_name(conn, prepared[2], name)
    return prepared[2]
