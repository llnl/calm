"""Lazy inventories and detached, exact project selections."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from hashlib import sha256
from math import sqrt
import json
from types import MappingProxyType
from typing import Any

from calm.exceptions import ProjectPersistenceError
from calm.interface._candidate_view import strain_norm
from calm.operations.plotting import Plottable
from calm.project.storage import discovery, filters
from calm.project.storage.store import SnapshotStore, StoredSnapshot


class LineageSummary(Plottable):
    """Detached summary of the actual stored dependency nodes and edges."""

    def __init__(self, root_content_id: str, graph: Mapping[str, Any]):
        self.root_content_id = root_content_id
        self.nodes = tuple({
            "content_id": cid, "kind": row["kind"], "scientific_id": row["scientific_id"],
            "status": row["status"], "names": tuple(row["names"]),
            "occurrence_id": row["occurrence_id"], "rank": row["rank"],
            "label": row["kind"].replace("_", " ").title() + " · " + (row["names"][0] if row["names"] else cid[-10:]),
        } for cid, row in sorted(graph.items()))
        self.edges = tuple({
            "owner_id": cid, "role": role, "ordinal": ordinal, "dependency_id": dependency,
        } for cid, row in sorted(graph.items())
          for role, ordinal, dependency in row["dependencies"])

    def to_rows(self) -> tuple[dict[str, Any], ...]:
        return tuple(dict(row) for row in (*self.nodes, *self.edges))


def _frozen(value):
    if isinstance(value, dict):
        return MappingProxyType({k: _frozen(v) for k, v in value.items()})
    if isinstance(value, list):
        return tuple(_frozen(v) for v in value)
    return value


def _copy(value):
    if isinstance(value, Mapping):
        return {key: _copy(v) for key, v in value.items()}
    if isinstance(value, tuple):
        return tuple(_copy(v) for v in value)
    return value


@dataclass(frozen=True, slots=True)
class InventoryEntry:
    """Detached metadata. Only a single exact snapshot can be loaded."""

    kind: str
    names: tuple[str, ...]
    label: str
    variants: int
    scientific_id: str | None = field(repr=False)
    content_id: str | None = field(repr=False)
    details: Mapping[str, Any] = field(repr=False)
    search: str | None = None
    ordinal: int | None = None
    _search_id: str | None = field(default=None, repr=False)
    _scope: tuple = field(default=(), repr=False, compare=False)

    def exact_id(self) -> str:
        if self.content_id is None or self.variants != 1:
            raise ValueError(
                "Multiple saved variants. Use inventory.expand(entry) and choose one exact row."
            )
        return self.content_id

    def _resolve(self, conn, *, load: bool):
        """Verify the selection in the same committed view used by the caller."""
        cid = self.exact_id()
        selection_id = self.details.get("selection_id")
        if selection_id is not None:
            position = self.details["selection_position"]
            actual = conn.exec_driver_sql(
                "SELECT dependency_id FROM snapshot_edges WHERE owner_id=? AND role='member' AND ordinal=?",
                (selection_id, position),
            ).scalar_one_or_none()
            if actual != cid:
                raise ProjectPersistenceError("The selected membership has changed.")
        if self._search_id is not None:
            binding = {"content_id": self._search_id}
            if self.search is not None:
                binding = SnapshotStore.resolve_name(conn, self.search, verify=False)
                if binding["content_id"] != self._search_id:
                    raise ProjectPersistenceError("Selected search has changed.")
            record = SnapshotStore.read_member(conn, binding, self.ordinal)
            if record["payload"]["occurrence_id"] != self.details["occurrence_id"]:
                raise ProjectPersistenceError("Selected occurrence has changed.")
            binding["ordinal"] = self.ordinal
        else:
            binding = {"content_id": cid}
            if self.names:
                resolved = SnapshotStore.resolve_name(conn, self.names[0])
                if resolved["content_id"] != cid:
                    raise ProjectPersistenceError("Selected name has changed.")
                if len(self.names) == 1:
                    binding = resolved
            if not load:
                return cid
            record = SnapshotStore._read_graph(conn, cid)
        if (record["content_id"], record["kind"], record["scientific_id"]) != (
            cid,
            self.kind,
            self.scientific_id,
        ):
            raise ProjectPersistenceError("Selected inventory content has changed.")
        if selection_id is not None:
            binding.update(selection_id=selection_id, selection_position=position)
        record["binding"] = binding
        return record if load else cid

    def to_dict(self) -> dict:
        """Return a fresh record for tables and optional DataFrame conversion."""
        return dict(
            kind=self.kind,
            names=self.names,
            label=self.label,
            variants=self.variants,
            scientific_id=self.scientific_id,
            content_id=self.content_id,
            search=self.search,
            ordinal=self.ordinal,
            **_copy(self.details),
        )


@dataclass(frozen=True, slots=True)
class InventoryPage(Sequence[InventoryEntry]):
    """One detached, ordered page. Positions in the page are zero-based."""

    _entries: tuple[InventoryEntry, ...] = field(repr=False)
    offset: int
    has_more: bool

    def __len__(self) -> int:
        return len(self._entries)

    def __getitem__(self, index):
        return self._entries[index]

    def __repr__(self) -> str:
        title = f"InventoryPage(offset={self.offset}, rows={len(self)}, has_more={self.has_more})"
        return "\n".join(
            [title, *(f"  [{i}] {row.label}" for i, row in enumerate(self))]
        )

    def to_rows(self) -> tuple[dict, ...]:
        """Return fresh dictionaries for this page in display order."""
        return tuple(entry.to_dict() for entry in self)

    def to_dataframe(self):
        """Convert this page alone to a pandas DataFrame."""
        try:
            import pandas as pd
        except ImportError as exc:
            raise ImportError(
                "to_dataframe() requires pandas. Check the active Python "
                "environment and reinstall CALM from the checkout or wheel. "
                "Use to_rows() to obtain plain Python records."
            ) from exc
        return pd.DataFrame.from_records(self.to_rows())


def _label(kind: str, names: tuple, details: dict, variants: int) -> str:
    title = kind.replace("_", " ").title()
    if variants > 1:
        title += f" ({variants} variants)"
    elif "formula" in details:
        title = details["formula"]
        if "miller" in details:
            title += (
                f" {details['miller']} top {details['termination_top']}, "
                f"bottom {details['termination_bottom']}, shift {details['termination_shift']}"
            )
        else:
            title += f" {details['state']}"
    elif "formula_a" in details:
        title = " / ".join(
            f"{details['formula_' + side]} {details['miller_' + side]} "
            f"{details['termination_' + side]} (shift {details['shift_' + side]})"
            for side in ("a", "b")
        )
        if "n_retained" in details:
            title += f" · {details['n_retained']} retained"
        if "stage" in details:
            title += f" · {details['stage']}"
        if "rank" in details:
            title += f" · rank {details['rank']}"
    return " · ".join((*names, title))


def _check_page(offset: int, limit: int) -> None:
    if type(offset) is not int or not 0 <= offset < 2**63:
        raise ValueError(
            "offset must be a nonnegative integer within SQLite's integer range."
        )
    if type(limit) is not int or not 1 <= limit <= 200:
        raise ValueError("limit must be an integer between 1 and 200.")


def _project_rows(conn, pages, *, columns=None):
    """Read only the selected recipes, keeping the exact saved order and repetitions."""
    if isinstance(columns, str):
        raise TypeError("Supply an ordered sequence of column names.")
    fields = tuple(columns) if columns is not None else None
    rows = []
    for page in pages:
        for entry in page:
            row = entry.to_dict()
            if entry.kind in discovery.KINDS["candidates"]:
                if entry._search_id is None:
                    raise ValueError("Choose an exact saved search for candidate table evidence.")
                data = entry._resolve(conn, load=True)["payload"]
                recipe, origin = data["recipe"], data["origin"]
                e1, e2 = recipe["principal_strains"]["values"]
                row.update(recipe["metrics"])
                row.update(
                    search_uid=entry._search_id, selection_scope="search",
                    selection_policy=recipe["pareto_policy"], selection_policy_version=recipe["pareto_policy_version"],
                    selection_population_id=origin["search_id"], selection_population_size=origin["population_size"],
                    supercell_a=recipe["supercell_a"]["N_tot"], supercell_b=recipe["supercell_b"]["N_tot"],
                    n_atoms_estimate=recipe["n_atoms_estimate"], principal_strains=[e1, e2],
                    max_principal_strain=max(abs(e1), abs(e2)), strain_norm=strain_norm((e1, e2)),
                    isotropic_strain_norm=abs(e1 + e2) / sqrt(2), deviatoric_strain_norm=abs(e1 - e2) / sqrt(2),
                )
            rows.append(row if fields is None else {key: row[key] for key in fields})
    return rows


class Inventory(Plottable):
    """A live query. The first count or page establishes its committed population."""

    def __init__(self, store: SnapshotStore, query: discovery.Query, generation=None):
        self._store = store
        self._query = query
        self._generation = generation

    def __repr__(self) -> str:
        q = self._query
        options = [f"visibility={q.visibility!r}"]
        for key in (
            "search",
            "aggregate",
            "predicates",
            "groups",
            "ordering",
            "maximum",
        ):
            value = getattr(q, key)
            if value:
                options.append(f"{key}={value!r}")
        if q.exact:
            options.append("exact=True")
        if q.across_groups:
            options.append("across_groups=True")
        return f"Inventory({q.family!r}, {', '.join(options)})"

    def _derive(self, **changes) -> Inventory:
        return Inventory(self._store, replace(self._query, **changes), self._generation)

    def where(
        self,
        field: str | tuple,
        operator: str | None = None,
        value: Any = None,
        *,
        unit: str | None = None,
    ) -> Inventory:
        """Require one predicate or nested ('and'/'or'/'not', ...) group.

        Bounds in between are inclusive. is_missing and is_present take no
        value. Strain is dimensionless by default, or specify unit="%".
        """
        if isinstance(field, tuple):
            if operator is not None or value is not None or unit is not None:
                raise ValueError("Supply a Boolean group as a single tuple.")
            term = field
        elif value is None and unit is None:
            term = (field, operator)
        else:
            term = (
                (field, operator, value)
                if unit is None
                else (field, operator, value, unit)
            )
        return self._derive(
            predicates=(*self._query.predicates, filters.immutable(term))
        )

    def aggregate(self, field: str, function: str) -> Inventory:
        """Use one min or max per candidate identity over matching occurrences.

        Apply other occurrence conditions together before the aggregate.
        Use expand() to see all contributors, including ties.
        """
        if self._query.aggregate:
            raise ValueError("Only one contextual aggregate is allowed per identity.")
        return self._derive(aggregate=(field, function))

    def order_by(
        self, field: str, *, descending: bool = False, across_groups: bool = False
    ) -> Inventory:
        """Append a sort key. Ties are stable. Missing values come last.

        Energy order defaults to compatible groups. Explicitly request
        across_groups to compare labeled values of the same dimension.
        """
        if type(across_groups) is not bool:
            raise TypeError("across_groups must be a boolean.")
        if across_groups and field not in filters.ENERGIES:
            raise ValueError("across_groups applies to an energy field.")
        return self._derive(
            ordering=(*self._query.ordering, (field, descending)),
            across_groups=self._query.across_groups or across_groups,
        )

    def group_by(self, *fields: str) -> Inventory:
        """Keep rows together by key, showing the group and its size before limits."""
        if not fields or len(fields) != len(set(fields)):
            raise ValueError("Choose one or more distinct grouping fields.")
        return self._derive(groups=fields)

    def limit(self, count: int) -> Inventory:
        """Cap the ordered population across pages at a positive number of rows."""
        return self._derive(maximum=count)

    def refresh(self) -> Inventory:
        """Return a new live view of the definition against current committed data."""
        return Inventory(self._store, self._query)

    def _snapshot(self, store: SnapshotStore) -> StoredSnapshot:
        if self._store.path != store.path:
            raise ValueError("Save the query in its originating project.")
        with store._reader() as conn:
            return self._query.snapshot(conn)

    def _scope(self):
        return self._store.path, self._query, self._generation

    def _check(self, conn):
        current = discovery.generation(conn)
        if self._generation is not None and self._generation != current:
            raise ProjectPersistenceError(
                "Stale inventory. Request a new inventory to see committed changes."
            )
        self._generation = current

    def count(self) -> int:
        """Count the matching rows without materializing snapshots."""
        with self._store._reader() as conn:
            self._check(conn)
            return self._query.select(conn)

    def page(self, *, offset: int = 0, limit: int = 20) -> InventoryPage:
        """Read up to 200 rows from a zero-based offset, or report a stale view."""
        _check_page(offset, limit)
        query = self._query
        with self._store._reader() as conn:
            self._check(conn)
            rows, search_id = query.select(conn, offset=offset, limit=limit + 1)
            metadata = discovery.project_page(conn, query.family, rows[:limit])
        return self._render(rows, metadata, search_id, offset, limit)

    def iter_pages(self, *, limit: int = 200):
        """Yield up to 200 entries per page in one read transaction.

        Exhaust or close the iterator before writing to the project.
        """
        _check_page(0, limit)
        with self._store._reader() as conn:
            self._check(conn)
            for index, (rows, root) in enumerate(self._query.iter_pages(conn, limit)):
                self._store._ensure_open()
                metadata = discovery.project_page(conn, self._query.family, rows[:limit])
                yield self._render(rows, metadata, root, index * limit, limit)

    def to_rows(self, *, columns: Sequence[str] | None = None) -> list[dict]:
        """Project the ordered query across pages. Candidate rows require an exact search origin."""
        with self._store._reader() as conn:
            self._check(conn)
            pages = (self._render(rows, discovery.project_page(conn, self._query.family, rows[:200]),
                                  root, i * 200, 200)
                     for i, (rows, root) in enumerate(self._query.iter_pages(conn, 200)))
            return _project_rows(conn, pages, columns=columns)

    def one(self) -> InventoryEntry:
        """Require one exact entry for loading or freezing in a selection."""
        from calm.slab.surface import AmbiguousSelectionError

        rows = self.page(limit=2)
        if not rows:
            raise LookupError("No matching inventory entries. Check the scope and filters.")
        if len(rows) > 1:
            raise AmbiguousSelectionError("Multiple inventory entries. Refine the filters or save a shortlist.")
        rows[0].exact_id()
        return rows[0]

    def _plot_candidates(self):
        """Order once, verify membership and read recipes in bounded batches."""
        if self._query.family != "candidates":
            raise ValueError("Choose a candidate inventory to plot.")
        with self._store._reader() as conn:
            self._check(conn)
            rows, root = self._query.select(conn, limit=2**63 - 1)
            entries = []
            for offset in range(0, len(rows), 200):
                batch = rows[offset : offset + 200]
                if any(row.variants != 1 for row in batch):
                    raise ValueError(
                        "Choose a search or expand ambiguous candidate variants before plotting."
                    )
                metadata = discovery.project_page(conn, "candidates", batch, plot=True)
                entries.extend(self._render(batch, metadata, root, offset, 200))
        return tuple(entries)

    def _render(self, rows, metadata, search_id, offset, limit, *, selection=None):
        """Share detached entry construction with immutable, ordered selections."""
        query = self._query
        entries = []
        fields = filters.fields_for(query.family) if query.groups else {}
        for position, row in enumerate(rows[:limit], offset):
            names = tuple(
                sorted(name for name in json.loads(row.aliases) if name is not None)
            )
            details = dict(metadata.get(row.content_id, {}))
            if row.variants > 1 and "strain" in row._mapping:
                details.update(
                    strain=row.strain,
                    buildable=None if row.buildable is None else bool(row.buildable),
                )
            origins = details.pop("origins", ())
            root, ordinal, source = search_id, row.ordinal, query.search
            if selection is not None:
                details.update(
                    selection_id=selection.content_id, selection_position=position
                )
                if query.family == "candidates":
                    origin = selection._membership.origins[position]
                    if origin is None:
                        origins = ()
                    else:
                        root, source, ordinal = origin
                        if not any(item[:2] == (root, ordinal) for item in origins):
                            raise ProjectPersistenceError(
                                "Missing search context for a selected member."
                            )
            label = _label(row.kind, names, details, row.variants)
            if details.get("quantity"):
                key = "total_energy_eV" if details["unit"] == "eV" else "value_J_per_m2"
                label += (
                    f" · {details['quantity']} {details[key]:.6g} {details['unit']}"
                )
                group = details["comparison_group"]
                fingerprint = sha256(
                    json.dumps(group, sort_keys=True).encode()
                ).hexdigest()[:10]
                details["comparison_label"] = (
                    f"{group['stage']} · {group['calculator'].get('model', '')} · group {fingerprint}"
                )
                label += " · " + details["comparison_label"]
            if query.aggregate and not query.exact:
                key, op = query.aggregate
                value = (
                    bool(row.aggregate_value)
                    if key == "is_pareto"
                    else row.aggregate_value
                )
                details[op + "_" + key] = value
                details["contributors"] = row.variants
                scope = "project"
                details["aggregate_scope"] = scope
                label += f" · {op} {key} {value} across {row.variants} occurrence(s) in {scope}"
            if query.groups:
                details["group"] = tuple(
                    (key, fields[key].display(row._mapping[f"sort_{i}"]))
                    for i, key in enumerate(query.groups)
                )
                label += " · " + ", ".join(f"{k}={v}" for k, v in details["group"])
            if "group_size" in row._mapping:
                details["group_size"] = row.group_size
            if row.variants > 1:
                label += f" · {row.scientific_id[-10:]}"
            if origins:
                if root is not None:
                    origins = [
                        origin for origin in origins if origin[:2] == (root, ordinal)
                    ]
                if len(origins) == 1:
                    root, ordinal, aliases = origins[0]
                    details.update(search_names=aliases)
                    if source is None and len(aliases) == 1 and selection is None:
                        source = aliases[0]
                    parent = (
                        source
                        or " / ".join(aliases)
                        or "Unnamed search"
                    )
                    if not aliases:
                        parent += f" · {root[-10:]}"
                    label = f"{parent}[{ordinal}] · {label}"
                else:
                    details["search_origins"] = tuple(origins)
            entries.append(
                InventoryEntry(
                    row.kind,
                    names,
                    label,
                    row.variants,
                    row.scientific_id,
                    row.content_id,
                    _frozen(details),
                    source,
                    ordinal,
                    root,
                    self._scope(),
                )
            )
        return InventoryPage(tuple(entries), offset, len(rows) > limit)

    def expand(self, entry: InventoryEntry) -> Inventory:
        """Keep the current scope and show exact variants of one scientific identity."""
        if (
            not isinstance(entry, InventoryEntry)
            or entry.kind not in discovery.KINDS[self._query.family]
            or entry.scientific_id is None
        ):
            raise TypeError("Choose a scientific identity from this inventory.")
        if entry._scope != self._scope():
            raise ValueError(
                "Expand the entry using its originating inventory and filters."
            )
        return Inventory(
            self._store,
            self._query.expanded(entry.kind, entry.scientific_id),
            self._generation,
        )
