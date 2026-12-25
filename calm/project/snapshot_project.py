"""Small public facade for the versioned scientific snapshot store."""

from __future__ import annotations

from collections.abc import Iterable
from contextlib import contextmanager
import fcntl
from pathlib import Path
from typing import TYPE_CHECKING, Any

from calm.operations.files import external_directory
from calm.calculators.potential import Potential
from calm.exceptions import ProjectPersistenceError
from calm.operations.observation import observe_with, suspended
from calm.operations.reporting import reported
from calm.operations import retention as retention_policy
from calm.project import refinement
from calm.project.discovery import Inventory, InventoryEntry, LineageSummary
from calm.project.recording import Origins, POLICIES, Recorder
from calm.project.selection import Selection, create as _create_selection
from calm.project.storage import cleanup, codecs, discovery, history, selections
from calm.project.storage.store import SnapshotStore, StoredSnapshot, _normalize, open_snapshot_store

if TYPE_CHECKING:
    from calm.project.orientations import OrientationStudy, SearchComparison
    from calm.types import ScientificObject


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

    @reported
    @suspended()
    def save(self, obj: ScientificObject | Inventory | refinement.RefinementPlan, *, name: str) -> None:
        """Bind one exact name to a scientific snapshot, inventory definition or refinement plan.

        Saving a query retains its scope, criteria and ordering in this project.
        Matches are evaluated on demand. Changed content requires a new name.
        """
        self._store.ensure_writable()
        try:
            from calm.interface.results import InterfaceSearchResult
            if isinstance(obj, refinement.RefinementPlan):
                self._store.write_snapshot(obj._snapshot(self), name=name)
                return
            if isinstance(obj, Inventory):
                self._store.write_snapshot(obj._snapshot(self._store), name=name)
                return
            if isinstance(obj, InterfaceSearchResult):
                self._store.write_search(
                    lambda publish: self._closure(obj, publish=publish)[1], name=name,
                )
                return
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
    def load(self, name: str | InventoryEntry) -> ScientificObject | Inventory | Selection | refinement.RefinementPlan:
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
                    if kind == refinement.PLAN_KIND:
                        return refinement.read_plan(self, conn, binding["content_id"])
                    if kind == discovery.QUERY_KIND:
                        return Inventory(self._store, discovery.read_query(conn, binding["content_id"]))
                    if kind == discovery.SELECTION_KIND:
                        cid = binding["content_id"]
                        return Selection(name, cid, selections.read(conn, cid), self._store, self.load)
                    record = self._store._read_graph(conn, binding["content_id"])
                    record["binding"] = binding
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

    def require(self, *names: str) -> None:
        """Require saved names in the open study without loading scientific objects."""
        from calm.project.storage.store import _validate_name

        saved = set(self.names())
        missing = [_validate_name(name) for name in names if name not in saved]
        if missing:
            raise KeyError(f"Missing {', '.join(missing)} in {self.path}. Check project.names() or save the inputs first.")

    def orientations(self, name: str, material_a=None, material_b=None, *, layers: int | None = None,
                     thickness: float | None = None, settings=None, search_names=None) -> OrientationStudy:
        """Open a live view over individually named orientation searches.

        Supply bounds and prepared surface pairs on extension, or supply ordered
        bulks with layers or thickness (Å). For custom search_names, pass the
        same mapping of pairs to names when reopening.
        An empty prefix uses bare pair names such as 100-110.
        """
        from calm.project.orientations import OrientationStudy

        self._ensure_open()
        return OrientationStudy(self, name, material_a, material_b, layers, thickness, settings, search_names)

    def compare_searches(self, names) -> SearchComparison:
        """Pool complete named searches in order, retaining repeated occurrences."""
        from calm.project.orientations import compare_searches

        return compare_searches(self, names)

    def plan_refinement(self, picks, *, build, scan, registry, relaxation, labels=None) -> refinement.RefinementPlan:
        """Preview ordered (search name, occurrence ID) picks without building or calculating.

        Use optimized source materials with identified calculator evidence. Registry
        controls may be shared or supplied per position. Save the reviewed plan
        explicitly. Each unique label prefixes the five named checkpoints.
        """
        return refinement.preview(self, picks, build=build, scan=scan, registry=registry,
                                  relaxation=relaxation, labels=labels)

    def revise_refinement(self, plan, *, positions, relaxation) -> refinement.RefinementPlan:
        """Preview changed relaxation settings at distinct zero-based positions.

        Supply a saved plan or its name. Review the successor and save it under
        a new name to approve. Earlier checkpoints and the parent are preserved.
        """
        return refinement.revise(self, plan, positions, relaxation)

    def progress(self, plan=None, *, include_results: bool = False) -> dict[str, Any]:
        """Read ordered stage references, latest attempts and counts in one committed view.

        Include detached candidates and stage results with include_results=True.
        Only complete chains carry both measured energies (eV) and their signed
        difference per atom. Totals are unknown without a plan.
        """
        self._ensure_open()
        return refinement.progress(self, plan, include_results)

    def summary(self) -> dict[str, Any]:
        """Count identities, retained occurrences and recorded statuses in one committed view.

        Includes unnamed scientific inputs, distinct named queries and selection
        snapshots. Aliases only increase the name count.
        Results without a scientific identity are counted by exact saved content.
        Attempt counts are grouped by status.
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

    def materials(self, *, visibility: str = "all") -> Inventory:
        """Browse saved bulks by formula and state, including unnamed dependencies.

        For every inventory, visibility is "all", "named" or "unnamed".
        Use page() or count() while open.
        """
        return self._inventory("materials", visibility=visibility)

    def surfaces(self, *, material: str | InventoryEntry | None = None,
                 miller: tuple[int, int, int] | None = None, termination_top: str | None = None,
                 termination_bottom: str | None = None, visibility: str = "all") -> Inventory:
        """Browse exact surface terminations by source material, Miller indices and face labels.

        Pass an exact material name or a single entry from materials().
        Visibility behaves as in materials().
        """
        return self._inventory("surfaces", parent_kind="material", parent=material, miller=miller,
                               termination_top=termination_top, termination_bottom=termination_bottom,
                               visibility=visibility)

    def searches(self, *, surface: str | InventoryEntry | None = None,
                 visibility: str = "all") -> Inventory:
        """Browse ordered searches using a surface on either side, by name or exact row.

        Pages show the A-top and B-bottom contacts and admitted and retained counts.
        """
        return self._inventory("searches", parent_kind="surface", parent=surface,
                               visibility=visibility)

    def candidates(self, *, search: str | InventoryEntry | None = None, occurrences: bool = False,
                   visibility: str = "all") -> Inventory:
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
                               visibility=visibility)

    def structures(self, *, surface: str | InventoryEntry | None = None, stage: str | None = None,
                   visibility: str = "all") -> Inventory:
        """Browse candidate-built interfaces, optionally by surface and built or relaxed stage."""
        return self._inventory("structures", parent_kind="surface", parent=surface, stage=stage,
                               visibility=visibility)

    def results(self, *, visibility: str = "all") -> Inventory:
        """Browse saved calculator, refinement and energy results including their status."""
        return self._inventory("results", visibility=visibility)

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
        return _create_selection(self._store, self.load, name, source, dynamic=dynamic)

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
        # Reject foreign writes before even creating a cleanup lock file.
        with self._store._reader():
            pass
        # Coordinate with earlier v3 writers using the same advisory lock.
        with _cleanup_lock(self.path / ".campaign.lock"):
            return cleanup.apply(self._store, preview)

    @reported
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

    def record(self):
        """Record standalone CALM operations and their software evidence in a writable project.

        Use as a context manager. Each outer operation records a separate
        attempt. Saving a result under a name remains explicit.
        """
        return self._record()

    def check_reuse(self, source: Any, *, operation: str, name: str, settings: Any = None,
                    retention: str | None = None) -> dict[str, Any]:
        """Check a named result without writing history or running a calculator.

        Return decision, reason, source attempt content ID and attempt_id. A
        missing result has no producer. Only unverifiable compatible evidence
        may be accepted with an explicit reason in calculate().
        """
        from calm.project.reuse import check_reuse

        return check_reuse(self, source, operation, settings, name, retention)

    @reported
    def calculate(self, interface: Any, *, operation: str = "evaluate_energy",
                  settings: Any = None, reuse: bool = False,
                  retention: str | None = None, name: str | None = None,
                  accept_unverified: str | None = None) -> Any:
        """Run a calculation with the project's fixed potential.

        Pass a Material for optimize_bulk or an Interface for evaluate_energy,
        relax_interface, scan_strain_partition or search_registry. Supply
        StrainPartitionSettings to choose the scan objective explicitly. Only optimization
        and relaxation support history and trajectory retention.
        With name, bind the successful result atomically with its attempt.
        Nonconverged results use name-attempt-N. A retry restarts from the
        supplied interface. Reuse is opt-in and requires a verified compatible success. History
        records the decision, reason and source attempt when available.
        Set accept_unverified to a nonempty review reason only for an
        unverifiable named result. This records the decision in history.
        Requires a writable potential project. Invalid controls raise ValueError
        or TypeError. Calculation errors propagate after recording.
        """
        from calm.project.reuse import calculate

        return calculate(self, interface, operation, settings, reuse, retention, name, accept_unverified)

    def _inspection_id(self, obj: Any) -> str:
        if isinstance(obj, Selection):
            obj._require_project(self._store)
            return obj.content_id
        if isinstance(obj, refinement.RefinementPlan):
            return _normalize(obj._snapshot(self))[2]
        if isinstance(obj, Inventory):
            return _normalize(obj._snapshot(self._store))[2]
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
        either. A standalone save creates no attempt. An unknown object raises
        KeyError and an invalid direction raises ValueError.
        """
        with self._inspection(obj_or_name) as (conn, cid):
            return history.attempts(conn, cid, direction)

    def close(self) -> None:
        """Close project storage without invalidating detached scientific results."""
        self._store.close()

    def _stored_content_id(self, value: Any) -> str | None:
        try:
            return self._closure(value)[1]
        except (TypeError, ValueError):
            return None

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
    create: bool = True, retention: str = "final", trajectory_directory: str | Path | None = None,
) -> SnapshotProject:
    """Open a local project directory, creating it when needed in write mode.

    Set create=False to require an initialized project even in write mode.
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
    if type(create) is not bool:
        raise TypeError("create must be a boolean.")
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
    if not create and not database.is_file():
        raise FileNotFoundError(f"CALM snapshot database not found: {database}")
    if not database.is_file():
        external_directory(directory.parent)
    directory.mkdir(parents=True, exist_ok=True)
    existing = {child.name for child in directory.iterdir()}
    allowed = {"calm.sqlite", ".campaign.lock"}
    if "calm.sqlite" in existing:
        allowed.add("calm.sqlite-journal")
    if existing - allowed:
        raise ProjectPersistenceError(
            "Snapshot project directory must be empty or contain only calm.sqlite. "
            "For a legacy CALM project, reopen it with the original CALM version "
            "and build the new study in a separate directory."
        )
    if ".campaign.lock" in existing and not database.exists():
        raise ProjectPersistenceError("Campaign lock exists but snapshot database is missing; refusing to initialize this directory.")
    try:
        return SnapshotProject(open_snapshot_store(database, potential=potential, create=create), directory,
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


@contextmanager
def _cleanup_lock(path: Path):
    """Acquire the exclusive project cleanup lock."""
    with path.open("a+") as stream:
        try:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ProjectPersistenceError(f"Another writer holds the project lock: {exc}") from exc
        try:
            yield
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
