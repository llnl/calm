"""Small public facade for the versioned scientific snapshot store."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from calm.public.errors import ProjectPersistenceError
from calm.project.storage import codecs
from calm.project.storage.store import SnapshotStore, StoredSnapshot, _normalize, open_snapshot_store


class LineageSummary:
    """Detached summary of the actual stored dependency nodes and edges."""

    def __init__(self, root_content_id: str, graph: Mapping[str, Any]):
        self.root_content_id = root_content_id
        self.nodes = tuple({
            "content_id": cid, "kind": row["kind"], "scientific_id": row["scientific_id"],
            "status": row["payload"].get("status"),
        } for cid, row in sorted(graph.items()))
        self.edges = tuple({
            "owner_id": cid, "role": role, "ordinal": ordinal, "dependency_id": dependency,
        } for cid, row in sorted(graph.items())
          for role, ordinal, dependency in row["dependencies"])

    def to_rows(self) -> tuple[dict[str, Any], ...]:
        return tuple(dict(row) for row in (*self.nodes, *self.edges))


class SnapshotProject:
    """Project operations for immutable supported scientific snapshots."""

    def __init__(self, store: SnapshotStore, path: Path):
        self._store, self.path = store, path

    def save(self, obj: Any, *, name: str) -> None:
        self._ensure_open()
        try:
            nodes, root = self._closure(obj)
            self._store.write_snapshot_graph(tuple(nodes.values()), root_content_id=root, name=name)
        except KeyError:
            raise
        except (TypeError, ValueError, ProjectPersistenceError):
            raise
        except Exception as exc:
            raise ProjectPersistenceError(f"Could not save scientific snapshot {name!r}: {exc}") from exc

    def load(self, name: str) -> Any:
        self._ensure_open()
        try:
            return codecs.decode_stored_record(self._store.read_snapshot(name))
        except KeyError:
            raise
        except Exception as exc:
            raise ProjectPersistenceError(f"Could not load scientific snapshot {name!r}: {exc}") from exc

    def names(self) -> tuple[str, ...]:
        self._ensure_open()
        return self._store.names()

    def lineage(self, obj_or_name: Any) -> LineageSummary:
        self._ensure_open()
        if isinstance(obj_or_name, str):
            record = self._store.read_snapshot(obj_or_name)
        else:
            _nodes, root = self._closure(obj_or_name)
            if not self._store.contains_snapshot(root):
                raise KeyError(root)
            record = self._store.read_snapshot(root)
        return LineageSummary(record["content_id"], record["graph"])

    def close(self) -> None:
        self._store.close()

    def __enter__(self) -> "SnapshotProject":
        self._ensure_open()
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def _ensure_open(self) -> None:
        if self._store.closed:
            raise ProjectPersistenceError("Snapshot Project is closed.")

    def _closure(self, root: Any) -> tuple[dict[str, StoredSnapshot], str]:
        nodes: dict[str, StoredSnapshot] = {}
        active: set[int] = set()

        def add(record: StoredSnapshot) -> str:
            cid = _normalize(record)[2]
            nodes[cid] = record
            return cid

        def encode(obj: Any) -> str:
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
                    return add(codecs.encode_surface(obj, material_content_id=encode(obj.material)))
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
                    candidate_ids = tuple(encode(item) for item in obj.candidates)
                    collection = add(codecs.encode_candidate_collection(obj.candidates, member_content_ids=candidate_ids))
                    return add(codecs.encode_search_result(obj, surface_a_content_id=a,
                        surface_b_content_id=b, candidate_collection_content_id=collection))
                if isinstance(obj, Interface):
                    if obj.candidate is None:
                        raise ValueError("Interface codec requires its retained candidate correspondence.")
                    candidate = encode(obj.candidate)
                    a, b = encode(obj.surface_a), encode(obj.surface_b)
                    return add(codecs.encode_interface(obj, candidate_content_id=candidate,
                        candidate_content_ids=(candidate, a, b)))
                if isinstance(obj, BulkOptimizationResult):
                    source = encode(obj.input_material)
                    output = None if obj.material is None else encode(obj.material)
                    return add(codecs.encode_bulk_optimization_result(obj,
                        input_material_content_id=source, output_material_content_id=output))
                if isinstance(obj, RelaxationResult):
                    source, terminal = encode(obj.input_interface), encode(obj.terminal_interface)
                    return add(codecs.encode_relaxation_result(obj, input_interface_content_id=source,
                                                               terminal_interface_content_id=terminal))
                if isinstance(obj, EnergyResult):
                    return add(codecs.encode_energy_result(obj, interface_content_id=encode(obj.interface)))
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
                            raw_record = codecs.encode_energy_result(point.interfacial_energy.energy,
                                                                    interface_content_id=target_id)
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

        return nodes, encode(root)


def open_snapshot_project(path: str | Path) -> SnapshotProject:
    directory = Path(path).expanduser().resolve()
    if directory.exists() and not directory.is_dir():
        raise ProjectPersistenceError("Snapshot project path must be a directory.")
    directory.mkdir(parents=True, exist_ok=True)
    if any(child.name != "calm.sqlite" for child in directory.iterdir()):
        raise ProjectPersistenceError("Snapshot project directory must be empty or contain only calm.sqlite.")
    try:
        return SnapshotProject(open_snapshot_store(directory / "calm.sqlite"), directory)
    except Exception as exc:
        if isinstance(exc, ProjectPersistenceError):
            raise
        raise ProjectPersistenceError(f"Could not open snapshot project: {exc}") from exc


Project = SnapshotProject
__all__ = ["LineageSummary", "Project", "SnapshotProject", "open_snapshot_project"]
