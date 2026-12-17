"""Small public facade for the versioned scientific snapshot store."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from contextlib import contextmanager
from datetime import datetime, timezone
import uuid
import fcntl
from pathlib import Path
from typing import TYPE_CHECKING, Any

from calm.operations.files import external_directory
from calm.operations.plotting import Plottable
from calm.calculators.potential import Potential
from calm.exceptions import ProjectPersistenceError
from calm.operations.observation import observe_with, suspended
from calm.operations import retention as retention_policy
from calm.project.discovery import Inventory, InventoryEntry
from calm.project.recording import Origins, POLICIES, Recorder
from calm.project.selection import Selection, create as _create_selection
from calm.project.storage import cleanup, codecs, discovery, history, selections
from calm.project.storage.store import SnapshotNameConflictError, SnapshotStore, StoredSnapshot, _normalize, open_snapshot_store

if TYPE_CHECKING:
    from calm.project.campaign_declarations import Campaign
    from calm.project.snapshot_dataset import Dataset
    from calm.types import ScientificObject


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


class SnapshotProject:
    """Project operations for immutable supported scientific snapshots."""

    def __init__(self, store: SnapshotStore, path: Path, *, retention_settings=("final", None)):
        self._store, self.path = store, path
        self._retention = retention_settings
        self._origins = Origins()

    @contextmanager
    def _record(self, *, policy: str = "default"):
        """Observe this task only. The default retains completed and failed calls."""
        self._store.ensure_writable()
        if policy not in POLICIES:
            raise ValueError(f"Recording policy must be one of {POLICIES}.")
        with observe_with(Recorder(self, policy)), retention_policy.using(self._retention, exclude=self.path):
            yield self

    @property
    def potential(self) -> Potential | None:
        """Return the fixed potential declaration, or None for a geometry-only project."""
        return self._store.scope.potential

    @suspended()
    def save(self, obj: ScientificObject | Inventory, *, name: str) -> None:
        """Bind one exact name to a scientific snapshot or an inventory definition.

        Saving a query retains its scope, criteria and ordering in this project.
        Matches are evaluated on demand. Changed content requires a new name.
        """
        self._store.ensure_writable()
        try:
            from calm.project.campaign_declarations import Campaign
            from calm.interface.results import InterfaceSearchResult
            if isinstance(obj, Inventory):
                self._store.write_snapshot(obj._snapshot(self._store), name=name)
                return
            if isinstance(obj, InterfaceSearchResult):
                self._store.write_search(
                    lambda publish: self._closure(obj, publish=publish)[1], name=name,
                )
                return
            if isinstance(obj, Campaign):
                nodes, root = _campaign_declaration_record(self, obj)
            else:
                nodes, root = self._closure(obj)
            self._store.write_snapshot_graph(
                tuple(nodes.values()), root_content_id=root, name=name,
            )
        except KeyError:
            raise
        except (TypeError, ValueError, ProjectPersistenceError):
            raise
        except Exception as exc:
            raise ProjectPersistenceError(f"Could not save scientific snapshot {name!r}: {exc}") from exc

    @suspended()
    def load(self, name: str | InventoryEntry) -> ScientificObject | Campaign | Dataset | Inventory | Selection:
        """Load one exact name or inventory entry without rerunning science.

        An ambiguous entry requires inventory.expand(entry) first. An exact
        selection keeps its original content even after new results arrive.
        A named query returns a fresh inventory. Its first count or page
        evaluates the saved criteria against committed data. A selection
        always returns its saved membership, even when dynamic.
        """
        self._ensure_open()
        if isinstance(name, InventoryEntry):
            name.exact_id()
        try:
            with self._store._reader() as conn:
                if isinstance(name, InventoryEntry):
                    record = name._resolve(conn, load=True)
                else:
                    binding, kind = self._store.name_binding(conn, name)
                    if kind == discovery.QUERY_KIND:
                        return Inventory(self._store, discovery.read_query(conn, binding["content_id"]))
                    if kind == discovery.SELECTION_KIND:
                        cid = binding["content_id"]
                        return Selection(name, cid, selections.read(conn, cid), self._store)
                    record = self._store._read_graph(conn, binding["content_id"])
                    record["binding"] = binding
            if record["kind"] == "campaign_declaration":
                return self._attach_campaign(self._decode_campaign(record))
            value = codecs.decode_stored_record(record)
            self._origins.remember(value, **record["binding"])
            return value
        except (KeyError, ProjectPersistenceError):
            raise
        except Exception as exc:
            raise ProjectPersistenceError(f"Could not load scientific snapshot {name!r}: {exc}") from exc

    @suspended()
    def _load_candidate(self, name: str, *, ordinal: int) -> codecs.InterfaceCandidate:
        """Detach one retained occurrence without materializing the full named search."""
        self._ensure_open()
        record = self._store.read_candidate(name, ordinal)
        try:
            value = codecs.decode_stored_record(record)
            self._origins.remember(value, **record["binding"], ordinal=ordinal)
            return value
        except Exception as exc:
            raise ProjectPersistenceError(f"Invalid candidate {ordinal} of {name!r}: {exc}") from exc

    def names(self) -> tuple[str, ...]:
        """List exact saved names in sorted order."""
        self._ensure_open()
        return self._store.names()

    def summary(self) -> dict[str, Any]:
        """Count identities, retained occurrences and recorded statuses in one committed view.

        Includes unnamed scientific inputs, distinct named queries and selection
        snapshots. Aliases only increase the name count.
        Results without a scientific identity are counted by exact saved content.
        Individual attempts and campaign runs have separate status counts.
        """
        with self._store._reader() as conn:
            return discovery.summary(conn)

    def _inventory(self, family, *, parent_kind=None, parent=None, **options):
        self._ensure_open()
        if parent is not None:
            if isinstance(parent, InventoryEntry):
                if parent.kind != parent_kind:
                    raise TypeError(f"Expected a {parent_kind} inventory entry.")
                options["parent_id"] = parent.exact_id()
            else:
                options["parent_name"] = parent
            options["parent_kind"] = parent_kind
        return Inventory(self._store, discovery.Query(family, **options))

    def materials(self, *, visibility: str = "all", study: str | None = None) -> Inventory:
        """Browse saved bulks by formula and state, including unnamed dependencies.

        For every inventory, visibility is "all", "named" or "unnamed".
        Study is an exact campaign name. Use page() or count() while open.
        """
        return self._inventory("materials", visibility=visibility, study=study)

    def surfaces(self, *, material: str | InventoryEntry | None = None,
                 miller: tuple[int, int, int] | None = None, termination_top: str | None = None,
                 termination_bottom: str | None = None, visibility: str = "all",
                 study: str | None = None) -> Inventory:
        """Browse exact surface terminations by source material, Miller indices and face labels.

        Pass an exact material name or a single entry from materials().
        Visibility and study behave as in materials().
        """
        return self._inventory("surfaces", parent_kind="material", parent=material, miller=miller,
                               termination_top=termination_top, termination_bottom=termination_bottom,
                               visibility=visibility, study=study)

    def searches(self, *, surface: str | InventoryEntry | None = None,
                 visibility: str = "all", study: str | None = None) -> Inventory:
        """Browse ordered searches using a surface on either side, by name or exact row.

        Pages show the A-top and B-bottom contacts and admitted and retained counts.
        """
        return self._inventory("searches", parent_kind="surface", parent=surface,
                               visibility=visibility, study=study)

    def candidates(self, *, search: str | InventoryEntry | None = None, occurrences: bool = False,
                   visibility: str = "all", study: str | None = None) -> Inventory:
        """Browse unique candidate identities or exact occurrences in one search.

        A search name or entry preserves the original zero-based order.
        Set occurrences=True for individual snapshots across searches.
        Expand a grouped row before loading.
        """
        search_id = None
        if isinstance(search, InventoryEntry):
            if search.kind != "interface_search_result":
                raise TypeError("Expected a search inventory entry.")
            search_id = search.exact_id()
            search = search.names[0] if len(search.names) == 1 else None
        return self._inventory("candidates", search=search, search_id=search_id, exact=occurrences,
                               visibility=visibility, study=study)

    def structures(self, *, surface: str | InventoryEntry | None = None, stage: str | None = None,
                   visibility: str = "all", study: str | None = None) -> Inventory:
        """Browse candidate-built interfaces, optionally by surface and built or relaxed stage."""
        return self._inventory("structures", parent_kind="surface", parent=surface, stage=stage,
                               visibility=visibility, study=study)

    def results(self, *, visibility: str = "all", study: str | None = None) -> Inventory:
        """Browse saved calculator, refinement and energy results including their status."""
        return self._inventory("results", visibility=visibility, study=study)

    def datasets(self, *, visibility: str = "all", study: str | None = None) -> Inventory:
        """Browse dataset declarations and population sizes without loading their members."""
        return self._inventory("datasets", visibility=visibility, study=study)

    def campaigns(self, *, visibility: str = "all") -> Inventory:
        """Browse campaigns and case counts. Use a campaign name as a study filter."""
        return self._inventory("campaigns", visibility=visibility)

    def create_selection(
        self, name: str, source: Inventory | Iterable[InventoryEntry], *, dynamic: bool = False,
    ) -> Selection:
        """Save exact membership in order, including repeated entries.

        Args:
            name: Immutable name in this writable project.
            source: An inventory or a nonempty ordered iterable of exact entries
                from one inventory family in this project. An inventory includes
                all matching rows up to its query limit, even across pages.
            dynamic: Defaults to False for a fixed selection. True requires an
                inventory and enables explicit refresh under a new name.

        Returns:
            (Selection): The saved membership. Loading it never reruns the query.

        Raises:
            TypeError: The source or dynamic flag has an unsupported type.
            ValueError: The name is invalid or the entries are ambiguous, mixed
                across families or from another project.
            ProjectPersistenceError: The view is stale, the name conflicts with
                an existing snapshot or the project cannot be written.
        """
        return _create_selection(self._store, name, source, dynamic=dynamic)

    def preview_cleanup(self, *, names: Iterable[str] = ()) -> cleanup.CleanupPreview:
        """Inspect project space and the effect of retiring exact names without writing.

        Pass names together to remove their exclusive dependencies as a batch.
        Any protected target blocks the whole batch. Omit names to inspect
        storage and preview compaction alone. Available in read-only projects.

        Returns:
            (CleanupPreview): Requested names, protected references, affected
                counts and estimated bytes by category.

        Raises:
            KeyError: A requested name is unknown or already retired.
            ProjectPersistenceError: Stored provenance failed verification.
        """
        return cleanup.preview(self._store, names)

    def apply_cleanup(self, preview: cleanup.CleanupPreview) -> cleanup.CleanupResult:
        """Confirm a reviewed preview and permanently retire its names.

        Use a writable handle to the same project. All references are checked
        again under the writer lock. A retired name cannot be reused.
        SQLite compacts the file after commit. Check compaction_error if
        compaction could not finish. No exported files are removed.

        Returns:
            (CleanupResult): Retired names, database sizes and net bytes reclaimed.

        Raises:
            ValueError: The preview belongs to another project.
            ProjectPersistenceError: The preview is stale or blocked, or the
                project cannot be written safely.
        """
        self._store.ensure_writable()
        # Campaign outputs can be persisted before their checkpoint commits.
        with _campaign_lock(self.path / ".campaign.lock"):
            return cleanup.apply(self._store, preview)

    def export_manifest(
        self, path: str | Path, *, result: str | InventoryEntry | None = None
    ) -> Path:
        """Export reproducibility evidence without running a calculator.

        Args:
            path: New external JSON Lines file. Use a .gz suffix for compression.
            result: Exact name or entry for one saved result and its inputs.
                Omit for a consistent snapshot of the whole project.

        Returns:
            (Path): Absolute path of the completed manifest.

        Raises:
            FileExistsError: The destination exists.
            ValueError: The requested path or evidence is unsafe to export.
            ProjectPersistenceError: Stored evidence cannot be authenticated.
        """
        from calm.project.manifest import write_manifest

        with self._inspection(result) as (conn, root):
            return write_manifest(conn, Path(path), root, self._store.scope)

    def collect_batch(
        self, plan: str | Path, *, output_directory: str | Path | None = None,
        jobs: Iterable[int] | None = None,
    ) -> dict[str, Any]:
        """Validate and import independent jobs, including earlier complete checkpoints.

        Supply a plan and optionally an output directory or zero-based job
        indices. Return counts, ordered item details, issues, imported attempts
        and duplicate counts. Each attempt is immutable. Scientific outputs
        become available through project inventories and history. A foreign
        project potential or read-only handle raises ProjectPersistenceError.
        """
        from calm.project.batch.collection import inspect_batch

        return inspect_batch(plan, output_directory, jobs, self._store)

    def calculate(self, interface: Any, *, operation: str = "evaluate_energy",
                  settings: Any = None, reuse: bool = False,
                  retention: str | None = None) -> Any:
        """Evaluate or relax an interface using this project's fixed potential.

        Choose evaluate_energy with EnergySettings for total energy in eV
        or relax_interface with RelaxSettings for a detached optimized state.
        Retention follows the project unless overridden for relaxation.
        Reuse is opt-in and requires a verified compatible success. History
        records the decision, reason and source attempt when available.
        Requires a writable potential project. Invalid controls raise ValueError
        or TypeError. Calculation errors propagate after recording.
        """
        from calm.project.reuse import calculate

        return calculate(self, interface, operation, settings, reuse, retention)

    def create_dataset(self, name: str, results, *, settings):
        """Persist exact ordered results or the current membership of a saved selection."""
        self._store.ensure_writable()
        if isinstance(results, Selection):
            return self._dataset_from_selection(name, results, settings)
        dataset, nodes = self._prepare_dataset(name, results, settings)
        self._store.write_snapshot_graph(tuple(nodes.values()), root_content_id=dataset.content_id, name=name)
        return dataset

    def _dataset_from_selection(self, name, selection, settings):
        from calm.project import snapshot_dataset
        from calm.project.storage.store import _validate_name

        _validate_name(name)
        selection._require_project(self._store)
        snapshot_dataset.check_settings(settings)
        if selection._membership.family not in ("structures", "results"):
            raise TypeError("Select saved structures or results compatible with the dataset settings.")
        declaration = snapshot_dataset.declaration(
            name, settings, selection._membership.members, selection_id=selection.content_id,
        )
        payload, edges, root = _normalize(declaration)
        with self._store._reader() as conn:
            selection._verify(conn)
            graph = self._store._read_graph(conn, selection.content_id)["graph"]
        graph[root] = dict(content_id=root, kind=declaration.kind, codec_version=declaration.codec_version,
                           scientific_id=None, payload=payload, dependencies=edges)
        dataset = codecs.decode_stored_record({"content_id": root, "graph": graph})
        self._store.write_snapshot(declaration, name=name)
        return dataset

    def _prepare_dataset(self, name, results, settings):
        from calm.project import snapshot_dataset
        from calm.project.storage.store import _validate_name

        _validate_name(name)
        snapshot_dataset.check_settings(settings)
        nodes = {}
        source_ids = []
        for source in results:
            snapshot_dataset.check_source(settings, source)
            closure, source_id = self._closure(source)
            nodes.update(closure)
            source_ids.append(source_id)
        declaration = snapshot_dataset.declaration(name, settings, tuple(source_ids))
        root = _normalize(declaration)[2]
        nodes[root] = declaration
        graph = {}
        for cid, snapshot in nodes.items():
            payload, dependencies, _ = _normalize(snapshot)
            graph[cid] = {"kind": snapshot.kind, "codec_version": snapshot.codec_version,
                          "scientific_id": snapshot.scientific_id, "payload": payload,
                          "dependencies": dependencies, "content_id": cid}
        # Validate the same typed graph that a reopened project will see,
        # before the transaction can write either the sources or the name.
        dataset = codecs.decode_stored_record({"content_id": root, "graph": graph})
        return dataset, nodes

    def _inspection_id(self, obj: Any) -> str:
        from calm.project.campaign_declarations import Campaign
        from calm.project.snapshot_dataset import Dataset

        if isinstance(obj, Selection):
            obj._require_project(self._store)
            return obj.content_id
        if isinstance(obj, Inventory):
            return _normalize(obj._snapshot(self._store))[2]
        if isinstance(obj, Campaign):
            return obj.declaration_id
        if isinstance(obj, Dataset):
            return obj.content_id
        return self._closure(obj)[1]

    @contextmanager
    def _inspection(self, obj_or_name: Any):
        self._ensure_open()
        cid = None
        if obj_or_name is not None and not isinstance(obj_or_name, (str, InventoryEntry)):
            cid = self._inspection_id(obj_or_name)
        with self._store._reader() as conn:
            if isinstance(obj_or_name, str):
                cid = self._store.resolve_name(conn, obj_or_name)["content_id"]
            elif isinstance(obj_or_name, InventoryEntry):
                cid = obj_or_name._resolve(conn, load=False)
            if cid is not None and not conn.exec_driver_sql(
                "SELECT 1 FROM snapshots WHERE content_id=?", (cid,)
            ).first():
                raise KeyError(cid)
            yield conn, cid

    def lineage(self, obj_or_name: Any, *, direction: str = "both") -> LineageSummary:
        """Trace upstream dependencies and downstream consumers by exact object or name.

        Use direction="upstream", "downstream" or "both" (default). The detached
        nodes and edges retain each role and zero-based ordinal. Unknown objects
        raise KeyError. Invalid directions raise ValueError.
        """
        if obj_or_name is None:
            raise TypeError("Lineage requires a saved object or name.")
        with self._inspection(obj_or_name) as (conn, cid):
            return LineageSummary(cid, history.scientific_graph(conn, cid, direction))

    def history(self, obj_or_name: Any = None, *, direction: str = "both") -> tuple[dict, ...]:
        """Return detached recorded attempts for an exact saved object or name.

        With no object, list project attempts. For an object, use direction
        "upstream" for producers, "downstream" for consumers or "both" for
        either. Managed campaigns contribute committed stage records, including
        reuse diagnostics. A standalone save creates no attempt. An unknown object raises
        KeyError and an invalid direction raises ValueError.
        """
        with self._inspection(obj_or_name) as (conn, cid):
            return history.attempts(conn, cid, direction)

    def _check_campaign_scope(self, settings, cases, effective_settings=()):
        checked = []
        for declaration in (settings, *cases, *effective_settings):
            potential = declaration.potential
            if potential is not None and potential not in checked:
                self._store.scope.check_potential(potential)
                checked.append(potential)

    def create_campaign(self, *, name: str, cases: Any, settings: Any):
        """Create and persist an immutable declaration without executing stages."""
        from calm.project.campaign_api import create_campaign_declaration

        self._store.ensure_writable()
        campaign = create_campaign_declaration(self, name=name, cases=cases, settings=settings)
        object.__setattr__(campaign, "_project", self)
        return campaign

    def _create_campaign_snapshot_declaration(self, *, name: str, cases: Any, settings: Any):
        self._ensure_open()
        from calm.project.campaign_declarations import Campaign, CampaignCase, CampaignSettings
        from calm.project.campaign_dataset import dataset_name, validate_dataset_case, validate_explicit_source
        from calm.interface.model import Interface
        from calm.interface.results import InterfaceSearchResult
        from calm.interface.refinement.relaxation import RelaxationResult
        from calm.slab.surface import Surface

        self._ensure_open()
        if not isinstance(name, str) or not name or name != name.strip():
            raise ValueError("Campaign name must be a nonempty exact name.")
        if not isinstance(settings, CampaignSettings):
            raise TypeError("settings must be CampaignSettings.")
        settings.validate()
        case_values = tuple(cases)
        if not case_values or any(not isinstance(case, CampaignCase) for case in case_values):
            raise TypeError("cases must be a nonempty iterable of CampaignCase values.")
        if len({case.name for case in case_values}) != len(case_values):
            raise ValueError("Campaign case names must be unique.")
        self._check_campaign_scope(settings, case_values)
        resolved, searches, initial_interfaces, initial_relaxations = [], [], [], []
        nodes: dict[str, StoredSnapshot] = {}
        edges: list[tuple[str, int, str]] = []

        def resolve(value: Any, expected: type, field: str) -> Any:
            result = self.load(value) if isinstance(value, str) else value
            if not isinstance(result, expected):
                raise TypeError(f"{field} must be {expected.__name__} or exact saved name of that type.")
            return result

        def retain(value: Any, role: str, ordinal: int) -> None:
            closure, content_id = self._closure(value)
            nodes.update(closure)
            edges.append((role, ordinal, content_id))

        from calm.project.campaign_declarations import effective_settings_for_case
        effective = tuple(effective_settings_for_case(case, settings) for case in case_values)
        _validate_no_unused_case_overrides(case_values, settings)
        dataset_names = {name}
        for index, case in enumerate(case_values):
            case.validate()
            a = resolve(case.surface_a, Surface, f"case {case.name} surface_a")
            b = resolve(case.surface_b, Surface, f"case {case.name} surface_b")
            retain(a, "case_surface_a", index)
            retain(b, "case_surface_b", index)
            search = None if case.initial_search is None else resolve(case.initial_search, InterfaceSearchResult, "initial_search")
            if search is not None:
                if "search" in settings.stages:
                    raise ValueError(f"Case {case.name} cannot combine initial_search and search stage.")
                if (search.surface_a.scientific_id, search.surface_b.scientific_id) != (a.scientific_id, b.scientific_id):
                    raise ValueError(f"Case {case.name} search inputs are not the exact ordered surfaces.")
                retain(search, "case_initial_search", index)
                if effective[index].build_selection is not None and effective[index].build_selection.mode == "explicit":
                    available = {candidate.occurrence_id for candidate in search.candidates}
                    missing = set(effective[index].build_selection.occurrence_ids) - available
                    if missing:
                        raise ValueError(f"Case {case.name} selected absent candidate occurrences {sorted(missing)!r}.")
            states = tuple(resolve(v, Interface, "initial interface") for v in case.initial_interfaces)
            relaxations = tuple(resolve(v, RelaxationResult, "initial relaxation") for v in case.initial_relaxations)
            allow_unknown_raw = _allows_unknown_initial_dataset_raw(effective[index])
            explicit = []
            for item in case.initial_dataset_results:
                if isinstance(item, str):
                    if allow_unknown_raw:
                        item = codecs.decode_stored_record(self._store.read_named(item), allow_unknown_raw=True)
                    else:
                        item = self.load(item)
                explicit.append(item)
            explicit = tuple(explicit)
            validate_dataset_case(case, effective[index], states, relaxations, explicit)
            if "dataset" in settings.stages:
                output_name = dataset_name(name, case, effective[index])
                if output_name in dataset_names:
                    raise ValueError(f"Campaign dataset name {output_name!r} collides with another declaration name.")
                dataset_names.add(output_name)
                for ordinal, item in enumerate(explicit):
                    validate_explicit_source(item, effective[index].dataset_settings, a, b)
                    retain(item, f"case_initial_dataset_result:{index}", ordinal)
                if explicit:
                    self._prepare_dataset(output_name, explicit, effective[index].dataset_settings)
            if "build" in settings.stages and states:
                raise ValueError(f"Case {case.name} cannot combine initial_interfaces and build stage.")
            if "search" in settings.stages and (states or relaxations):
                raise ValueError(f"Case {case.name} has initial states and requests a new search.")
            if "build" in settings.stages and "search" not in settings.stages and search is None:
                raise ValueError(f"Case {case.name} build requires search stage or initial_search.")
            if any(stage in settings.stages for stage in ("refine", "relax", "energy")):
                if settings.potential is None and effective[index].potential is None:
                    raise ValueError(f"Case {case.name} calculator-backed stages need a Potential specification.")
            if "refine" in settings.stages and not states and "build" not in settings.stages:
                raise ValueError(f"Case {case.name} refine requires explicit initial interfaces or build stage.")
            if "relax" in settings.stages and not states and not relaxations and "build" not in settings.stages:
                raise ValueError(f"Case {case.name} relax has no eligible input interfaces.")
            if "energy" in settings.stages and not states and not relaxations and "build" not in settings.stages:
                raise ValueError(f"Case {case.name} energy has no eligible input interfaces.")
            if ("energy" in settings.stages and states and relaxations
                    and not any(stage in settings.stages for stage in ("build", "refine", "relax"))):
                raise ValueError(f"Case {case.name} energy requires one explicit initial input population.")
            if "refine" in settings.stages and effective[index].strain_settings is not None:
                strain = effective[index].strain_settings
                if strain.resolve_metric() == "gamma_eV_per_A2":
                    convention = effective[index].strain_convention
                    if convention is None:
                        raise ValueError(f"Case {case.name} gamma refinement needs an explicit convention.")
                    if any(surface.material.state != "optimized_bulk" for surface in (a, b)):
                        raise ValueError(f"Case {case.name} gamma refinement needs optimized source Materials.")
            for ordinal, state in enumerate(states):
                if (state.surface_a.scientific_id, state.surface_b.scientific_id) != (a.scientific_id, b.scientific_id):
                    raise ValueError(f"Case {case.name} initial Interface pair is incompatible.")
                if "refine" in settings.stages and state.stage == "relaxed":
                    raise ValueError(f"Case {case.name} cannot refine a relaxed Interface.")
                retain(state, "case_initial_interface", index * 10000 + ordinal)
            for ordinal, relaxation in enumerate(relaxations):
                if (relaxation.terminal_interface.surface_a.scientific_id,
                    relaxation.terminal_interface.surface_b.scientific_id) != (a.scientific_id, b.scientific_id):
                    raise ValueError(f"Case {case.name} initial relaxation pair is incompatible.")
                retain(relaxation, "case_initial_relaxation", index * 10000 + ordinal)
            case_potential = case.potential if case.potential is not None else settings.potential
            resolved.append(CampaignCase(
                name=case.name, surface_a=a, surface_b=b, dimensions=case.dimensions,
                initial_search=search, initial_interfaces=states, initial_relaxations=relaxations,
                search_settings=case.search_settings, build_selection=case.build_selection,
                build_settings=case.build_settings, strain_settings=case.strain_settings,
                registry_settings=case.registry_settings, strain_convention=case.strain_convention,
                relax_settings=case.relax_settings, potential=case_potential,
                energy_settings=case.energy_settings, energy_convention=case.energy_convention,
                reference_settings=case.reference_settings, surface_relaxation=case.surface_relaxation,
                dataset_settings=case.dataset_settings, dataset_source=case.dataset_source,
                dataset_name=case.dataset_name, initial_dataset_results=explicit,
            ))
            searches.append(search)
            initial_interfaces.append(states)
            initial_relaxations.append(relaxations)
        from calm.project.campaign_declarations import declaration_payload
        payload = declaration_payload(name, tuple(resolved), settings, effective, tuple(sorted(edges)))
        for index, case in enumerate(resolved):
            payload["cases"][index].update({
                "has_initial_search": case.initial_search is not None,
                "initial_interfaces_count": len(case.initial_interfaces),
                "initial_relaxations_count": len(case.initial_relaxations),
            })
        declaration = StoredSnapshot(kind="campaign_declaration", codec_version=1,
            scientific_id=None, payload=payload, dependencies=tuple(edges))
        content_id = _normalize(declaration)[2]
        nodes[content_id] = declaration
        self._store.write_snapshot_graph(tuple(nodes.values()), root_content_id=content_id, name=name)
        campaign = Campaign(name, tuple(resolved), settings, effective, content_id,
                            tuple(searches), tuple(initial_interfaces), tuple(initial_relaxations))
        return self._attach_campaign(campaign)

    def _decode_campaign(self, record: Mapping[str, Any]):
        from calm.project.campaign_declarations import Campaign
        from calm.interface.model import Interface
        from calm.interface.results import InterfaceSearchResult
        from calm.interface.refinement.relaxation import RelaxationResult
        from calm.slab.surface import Surface
        settings = _campaign_settings_from_payload(record["payload"]["settings"])
        cases, searches, interfaces_by_case, relaxations_by_case, effective = [], [], [], [], []
        edges = record["dependencies"]
        for index, row in enumerate(record["payload"]["cases"]):
            resolved_settings = _campaign_settings_from_payload(row["effective_settings"])

            def get(role: str, ordinal: int, expected: type | None = None, *, allow_unknown_raw=False):
                match = next((cid for r, o, cid in edges if r == role and o == ordinal), None)
                if match is None:
                    return None
                value = codecs.decode_stored_record({"content_id": match, "graph": record["graph"]},
                                                    allow_unknown_raw=allow_unknown_raw)
                if expected is not None and not isinstance(value, expected):
                    raise ProjectPersistenceError(f"Campaign dependency {role} has an invalid decoded type.")
                return value
            a = get("case_surface_a", index, Surface)
            b = get("case_surface_b", index, Surface)
            search = get("case_initial_search", index, InterfaceSearchResult)
            states = tuple(get("case_initial_interface", index * 10000 + k, Interface)
                           for k in range(row["initial_interfaces_count"]))
            relaxations = tuple(get("case_initial_relaxation", index * 10000 + k, RelaxationResult)
                                for k in range(row["initial_relaxations_count"]))
            explicit = tuple(get(f"case_initial_dataset_result:{index}", k,
                                 allow_unknown_raw=_allows_unknown_initial_dataset_raw(resolved_settings))
                             for k in range(row.get("initial_dataset_results_count", 0)))
            case = _case_from_payload(row, a, b, search, states, relaxations, explicit)
            cases.append(case)
            searches.append(search)
            interfaces_by_case.append(states)
            relaxations_by_case.append(relaxations)
            effective.append(resolved_settings)
        campaign = Campaign(record["payload"]["name"], tuple(cases), settings, tuple(effective), record["content_id"],
                            tuple(searches), tuple(interfaces_by_case), tuple(relaxations_by_case))
        return self._attach_campaign(campaign)

    def close(self) -> None:
        """Close project storage without invalidating detached scientific results."""
        self._store.close()

    @suspended()
    def _run_campaign(self, campaign: Any, *, resume: bool = False, reuse: bool = True):
        """Execute snapshot campaign stages, including calculated and manual energetics."""
        self._store.ensure_writable()
        self._check_campaign_scope(campaign.settings, campaign.cases, campaign.effective_settings)
        if "energy" in campaign.settings.stages:
            for settings in campaign.effective_settings:
                if settings.reference_settings is not None:
                    settings.reference_settings.validate_for(settings.energy_convention, require_typed_evidence=True)
                    if settings.surface_relaxation is not None:
                        raise ValueError("surface_relaxation is supported only for calculated adhesion.")
                    continue
                convention = settings.energy_convention
                adhesion = convention is not None and convention.formula == "work_of_adhesion_relaxed_surfaces"
                if convention is not None:
                    convention.reference_capability().raise_for_calculated_references()
                if adhesion:
                    if settings.surface_relaxation is None or settings.surface_relaxation.relax_cell:
                        raise ValueError("Calculated adhesion requires fixed-cell surface_relaxation settings.")
                elif settings.surface_relaxation is not None:
                    raise ValueError("surface_relaxation is supported only for calculated adhesion.")
        with _campaign_lock(self.path / ".campaign.lock"):
            history = self._store.campaign_runs(campaign.declaration_id)
            if history and history[-1]["status"] == "running" and not resume:
                raise ValueError("Previous campaign attempt was interrupted; call run(resume=True) to recover committed checkpoints.")
            source_run = None
            source_checkpoints: tuple[dict[str, Any], ...] = ()
            if resume:
                if not history or history[-1]["status"] not in {"running", "interrupted", "failed", "partial"}:
                    raise ValueError("resume=True requires the latest attempt to be failed, partial, or interrupted.")
                source_run = history[-1]
                if reuse:
                    source_checkpoints = self._store.campaign_checkpoints(source_run["run_id"])
            attempt = (history[-1]["attempt"] + 1) if history else 1
            run_id = f"campaign-run:{uuid.uuid4().hex}"
            self._store.write_campaign_run(run_id=run_id, campaign_id=campaign.declaration_id,
                attempt=attempt, started_at=datetime.now(timezone.utc).isoformat(), status="running")
            self._active_run_id = run_id
            try:
                report, raised = self._execute_campaign_attempt(
                    campaign, run_id, attempt, source_run, source_checkpoints, resume=resume,
                )
                if raised is not None:
                    raise raised
                if report.status == "interrupted":
                    return report
                return report
            finally:
                self._active_run_id = None

    def _execute_campaign_attempt(self, campaign: Any, run_id: str, attempt: int,
                                  source_run: Mapping[str, Any] | None,
                                  source_checkpoints: tuple[dict[str, Any], ...], *, resume: bool):
        from calm.project.campaign_declarations import CampaignCaseResult, CampaignStageOutcome, CampaignReport

        from calm.project.reuse import geometry_eligible, geometry_proof

        source_by_case_stage = {(row["case_ordinal"], row["stage"]): row for row in source_checkpoints}
        case_reports: list[Any] = []
        failures: list[Exception] = []
        case_failed = False
        case_succeeded = False
        reused_any = False
        run_status = "completed"
        for case_index, (case, effective) in enumerate(zip(campaign.cases, campaign.effective_settings, strict=True)):
                outcomes: list[Any] = []
                search_value = case.initial_search
                build_inputs: tuple[Any, ...] = tuple(case.initial_interfaces)
                case_failure = None
                halted = False
                for stage in campaign.settings.stages:
                    resume_ineligible_reason = "deliberate recomputation" if resume and not source_checkpoints else None
                    previous = source_by_case_stage.get((case_index, stage))
                    interrupted_prior = resume and previous is not None and previous["status"] in {
                        "interrupted", "failed", "nonconverged"
                    }
                    if interrupted_prior:
                        if stage in {"refine", "relax", "energy", "dataset"}:
                            resume_ineligible_reason = (
                                f"source checkpoint status {previous['status']!r} is unsuccessful and will be reexecuted"
                            )
                        previous = None
                    if not halted and previous is not None and previous["status"] == "completed":
                        if stage == "dataset":
                            resume_ineligible_reason = "dataset population resolved again from current attempt"
                        elif stage in {"refine", "relax", "energy"}:
                            from calm.project.reuse import resume_stage

                            restored, resume_ineligible_reason = resume_stage(
                                self, campaign, case_index, stage, source_run["run_id"],
                                run_id, outcomes, build_inputs,
                            )
                            if restored is not None:
                                outcomes.append(restored)
                                reused_any = True
                                if stage == "refine":
                                    build_inputs = self._refinement_terminal_interfaces(
                                        restored.results, effective, len(restored.inputs),
                                    )
                                elif stage == "relax":
                                    build_inputs = tuple(item.interface for item in restored.results)
                                continue
                        else:
                            previous_rows = self._store.campaign_checkpoints_by_stage(
                                source_run["run_id"], case_index, stage,
                            )
                            if not geometry_eligible(
                                self, campaign, case_index, stage, previous_rows, search_value,
                            ):
                                resume_ineligible_reason = "geometric input, output or implementation changed"
                            elif stage == "search":
                                outputs = tuple(
                                    codecs.decode_stored_record(self._store.read_content(row["output_content_id"]))
                                    for row in previous_rows if row["output_content_id"] is not None
                                )
                                if len(outputs) != 1:
                                    raise ProjectPersistenceError("Successful search checkpoint does not contain exactly one result.")
                                stage_inputs = (case.surface_a, case.surface_b)
                                input_cid = None
                            else:  # build
                                source_search = search_value or case.initial_search
                                input_cid = (None if source_search is None
                                             else self._stored_content_id(source_search))
                                saved_search_id = (None if not previous_rows
                                                   else previous_rows[0]["input_content_id"])
                                if input_cid is None or input_cid != saved_search_id:
                                    resume_ineligible_reason = "exact upstream search content changed; build checkpoint reexecuted"
                                else:
                                    stage_inputs = self._selection_for_search(
                                        source_search, effective.build_selection, effective.build_settings,
                                    )
                                    outputs = tuple(
                                        codecs.decode_stored_record(self._store.read_content(cid))
                                        for cid in previous_rows[0]["diagnostics"].get("outputs", ())
                                    )
                                    if previous["diagnostics"].get("selected_occurrence_ids") != [
                                        item.occurrence_id for item in stage_inputs
                                    ]:
                                        resume_ineligible_reason = "source search/build selection differs; build checkpoint reexecuted"
                                    elif len(outputs) != len(stage_inputs) or any(
                                        not _build_output_matches(self, candidate, built, effective.build_settings)
                                        for candidate, built in zip(stage_inputs, outputs)
                                    ):
                                        resume_ineligible_reason = "saved built Interface differs from selected recipe"
                            if resume_ineligible_reason is None:
                                if stage == "search":
                                    search_value = outputs[0]
                                else:
                                    build_inputs = outputs
                                output_ids = tuple(row["output_content_id"] for row in previous_rows)
                                diagnostics = dict(previous["diagnostics"])
                                diagnostics["reused_from_run"] = source_run["run_id"]
                                if stage == "build":
                                    diagnostics["outputs"] = list(output_ids)
                                self._write_stage_checkpoint(
                                    run_id, case_index, stage, campaign.declaration_id,
                                    input_id=input_cid, outputs=output_ids, status="completed",
                                    diagnostics=diagnostics,
                                )
                                outcomes.append(CampaignStageOutcome(
                                    stage, "completed", inputs=stage_inputs, results=outputs,
                                    reused=True, source_run_id=source_run["run_id"],
                                ))
                                reused_any = True
                                continue
                    if halted:
                        self._write_simple_checkpoint(run_id, case_index, stage, campaign.declaration_id,
                            "not_run", {"reason": "an earlier stage failed"})
                        outcomes.append(CampaignStageOutcome(stage, "not_run",
                            failure={"reason": "an earlier stage failed"}))
                        continue
                    dataset_inputs = ()
                    try:
                        if stage == "dataset":
                            from calm.project.campaign_dataset import dataset_name, dataset_population

                            dataset_inputs = dataset_population(effective, case, outcomes, self._closure,
                                                                self._refinement_terminal_interfaces)
                            if not dataset_inputs:
                                raise ValueError("Dataset stage has no eligible sources.")
                            dataset = self.create_dataset(dataset_name(campaign.name, case, effective), dataset_inputs,
                                                          settings=effective.dataset_settings)
                            input_ids = [self._closure(item)[1] for item in dataset_inputs]
                            self._write_stage_checkpoint(run_id, case_index, stage, campaign.declaration_id,
                                input_id=input_ids[0], outputs=(dataset.content_id,), status="completed", diagnostics={
                                    "input_content_ids": input_ids, "resume_ineligible_reason": resume_ineligible_reason,
                                })
                            outcomes.append(CampaignStageOutcome(stage, "completed", inputs=dataset_inputs, results=(dataset,)))
                            continue
                        if stage == "refine":
                            if resume_ineligible_reason and not self._campaign_stage_inputs(
                                    "refine", case, outcomes, build_inputs):
                                resume_ineligible_reason = f"{resume_ineligible_reason}; no current upstream inputs available to rerun refinement"
                            self._execute_refinement_stage(
                                campaign, case, effective, case_index, run_id,
                                outcomes, build_inputs, failures,
                                resume_ineligible_reason=resume_ineligible_reason,
                            )
                            if outcomes[-1].status != "completed":
                                case_failure = outcomes[-1].failure or {"reason": "refinement did not complete"}
                                halted = True
                            else:
                                build_inputs = self._refinement_terminal_interfaces(
                                    outcomes[-1].results, effective, len(outcomes[-1].inputs),
                                )
                            continue
                        if stage == "relax":
                            self._execute_relaxation_stage(
                                campaign, case, effective, case_index, run_id,
                                outcomes, build_inputs, failures,
                                resume_ineligible_reason=resume_ineligible_reason,
                            )
                            if outcomes[-1].status != "completed":
                                case_failure = outcomes[-1].failure or {"reason": "relaxation did not converge"}
                                halted = True
                            else:
                                build_inputs = tuple(result.interface for result in outcomes[-1].results)
                            continue
                        if stage == "energy":
                            self._execute_energy_stage(
                                campaign, case, effective, case_index, run_id, outcomes, build_inputs,
                                failures, resume_ineligible_reason=resume_ineligible_reason,
                            )
                            if outcomes[-1].status == "failed":
                                case_failure = outcomes[-1].failure
                                halted = True
                            continue
                        if stage == "search":
                            from calm.interface.search import search_interfaces
                            search_value = search_interfaces(case.surface_a, case.surface_b, settings=effective.search_settings)
                            output_ids = self._persist_campaign_results((search_value,))
                            outcome = CampaignStageOutcome(stage, "completed", inputs=(case.surface_a, case.surface_b),
                                                           results=(search_value,))
                            self._write_stage_checkpoint(run_id, case_index, stage, campaign.declaration_id,
                                input_id=None, outputs=output_ids, status="completed", diagnostics={
                                    "proof": geometry_proof(stage, effective, [
                                        self._stored_content_id(item) for item in (case.surface_a, case.surface_b)
                                    ], output_ids),
                                    "n_admitted": search_value.n_admitted, "n_retained": search_value.n_retained,
                                    "scientific_id": search_value.scientific_id,
                                })
                            outcomes.append(outcome)
                        else:
                            search_source = search_value or case.initial_search
                            if search_source is None:
                                raise ValueError("build stage has no completed or explicitly supplied search.")
                            selected = self._selection_for_search(
                                search_source, effective.build_selection, effective.build_settings
                            )
                            if not selected:
                                raise ValueError("build selection contains no candidates.")
                            build_inputs = tuple(selected)
                            built = tuple(candidate.build(settings=effective.build_settings) for candidate in selected)
                            output_ids = self._persist_campaign_results(built)
                            source_id = self._stored_content_id(search_source)
                            outcome = CampaignStageOutcome(stage, "completed", inputs=tuple(selected), results=built)
                            self._write_stage_checkpoint(run_id, case_index, stage, campaign.declaration_id,
                                input_id=source_id, outputs=output_ids, status="completed",
                                diagnostics={"proof": geometry_proof(stage, effective, [source_id], output_ids),
                                             "selected_occurrence_ids": [candidate.occurrence_id for candidate in selected],
                                             "outputs": list(output_ids)})
                            outcomes.append(outcome)
                            # The build output Interfaces, not candidate recipes,
                            # are the inputs to a following relaxation stage.
                            build_inputs = built
                    except (KeyboardInterrupt, SystemExit):
                        self._write_simple_checkpoint(run_id, case_index, stage, campaign.declaration_id,
                            "interrupted", {"type": "KeyboardInterrupt", "message": "interrupted during stage"})
                        self._store.finish_campaign_run(run_id=run_id, status="interrupted",
                                                        ended_at=datetime.now(timezone.utc).isoformat())
                        raise
                    except (TypeError, ValueError, LookupError, RuntimeError, SnapshotNameConflictError) as exc:
                        if isinstance(exc, SnapshotNameConflictError) and stage != "dataset":
                            raise
                        failure = {"type": type(exc).__name__, "message": str(exc)}
                        failures.append(exc)
                        case_failure = failure
                        halted = True
                        stage_inputs = (self._campaign_stage_inputs(stage, case, outcomes, build_inputs)
                                        if stage in {"refine", "relax"} else dataset_inputs if stage == "dataset" else build_inputs)
                        outcome = CampaignStageOutcome(stage, "failed", inputs=stage_inputs, failure=failure)
                        outcomes.append(outcome)
                        diagnostics = failure
                        if stage == "dataset":
                            diagnostics = {**failure, "failure": failure,
                                           "population_resolved": bool(dataset_inputs),
                                           "resume_ineligible_reason": resume_ineligible_reason}
                        elif stage in {"refine", "relax"}:
                            diagnostics = {**failure, "failure": failure,
                                           "input_content_ids": [self._stored_content_id(item)
                                                                 for item in stage_inputs]}
                        self._write_simple_checkpoint(run_id, case_index, stage, campaign.declaration_id,
                                                      "failed", diagnostics)
                        # The halted path records not_run for all remaining
                        # stages, including skip and raise policies.
                state = "skipped" if case_failure is not None and campaign.settings.on_error == "skip" else "failed" if case_failure else "completed"
                case_failed |= state == "failed"
                case_succeeded |= state == "completed"
                reused_outcomes = tuple(outcome for outcome in outcomes if outcome.reused)
                case_reports.append(CampaignCaseResult(case, state, tuple(outcomes), effective,
                    reused=bool(reused_outcomes),
                    source_run_id=(reused_outcomes[0].source_run_id if reused_outcomes else None)))
                if case_failure and campaign.settings.on_error == "raise":
                    for remaining in range(case_index + 1, len(campaign.cases)):
                        pending = campaign.cases[remaining]
                        pending_outcomes = []
                        for pending_stage in campaign.settings.stages:
                            self._write_simple_checkpoint(run_id, remaining, pending_stage,
                                campaign.declaration_id, "not_run", {"reason": "previous case failed"})
                            pending_outcomes.append(CampaignStageOutcome(pending_stage, "not_run",
                                failure={"reason": "previous case failed"}))
                        case_reports.append(CampaignCaseResult(pending, "not_run", tuple(pending_outcomes),
                                                               campaign.effective_settings[remaining]))
                    break
        status = (run_status if run_status == "interrupted" else "failed" if case_failed and not case_succeeded else "partial" if case_failed
                  else "skipped" if case_reports and all(item.status == "skipped" for item in case_reports)
                  else "completed")
        self._store.finish_campaign_run(run_id=run_id, status=status,
                                        ended_at=datetime.now(timezone.utc).isoformat())
        reused_sources = tuple(dict.fromkeys(
            outcome.source_run_id for case_result in case_reports
            for outcome in case_result.stages if outcome.reused and outcome.source_run_id is not None
        ))
        report = CampaignReport(campaign.name, run_id, attempt, status, tuple(case_reports),
            reused_any, reused_sources)
        return report, (failures[0] if failures and campaign.settings.on_error == "raise" else None)

    def _execute_relaxation_stage(self, campaign: Any, case: Any, effective: Any,
                                  case_index: int, run_id: str, outcomes: list[Any],
                                  build_inputs: tuple[Any, ...],
                                  failures: list[Exception], *, resume_ineligible_reason: str | None = None) -> None:
        """Run and checkpoint one managed fixed/in-plane relaxation stage."""
        from calm.interface.refinement.relaxation import relax_interface
        from calm.project.campaign_declarations import CampaignStageOutcome

        targets = self._campaign_stage_inputs("relax", case, outcomes, build_inputs)
        if not targets:
            raise ValueError("relax stage requires explicitly supplied or built Interfaces")
        relaxation_potential = case.potential if case.potential is not None else effective.potential
        if relaxation_potential is None:
            raise ValueError(f"Case {case.name} relaxation requires a Potential specification.")
        relaxation_results = tuple(relax_interface(
            interface, potential=relaxation_potential, settings=effective.relax_settings,
        ) for interface in targets)
        result_content_ids = self._persist_campaign_results(relaxation_results)
        converged = all(result.converged and result.interface is not None for result in relaxation_results)
        status = "completed" if converged else "failed"
        diagnostics = {
            "type": "NonconvergedRelaxation" if not converged else "RelaxationStage",
            "message": None if converged else "One or more interface relaxations did not converge.",
            "relax_settings": effective.relax_settings.to_dict(),
            "potential_spec": relaxation_potential.to_spec(),
            "calculator_uids": [result.calculator_evidence.get("calculator_uid")
                                 for result in relaxation_results],
            "input_interface_ids": [interface.scientific_id for interface in targets],
            "input_content_ids": [self._stored_content_id(interface) for interface in targets],
            "settings_signature": effective.relax_settings.to_dict(),
            "calculator_evidence": [dict(result.calculator_evidence) for result in relaxation_results],
            "result_content_ids": list(result_content_ids),
            "trajectory_owners": [
                result.retained.trajectory.owner if result.retained and result.retained.trajectory else None
                for result in relaxation_results
            ],
            "converged": [result.converged for result in relaxation_results],
            "resume_ineligible_reason": resume_ineligible_reason,
        }
        from calm.project.reuse import stage_proof

        diagnostics["proof"] = stage_proof(
            self, "relax", effective, diagnostics["input_content_ids"], result_content_ids,
        ) if converged else None
        self._write_stage_checkpoint(
            run_id, case_index, "relax", campaign.declaration_id,
            input_id=self._stored_content_id(targets[0]), outputs=result_content_ids,
            status=status, diagnostics=diagnostics,
        )
        failure = None if converged else {
            "type": "NonconvergedRelaxation",
            "message": "One or more interface relaxations did not converge.",
        }
        outcomes.append(CampaignStageOutcome(
            stage="relax", status="completed" if converged else "failed",
            inputs=targets, results=relaxation_results, failure=failure,
        ))
        if not converged:
            failures.append(RuntimeError(failure["message"]))

    def _execute_refinement_stage(self, campaign: Any, case: Any, effective: Any,
                                  case_index: int, run_id: str, outcomes: list[Any],
                                  build_inputs: tuple[Any, ...],
                                  failures: list[Exception], *, resume_ineligible_reason: str | None = None) -> None:
        """Run the declared strain scan, then registry search, retaining each result."""
        from calm.interface.refinement.registry_search import search_registry
        from calm.interface.refinement.scan import scan_strain_partition
        from calm.project.campaign_declarations import CampaignStageOutcome

        targets = self._campaign_stage_inputs("refine", case, outcomes, build_inputs)
        if not targets:
            raise ValueError("refine stage requires explicitly supplied or built Interfaces")
        potential = case.potential if case.potential is not None else effective.potential
        if potential is None:
            raise ValueError(f"Case {case.name} refinement requires a Potential specification.")

        results = []
        terminal_interfaces = []
        failures_by_item = []
        for source in targets:
            current = source
            if effective.strain_settings is not None:
                try:
                    scan = scan_strain_partition(
                        current, potential=potential, settings=effective.strain_settings,
                        convention=effective.strain_convention,
                    )
                except (TypeError, ValueError, LookupError, RuntimeError) as exc:
                    failures_by_item.append({
                        "type": type(exc).__name__, "message": str(exc),
                        "operation": "scan_strain_partition",
                        "input_interface_id": source.scientific_id,
                    })
                    break
                results.append(scan)
                if scan.status != "completed" or scan.best_interface is None:
                    failures_by_item.append({
                        "type": "IncompleteStrainPartitionScan",
                        "message": f"Strain scan status={scan.status!r} has no completed best state.",
                        "input_interface_id": source.scientific_id,
                    })
                    break
                current = scan.best_interface
            if effective.registry_settings is not None:
                try:
                    registry = search_registry(
                        current, potential=potential, settings=effective.registry_settings,
                    )
                except (TypeError, ValueError, LookupError, RuntimeError) as exc:
                    failures_by_item.append({
                        "type": type(exc).__name__, "message": str(exc),
                        "operation": "search_registry",
                        "input_interface_id": current.scientific_id,
                    })
                    break
                results.append(registry)
                if registry.status != "completed" or registry.best_interface is None:
                    failures_by_item.append({
                        "type": "IncompleteRegistrySearch",
                        "message": f"Registry search status={registry.status!r} has no completed best state.",
                        "input_interface_id": source.scientific_id,
                    })
                    break
                current = registry.best_interface
            terminal_interfaces.append(current)
            if failures_by_item:
                break

        completed = not failures_by_item and len(terminal_interfaces) == len(targets)
        output_ids = self._persist_campaign_results(tuple(results))
        failure = None if completed else {
            "type": "IncompleteRefinement",
            "message": "One or more refinement operations did not produce a completed best state.",
            "items": failures_by_item,
        }
        from calm.project.reuse import stage_proof

        input_ids = [self._stored_content_id(item) for item in targets]
        self._write_stage_checkpoint(
            run_id, case_index, "refine", campaign.declaration_id,
            input_id=self._stored_content_id(targets[0]), outputs=output_ids,
            status="completed" if completed else "failed",
            diagnostics={
                "potential_spec": potential.to_spec(),
                "strain_settings": (None if effective.strain_settings is None
                                    else effective.strain_settings.to_dict()),
                "registry_settings": (None if effective.registry_settings is None
                                      else effective.registry_settings.to_dict()),
                "strain_convention": (None if effective.strain_convention is None
                                      else effective.strain_convention.to_dict()),
                "input_interface_ids": [item.scientific_id for item in targets],
                "input_content_ids": input_ids,
                "proof": stage_proof(self, "refine", effective, input_ids, output_ids) if completed else None,
                "settings_signature": {
                    "strain": None if effective.strain_settings is None else effective.strain_settings.to_dict(),
                    "registry": None if effective.registry_settings is None else effective.registry_settings.to_dict(),
                    "convention": None if effective.strain_convention is None else effective.strain_convention.to_dict(),
                },
                "result_types": [type(item).__name__ for item in results],
                "operation_statuses": [item.status for item in results],
                "best_interface_ids": [item.scientific_id for item in terminal_interfaces],
                "result_content_ids": list(output_ids),
                "failure": failure,
                "resume_ineligible_reason": resume_ineligible_reason,
            },
        )
        outcomes.append(CampaignStageOutcome(
            stage="refine", status="completed" if completed else "failed",
            inputs=targets, results=tuple(results), failure=failure,
        ))
        if not completed:
            failures.append(RuntimeError(failure["message"]))

    def _execute_energy_stage(self, campaign: Any, case: Any, effective: Any,
                              case_index: int, run_id: str, outcomes: list[Any],
                              build_inputs: tuple[Any, ...], failures: list[Exception], *,
                              resume_ineligible_reason: str | None) -> None:
        """Evaluate the latest exact states and checkpoint each ordered input/result pair."""
        from calm.calculators.exceptions import CalculatorError
        from calm.interface.energy.standalone import (
            derive_interfacial_energy, evaluate_reference_energies, manual_reference_energies,
        )
        from calm.interface.refinement.relaxation import RelaxationResult, evaluate_energy
        from calm.project.campaign_declarations import CampaignStageOutcome

        from calm.project.reuse import energy_targets, stage_proof

        targets = energy_targets(case, outcomes, build_inputs)
        if not targets:
            raise ValueError("energy stage requires eligible current or explicitly declared inputs")

        results = []
        rows = []
        item_failures = []
        input_ids = []
        convention = effective.energy_convention
        for ordinal, target in enumerate(targets):
            input_id = self._closure(target)[1]
            input_ids.append(input_id)
            item_results = []
            status = "completed"
            try:
                if isinstance(target, RelaxationResult):
                    if not target.converged or target.interface is None:
                        raise ValueError("Energy input RelaxationResult must be converged.")
                    interface = target.interface
                else:
                    interface = target
                raw = evaluate_energy(interface, potential=effective.potential, settings=effective.energy_settings)
                item_results.append(raw)
                if convention is not None:
                    if effective.reference_settings is not None:
                        # Standalone validation binds the evidence to this exact raw-energy target.
                        references = manual_reference_energies(raw, convention=convention,
                                                               settings=effective.reference_settings)
                    else:
                        # Keep the actual relaxation evidence, not just its terminal geometry.
                        references = evaluate_reference_energies(
                            target, convention=convention, potential=effective.potential,
                            settings=effective.energy_settings, surface_relaxation=effective.surface_relaxation,
                        )
                    item_results.append(references)
                    item_results.append(derive_interfacial_energy(raw, references, convention=convention))
            except (CalculatorError, TypeError, ValueError, LookupError, RuntimeError) as exc:
                failures.append(exc)
                item_failures.append({"ordinal": ordinal, "type": type(exc).__name__, "message": str(exc)})
                status = "failed"
            output_ids = self._persist_campaign_results(tuple(item_results))
            results.extend(item_results)
            for output_id in output_ids or (None,):
                rows.append({"run_id": run_id, "case_ordinal": case_index, "stage": "energy",
                             "item_ordinal": len(rows), "status": status,
                             "input_declaration_id": campaign.declaration_id, "input_content_id": input_id,
                             "output_content_id": output_id})

        failure = None
        if item_failures:
            failure = {"type": item_failures[0]["type"], "message": item_failures[0]["message"],
                       "items": item_failures}
        diagnostics = {"failure": failure, "resume_ineligible_reason": resume_ineligible_reason}
        # Several output rows may share an input. Keep its declared multiplicity.
        diagnostics["input_content_ids"] = input_ids
        if failure is None:
            diagnostics["proof"] = stage_proof(
                self, "energy", effective, input_ids, [row["output_content_id"] for row in rows],
            )
        self._store.write_campaign_stage_checkpoint(
            run_id=run_id, case_ordinal=case_index, stage="energy",
            checkpoints=tuple({**row, "diagnostics": diagnostics} for row in rows),
        )
        outcomes.append(CampaignStageOutcome("energy", "failed" if failure else "completed",
                                            inputs=targets, results=tuple(results), failure=failure))

    def _campaign_stage_inputs(self, stage: str, case: Any, outcomes: list[Any],
                               build_inputs: tuple[Any, ...]) -> tuple[Any, ...]:
        """Resolve scientific inputs using only the current attempt's state."""
        predecessors = ("build",) if stage == "refine" else ("build", "refine")
        if any(outcome.stage in predecessors and outcome.status != "completed"
               for outcome in outcomes):
            return ()
        for outcome in reversed(outcomes):
            if outcome.stage in predecessors:
                # A successful refine stage has advanced build_inputs to the
                # selected terminal Interfaces, independently of report inputs.
                return build_inputs if outcome.stage == "refine" else tuple(outcome.results)
        return tuple(case.initial_interfaces)

    def _calculator_checkpoint_ineligibility(self, stage: str, checkpoint: Mapping[str, Any],
                                             outputs: tuple[Any, ...], effective: Any, case: Any,
                                             inputs: tuple[Any, ...], *, verified_ids=None) -> str:
        potential = case.potential if case.potential is not None else effective.potential
        if potential is None:
            return "calculator specification is absent"
        if not outputs or any(not _successful_operation_result(stage, result) for result in outputs):
            return "checkpoint does not contain successful scientific results"
        diagnostics = checkpoint["diagnostics"]
        expected_content_ids = (tuple(verified_ids[0]) if verified_ids is not None
                                else tuple(self._stored_content_id(value) for value in inputs))
        recorded_content_ids = tuple(diagnostics.get("input_content_ids", ()))
        if None in expected_content_ids or recorded_content_ids != expected_content_ids:
            return "exact scientific input content identity differs or is unavailable"
        if stage == "refine":
            expected_settings = {
                "strain": None if effective.strain_settings is None else effective.strain_settings.to_dict(),
                "registry": None if effective.registry_settings is None else effective.registry_settings.to_dict(),
                "convention": None if effective.strain_convention is None else effective.strain_convention.to_dict(),
            }
        else:
            expected_settings = effective.relax_settings.to_dict()
        if diagnostics.get("settings_signature") != expected_settings:
            return "resolved operation settings or convention differ"
        expected_spec = potential.to_spec()
        if diagnostics.get("potential_spec") != expected_spec:
            return "calculator specification differs"
        from calm.project.reuse import UNKNOWN, stage_proof

        proof = diagnostics.get("proof")
        if not proof:
            return UNKNOWN
        output_ids = (verified_ids[1] if verified_ids is not None
                      else [self._stored_content_id(value) for value in outputs])
        if proof != stage_proof(self, stage, effective, expected_content_ids, output_ids):
            return "implementation or output evidence differs; checkpoint reexecuted"
        return ""

    def _calculator_checkpoint_eligible(self, stage: str, checkpoint: Mapping[str, Any],
                                        outputs: tuple[Any, ...], effective: Any, case: Any,
                                        inputs: tuple[Any, ...]) -> bool:
        return not self._calculator_checkpoint_ineligibility(
            stage, checkpoint, outputs, effective, case, inputs,
        )

    @staticmethod
    def _refinement_terminal_interfaces(results: tuple[Any, ...], effective: Any,
                                        input_count: int) -> tuple[Any, ...]:
        from calm.interface.refinement.registry_search import RegistrySearchResult
        from calm.interface.refinement.scan import StrainPartitionScan

        operations_per_input = int(effective.strain_settings is not None) + int(
            effective.registry_settings is not None
        )
        if operations_per_input < 1 or len(results) != input_count * operations_per_input:
            return ()
        terminal = []
        for index in range(operations_per_input - 1, len(results), operations_per_input):
            result = results[index]
            if isinstance(result, (StrainPartitionScan, RegistrySearchResult)):
                if result.status != "completed" or result.best_interface is None:
                    return ()
                terminal.append(result.best_interface)
        return tuple(terminal)

    def _write_simple_checkpoint(self, run_id: str, case_index: int, stage: str,
                                 declaration_id: str, status: str, diagnostics: Mapping[str, Any]) -> None:
        if status == "failed" and diagnostics.get("type") == "KeyboardInterrupt":
            status = "interrupted"
        self._store.write_campaign_checkpoint(run_id=run_id, case_ordinal=case_index, stage=stage,
            item_ordinal=0, status=status, diagnostics=diagnostics,
            input_declaration_id=declaration_id)

    def _select_campaign_candidates(self, search: Any, selection: Any) -> tuple[Any, ...]:
        if selection.mode == "explicit":
            indexed = {candidate.occurrence_id: candidate for candidate in search.candidates}
            if any(identifier not in indexed for identifier in selection.occurrence_ids):
                raise ValueError("Explicit build selection contains an absent candidate occurrence.")
            return tuple(indexed[identifier] for identifier in selection.occurrence_ids)
        collection = search.candidates
        if selection.mode == "pareto_top":
            collection = collection.pareto(scope="search")
        return tuple(collection.top(selection.n, by=selection.by))

    def _persist_campaign_results(self, results: tuple[Any, ...]) -> tuple[str, ...]:
        ids = []
        for result in results:
            nodes, root = self._closure(result)
            self._store.write_snapshot_graph(tuple(nodes.values()), root_content_id=root)
            ids.append(root)
        return tuple(ids)

    def _selection_for_search(self, search: Any, selection: Any, build_settings: Any):
        if selection.mode == "explicit":
            selected = {candidate.occurrence_id: candidate for candidate in search.candidates}
            missing = [item for item in selection.occurrence_ids if item not in selected]
            if missing:
                raise ValueError(f"Explicit candidate occurrence IDs are absent: {missing!r}.")
            return tuple(selected[item] for item in selection.occurrence_ids)
        candidates = search.candidates
        if selection.mode == "pareto_top":
            candidates = candidates.pareto(scope="search")
        return tuple(candidates.top(selection.n, by=selection.by))

    def _stored_content_id(self, value: Any) -> str | None:
        try:
            return self._closure(value)[1]
        except (TypeError, ValueError):
            return None

    def _write_stage_checkpoint(self, run_id: str, case_index: int, stage: str,
                                declaration_id: str, *, input_id: str | None,
                                outputs: tuple[str | None, ...], status: str, diagnostics: Mapping[str, Any]) -> None:
        rows = tuple({"run_id": run_id, "case_ordinal": case_index, "stage": stage,
            "item_ordinal": ordinal, "status": status,
            "input_declaration_id": declaration_id, "input_content_id": input_id,
            "output_content_id": output_id, "diagnostics": diagnostics}
            for ordinal, output_id in enumerate(outputs)) or ({
                "run_id": run_id, "case_ordinal": case_index, "stage": stage, "item_ordinal": 0,
                "status": status, "input_declaration_id": declaration_id,
                "input_content_id": input_id, "output_content_id": None, "diagnostics": diagnostics,
            },)
        self._store.write_campaign_stage_checkpoint(run_id=run_id, case_ordinal=case_index,
            stage=stage, checkpoints=rows)

    def _restore_campaign_stage(self, checkpoint: Mapping[str, Any], campaign: Any, case: Any,
                                source_run_id: str):
        from calm.project.campaign_declarations import CampaignStageOutcome
        if checkpoint["input_declaration_id"] != campaign.declaration_id:
            raise ValueError("Resume checkpoint declaration identity does not match current campaign.")
        rows = self._store.campaign_checkpoints_by_stage(
            source_run_id, checkpoint["case_ordinal"], checkpoint["stage"]
        )
        search = None
        if checkpoint["stage"] == "build" and rows:
            search_id = rows[0]["input_content_id"]
            if search_id is None:
                raise ProjectPersistenceError("Build checkpoint is missing retained source search.")
            search = codecs.decode_stored_record(self._store.read_content(search_id))
            if type(search).__name__ != "InterfaceSearchResult":
                raise ProjectPersistenceError("Build checkpoint source is not an InterfaceSearchResult.")
        if checkpoint["stage"] == "build" and rows:
            output_ids = rows[0]["diagnostics"].get("outputs", [])
            materialized = tuple(codecs.decode_stored_record(self._store.read_content(cid)) for cid in output_ids)
        else:
            materialized = tuple(
                codecs.decode_stored_record(self._store.read_content(row["output_content_id"]))
                for row in rows if row["output_content_id"] is not None
            )
        inputs = ()
        if checkpoint["stage"] == "search":
            inputs = (case.surface_a, case.surface_b)
        elif checkpoint["stage"] == "build":
            source_search = search if checkpoint["stage"] == "build" and rows else next(
                (item for item in materialized if type(item).__name__ == "InterfaceSearchResult"), None)
            if source_search is None:
                source_search = case.initial_search
            if source_search is not None:
                effective = campaign.effective_settings[checkpoint["case_ordinal"]]
                inputs = tuple(self._selection_for_search(source_search,
                    effective.build_selection, effective.build_settings))
        return CampaignStageOutcome(
            checkpoint["stage"], "completed", inputs=inputs, results=materialized, reused=True
        )

    def _campaign_reports(self, campaign: Any):
        reports = []
        for run in self._store.campaign_runs(campaign.declaration_id):
            report = self._report_from_run(campaign, run)
            object.__setattr__(report, "_project", self)
            reports.append(report)
        return tuple(reports)

    def _attach_campaign(self, campaign: Any):
        object.__setattr__(campaign, "_project", self)
        return campaign

    def _report_from_run(self, campaign: Any, run: Mapping[str, Any]):
        from calm.project.campaign_declarations import (
            CampaignCaseResult, CampaignReport, CampaignStageOutcome, case_status, checkpoint_status,
        )

        rows = self._store.campaign_checkpoints(run["run_id"])
        grouped = {}
        for row in rows:
            grouped.setdefault((row["case_ordinal"], row["stage"]), []).append(row)
        cases = []
        for index, case in enumerate(campaign.cases):
            outcomes = []
            effective = campaign.effective_settings[index]
            for stage in campaign.settings.stages:
                stage_rows = sorted(grouped.get((index, stage), ()),
                                    key=lambda item: item["item_ordinal"])
                if not stage_rows:
                    outcomes.append(CampaignStageOutcome(stage, "unfinished"))
                    continue
                row = stage_rows[0]
                diagnostics = row["diagnostics"]
                output_ids = tuple(item["output_content_id"] for item in stage_rows
                                   if item["output_content_id"] is not None)
                if stage == "build" and diagnostics.get("outputs"):
                    output_ids = tuple(diagnostics["outputs"])
                results = tuple(codecs.decode_stored_record(self._store.read_content(cid))
                                for cid in output_ids)
                stage_status = checkpoint_status(
                    (item["status"], item["output_content_id"] is not None) for item in stage_rows
                )
                inputs = ()
                failure = None
                if stage_status in {"failed", "skipped", "interrupted", "not_run"}:
                    failure = diagnostics.get("failure") or diagnostics
                    if stage == "relax" and diagnostics.get("type") == "NonconvergedRelaxation":
                        failure = {key: diagnostics[key] for key in ("type", "message")}
                if stage_status == "completed" and stage == "search":
                    inputs = (case.surface_a, case.surface_b)
                elif stage_status == "completed" and stage == "build":
                    search_id = row["input_content_id"]
                    if search_id is None:
                        raise ProjectPersistenceError("Build checkpoint is missing retained source search.")
                    search = codecs.decode_stored_record(self._store.read_content(search_id))
                    inputs = self._selection_for_search(search, effective.build_selection,
                                                        effective.build_settings)
                elif stage_status == "failed" and stage == "build":
                    # Older failed checkpoints omit their selected inputs. Recover
                    # them from the exact, already retained search and selector.
                    search = next((item.results[0] for item in outcomes
                                   if item.stage == "search" and item.status == "completed"), case.initial_search)
                    if search is not None:
                        try:
                            inputs = self._selection_for_search(search, effective.build_selection,
                                                                effective.build_settings)
                        except (TypeError, ValueError, LookupError, RuntimeError):
                            pass  # The selection itself failed; there are no selected inputs.
                elif stage == "energy" and row["input_content_id"] is not None:
                    input_ids = diagnostics.get("input_content_ids", [item["input_content_id"] for item in stage_rows])
                    inputs = tuple(codecs.decode_stored_record(self._store.read_content(cid)) for cid in input_ids)
                elif stage == "dataset" and (diagnostics.get("population_resolved") or stage_status == "completed"):
                    from calm.project.campaign_dataset import dataset_population

                    inputs = dataset_population(effective, case, outcomes, self._closure,
                                                self._refinement_terminal_interfaces)
                    if stage_status == "completed" and [self._closure(item)[1] for item in inputs] != diagnostics["input_content_ids"]:
                        raise ProjectPersistenceError("Dataset checkpoint inputs disagree with the retained population.")
                elif stage in {"refine", "relax", "dataset"} and stage_status in {"completed", "failed"}:
                    if "input_content_ids" in diagnostics:
                        inputs = tuple(codecs.decode_stored_record(self._store.read_content(cid))
                                       for cid in diagnostics["input_content_ids"])
                    elif stage == "refine" and results:
                        # Earlier checkpoints retained the source population in the declaration/build.
                        built = next((item for item in outcomes if item.stage == "build"
                                      and item.status == "completed"), None)
                        inputs = tuple(built.results) if built is not None else tuple(case.initial_interfaces)
                    elif stage == "relax" and results:
                        inputs = tuple(item.input_interface for item in results)
                reused_from_run = diagnostics.get("reused_from_run")
                outcomes.append(CampaignStageOutcome(stage, stage_status,
                    inputs=inputs, results=results, failure=failure,
                    reused=reused_from_run is not None, source_run_id=reused_from_run))
            status = case_status((item.status for item in outcomes), effective.on_error)
            reused_outcomes = tuple(outcome for outcome in outcomes if outcome.reused)
            cases.append(CampaignCaseResult(case, status, tuple(outcomes), campaign.effective_settings[index],
                reused=bool(reused_outcomes),
                source_run_id=(reused_outcomes[0].source_run_id if reused_outcomes else None)))
        reused_sources = tuple(dict.fromkeys(
            outcome.source_run_id for case_result in cases
            for outcome in case_result.stages if outcome.reused and outcome.source_run_id is not None
        ))
        return CampaignReport(campaign.name, run["run_id"], run["attempt"], run["status"], tuple(cases),
            reused=any(case_result.reused for case_result in cases), source_run_ids=reused_sources)

    def __enter__(self) -> "SnapshotProject":
        self._ensure_open()
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def _ensure_open(self) -> None:
        if self._store.closed:
            raise ProjectPersistenceError("Snapshot Project is closed.")

    @suspended()
    def _closure(self, root: Any, *, publish=None) -> tuple[dict[str, StoredSnapshot], str]:
        from calm.project.campaign_declarations import Campaign

        if isinstance(root, Campaign):
            return _campaign_declaration_record(self, root)
        return self._scientific_closure(root, publish=publish)

    @staticmethod
    def _scientific_closure(root: Any, *, publish=None) -> tuple[dict[str, StoredSnapshot], str]:
        """Encode typed scientific dependencies without opening a project."""
        nodes: dict[str, StoredSnapshot] = {}
        active: set[int] = set()
        encoded: dict[int, tuple[Any, str]] = {}
        surfaces: dict[tuple[str, str], tuple[codecs.Surface, str]] = {}

        def add(record: StoredSnapshot) -> str:
            payload, edges, cid = _normalize(record)
            if publish is None:
                nodes[cid] = record
            else:
                publish(record, payload, edges, cid)
            return cid

        def encode(obj: Any) -> str:
            # Keep the object alive alongside its ID. Some getters return
            # temporary snapshots whose Python IDs could otherwise be reused.
            cached = encoded.get(id(obj))
            if cached is not None:
                return cached[1]
            cid = encode_new(obj)
            if not isinstance(obj, codecs.Surface):
                encoded[id(obj)] = obj, cid
            return cid

        def encode_new(obj: Any) -> str:
            marker = id(obj)
            if marker in active:
                raise ValueError("Scientific dependency graph contains a cycle.")
            active.add(marker)
            try:
                if isinstance(obj, codecs.Material):
                    if obj.state == "optimized_bulk" and obj.input_material is None:
                        raise ValueError("Optimized Material lacks its retained input_material dependency.")
                    parent_id = None if obj.input_material is None else encode(obj.input_material)
                    return add(codecs.encode_material(
                        obj, input_material=obj.input_material,
                        input_material_content_id=parent_id,
                    ))
                if isinstance(obj, codecs.Surface):
                    # Candidates expose detached surface copies. Scientific IDs
                    # narrow the lookup but do not cover all stored evidence.
                    material_id = encode(obj.material)
                    key = obj.scientific_id, material_id
                    prior = surfaces.get(key)
                    if prior is not None and codecs._same_surface_inputs(prior[0], obj):
                        return prior[1]
                    cid = add(codecs.encode_surface(obj, material_content_id=material_id))
                    surfaces[key] = obj, cid
                    return cid
                if isinstance(obj, codecs.SurfaceCollection):
                    return add(codecs.encode_surface_collection(
                        obj, member_content_ids=tuple(encode(item) for item in obj)
                    ))

                from calm.interface.model import Interface, InterfaceCandidate, CandidateCollection
                from calm.interface.results import InterfaceSearchResult
                from calm.bulk.optimization import BulkOptimizationResult
                from calm.interface.refinement.relaxation import RelaxationResult, EnergyResult
                from calm.interface.energy.standalone import ReferenceEnergySet, InterfacialEnergyResult
                from calm.interface.refinement.scan import StrainPartitionScan
                from calm.interface.refinement.registry_search import RegistrySearchResult
                from calm.project.learning_projection import sample_snapshot
                from calm.types import LearningSample

                if isinstance(obj, LearningSample):
                    if isinstance(obj.relaxation, RelaxationResult) and obj.relaxation.converged:
                        if encode(obj.relaxation.interface) != encode(obj.relaxation.terminal_interface):
                            raise ValueError("LearningSample relaxation output is not its exact terminal Interface.")
                    return add(sample_snapshot(
                        encode(obj.relaxation), encode(obj.raw_energy),
                        None if obj.thermodynamic is None else encode(obj.thermodynamic),
                    ))

                if isinstance(obj, InterfaceCandidate):
                    a, b = encode(obj.surface_a), encode(obj.surface_b)
                    return add(codecs.encode_candidate(obj, surface_a_content_id=a, surface_b_content_id=b))
                if isinstance(obj, CandidateCollection):
                    return add(codecs.encode_candidate_collection(obj, member_content_ids=tuple(encode(x) for x in obj)))
                if isinstance(obj, InterfaceSearchResult):
                    a, b = encode(obj.surface_a), encode(obj.surface_b)
                    collection = encode(obj.candidates)
                    return add(codecs.encode_search_result(obj, surface_a_content_id=a,
                        surface_b_content_id=b, candidate_collection_content_id=collection))
                if isinstance(obj, Interface):
                    if obj.candidate is None:
                        raise ValueError("Interface codec requires its retained candidate correspondence.")
                    candidate = encode(obj.candidate)
                    # Interface surfaces are exactly the candidate's ordered pair.
                    if publish is None:
                        a, b = (cid for _, _, cid in nodes[candidate].dependencies)
                    else:
                        a, b = encode(obj.surface_a), encode(obj.surface_b)
                    return add(codecs.encode_interface(obj, candidate_content_id=candidate,
                        candidate_content_ids=(candidate, a, b)))
                if isinstance(obj, BulkOptimizationResult):
                    source = encode(obj.input_material)
                    output = None if obj.material is None else encode(obj.material)
                    deps = (source,) if output is None else (source, output)
                    return add(codecs.encode_retained(obj, dependency_content_ids=deps))
                if isinstance(obj, RelaxationResult):
                    deps = encode(obj.input_interface), encode(obj.terminal_interface)
                    return add(codecs.encode_retained(obj, dependency_content_ids=deps))
                if isinstance(obj, EnergyResult):
                    return add(codecs.encode_retained(obj, dependency_content_ids=(encode(obj.interface),)))
                if isinstance(obj, ReferenceEnergySet):
                    target = encode(obj.interface)
                    reference_nodes = codecs.encode_reference_snapshots(obj)
                    reference_ids = tuple(add(row) for row in reference_nodes)
                    return add(codecs.encode_reference_energy_set(obj, dependency_content_ids=(target, *reference_ids)))
                if isinstance(obj, InterfacialEnergyResult):
                    energy, references = encode(obj.energy), encode(obj.references)
                    return add(codecs.encode_interfacial_energy_result(obj, energy_content_id=energy,
                                                                        reference_content_id=references))
                if isinstance(obj, StrainPartitionScan):
                    source = encode(obj.source_interface)
                    states = tuple(None if point.interface is None else encode(point.interface) for point in obj.points)
                    gamma = []
                    for index, point in enumerate(obj.points):
                        if point.interfacial_energy is None:
                            continue
                        references = point.references
                        target_id = states[index]
                        refs = codecs.encode_reference_snapshots(references)
                        ref_ids = tuple(add(row) for row in refs)
                        ref_record = codecs.encode_reference_energy_set(references,
                            dependency_content_ids=(target_id, *ref_ids))
                        ref_id = add(ref_record)
                        gamma.append(ref_id)
                        if point.interfacial_energy is not None:
                            raw_record = codecs.encode_retained(point.interfacial_energy.energy,
                                                                dependency_content_ids=(target_id,))
                            raw_record = StoredSnapshot(kind="strain_scan_raw_energy",
                                codec_version=raw_record.codec_version, scientific_id=None,
                                payload=raw_record.payload, dependencies=raw_record.dependencies)
                            raw_id = add(raw_record)
                            derived = codecs.encode_interfacial_energy_result(point.interfacial_energy,
                                energy_content_id=raw_id, reference_content_id=ref_id)
                            derived_id = add(derived)
                            gamma.extend((raw_id, derived_id))
                    return add(codecs.encode_strain_partition_scan(obj,
                        dependency_content_ids=(source, *states, *gamma)))
                if isinstance(obj, RegistrySearchResult):
                    source = encode(obj.source_interface)
                    states = tuple(None if sample.interface is None else encode(sample.interface) for sample in obj.samples)
                    return add(codecs.encode_registry_search_result(obj, dependency_content_ids=(source, *states)))
                raise TypeError(f"Unsupported scientific object type {type(obj).__name__}.")
            finally:
                active.remove(marker)

        try:
            return nodes, encode(root)
        finally:
            encoded.clear()
            surfaces.clear()


def _project_directory(path: str | Path) -> Path:
    directory = Path(path).expanduser().resolve()
    # Reject filesystem surrogate escapes before mkdir creates any parents.
    str(directory).encode("utf-8")
    return directory


def open_snapshot_project(
    path: str | Path, *, potential: Potential | None = None, read_only: bool = False,
    retention: str = "final", trajectory_directory: str | Path | None = None,
) -> SnapshotProject:
    """Open a local project directory, creating it when needed in write mode.

    A new project without a potential stays geometry-only. Supply a CALM
    Potential at creation to fix its calculator scope. On reopen, omit the
    potential to use the stored declaration. Conflicts raise ProjectPersistenceError.
    Create projects outside existing project directories. Use a separate,
    unlinked calm.sqlite file in each project directory.
    Set read_only=True to inspect an existing project without creating files.
    A missing read-only database raises FileNotFoundError. Writes from that
    handle raise ProjectPersistenceError. Opening a project is passive.
    Retention sets the default for this handle's managed optimizations only.
    Choose final, history or trajectory with an external trajectory_directory.
    """
    if potential is not None and not isinstance(potential, Potential):
        raise TypeError("potential must be a CALM Potential or None.")
    if type(read_only) is not bool:
        raise TypeError("read_only must be a boolean.")
    retention_settings = retention_policy.defaults(retention, trajectory_directory)
    if read_only:
        return open_existing_snapshot_project(path, potential=potential)
    directory = _project_directory(path)
    if retention_settings[1] is not None and retention_settings[1].resolve().is_relative_to(directory):
        raise ValueError("Choose a trajectory directory outside the project.")
    if directory.exists() and not directory.is_dir():
        raise ProjectPersistenceError("Snapshot project path must be a directory.")
    database = directory / "calm.sqlite"
    if not database.is_file():
        external_directory(directory.parent)
    directory.mkdir(parents=True, exist_ok=True)
    existing = {child.name for child in directory.iterdir()}
    allowed = {"calm.sqlite", ".campaign.lock"}
    if "calm.sqlite" in existing:
        allowed.add("calm.sqlite-journal")
    if existing - allowed:
        raise ProjectPersistenceError("Snapshot project directory must be empty or contain only calm.sqlite.")
    if ".campaign.lock" in existing and not database.exists():
        raise ProjectPersistenceError("Campaign lock exists but snapshot database is missing; refusing to initialize this directory.")
    try:
        return SnapshotProject(open_snapshot_store(database, potential=potential), directory,
                               retention_settings=retention_settings)
    except Exception as exc:
        if isinstance(exc, ProjectPersistenceError):
            raise
        raise ProjectPersistenceError(f"Could not open snapshot project: {exc}") from exc


def open_existing_snapshot_project(path: str | Path, *, potential: Potential | None = None) -> SnapshotProject:
    """Open an initialized snapshot project for reading without creating files."""
    directory = _project_directory(path)
    database = directory / "calm.sqlite"
    if not database.is_file():
        raise FileNotFoundError(f"CALM snapshot database not found: {database}")
    return SnapshotProject(open_snapshot_store(database, read_only=True, potential=potential), directory)


def _allows_unknown_initial_dataset_raw(settings: Any) -> bool:
    dataset = settings.dataset_settings
    return ("dataset" in settings.stages and settings.dataset_source == "explicit"
            and dataset is not None and dataset.schema == "calm.raw_energy.v1"
            and not dataset.require_complete_provenance)


def _campaign_settings_from_payload(payload: Mapping[str, Any]):
    from calm.project.campaign_declarations import CampaignBuildSelection, CampaignSettings
    from calm.interface.settings import (BuildSettings, EnergySettings,
        RegistrySettings, RelaxSettings, StrainPartitionSettings)
    from calm.calculators.potential import Potential
    data = dict(payload)
    selection = data.get("build_selection")
    data["build_selection"] = None if selection is None else CampaignBuildSelection(
        selection["mode"], selection["n"], selection["by"], tuple(selection["occurrence_ids"]))
    data["build_settings"] = BuildSettings(**data["build_settings"])
    data["search_settings"] = _decode_search_settings(data["search_settings"])
    data["enabled_stages"] = tuple(data.get("enabled_stages", ()))
    if data.get("strain_settings") is not None:
        data["strain_settings"] = StrainPartitionSettings(**data["strain_settings"])
    if data.get("registry_settings") is not None:
        data["registry_settings"] = RegistrySettings(**data["registry_settings"])
    if data.get("relax_settings") is not None:
        data["relax_settings"] = RelaxSettings(**data["relax_settings"])
    data["energy_settings"] = EnergySettings(**data["energy_settings"])
    for key in ("strain_convention", "energy_convention"):
        if data.get(key) is not None:
            data[key] = _decode_campaign_convention(data[key])
    if data.get("reference_settings") is not None:
        data["reference_settings"] = _typed_setting("reference_settings", data["reference_settings"])
    if data.get("dataset_settings") is not None:
        data["dataset_settings"] = _typed_setting("dataset_settings", data["dataset_settings"])
    if data.get("surface_relaxation") is not None:
        data["surface_relaxation"] = RelaxSettings(**data["surface_relaxation"])
    potential = data.get("potential")
    if potential is not None:
        data["potential"] = Potential(family=potential["family"], model=potential.get("model"),
                                       device=potential.get("device") or "cpu", options=potential.get("options"))
    return CampaignSettings(**data)


@contextmanager
def _campaign_lock(path: Path):
    """Acquire the persistent local-project exclusive campaign advisory lock."""
    path.touch(exist_ok=True)
    with path.open("r+") as stream:
        try:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ProjectPersistenceError(f"Another campaign attempt holds the project lock: {exc}") from exc
        try:
            yield
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def _successful_operation_result(stage: str, result: Any) -> bool:
    from calm.interface.refinement.registry_search import RegistrySearchResult
    from calm.interface.refinement.relaxation import RelaxationResult
    from calm.interface.refinement.scan import StrainPartitionScan

    if stage == "relax":
        return isinstance(result, RelaxationResult) and result.converged and result.interface is not None
    if isinstance(result, (StrainPartitionScan, RegistrySearchResult)):
        return result.status == "completed" and result.best_interface is not None
    return False


def _build_output_matches(project: SnapshotProject, candidate: Any, interface: Any,
                          settings: Any) -> bool:
    from calm.interface.model import Interface
    from calm.interface.pipeline import _effective_candidate_build_settings
    from calm.serialization.json import canonical_json

    if not isinstance(interface, Interface) or interface.candidate is None:
        return False
    effective = _effective_candidate_build_settings(settings)
    # Compare JSON-native effective controls: storage represents translation
    # tuples as arrays, and the builder resolves partition aliases and registry.
    return (interface.candidate.scientific_id == candidate.scientific_id
            and interface.candidate.occurrence_id == candidate.occurrence_id
            and canonical_json(interface.settings.to_dict()) == canonical_json(effective.to_dict())
            and interface.stage == "built"
            and project._stored_content_id(interface) is not None)


def _campaign_declaration_record(project: SnapshotProject, campaign: Any) -> tuple[dict[str, StoredSnapshot], str]:
    from calm.project.campaign_declarations import declaration_payload
    project._check_campaign_scope(campaign.settings, campaign.cases, campaign.effective_settings)
    dependencies: list[tuple[str, int, str]] = []
    nodes: dict[str, StoredSnapshot] = {}

    def retain(value: Any, role: str, ordinal: int) -> None:
        closure, cid = project._closure(value)
        nodes.update(closure)
        dependencies.append((role, ordinal, cid))

    for index, case in enumerate(campaign.cases):
        retain(case.surface_a, "case_surface_a", index)
        retain(case.surface_b, "case_surface_b", index)
        if case.initial_search is not None:
            retain(case.initial_search, "case_initial_search", index)
            if campaign.settings.build_selection is not None and campaign.settings.build_selection.mode == "explicit":
                available = {item.occurrence_id for item in case.initial_search.candidates}
                absent = set(campaign.settings.build_selection.occurrence_ids) - available
                if absent:
                    raise ValueError(f"Campaign explicit occurrence IDs are absent: {sorted(absent)!r}.")
        for ordinal, state in enumerate(case.initial_interfaces):
            retain(state, "case_initial_interface", index * 10000 + ordinal)
        for ordinal, state in enumerate(case.initial_relaxations):
            retain(state, "case_initial_relaxation", index * 10000 + ordinal)
        for ordinal, item in enumerate(case.initial_dataset_results):
            retain(item, f"case_initial_dataset_result:{index}", ordinal)
    payload = declaration_payload(campaign.name, campaign.cases, campaign.settings,
                                  campaign.effective_settings, tuple(sorted(dependencies)))
    for index, case in enumerate(campaign.cases):
        payload["cases"][index].update({
            "has_initial_search": case.initial_search is not None,
            "initial_interfaces_count": len(case.initial_interfaces),
            "initial_relaxations_count": len(case.initial_relaxations),
        })
    record = StoredSnapshot(kind="campaign_declaration", codec_version=1, scientific_id=None,
                            payload=payload, dependencies=tuple(dependencies))
    cid = _normalize(record)[2]
    nodes[cid] = record
    return nodes, cid


def _case_from_payload(row: Mapping[str, Any], surface_a: Any, surface_b: Any,
                       initial_search: Any, initial_interfaces: tuple[Any, ...],
                       initial_relaxations: tuple[Any, ...], initial_dataset_results: tuple[Any, ...]):
    from calm.project.campaign_declarations import CampaignBuildSelection, CampaignCase
    from calm.calculators.potential import Potential
    values = dict(row["settings_overrides"])
    if row.get("case_potential") is not None and "potential" not in values:
        spec = row["case_potential"]
        values["potential"] = Potential(family=spec["family"], model=spec.get("model"),
                                        device=spec.get("device") or "cpu", options=spec.get("options"))
    for key, value in tuple(values.items()):
        if key == "build_selection":
            values[key] = CampaignBuildSelection(value["mode"], value["n"], value["by"], tuple(value["occurrence_ids"]))
        elif key == "potential":
            values[key] = Potential(family=value["family"], model=value.get("model"),
                                    device=value.get("device") or "cpu", options=value.get("options"))
        elif key.endswith("_convention") and value is not None:
            values[key] = _decode_campaign_convention(value)
        elif (key.endswith("_settings") or key == "surface_relaxation") and value is not None:
            values[key] = (_decode_search_settings(value) if key == "search_settings"
                           else _typed_setting(key, value))
    return CampaignCase(name=row["name"], surface_a=surface_a, surface_b=surface_b,
        dimensions=row["dimensions"], initial_search=initial_search,
        initial_interfaces=initial_interfaces, initial_relaxations=initial_relaxations,
        initial_dataset_results=initial_dataset_results, **values)


def _decode_campaign_convention(payload: Mapping[str, Any]):
    from calm.interface.settings import EnergyConvention

    fields = dict(payload)
    quantity = fields.pop("quantity", None)
    convention = EnergyConvention(**fields)
    if quantity is not None and quantity != convention.quantity:
        raise ValueError("Stored campaign energy quantity disagrees with its convention.")
    return convention


def _typed_setting(name: str, payload: Mapping[str, Any]):
    from calm.interface.settings import (BuildSettings, EnergySettings, ReferenceEnergySettings,
        RegistrySettings, RelaxSettings, SearchSettings, StrainPartitionSettings)
    from calm.project.dataset_settings import DatasetSettings
    cls = {"search_settings": SearchSettings, "build_settings": BuildSettings,
           "strain_settings": StrainPartitionSettings, "registry_settings": RegistrySettings,
           "relax_settings": RelaxSettings, "energy_settings": EnergySettings,
           "reference_settings": ReferenceEnergySettings, "surface_relaxation": RelaxSettings,
           "dataset_settings": DatasetSettings}[name]
    fields = dict(payload)
    if name == "reference_settings" and "reference_evidence" in fields:
        fields["reference_evidence"] = codecs._decode_manual_evidence(fields["reference_evidence"])
    return cls(**fields)


def _decode_search_settings(payload: Mapping[str, Any]):
    from calm.interface.settings import SearchSettings
    keys = set(SearchSettings.__dataclass_fields__)
    return SearchSettings(**{key: value for key, value in payload.items() if key in keys})


def _validate_no_unused_case_overrides(cases: tuple[Any, ...], settings: Any) -> None:
    active = {
        "search_settings": "search", "build_selection": "build", "build_settings": "build",
        "strain_settings": "refine", "registry_settings": "refine", "strain_convention": "refine",
        "relax_settings": "relax", "potential": None, "energy_settings": "energy",
        "energy_convention": "energy", "reference_settings": "energy", "surface_relaxation": "energy",
        "dataset_settings": "dataset", "dataset_source": "dataset", "dataset_name": "dataset",
    }
    for case in cases:
        for field_name, stage in active.items():
            value = getattr(case, field_name)
            if value is None:
                continue
            if stage is None:
                if not any(item in settings.stages for item in ("refine", "relax", "energy")):
                    raise ValueError(f"Case {case.name} Potential override is unused by all calculator-backed stages.")
                continue
            if stage not in settings.stages:
                raise ValueError(f"Case {case.name} override {field_name} is unused without {stage} stage.")


Project = SnapshotProject
__all__ = ["LineageSummary", "Project", "SnapshotProject", "open_snapshot_project"]
