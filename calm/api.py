"""Declarative owner of CALM's single supported public API.

All supported user imports originate from :mod:`calm`.  Implementation
packages such as :mod:`calm.project`, :mod:`calm.interface`, and
:mod:`calm.slab` are internal and may change without compatibility guarantees.
Scientific operations are standalone; a snapshot project is optional.
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover - static-analysis imports only
    pass

_OPTIONAL_DEP_INSTALL_HINTS: dict[str, str] = {
    "ase": 'python -m pip install "calm[science]"',
    "scipy": 'python -m pip install "calm[science]"',
    "spglib": 'python -m pip install "calm[science]"',
    "matplotlib": 'python -m pip install "calm[plot]"',
    "sqlalchemy": 'python -m pip install "SQLAlchemy>=2,<3"',
}

# Name -> (module path, attribute name). This is the sole runtime registry for
# supported ``calm.<name>`` attributes.  The order below is the teaching order
# used by ``from calm import *`` and the generated reference.
_EXPORT_MAP: dict[str, tuple[str, str]] = {
    "__version__": ("calm._version", "__version__"),
    # Project entry point.
    "Project": ("calm.project.snapshot_project", "SnapshotProject"),
    "open_project": ("calm.project.snapshot_project", "open_snapshot_project"),
    # User-authored workflow inputs.
    "Material": ("calm.bulk.material", "Material"),
    "Potential": ("calm.calculators.potential", "Potential"),
    "BulkOptimizationSettings": ("calm.bulk.optimization", "BulkOptimizationSettings"),
    "BulkOptimizationResult": ("calm.bulk.optimization", "BulkOptimizationResult"),
    "optimize_bulk": ("calm.bulk.optimization", "optimize_bulk"),
    "Surface": ("calm.slab.surface", "Surface"),
    "SurfaceCollection": ("calm.slab.surface", "SurfaceCollection"),
    "generate_surfaces": ("calm.slab.surface", "generate_surfaces"),
    "search_interfaces": ("calm.interface.search", "search_interfaces"),
    "InterfaceSearchResult": ("calm.interface.results", "InterfaceSearchResult"),
    "InterfaceCandidate": ("calm.interface.model", "InterfaceCandidate"),
    "CandidateCollection": ("calm.interface.model", "CandidateCollection"),
    "Interface": ("calm.interface.model", "Interface"),
    "SearchSettings": ("calm.interface.settings", "SearchSettings"),
    "StrainPartitionSettings": (
        "calm.interface.settings",
        "StrainPartitionSettings",
    ),
    "StrainPartitionScan": (
        "calm.interface.refinement.scan",
        "StrainPartitionScan",
    ),
    "scan_strain_partition": (
        "calm.interface.refinement.scan",
        "scan_strain_partition",
    ),
    "BuildSettings": ("calm.interface.settings", "BuildSettings"),
    "RegistrySettings": ("calm.interface.settings", "RegistrySettings"),
    "RegistrySearchResult": (
        "calm.interface.refinement.registry_search",
        "RegistrySearchResult",
    ),
    "search_registry": (
        "calm.interface.refinement.registry_search",
        "search_registry",
    ),
    "RelaxationResult": (
        "calm.interface.refinement.relaxation",
        "RelaxationResult",
    ),
    "relax_interface": (
        "calm.interface.refinement.relaxation",
        "relax_interface",
    ),
    "EnergyResult": (
        "calm.interface.refinement.relaxation",
        "EnergyResult",
    ),
    "evaluate_energy": (
        "calm.interface.refinement.relaxation",
        "evaluate_energy",
    ),
    "StrainedBulkReference": (
        "calm.interface.energy.standalone",
        "StrainedBulkReference",
    ),
    "SurfaceReference": (
        "calm.interface.energy.standalone",
        "SurfaceReference",
    ),
    "ReferenceEnergySet": (
        "calm.interface.energy.standalone",
        "ReferenceEnergySet",
    ),
    "ManualReferenceEvidence": (
        "calm.interface.energy.standalone",
        "ManualReferenceEvidence",
    ),
    "evaluate_reference_energies": (
        "calm.interface.energy.standalone",
        "evaluate_reference_energies",
    ),
    "manual_reference_energies": (
        "calm.interface.energy.standalone",
        "manual_reference_energies",
    ),
    "InterfacialEnergyResult": (
        "calm.interface.energy.standalone",
        "InterfacialEnergyResult",
    ),
    "derive_interfacial_energy": (
        "calm.interface.energy.standalone",
        "derive_interfacial_energy",
    ),
    "RelaxSettings": ("calm.interface.settings", "RelaxSettings"),
    "EnergySettings": ("calm.interface.settings", "EnergySettings"),
    "EnergyConvention": ("calm.interface.settings", "EnergyConvention"),
    "ReferenceEnergySettings": (
        "calm.interface.settings",
        "ReferenceEnergySettings",
    ),
    "DatasetFeature": ("calm.project.dataset_settings", "DatasetFeature"),
    "DatasetTarget": ("calm.project.dataset_settings", "DatasetTarget"),
    "DatasetSplitSettings": (
        "calm.project.dataset_settings",
        "DatasetSplitSettings",
    ),
    "DatasetSettings": ("calm.project.dataset_settings", "DatasetSettings"),
    "Dataset": ("calm.project.snapshot_dataset", "Dataset"),
    "CampaignCase": ("calm.project.campaign_declarations", "CampaignCase"),
    "CampaignSettings": ("calm.project.campaign_declarations", "CampaignSettings"),
    "CampaignBuildSelection": ("calm.project.campaign_declarations", "CampaignBuildSelection"),
    "Campaign": ("calm.project.campaign_declarations", "Campaign"),
    "CampaignReport": ("calm.project.campaign_declarations", "CampaignReport"),
    "CampaignComparison": ("calm.project.campaign_declarations", "CampaignComparison"),
    "CampaignComparisonGroup": ("calm.project.campaign_declarations", "CampaignComparisonGroup"),
    # Catchable public workflow failures.
    "AmbiguousSelectionError": ("calm.slab.surface", "AmbiguousSelectionError"),
    "IncompleteSearchError": ("calm.interface.search", "IncompleteSearchError"),
    "CalculationError": ("calm.calculators.exceptions", "CalculatorExecutionError"),
    "IncompatibleReferenceError": ("calm.exceptions", "IncompatibleReferenceError"),
    "UnsupportedOperationError": ("calm.exceptions", "UnsupportedOperationError"),
    "ProjectPersistenceError": (
        "calm.exceptions",
        "ProjectPersistenceError",
    ),
    "UnsupportedReferenceWorkflowError": (
        "calm.interface.energy.contract",
        "UnsupportedReferenceWorkflowError",
    ),
    # Packaged tutorial data.
    "tutorial_structure": ("calm.structure.tutorials", "tutorial_structure"),
    "export": ("calm.operations.export", "export"),
    "verify_manifest": ("calm.project.manifest", "verify_manifest"),
    "prepare_batch": ("calm.project.batch.plan", "prepare_batch"),
    "run_job": ("calm.project.batch.worker", "run_job"),
    "batch_status": ("calm.project.batch.collection", "batch_status"),
    "restart_batch": ("calm.project.batch.restart", "restart_batch"),
    "plot": ("calm.viz.plot", "plot"),
    "DatasetIdentityConflictError": ("calm.exceptions", "DatasetIdentityConflictError"),
    "CampaignIdentityConflictError": ("calm.exceptions", "CampaignIdentityConflictError"),
}

PUBLIC_EXPORTS = tuple(_EXPORT_MAP)
__all__ = [name for name in PUBLIC_EXPORTS if name != "__version__"]

# Supporting paths reuse canonical owners rather than defining parallel classes.
_TYPE_EXPORTS = {
    **{name: _EXPORT_MAP[name] for name in (
        "ManualReferenceEvidence", "CampaignBuildSelection", "CampaignReport",
        "CampaignComparison", "CampaignComparisonGroup",
    )},
    "LineageSummary": ("calm.project.snapshot_project", "LineageSummary"),
    "CampaignCaseResult": ("calm.project.campaign_declarations", "CampaignCaseResult"),
    "CampaignStageOutcome": ("calm.project.campaign_declarations", "CampaignStageOutcome"),
    "StrainSample": ("calm.interface.refinement.scan", "StrainPartitionSample"),
    "RegistryProposal": ("calm.interface.refinement.registry_search", "RegistryTraceRecord"),
    "ReferenceCapability": ("calm.interface.settings", "ReferenceEnergyCapability"),
}


def _validate_contract() -> None:
    """Validate the import-light public registry."""

    if len(PUBLIC_EXPORTS) != len(set(PUBLIC_EXPORTS)):
        raise ValueError("calm.api public export registry contains duplicates")
    if set(__all__) != set(PUBLIC_EXPORTS) - {"__version__"}:
        raise ValueError("calm.api.__all__ must match the public export registry")


_validate_contract()


def _raise_optional_dependency_error(
    *,
    missing: str,
    symbol: str,
    module_path: str,
    err: BaseException,
) -> None:
    hint = _OPTIONAL_DEP_INSTALL_HINTS.get(missing, f"pip install {missing}")
    raise ImportError(
        f"Optional dependency {missing!r} is required to use calm.{symbol} "
        f"(needed to import {module_path!r}).\nInstall it with: {hint}"
    ) from err


def resolve(name: str) -> Any:
    """Resolve and cache one declared public symbol."""

    target = _EXPORT_MAP.get(name)
    if target is None:
        target = _TYPE_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

    return _resolve_optional_target(name, target)


def _resolve_optional_target(name: str, target: tuple[str, str]) -> Any:
    module_path, attribute = target
    try:
        module = import_module(module_path)
    except ModuleNotFoundError as exc:
        missing_name = exc.name or ""
        missing_root = missing_name.split(".", maxsplit=1)[0]
        if missing_root in _OPTIONAL_DEP_INSTALL_HINTS:
            _raise_optional_dependency_error(
                missing=missing_root,
                symbol=name,
                module_path=module_path,
                err=exc,
            )
        raise

    value = getattr(module, attribute)
    globals()[name] = value
    return value


def resolve_type(name: str) -> Any:
    """Resolve one documented supporting type from its canonical owner."""
    target = _TYPE_EXPORTS.get(name)
    if target is None:
        target = _EXPORT_MAP.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no type {name!r}")
    return resolve_target(name, target)


def resolve_target(name: str, target: tuple[str, str]) -> Any:
    """Resolve one identity-preserving API object from its declared owner."""
    return _resolve_optional_target(name, target)


def __getattr__(name: str) -> Any:
    return resolve(name)


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(PUBLIC_EXPORTS))
