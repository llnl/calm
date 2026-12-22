"""Project selections preserve positions independently of saved search ranks."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

from calm.exceptions import ProjectPersistenceError
from calm.operations.plotting import Plottable
from calm.project.discovery import Inventory, InventoryEntry, InventoryPage, _check_page, _project_rows
from calm.project.storage import discovery, selections
from calm.project.storage.store import SnapshotStore, _validate_name


@dataclass(frozen=True, slots=True, repr=False)
class Selection(Plottable):
    """One immutable membership snapshot. Loading it never reruns its query."""

    name: str
    content_id: str
    _membership: selections.Membership = field(repr=False)
    _store: SnapshotStore = field(repr=False, compare=False)
    _load: Callable = field(repr=False, compare=False)

    def one(self):
        """Load the sole saved position from the open project without reselecting."""
        from calm.slab.surface import AmbiguousSelectionError

        if not self.count():
            raise LookupError("Empty selection. Check the saved selection name.")
        if self.count() != 1:
            raise AmbiguousSelectionError(f"Selection has {self.count()} positions. Use load_all() or page().")
        return self.load_all()[0]

    def load_all(self) -> tuple:
        """Load every saved position in order, preserving repetitions."""
        with self._store._reader() as conn:
            self._verify(conn)
        return tuple(self._load(row) for offset in range(0, self.count(), 200)
                     for row in self.page(offset=offset, limit=200))

    @property
    def dynamic(self) -> bool:
        """Whether a fresh evaluation can produce a successor."""
        return self._membership.dynamic

    def count(self) -> int:
        """Number of saved positions, including repetitions."""
        return len(self._membership.members)

    def __repr__(self):
        return (
            f"Selection({self.name!r}, family={self._membership.family!r}, "
            f"dynamic={self.dynamic}, count={self.count()})"
        )

    def _require_project(self, store):
        if store.path != self._store.path:
            raise ValueError("Use this selection in its originating project.")

    def _verify(self, conn):
        if (
            SnapshotStore.resolve_name(conn, self.name)["content_id"] != self.content_id
            or selections.read(conn, self.content_id) != self._membership
        ):
            raise ProjectPersistenceError("The saved selection has changed.")

    def page(self, *, offset: int = 0, limit: int = 20) -> InventoryPage:
        """Inspect up to 200 rows in saved order. Positions and offsets start at zero."""
        _check_page(offset, limit)
        with self._store._reader() as conn:
            return self._page(conn, offset, limit)

    def to_rows(self, *, columns: Sequence[str] | None = None) -> list[dict]:
        """Project frozen positions in order, including repeated occurrences and their source evidence."""
        with self._store._reader() as conn:
            self._verify(conn)
            pages = (self._page(conn, offset, 200) for offset in range(0, self.count(), 200))
            return _project_rows(conn, pages, columns=columns)

    def _plot_candidates(self):
        if self._membership.family != "candidates":
            raise ValueError("Choose a selection of candidates to plot.")
        with self._store._reader() as conn:
            self._verify(conn)
            return tuple(
                entry
                for offset in range(0, self.count(), 200)
                for entry in self._page(conn, offset, 200, plot=True)
            )

    def _page(self, conn, offset, limit, *, plot=False):
        ids = self._membership.members[offset : offset + limit + 1]
        rows = conn.exec_driver_sql(
            """
            SELECT s.kind,s.scientific_id,e.dependency_id AS content_id,1 AS variants,
                   e.ordinal AS position,NULL AS ordinal,
                   (SELECT json_group_array(name) FROM names WHERE content_id=s.content_id) AS aliases
            FROM snapshot_edges e JOIN snapshots s ON s.content_id=e.dependency_id
            WHERE e.owner_id=? AND e.role='member' AND e.ordinal>=?
            ORDER BY e.ordinal LIMIT ?
        """,
            (self.content_id, offset, limit + 1),
        ).all()
        family = self._membership.family
        if len(rows) != len(ids) or any(
            row.content_id != ids[i]
            or row.position != offset + i
            or row.kind not in discovery.KINDS[family]
            for i, row in enumerate(rows)
        ):
            raise ProjectPersistenceError("Missing or redirected selection member.")
        details = discovery.project_page(conn, family, rows[:limit], plot=plot)
        inventory = Inventory(
            self._store, discovery.Query(family), discovery.generation(conn)
        )
        return inventory._render(rows, details, None, offset, limit, selection=self)

    def history(self) -> tuple[dict, ...]:
        """Return this branch's saved snapshots, oldest first, with names and counts."""
        chain = []
        with self._store._reader() as conn:
            self._verify(conn)
            cid = self.content_id
            item = self._membership
            while True:
                names = tuple(
                    conn.exec_driver_sql(
                        "SELECT name FROM names WHERE content_id=? ORDER BY name",
                        (cid,),
                    ).scalars()
                )
                for name in names:
                    SnapshotStore.resolve_name(conn, name)
                chain.append(
                    dict(
                        content_id=cid,
                        names=names,
                        count=len(item.members),
                        dynamic=item.dynamic,
                    )
                )
                if item.previous_id is None:
                    break
                cid = item.previous_id
                item = selections.read(conn, cid)
                if not item.dynamic or item.query_id != self._membership.query_id:
                    raise ProjectPersistenceError(
                        "Selection history changed its originating query."
                    )
        return tuple(reversed(chain))

    def diff(self, earlier: Selection) -> dict[str, tuple]:
        """Report added and removed positions and (old, new) moves against an earlier selection.

        Match repeated exact members in visit order. Added positions refer
        to this selection and removed positions to the earlier selection.
        """
        if (
            not isinstance(earlier, Selection)
            or earlier._membership.family != self._membership.family
        ):
            raise TypeError("Compare selections of the same inventory family.")
        earlier._require_project(self._store)
        positions = defaultdict(list)
        for i in reversed(range(earlier.count())):
            positions[earlier._membership.members[i]].append(i)
        added = []
        moved = []
        for i, cid in enumerate(self._membership.members):
            if not positions.get(cid):
                added.append(i)
            else:
                old = positions[cid].pop()
                if old != i:
                    moved.append((old, i))
        removed = sorted(i for indices in positions.values() for i in indices)
        return dict(added=tuple(added), removed=tuple(removed), moved=tuple(moved))

    def refresh(self, *, name: str) -> Selection:
        """Evaluate this dynamic selection's query in its open, writable project.

        Return the result under the requested name, leaving this selection
        unchanged. Changed membership requires a new name and extends history.
        Unchanged membership reuses this snapshot, even under a new name.

        A fixed selection or ambiguous query result raises ValueError. A name
        conflict, concurrent write or read-only project raises ProjectPersistenceError.
        """
        self._store.ensure_writable()
        _validate_name(name)
        if not self.dynamic:
            raise ValueError("A fixed selection cannot be refreshed.")
        with self._store._reader() as conn:
            self._verify(conn)
            query = discovery.read_query(conn, self._membership.query_id)
            generation = discovery.generation(conn)
            membership, record = selections.from_query(
                conn, query, True, self.content_id
            )
            if membership.query_id != self._membership.query_id:
                raise ProjectPersistenceError("Selection query scope has changed.")
            if membership.members == self._membership.members:
                membership = self._membership
        cid = selections.write(self._store, name, membership, record, generation)
        return Selection(name, cid, membership, self._store, self._load)


def create(
    store: SnapshotStore,
    load: Callable,
    name: str,
    source: Inventory | Iterable[InventoryEntry],
    *,
    dynamic: bool = False,
) -> Selection:
    """Capture one consistent ordered population before starting the write."""
    store.ensure_writable()
    _validate_name(name)
    if type(dynamic) is not bool:
        raise TypeError("dynamic must be a boolean.")
    if isinstance(source, Inventory):
        if source._store.path != store.path:
            raise ValueError("Use the inventory in its originating project.")
        with store._reader() as conn:
            generation = discovery.generation(conn)
            if source._generation is not None and source._generation != generation:
                raise ProjectPersistenceError(
                    "Stale inventory. Call refresh() before selecting."
                )
            membership, record = selections.from_query(conn, source._query, dynamic)
    else:
        if dynamic:
            raise TypeError(
                "A dynamic selection requires a live inventory with a reusable query."
            )
        if isinstance(source, (str, bytes, dict, set, frozenset)):
            raise TypeError("Supply an ordered sequence of exact inventory entries.")
        rows = tuple(source)
        if not rows or not all(isinstance(row, InventoryEntry) for row in rows):
            raise TypeError(
                "Supply an inventory or one or more exact inventory entries."
            )
        if any(not row._scope or row._scope[0] != store.path for row in rows):
            raise ValueError("Choose rows from the originating project.")
        family = rows[0]._scope[1].family
        record = None
        with store._reader() as conn:
            generation = discovery.generation(conn)
            membership = selections.from_rows(conn, family, rows)
    cid = selections.write(store, name, membership, record, generation)
    return Selection(name, cid, membership, store, load)
