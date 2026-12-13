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
            from calm.project.campaign_declarations import Campaign
            if isinstance(obj, Campaign):
                nodes, root = _campaign_declaration_record(self, obj)
                self._store.write_snapshot_graph(tuple(nodes.values()), root_content_id=root, name=name)
                return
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
            record = self._store.read_snapshot(name)
            if record["kind"] == "campaign_declaration":
                return self._decode_campaign(record)
            return codecs.decode_stored_record(record)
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

    def create_campaign(self, *, name: str, cases: Any, settings: Any):
        """Create and persist an immutable declaration without executing stages."""
        from calm.project.campaign_api import create_campaign_declaration

        return create_campaign_declaration(self, name=name, cases=cases, settings=settings)

    def _create_campaign_snapshot_declaration(self, *, name: str, cases: Any, settings: Any):
        self._ensure_open()
        from calm.project.campaign_declarations import Campaign, CampaignCase, CampaignSettings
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
        return Campaign(name, tuple(resolved), settings, effective, content_id,
                        tuple(searches), tuple(initial_interfaces), tuple(initial_relaxations))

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
            def get(role: str, ordinal: int, expected: type | None = None):
                match = next((cid for r, o, cid in edges if r == role and o == ordinal), None)
                if match is None:
                    return None
                value = codecs.decode_stored_record({"content_id": match, "graph": record["graph"]})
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
            case = _case_from_payload(row, a, b, search, states, relaxations)
            cases.append(case)
            searches.append(search)
            interfaces_by_case.append(states)
            relaxations_by_case.append(relaxations)
            effective.append(_campaign_settings_from_payload(row["effective_settings"]))
        return Campaign(record["payload"]["name"], tuple(cases), settings, tuple(effective), record["content_id"],
                        tuple(searches), tuple(interfaces_by_case), tuple(relaxations_by_case))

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
                from calm.project.campaign_declarations import Campaign
                if isinstance(obj, Campaign):
                    campaign_nodes, campaign_id = _campaign_declaration_record(self, obj)
                    nodes.update(campaign_nodes)
                    return campaign_id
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


def _campaign_settings_from_payload(payload: Mapping[str, Any]):
    from calm.project.campaign_declarations import CampaignBuildSelection, CampaignSettings
    from calm.public.inputs.settings import (BuildSettings, EnergyConvention, EnergySettings,
        ReferenceEnergySettings, RegistrySettings, RelaxSettings, StrainPartitionSettings)
    from calm.public.inputs.potentials import Potential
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
            data[key] = EnergyConvention(**data[key])
    if data.get("reference_settings") is not None:
        data["reference_settings"] = ReferenceEnergySettings(**data["reference_settings"])
    if data.get("surface_relaxation") is not None:
        data["surface_relaxation"] = RelaxSettings(**data["surface_relaxation"])
    potential = data.get("potential")
    if potential is not None:
        data["potential"] = Potential(family=potential["family"], model=potential.get("model"),
                                       device=potential.get("device") or "cpu", options=potential.get("options"))
    return CampaignSettings(**data)


def _campaign_declaration_record(project: SnapshotProject, campaign: Any) -> tuple[dict[str, StoredSnapshot], str]:
    from calm.project.campaign_declarations import declaration_payload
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
                       initial_relaxations: tuple[Any, ...]):
    from calm.project.campaign_declarations import CampaignBuildSelection, CampaignCase
    from calm.public.inputs.potentials import Potential
    from calm.public.inputs.settings import EnergyConvention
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
            values[key] = EnergyConvention(**value)
        elif key.endswith("_settings") and value is not None:
            values[key] = (_decode_search_settings(value) if key == "search_settings"
                           else _typed_setting(key, value))
    return CampaignCase(name=row["name"], surface_a=surface_a, surface_b=surface_b,
        dimensions=row["dimensions"], initial_search=initial_search,
        initial_interfaces=initial_interfaces, initial_relaxations=initial_relaxations, **values)


def _typed_setting(name: str, payload: Mapping[str, Any]):
    from calm.public.inputs.settings import (BuildSettings, EnergySettings, ReferenceEnergySettings,
        RegistrySettings, RelaxSettings, SearchSettings, StrainPartitionSettings)
    cls = {"search_settings": SearchSettings, "build_settings": BuildSettings,
           "strain_settings": StrainPartitionSettings, "registry_settings": RegistrySettings,
           "relax_settings": RelaxSettings, "energy_settings": EnergySettings,
           "reference_settings": ReferenceEnergySettings, "surface_relaxation": RelaxSettings}[name]
    return cls(**dict(payload))


def _decode_search_settings(payload: Mapping[str, Any]):
    from calm.public.inputs.settings import SearchSettings
    keys = set(SearchSettings.__dataclass_fields__)
    return SearchSettings(**{key: value for key, value in payload.items() if key in keys})


def _validate_no_unused_case_overrides(cases: tuple[Any, ...], settings: Any) -> None:
    active = {
        "search_settings": "search", "build_selection": "build", "build_settings": "build",
        "strain_settings": "refine", "registry_settings": "refine", "strain_convention": "refine",
        "relax_settings": "relax", "potential": None, "energy_settings": "energy",
        "energy_convention": "energy", "reference_settings": "energy", "surface_relaxation": "energy",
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


def _campaign_declaration_record(project: SnapshotProject, campaign: Any) -> tuple[dict[str, StoredSnapshot], str]:
    from calm.project.campaign_declarations import declaration_payload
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
        for ordinal, state in enumerate(case.initial_interfaces):
            retain(state, "case_initial_interface", index * 10000 + ordinal)
        for ordinal, state in enumerate(case.initial_relaxations):
            retain(state, "case_initial_relaxation", index * 10000 + ordinal)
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

Project = SnapshotProject
__all__ = ["LineageSummary", "Project", "SnapshotProject", "open_snapshot_project"]
