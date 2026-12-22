"""Standalone coherent-surface lattice matching operations."""

from __future__ import annotations

from typing import Any

from calm.exceptions import WorkflowError
from calm.operations.observation import observed
from calm.operations.reporting import current

from calm.analysis.pareto import STRAIN_SIZE_PARETO_POLICY, STRAIN_SIZE_PARETO_VERSION
from calm.bulk.material import Material
from calm.interface.settings import SearchSettings
from calm.interface.model import (
    CandidateCollection,
    InterfaceCandidate,
    _CandidateSource,
    _canonical_identity_value,
)
from calm.interface.pipeline import find_prototypes
from calm.interface.results import InterfaceSearchResult
from calm.keys._canonical_v2 import (
    CanonicalIdentityDomain,
    canonical_identity_digest_v2,
)
from calm.keys.uid import (
    material_uid_from_conv_atoms,
    slab_spec_uid,
    slab_uid as make_slab_uid,
)
from calm.slab.slab import Slab
from calm.slab.surface import Surface
from calm.slab.oriented.termination_identity import SUPPORTED_TERMINATION_IDENTITY_VERSIONS


_CLASS_RANKING = "anchored_weighted_cell_size_score_v2"
_LEGACY_RANKING = "baseline_weighted_cell_size_score_v1"


class IncompleteSearchError(WorkflowError, RuntimeError):
    """A finite matching domain could not be fully enumerated under the limits."""

    def __init__(self, message: str, *, settings: SearchSettings, diagnostic: Any = None):
        super().__init__(message)
        self.settings = settings
        self.diagnostic = diagnostic


@observed
def search_interfaces(
    surface_a: Surface,
    surface_b: Surface,
    *,
    settings: SearchSettings | None = None,
    **controls: Any,
) -> InterfaceSearchResult:
    """Search two ordered Surface snapshots using CALM's coupled-v2 kernel."""

    if not isinstance(surface_a, Surface) or not isinstance(surface_b, Surface):
        raise TypeError("search_interfaces requires two Surface objects.")
    if not isinstance(surface_a.material, Material) or not isinstance(surface_b.material, Material):
        raise TypeError("Surface source materials must be Material snapshots.")
    from calm.interface.model import _validate_surface_identity_snapshot

    _validate_surface_identity_snapshot(surface_a)
    _validate_surface_identity_snapshot(surface_b)
    if any(
        surface.termination_identity_version not in SUPPORTED_TERMINATION_IDENTITY_VERSIONS
        for surface in (surface_a, surface_b)
    ):
        raise ValueError("Surface termination identities must use version 2 or 3.")
    if surface_a.termination_top_identity is None or surface_b.termination_bottom_identity is None:
        raise ValueError("Selected A-top and B-bottom contact faces must be identified.")
    if controls:
        if settings is not None:
            raise TypeError("Use either settings or keyword controls, not both.")
        requested_settings = SearchSettings(**controls)
    else:
        requested_settings = SearchSettings() if settings is None else settings
    if not isinstance(requested_settings, SearchSettings):
        raise TypeError("settings must be SearchSettings or None.")
    requested_settings.validate()
    config = requested_settings.to_internal_config()
    report = current("search_interfaces")
    if report is not None:
        report.search(surface_a, surface_b, config.k_max)
    effective_settings = _resolve_effective_settings(requested_settings)
    effective = _canonical_identity_value(effective_settings.to_dict())
    owned_surface_a = surface_a.snapshot_copy()
    owned_surface_b = surface_b.snapshot_copy()
    slab_a = _matching_slab(owned_surface_a)
    slab_b = _matching_slab(owned_surface_b)

    request_id, _ = _derive_search_request_identity(
        owned_surface_a, owned_surface_b, requested_settings
    )

    if report is not None:
        report.phase("Preparing surface supercells and symmetry")
    from calm.interface.matching._correspondence import (
        CorrespondenceEnumerationLimitError,
        CorrespondenceRangeError,
    )
    from calm.interface.matching._orchestrator import SurfaceReductionError

    try:
        result = find_prototypes(slab_a, slab_b, config=config)
    except SurfaceReductionError as exc:
        raise IncompleteSearchError(
            str(exc),
            settings=requested_settings,
            diagnostic={
                "error": str(exc),
                "index_pair": exc.index_pair,
                "reduction_failed": exc.failed,
            },
        ) from exc
    except (CorrespondenceEnumerationLimitError, CorrespondenceRangeError) as exc:
        raise IncompleteSearchError(
            "The finite correspondence domain was not fully enumerated: "
            f"max_supercell_index={config.k_max}, "
            f"max_principal_strain={config.eps_principal_max:g}.",
            settings=requested_settings,
            diagnostic={
                "error": str(exc),
                "required_entry_bound": getattr(exc, "required_entry_bound", None),
                "entry_limit": getattr(exc, "entry_limit", None),
            },
        ) from exc
    if result.enumeration_audit is None:
        raise RuntimeError("Completed matching kernel lacks enumeration audit.")
    if report is not None:
        report.phase("Preparing retained matches and search evidence")
    admitted = int(result.n_admitted or result.pareto_population_size)
    if result.pareto_population_size != admitted or not result.admitted_population_digest:
        raise RuntimeError("Matching result lacks the complete admitted-population witness.")
    witness = tuple(dict(row) for row in result.admitted_population_witness)
    if len(witness) != admitted:
        raise RuntimeError("Admitted-population witness does not cover every class.")
    ranks = {
        tuple(int(value) for value in row["primitive_pair_key"]): int(row["rank"])
        for row in witness
    }
    audit = result.enumeration_audit.to_dict(cumulative=False)

    accepted_descriptions = int(
        result.enumeration_audit.identity_reduction.admitted_descriptions
    )
    if result.prototypes:
        source_a = _CandidateSource(owned_surface_a, slab_a)
        source_b = _CandidateSource(owned_surface_b, slab_b)
        candidates = CandidateCollection(
            InterfaceCandidate._create_from_prototype(
                prototype,
                source_a=source_a,
                source_b=source_b,
                rank=ranks[tuple(prototype.pair_identity.primitive_pair_key)],
                ordinal=ordinal,
                search_id=request_id,
                settings=effective,
                occurrence_witness=prototype.source_provenance.to_dict(),
            )
            for ordinal, prototype in enumerate(result.prototypes)
        )
    else:
        candidates = CandidateCollection()
    for candidate in candidates:
        candidate._bind_population_context(
            accepted_correspondences=accepted_descriptions,
            retained_count=len(candidates),
            population_digest=result.admitted_population_digest,
        )
    search_payload = {
        "search_request_id": request_id,
        "ranking_policy": _CLASS_RANKING,
        "effective_settings": _identity_settings_payload(effective_settings),
        "ordered_surface_ids": (
            owned_surface_a.scientific_id,
            owned_surface_b.scientific_id,
        ),
        "algorithm": "primitive_coupled_pair_v2",
        "pareto_policy": result.pareto_policy,
        "pareto_policy_version": result.pareto_policy_version,
        "accepted_descriptions": result.enumeration_audit.identity_reduction.admitted_descriptions,
        "admitted": admitted,
        "retained": len(candidates),
        "admitted_population_digest": result.admitted_population_digest,
        "admitted_population_witness": _canonical_identity_value(witness),
        "retained_candidate_ids": tuple(candidate.scientific_id for candidate in candidates),
        "enumeration_audit_digest": canonical_identity_digest_v2(
            _canonical_identity_value(audit),
            domain=CanonicalIdentityDomain.REGRESSION_SIGNATURE,
        ),
    }
    search_id = "science:search:v1:" + canonical_identity_digest_v2(
        {
            "schema": "calm.scientific_snapshot",
            "version": 1,
            "kind": "search",
            "payload": _canonical_identity_value(search_payload),
        },
        domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY,
    )
    for candidate in candidates:
        candidate._bind_search_id(search_id)
    candidates = CandidateCollection(
        candidates,
        _search_evidence={
            "search_id": search_id,
            "witness": witness,
            "population_digest": result.admitted_population_digest,
            "population_size": admitted,
            "policy": result.pareto_policy,
            "version": result.pareto_policy_version,
        },
    )
    search_result = InterfaceSearchResult(
        surface_a=owned_surface_a,
        surface_b=owned_surface_b,
        settings=effective_settings,
        candidates=candidates,
        n_accepted_correspondences=result.enumeration_audit.identity_reduction.admitted_descriptions,
        n_admitted=admitted,
        audit=audit,
        admitted_population_digest=result.admitted_population_digest,
        admitted_population_witness=witness,
        pareto_policy=str(result.pareto_policy),
        pareto_policy_version=int(result.pareto_policy_version or 0),
        identity_payload=search_payload,
        search_request_id=request_id,
        requested_settings=requested_settings,
    )
    return search_result


def _matching_slab(surface: Surface) -> Slab:
    """Wrap a privately owned Surface, retaining its sealed snapshot on the Slab."""

    standardization = surface.material.standardization
    material_uid = material_uid_from_conv_atoms(
        surface.material.conventional_atoms(),
        symprec=float(standardization["symprec"]),
        no_idealize=bool(standardization["no_idealize"]),
    )
    spec_payload = _surface_slab_spec_payload(surface, standardization)
    equivalence_uid = make_slab_uid(
        material_uid=material_uid,
        miller=surface.miller,
        slab_spec_uid=slab_spec_uid(spec_payload),
    )
    # Retain the sealed snapshot on the transient slab. Matching consumes the
    # surface geometry directly; it must not regenerate a slab from its bulk.
    slab = Slab.from_materialized(
        atoms=surface.to_ase(),
        miller=surface.miller,
        project_slab_uid_full=equivalence_uid,
        layers=surface.layers,
        vacuum=surface.vacuum,
    )
    slab.source_surface_scientific_id = surface.scientific_id
    slab.source_surface_identity_seal = surface.scientific_id
    slab.slab_equivalence_uid = equivalence_uid
    slab.source_surface_snapshot = surface
    return slab




def _surface_slab_spec_payload(
    surface: Surface,
    standardization: dict[str, Any],
) -> dict[str, Any]:
    """Extract baseline canonical slab-equivalence controls from snapshot state."""

    # Matching uses the recorded controls, without computing an inspection
    # summary of the parent normal repeat for every search.
    generation = surface._generation
    payload: dict[str, Any] = {
        "miller": surface.miller,
        "n_layers": surface.layers,
        "vacuum": surface.vacuum_per_side,
        "target_width": generation.get("target_width"),
        "size_mode": generation.get("size_mode"),
        "width_tol": generation.get("width_tolerance_A", 1e-4),
        "max_n_layers": generation.get("max_n_layers", max(10, surface.layers)),
        "pbc": tuple(bool(value) for value in surface.to_ase().pbc),
        "symprec": float(standardization["symprec"]),
        "no_idealize": bool(standardization["no_idealize"]),
        "wrap": True,
        "termination": surface.termination_pair_identity["digest"],
        "enumerate_all_terminations": bool(generation["enumerate_all_terminations"]),
        "reduce_inplane": bool(generation["reduce_inplane"]),
        "center_slab": bool(generation["center_slab"]),
        "layer_tolerance_A": float(generation["layer_tolerance_A"]),
        "position_tolerance_frac": float(generation["position_tolerance_frac"]),
        "stacking_tolerance_frac": float(generation["stacking_tolerance_frac"]),
        "max_stacking_order": int(generation["max_stacking_order"]),
        "surface_symmetry": _canonical_identity_value(generation["surface_symmetry"]),
        "prototype_group_policy": "calm.prototype_group.v1",
    }
    # Equal total counts can come from different frozen derivative repeats.
    if "sheared_repeat_layers" in generation:
        payload["sheared_repeat_layers"] = generation["sheared_repeat_layers"]
    return payload


def _effective_settings(settings: SearchSettings) -> dict[str, Any]:
    return settings.to_dict()


def _resolve_effective_settings(settings: SearchSettings) -> SearchSettings:
    """Resolve public controls through the authoritative internal config."""

    config = settings.to_internal_config()
    effective = SearchSettings(
        max_principal_strain=config.eps_principal_max,
        max_atoms=config.N_at_max,
        max_supercell_index=config.k_max,
        max_candidates=config.max_results,
        mismatch_weight=config.w_match,
        cond_max=config.cond_max,
        surface_symmetry_mode=config.surface_symmetry_mode,
        surface_symprec=config.surface_symprec,
        surface_angle_tolerance=config.surface_angle_tolerance,
        surface_metric_tolerance=config.surface_metric_tolerance,
    )
    return SearchSettings.from_dict(_canonical_identity_value(effective.to_dict()))


def _derive_search_request_identity(
    surface_a: Surface,
    surface_b: Surface,
    requested_settings: SearchSettings,
    *,
    ranking_policy: str = _CLASS_RANKING,
) -> tuple[str, dict[str, Any]]:
    """Rebuild the deterministic request identity from validated inputs."""

    if ranking_policy not in (_CLASS_RANKING, _LEGACY_RANKING):
        raise ValueError("Unsupported search ranking policy.")
    config = requested_settings.to_internal_config()
    effective_settings = _resolve_effective_settings(requested_settings)
    request_payload = {
        "ordered_surface_ids": (surface_a.scientific_id, surface_b.scientific_id),
        "contact_faces": ("top", "bottom"),
        "settings": _identity_settings_payload(effective_settings),
        "matching_implementation": "primitive_coupled_pair_v2",
        "pair_symmetry_policy": config.pair_symmetry_policy,
        "correspondence_orientation": config.correspondence_orientation,
        "material_exchange_identified": config.identify_material_exchange,
        "ranking_policy": ranking_policy,
        "pareto_policy": STRAIN_SIZE_PARETO_POLICY,
        "pareto_policy_version": STRAIN_SIZE_PARETO_VERSION,
    }
    request_id = "science:search_request:v1:" + canonical_identity_digest_v2(
        {
            "schema": "calm.scientific_snapshot",
            "version": 1,
            "kind": "search_request",
            "payload": request_payload,
        },
        domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY,
    )
    return request_id, request_payload


def _identity_settings_payload(settings: SearchSettings) -> dict[str, Any]:
    """Normalize runtime numeric types exactly as the matching kernel consumes them."""

    values = settings.to_dict()
    for name in (
        "max_principal_strain", "mismatch_weight", "cond_max", "surface_symprec",
        "surface_angle_tolerance", "surface_metric_tolerance",
    ):
        values[name] = float(values[name])
    for name in ("max_atoms", "max_supercell_index", "max_candidates"):
        values[name] = int(values[name])
    return values
