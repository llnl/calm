"""Read-only inventories over the existing v3 snapshot and occurrence indexes."""

from __future__ import annotations

import json
import zlib
from dataclasses import asdict, dataclass, fields, replace
from typing import Any

from calm.project.storage import characterization, compact, comparisons, filters, history
from calm.project.storage.store import (
    QUERY_KIND,
    RETIRED_KIND,
    SELECTION_KIND,
    SnapshotSchemaError,
    SnapshotStore,
    StoredSnapshot,
)

KINDS = {
    "materials": ("material",),
    "surfaces": ("surface",),
    "searches": (compact.SEARCH,),
    "candidates": (compact.CANDIDATE,),
    "structures": ("interface",),
    "results": (
        "bulk_optimization_result",
        "strain_partition_scan",
        "registry_search_result",
        "relaxation_result",
        "energy_result",
        "strain_scan_raw_energy",
        "reference_energy_set",
        "interfacial_energy_result",
    ),
    "datasets": ("dataset_declaration",),
    "campaigns": ("campaign_declaration",),
}


def summary(conn: Any) -> dict:
    """Count scientific identities, falling back to exact evidence where needed."""
    counts = dict(
        conn.exec_driver_sql(
            "SELECT kind,count(DISTINCT coalesce(scientific_id,content_id)) "
            "FROM snapshots GROUP BY kind"
        ).all()
    )
    totals = {
        key: sum(counts.get(kind, 0) for kind in kinds) for key, kinds in KINDS.items()
    }
    totals["queries"] = conn.exec_driver_sql(
        "SELECT count(DISTINCT n.content_id) FROM names n JOIN snapshots s USING(content_id) WHERE s.kind=?",
        (QUERY_KIND,),
    ).scalar_one()
    totals["selections"] = counts.get(SELECTION_KIND, 0)
    totals["candidate_occurrences"] = conn.exec_driver_sql(
        "SELECT count(DISTINCT occurrence_id) FROM candidate_occurrences"
    ).scalar_one()
    totals["names"] = conn.exec_driver_sql(
        "SELECT count(*) FROM names JOIN snapshots USING(content_id) WHERE kind!=?",
        (RETIRED_KIND,),
    ).scalar_one()
    totals["attempts"] = dict(
        conn.exec_driver_sql(
            "SELECT json_extract(payload,'$.status'), count(*) FROM snapshots "
            "WHERE kind='operation_attempt' GROUP BY 1 ORDER BY 1"
        ).all()
    )
    totals["campaign_runs"] = dict(
        conn.exec_driver_sql(
            "SELECT status,count(*) FROM campaign_runs GROUP BY status ORDER BY status"
        ).all()
    )
    return totals


def generation(conn: Any) -> tuple:
    # Maxima catch appends. Cleanup changes the transactionally stored counter
    # even when deleting interior rows or reusing the previous highest rowid.
    return tuple(
        conn.exec_driver_sql(
            "SELECT (SELECT max(rowid) FROM snapshots), (SELECT max(rowid) FROM names), "
            "(SELECT max(rowid) FROM campaign_checkpoints), (SELECT user_version FROM pragma_user_version)"
        ).one()
    )


def _named(conn: Any, name: str, kind: str) -> str:
    binding, actual = SnapshotStore.name_binding(conn, name)
    if actual != kind:
        raise TypeError(f"{name!r} is a {actual}, expected {kind}.")
    return binding["content_id"]


def campaign_window(conn: Any, name: str, offset: int, limit: int):
    """Read one latest-attempt window without materializing scientific results."""
    cid = _named(conn, name, "campaign_declaration")
    run = conn.exec_driver_sql(
        "SELECT run_id, status FROM campaign_runs WHERE campaign_id=? ORDER BY attempt DESC LIMIT 1",
        (cid,),
    ).first()
    if run is None:
        raise ValueError(f"Campaign {name!r} has no recorded attempts.")
    settings, total = conn.exec_driver_sql(
        "SELECT json_extract(payload,'$.settings'), json_array_length(payload,'$.cases') "
        "FROM snapshots WHERE content_id=?", (cid,),
    ).one()
    cases = conn.exec_driver_sql(
        "WITH RECURSIVE ordinals(i) AS (SELECT ? WHERE ? < ? "
        "UNION ALL SELECT i+1 FROM ordinals WHERE i+1 < ?) "
        "SELECT json_extract(s.payload,'$.cases[' || i || '].name') "
        "FROM snapshots s, ordinals WHERE s.content_id=? ORDER BY i",
        (offset, offset, total, min(total, offset + limit), cid),
    ).scalars().all()
    checkpoints = conn.exec_driver_sql(
        "SELECT DISTINCT case_ordinal,stage,status,output_content_id IS NOT NULL "
        "FROM campaign_checkpoints WHERE run_id=? AND case_ordinal>=? AND case_ordinal<?",
        (run.run_id, offset, min(total, offset + limit)),
    )
    grouped = {}
    for ordinal, stage, status, output in checkpoints:
        grouped.setdefault((ordinal, stage), []).append((status, bool(output)))
    return run, json.loads(settings), total, cases, grouped


@dataclass(frozen=True)
class Query:
    family: str
    visibility: str = "all"
    study: str | None = None
    search: str | None = None
    search_id: str | None = None
    parent_kind: str | None = None
    parent_name: str | None = None
    parent_id: str | None = None
    stage: str | None = None
    miller: tuple[int, int, int] | None = None
    termination_top: str | None = None
    termination_bottom: str | None = None
    exact: bool = False
    identity: tuple[str, str] | None = None

    predicates: tuple = ()
    ordering: tuple[tuple[str, bool], ...] = ()
    groups: tuple[str, ...] = ()
    aggregate: tuple[str, str] | None = None
    maximum: int | None = None
    across_groups: bool = False

    def __post_init__(self):
        if self.family not in KINDS:
            raise ValueError("Unknown inventory family.")
        filters.compile_filters(self, {})

        if self.visibility not in ("all", "named", "unnamed"):
            raise ValueError("visibility must be 'all', 'named' or 'unnamed'.")
        for value in (self.termination_top, self.termination_bottom):
            if value is not None and not isinstance(value, str):
                raise TypeError("Termination labels must be strings.")
        if self.stage is not None and self.stage not in ("built", "relaxed"):
            raise ValueError("stage must be 'built' or 'relaxed'.")
        if self.miller is not None and (
            not isinstance(self.miller, tuple)
            or len(self.miller) != 3
            or any(type(i) is not int for i in self.miller)
        ):
            raise ValueError("miller must be a tuple of three integer indices.")
        if type(self.exact) is not bool:
            raise TypeError("occurrences must be a boolean.")

    def definition(self) -> dict:
        """Return JSON data only. No connection, generation or materialized rows."""
        return {"version": 1, "parameters": asdict(self)}

    @classmethod
    def from_definition(cls, data: dict) -> Query:
        """Validate the version and recreate the same typed filter and ordering rules."""
        if (
            set(data) != {"version", "parameters"}
            or type(data["version"]) is not int
            or data["version"] != 1
        ):
            raise ValueError("Unsupported inventory query version.")
        params = data["parameters"]
        if not isinstance(params, dict) or set(params) != {
            item.name for item in fields(cls)
        }:
            raise ValueError("Invalid inventory query parameters.")
        for key in ("predicates", "ordering", "groups"):
            if not isinstance(params[key], (tuple, list)):
                raise ValueError(f"Invalid query {key}.")
        query = cls(**{key: filters.immutable(value) for key, value in params.items()})
        if len(set(query.groups)) != len(query.groups):
            raise ValueError("Duplicate query grouping fields.")
        for name in ("study", "search", "search_id", "parent_name", "parent_id"):
            value = getattr(query, name)
            if value is not None and (not isinstance(value, str) or not value):
                raise ValueError(f"Invalid query {name}.")
        if query.family != "candidates" and (query.search or query.search_id):
            raise ValueError("Only candidate queries have a search scope.")
        if query.family != "surfaces" and any(
            x is not None
            for x in (query.miller, query.termination_top, query.termination_bottom)
        ):
            raise ValueError("Invalid surface query scope.")
        if query.stage is not None and query.family != "structures":
            raise ValueError("Only structure queries have a stage.")
        parent_count = int(query.parent_id is not None) + int(
            query.parent_name is not None
        )
        if parent_count != int(query.parent_kind is not None):
            raise ValueError("Invalid parent query scope.")
        if query.parent_kind is not None and query.parent_kind != {
            "surfaces": "material",
            "searches": "surface",
            "structures": "surface",
        }.get(query.family):
            raise ValueError("Invalid parent query scope.")
        if query.identity is not None and (
            not query.exact
            or not isinstance(query.identity, tuple)
            or len(query.identity) != 2
            or query.identity[0] not in KINDS[query.family]
            or not isinstance(query.identity[1], str)
        ):
            raise ValueError("Invalid expanded query scope.")
        if query.family != "candidates" and query.exact and query.identity is None:
            raise ValueError("Only candidate queries can request all occurrences.")
        return query

    def _bindings(self, conn, params):
        """Resolve explicit inputs only. A name comparison remains a dynamic filter."""
        edges = []
        for role, name, cid, kind in (
            ("study", self.study, None, "campaign_declaration"),
            ("parent", self.parent_name, self.parent_id, self.parent_kind),
            ("search", self.search, self.search_id, compact.SEARCH),
        ):
            if name is not None:
                resolved = _named(conn, name, kind)
                if cid is not None and cid != resolved:
                    raise SnapshotSchemaError(f"Selected {role} has changed.")
                cid = resolved
            elif cid is not None:
                actual = conn.exec_driver_sql(
                    "SELECT kind FROM snapshots WHERE content_id=?", (cid,)
                ).scalar_one_or_none()
                if actual != kind:
                    raise SnapshotSchemaError(f"Missing or invalid query {role}.")
            if cid is not None:
                params[role] = cid
                edges.append((role, 0, cid))
        related = 0
        for key, value in params.items():
            if isinstance(value, filters.RelatedName):
                cid = (
                    _named(conn, value.name, "campaign_declaration")
                    if value.campaign
                    else SnapshotStore.resolve_name(conn, value.name)["content_id"]
                )
                params[key] = cid
                edges.append(("related", related, cid))
                related += 1
        return tuple(sorted(edges))

    def snapshot(self, conn) -> StoredSnapshot:
        """Retain exact scope dependencies without executing or saving the result set."""
        params = {}
        filters.compile_filters(self, params)
        return StoredSnapshot(
            QUERY_KIND, self.definition(), dependencies=self._bindings(conn, params)
        )

    def expanded(self, kind: str, scientific_id: str) -> Query:
        return replace(
            self,
            exact=True,
            predicates=filters.occurrence_terms(self),
            identity=(kind, scientific_id),
            maximum=None,
            ordering=(),
            groups=(),
            across_groups=False,
        )

    def select(
        self,
        conn: Any,
        *,
        offset: int = 0,
        limit: int | None = None,
        stream: bool = False,
    ):
        """Group before paging. Alias names never multiply occurrences."""
        if stream:
            limit = 2**63 - 1
        kinds = KINDS[self.family]
        params = {f"kind{i}": kind for i, kind in enumerate(kinds)}
        conditions = [f"s.kind IN ({','.join(':' + key for key in params)})"]
        join = ""
        fields, predicates, having = filters.compile_filters(self, params)
        self._bindings(conn, params)
        conditions.extend(predicates)
        advanced = bool(
            self.predicates
            or self.ordering
            or self.groups
            or self.aggregate
            or self.maximum
        )
        if advanced:
            filters.register_functions(conn)
        if self.study is not None:
            conditions.append(f"s.content_id IN ({filters.study_members(':study')})")
        if self.parent_kind is not None:
            kind = self.parent_kind
            roles = (
                "('material')" if kind == "material" else "('surface_a','surface_b')"
            )
            conditions.append(f"""s.content_id IN (
                SELECT owner_id FROM snapshot_edges WHERE dependency_id=:parent AND role IN {roles}
            )""")
        for key, path in (
            ("stage", "stage"),
            ("termination_top", "termination_top"),
            ("termination_bottom", "termination_bottom"),
            ("miller", "miller.values"),
        ):
            value = getattr(self, key)
            if value is not None:
                params[key] = (
                    json.dumps(value, separators=(",", ":"))
                    if key == "miller"
                    else value
                )
                conditions.append(f"json_extract(s.payload,'$.{path}')=:{key}")
        if self.visibility != "all":
            named = "EXISTS (SELECT 1 FROM names n WHERE n.content_id=s.content_id)"
            conditions.append(named if self.visibility == "named" else "NOT " + named)
        if self.identity is not None:
            params["type"], params["identity"] = self.identity
            conditions.append("s.kind=:type AND s.scientific_id=:identity")
        ordinal = "NULL"
        root = params.get("search")
        if root is not None:
            try:
                headers = compact.membership(conn, self.search, root)
            except (TypeError, ValueError, IndexError, KeyError, zlib.error) as exc:
                raise SnapshotSchemaError(f"Invalid search header: {exc}") from exc
            params["collection"] = headers[0]
            expected = headers[2]["member_count"]
            # An unfiltered page can seek directly to the requested ordinal.
            # Validate that span alone. A filtered view must check the
            # population before filtering can hide a missing target.
            seek = (
                not stream
                and not advanced
                and limit is not None
                and self.study is None
                and self.visibility == "all"
                and self.identity is None
            )
            if seek:
                params["start"] = offset
                conditions.append("m.ordinal >= :start")
                offset = 0
            else:
                total, valid, projected = conn.exec_driver_sql(
                    """SELECT count(*), count(s.content_id), count(c.content_id) FROM snapshot_edges e
                    LEFT JOIN snapshots s ON s.content_id=e.dependency_id AND s.kind='interface_candidate'
                    LEFT JOIN candidate_occurrences c ON c.content_id=s.content_id
                    WHERE e.owner_id=? AND e.role='candidate'""",
                    (headers[0],),
                ).one()
                if total != expected or valid != expected or projected != expected:
                    raise SnapshotSchemaError(
                        "Stored candidate count disagrees with the search."
                    )
                if (
                    not advanced
                    and limit is None
                    and self.study is None
                    and self.visibility == "all"
                    and self.identity is None
                ):
                    return total
            join = """JOIN snapshot_edges m ON m.dependency_id=s.content_id AND m.role='candidate'
                AND m.owner_id=:collection"""
            ordinal = "m.ordinal"
        grouped = not (
            self.exact
            or root is not None
            or self.family in ("results", "datasets", "campaigns")
        )
        group = " GROUP BY s.scientific_id" if grouped else ""
        if grouped and having:
            group += " HAVING " + " AND ".join(having)
        index = (
            " INDEXED BY snapshot_science"
            if grouped and self.family == "candidates"
            else ""
        )
        if self.family == "candidates" and advanced:
            if (
                root is None
                and conn.exec_driver_sql(
                    """SELECT 1 FROM snapshots s LEFT JOIN candidate_occurrences c USING(content_id)
                WHERE s.kind='interface_candidate' AND c.content_id IS NULL LIMIT 1"""
                ).first()
            ):
                raise SnapshotSchemaError("Missing candidate occurrence projection.")
            join += " JOIN candidate_occurrences c ON c.content_id=s.content_id"
        if self.family == "results" and advanced:
            join += comparisons.result_source()
        if grouped and limit is not None:
            join += " LEFT JOIN names a ON a.content_id=s.content_id"
        source = (
            f" FROM snapshots s{index} {join} WHERE {' AND '.join(conditions)}{group}"
        )
        if limit is None:
            cap = ""
            if self.maximum is not None:
                params["cap"] = self.maximum
                cap = " LIMIT :cap"
            return conn.exec_driver_sql(
                f"SELECT count(*) FROM (SELECT 1{source}{cap})", params
            ).scalar_one()
        if self.maximum is not None:
            limit = max(0, min(limit, self.maximum - offset))
        # Aliases never multiply counts or affect extrema. Do not select
        # a representative for a group with several exact variants.
        if grouped:
            base = """CASE WHEN count(DISTINCT s.content_id)=1 THEN min(s.content_id) END AS content_id,
                        count(DISTINCT s.content_id) AS variants, json_group_array(a.name) AS aliases"""
        else:
            base = """s.content_id, 1 AS variants,
                (SELECT json_group_array(name) FROM names WHERE content_id=s.content_id) AS aliases"""
        select = f"SELECT s.kind,s.scientific_id,{base},{ordinal} AS ordinal"
        if grouped and self.family == "candidates" and advanced:
            select += """, CASE WHEN min(c.strain)=max(c.strain) THEN min(c.strain) END AS strain,
                    CASE WHEN min(c.buildable)=max(c.buildable) THEN min(c.buildable) END AS buildable"""
        if grouped and self.aggregate:
            key, op = self.aggregate
            select += f", {op}({fields[key].sql}) AS aggregate_value"
        order = (
            "m.ordinal"
            if root
            else ("s.scientific_id" if grouped else "s.scientific_id,s.content_id")
        )
        if self.ordering or self.groups:
            select, order = self._ordered(select, source, fields, grouped, root)
            source = ""
        result = conn.exec_driver_sql(
            f"{select}{source} ORDER BY {order} LIMIT :limit OFFSET :offset",
            dict(params, limit=limit, offset=offset),
        )
        if stream:
            # Selection capture validates search membership alongside unscoped
            # occurrences and handpicked rows, in the same read transaction.
            return result, root
        rows = result.all()
        if root is not None:
            if seek:
                start = params["start"]
                if [r.ordinal for r in rows] != list(
                    range(start, min(start + limit, expected))
                ):
                    raise SnapshotSchemaError(
                        "Incomplete or redirected candidate page."
                    )
            pages = {}
            try:
                for row in rows:
                    index, pos = divmod(row.ordinal, compact.WIDTH)
                    if index not in pages:
                        pages[index] = compact.member_page(conn, root, headers, index)
                    if pages[index][pos] != (row.content_id, row.scientific_id):
                        raise ValueError("Selected search member changed.")
            except (TypeError, ValueError, IndexError, KeyError, zlib.error) as exc:
                raise SnapshotSchemaError(f"Invalid search membership: {exc}") from exc
        return rows, root

    def _ordered(self, select, source, fields, grouped, root):
        """Order and count groups over the filtered population, before paging."""
        keys = dict.fromkeys((*self.groups, *(key for key, _ in self.ordering)))
        projection = {}
        for i, key in enumerate(keys):
            expr = fields[key].sql
            if grouped:
                if self.aggregate and key == self.aggregate[0]:
                    expr = f"{self.aggregate[1]}({expr})"
                else:
                    expr = f"CASE WHEN min({expr})=max({expr}) THEN min({expr}) END"
            projection[key] = f"sort_{i}"
            select += f", {expr} AS sort_{i}"
        groups = [projection[key] for key in self.groups]
        energies = [
            projection[key] for key, _ in self.ordering if key in filters.ENERGIES
        ]
        if energies and not self.across_groups:
            select += (
                ", "
                + comparisons.result_fields()["comparison_group"]
                + " AS compatibility"
            )
            groups.append("compatibility")
        window = ""
        if groups:
            window = f", count(*) OVER (PARTITION BY {','.join(groups)}) AS group_size"
        order = [f"{projection[key]} NULLS LAST" for key in self.groups]
        if energies and not self.across_groups:
            order.extend((f"{energies[0]} IS NULL", "compatibility NULLS LAST"))
        order.extend(
            f"{projection[key]} {'DESC' if desc else 'ASC'} NULLS LAST"
            for key, desc in self.ordering
        )
        order.append("ordinal" if root else "scientific_id, content_id")
        return f"SELECT *{window} FROM ({select}{source})", ",".join(order)


def read_query(conn, content_id: str) -> Query:
    """Verify the definition and direct edges without reading any search population."""
    row = conn.exec_driver_sql(
        "SELECT * FROM snapshots WHERE content_id=? AND kind=?",
        (content_id, QUERY_KIND),
    ).one()
    payload, edges = history._metadata(conn, row)
    try:
        query = Query.from_definition(payload)
        if row.scientific_id is not None or query.snapshot(conn).dependencies != edges:
            raise ValueError("Query scope differs from its saved inputs.")
    except (TypeError, ValueError, KeyError) as exc:
        raise SnapshotSchemaError(f"Invalid saved query: {exc}") from exc
    return query


def _records(conn: Any, sql: str, ids: set[str]):
    if ids:
        marks = ",".join("?" for _ in ids)
        yield from conn.exec_driver_sql(sql + f" IN ({marks})", tuple(ids))


def _geometry(conn: Any, details: dict[str, dict], family: str) -> None:
    """Project only the ordered faces and bulk formulas needed by this page."""
    pairs = {}
    surfaces = set(details) if family == "surfaces" else set()
    if family not in ("materials", "surfaces"):
        for owner, role, surface in _records(
            conn,
            """
            SELECT owner_id,role,dependency_id FROM snapshot_edges
            WHERE role IN ('surface_a','surface_b') AND owner_id""",
            set(details),
        ):
            surfaces.add(surface)
            pairs[owner, role[-1]] = surface
    material_ids = set(details) if family == "materials" else set()
    faces = {}
    for row in _records(
        conn,
        """
            SELECT s.content_id, e.dependency_id, json_extract(s.payload, '$.miller.values'),
                   json_extract(s.payload,'$.termination_top'), json_extract(s.payload,'$.termination_bottom'),
                   json_extract(s.payload,'$.termination_shift'), json_extract(s.payload,'$.layers')
            FROM snapshots s JOIN snapshot_edges e ON e.owner_id=s.content_id
            WHERE s.kind='surface' AND e.role='material' AND s.content_id""",
        surfaces,
    ):
        cid, material, miller, top, bottom, shift, layers = row
        faces[cid] = (
            material,
            dict(
                miller=tuple(json.loads(miller)),
                termination_top=top,
                termination_bottom=bottom,
                termination_shift=shift,
                layers=layers,
            ),
        )
        material_ids.add(material)
    materials = {}
    for cid, numbers, state in _records(
        conn,
        """
            SELECT content_id,json_extract(payload,'$.structure.atomic_numbers.values'),
                   json_extract(payload,'$.state') FROM snapshots WHERE kind='material' AND content_id""",
        material_ids,
    ):
        materials[cid] = dict(formula=filters.formula(numbers), state=state)
    for cid, item in details.items():
        if family == "materials":
            item.update(materials[cid])
        elif family == "surfaces":
            material, face = faces[cid]
            item.update(face, formula=materials[material]["formula"])
        else:
            for side, contact in (("a", "top"), ("b", "bottom")):
                material, face = faces[pairs[cid, side]]
                item[f"formula_{side}"] = materials[material]["formula"]
                item[f"miller_{side}"] = face["miller"]
                item[f"termination_{side}"] = face[f"termination_{contact}"]
                item[f"shift_{side}"] = face["termination_shift"]


def _studies(conn: Any, roots: set[str]) -> dict[str, tuple[str, ...]]:
    """Find campaign aliases for both supplied and computed searches."""
    names = {}
    for sql in (
        """SELECT e.dependency_id,n.name FROM snapshot_edges e JOIN names n ON n.content_id=e.owner_id
           WHERE e.role='case_initial_search' AND e.dependency_id""",
        """SELECT c.output_content_id,n.name FROM campaign_checkpoints c
           JOIN campaign_runs r USING(run_id) JOIN names n ON n.content_id=r.campaign_id
           WHERE c.stage='search' AND c.output_content_id""",
    ):
        for root, name in _records(conn, sql, roots):
            names.setdefault(root, set()).add(name)
    return {root: tuple(sorted(values)) for root, values in names.items()}


def project_page(
    conn: Any, family: str, rows: list, *, plot: bool = False
) -> dict[str, dict]:
    """Read scalar metadata in bounded batches, never reconstruct scientific objects."""
    details = {row.content_id: {} for row in rows if row.content_id is not None}
    ids = set(details)
    if not ids:
        return details
    try:
        if family in ("materials", "surfaces", "searches", "candidates", "structures"):
            _geometry(conn, details, family)
            characterization.project_page(conn, family, details)
        if family == "candidates":
            for cid, occurrence, rank, buildable, strain, score, payload in _records(
                conn,
                """
                    SELECT c.content_id,c.occurrence_id,c.rank,c.buildable,c.strain,c.score,s.payload FROM candidate_occurrences c JOIN snapshots s USING(content_id)
                    WHERE c.content_id""",
                ids,
            ):
                body, _ = compact._header(compact.CANDIDATE, payload)
                origin = body["origin"]
                if (
                    body["rank"],
                    body["occurrence_id"],
                    origin["score"],
                    body["context"]["buildable"],
                ) != (rank, occurrence, score, buildable):
                    raise ValueError("Candidate projection disagrees with occurrence.")
                details[cid].update(
                    occurrence_id=occurrence,
                    rank=rank,
                    buildable=bool(buildable),
                    strain=strain,
                    score=score,
                    is_pareto=origin["is_pareto"],
                    pareto_rank=origin["pareto_rank"],
                )
                if plot:
                    details[cid]["search_request_id"] = body["search_request_id"]
                    details[cid]["population_digest"] = origin["population_digest"]
            if plot:
                for block in _records(
                    conn,
                    """SELECT c.content_id,c.recipe,b.version,b.kind,b.data
                       FROM candidate_occurrences c LEFT JOIN snapshot_blocks b ON b.digest=c.recipe
                       WHERE c.content_id""",
                    ids,
                ):
                    binary = compact._verify_block(block, block.recipe, "recipe")
                    item = details[block.content_id]
                    if (
                        max(map(abs, compact._NUMBERS.unpack_from(binary)[-2:]))
                        != item["strain"]
                    ):
                        raise ValueError(
                            "Plotted strain disagrees with the stored recipe."
                        )
                    recipe = json.loads(binary[compact._NUMBERS.size :])
                    item.update(
                        n_atoms_estimate=recipe["n_atoms_estimate"],
                        d_cell=recipe["metrics"]["d_cell"],
                    )
            # A candidate can also be saved without its originating search.
            # Include the retained search context only when it exists.
            for cid, root, ordinal, names in _records(
                conn,
                """
                    SELECT m.dependency_id,h.owner_id,m.ordinal,
                        (SELECT json_group_array(name) FROM names WHERE content_id=h.owner_id)
                    FROM snapshot_edges m JOIN snapshot_edges h ON h.dependency_id=m.owner_id
                    WHERE h.role='candidate_collection' AND m.role='candidate' AND m.dependency_id""",
                ids,
            ):
                details[cid].setdefault("origins", []).append(
                    (root, ordinal, tuple(sorted(json.loads(names))))
                )
            roots = {
                root
                for item in details.values()
                for root, _, _ in item.get("origins", ())
            }
            studies = _studies(conn, roots)
            for item in details.values():
                item["origins"] = tuple(
                    (root, ordinal, aliases, studies.get(root, ()))
                    for root, ordinal, aliases in item.get("origins", ())
                )
            if any("occurrence_id" not in item for item in details.values()):
                raise ValueError("Missing retained candidate.")
        elif family == "searches":
            studies = _studies(conn, ids)
            for cid, payload in _records(
                conn, "SELECT content_id,payload FROM snapshots WHERE content_id", ids
            ):
                header, _ = compact._header(compact.SEARCH, payload)
                details[cid].update(
                    n_admitted=header["n_admitted"],
                    n_retained=header["member_count"],
                    studies=studies.get(cid, ()),
                )
        elif family == "results":
            projection = ", ".join(
                f"{expr} AS {key}" for key, expr in comparisons.result_fields().items()
            )
            fields = filters.fields_for(family)
            for key in ("retention", "has_forces", "has_stress", "history_steps"):
                projection += f", {fields[key].sql} AS {key}"
            for row in _records(
                conn,
                f"""
                SELECT s.content_id, json_extract(s.payload,'$.status') AS status,
                     json_extract(s.payload,'$.converged') AS converged,
                     json_extract(s.payload,'$.retained.energy_eV') AS final_energy_eV, {projection}
                FROM snapshots s {comparisons.result_source()} WHERE s.content_id""",
                ids,
            ):
                item = details[row.content_id]
                item.update(
                    status=row.status,
                    retention=row.retention,
                    has_forces=fields["has_forces"].display(row.has_forces),
                    has_stress=fields["has_stress"].display(row.has_stress),
                    history_steps=row.history_steps,
                    final_energy_eV=row.final_energy_eV,
                    converged=None if row.converged is None else bool(row.converged),
                    quantity=row.quantity,
                    unit=row.unit,
                    total_energy_eV=row.total_energy_eV,
                    value_J_per_m2=row.value_J_per_m2,
                    comparison_group=None
                    if row.comparison_group is None
                    else json.loads(row.comparison_group),
                )
                if row.quantity is not None and row.comparison_group is None:
                    raise ValueError("Missing energy comparison evidence.")
        elif family in ("structures", "datasets", "campaigns"):
            for cid, stage, size, cases in _records(
                conn,
                """
                    SELECT content_id,json_extract(payload,'$.stage'),json_extract(payload,'$.declared_count'),
                      json_array_length(payload,'$.cases') FROM snapshots WHERE content_id""",
                ids,
            ):
                if family == "structures":
                    details[cid]["stage"] = stage
                elif family == "datasets":
                    details[cid]["members"] = size
                else:
                    details[cid]["cases"] = cases
    except (ValueError, KeyError, IndexError, TypeError, zlib.error) as exc:
        raise SnapshotSchemaError(
            f"Invalid {family} inventory metadata: {exc}"
        ) from exc
    return details
