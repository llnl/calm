"""Pytest configuration, warning hygiene, and coarse test-tier markers.

This repository intentionally emits a small number of *user-facing* warnings in
edge/fallback paths (for example, reference-frame or surface-cell
canonicalization fallbacks). Those warnings are important for interactive use,
but they create noise in tests where we deliberately exercise those paths.

The warning policy is intentionally data-driven. Every accepted test warning
filter must be narrow, message-specific, tier-scoped, and carry its rationale in
``EXPECTED_TEST_WARNING_FILTERS``. Repository tests guard that contract so warning
filters do not become broad global ignores. Unasserted warnings are errors by
default; accepted filters are installed only while a test with a declared matching
tier is running.
"""

from __future__ import annotations

from dataclasses import dataclass
import importlib.util
from pathlib import Path
import warnings

import pytest


# Directory-based markers are used for the strongest test-suite tiers. They are
# intentionally coarse: individual tests may still add more specific markers.
TEST_PATH_MARKER_RULES: tuple[tuple[str, str], ...] = (
    ("tests/architecture/", "arch"),
    ("tests/repository/", "repository"),
    ("tests/public/", "public"),
    ("tests/examples/", "examples"),
    ("tests/slab/", "slab"),
    ("tests/integration/", "integration"),
    ("tests/integration/project/", "project"),
    ("tests/unit/", "unit"),
    ("tests/unit/interface/", "interface"),
    ("tests/unit/slab/", "slab"),
)

# Filename-based markers cover established root-level test families that have
# not yet been physically moved into tier directories.
TEST_FILENAME_MARKER_RULES: tuple[tuple[str, str], ...] = (
    ("test_examples_", "examples"),
    ("test_calculator", "calculators"),
    ("test_calculators", "calculators"),
    ("test_project_", "project"),
    ("test_schema_", "project"),
    ("test_tilt_metadata_", "project"),
    ("test_transaction_", "project"),
    ("test_workspace_", "project"),
    ("test_slab_", "slab"),
    ("test_oriented_slab_", "slab"),
    ("test_surface_", "slab"),
    ("test_interface_", "interface"),
    ("test_interfacial_", "interface"),
    ("test_registry_search_", "interface"),
    ("test_strain_", "interface"),
)


@dataclass(frozen=True)
class WarningFilterRule:
    """Documented warning filter installed for the test suite."""

    rule_id: str
    action: str
    message: str
    category: type[Warning]
    tiers: tuple[str, ...]
    reason: str


EXPECTED_TEST_WARNING_FILTERS: tuple[WarningFilterRule, ...] = (
    WarningFilterRule(
        rule_id="reference-frame-fallback",
        action="ignore",
        message=r"get_ortho_map: falling back to slab cell-vector basis .*",
        category=Warning,
        tiers=("slab", "interface"),
        reason=(
            "Reference-frame fallback warnings are intentionally exercised by "
            "selected guardrail tests. The fallback remains user-visible in "
            "normal use, but the repeated test warning is expected."
        ),
    ),
    WarningFilterRule(
        rule_id="surface-cell-handedness-auto-repair",
        action="ignore",
        message=r"canonical_gauss_reduce_2d: input 2D basis is left-handed.*",
        category=Warning,
        tiers=("slab", "interface", "examples"),
        reason=(
            "The 2D handedness warning documents deterministic auto-repair. "
            "Several smoke paths intentionally exercise this repair behavior."
        ),
    ),

    WarningFilterRule(
        rule_id="third-lattice-vector-xy-preservation",
        action="ignore",
        message=r"Third lattice vector has non-negligible xy components; not zeroing to preserve lattice geometry\.",
        category=UserWarning,
        tiers=("slab",),
        reason=(
            "Selected slab geometry tests intentionally exercise skew cells where "
            "the third lattice vector has in-plane components. The warning records "
            "that CALM preserves the geometry rather than silently zeroing it."
        ),
    ),

)


def _normalise_test_path(path: str | Path) -> str:
    """Return a slash-normalized path fragment for marker rules."""

    return Path(str(path)).as_posix()


def markers_for_test_path(path: str | Path) -> set[str]:
    """Return automatic coarse test-tier markers for a test path."""

    p = _normalise_test_path(path)
    marker_names: set[str] = set()

    for fragment, marker_name in TEST_PATH_MARKER_RULES:
        if f"/{fragment}" in f"/{p}":
            marker_names.add(marker_name)

    name = Path(p).name
    for prefix, marker_name in TEST_FILENAME_MARKER_RULES:
        if name.startswith(prefix):
            marker_names.add(marker_name)

    return marker_names


def _dependency_is_unavailable(module_name: str) -> bool:
    """Return whether an optional test dependency is unavailable."""

    return importlib.util.find_spec(module_name) is None


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Attach coarse tier markers and optional-dependency skips."""

    sqlalchemy_missing = _dependency_is_unavailable("sqlalchemy")
    sqlalchemy_skip = pytest.mark.skip(reason="SQLAlchemy is required for project-persistence tests")

    for item in items:
        marker_names = markers_for_test_path(item.fspath)
        for marker_name in sorted(marker_names):
            item.add_marker(getattr(pytest.mark, marker_name))
        if sqlalchemy_missing and "project" in marker_names:
            item.add_marker(sqlalchemy_skip)


def warning_filters_for_markers(marker_names: set[str]) -> tuple[WarningFilterRule, ...]:
    """Return warning filters authorized for the supplied test-tier markers."""

    return tuple(
        rule
        for rule in EXPECTED_TEST_WARNING_FILTERS
        if marker_names.intersection(rule.tiers)
    )


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item: pytest.Item, nextitem: pytest.Item | None):
    """Apply accepted warning filters only to tests in their declared tiers."""

    del nextitem
    marker_names = {marker.name for marker in item.iter_markers()}
    rules = warning_filters_for_markers(marker_names)

    with warnings.catch_warnings():
        for rule in rules:
            warnings.filterwarnings(
                rule.action,
                message=rule.message,
                category=rule.category,
            )
        yield


@pytest.fixture
def current_atoms_payload_factory():
    """Build fresh exact-current serialized atom structures."""

    from current_structure_fixtures import current_atoms_payload

    return current_atoms_payload


@pytest.fixture
def hydrogen_atoms_payload_factory():
    """Return a factory for the canonical one-atom periodic test payload."""

    pytest.importorskip("ase")
    from ase import Atoms

    from calm.structure.payloads import atoms_to_dict

    def factory() -> dict[str, object]:
        atoms = Atoms(
            "H",
            positions=[[0, 0, 0]],
            cell=[[3, 0, 0], [0, 3, 0], [0, 0, 3]],
            pbc=True,
        )
        from calm.slab.oriented.tilt import compute_slab_tilt_metadata

        atoms.info["calm:tilt"] = compute_slab_tilt_metadata(
            atoms,
            transforms=None,
        )
        return {"atoms": atoms_to_dict(atoms)}

    return factory


@pytest.fixture(scope="module")
def cu_ni_surfaces():
    """Unoptimized (100) inputs. Each campaign test owns its project."""
    from calm.bulk.material import Material
    from calm.slab.surface import generate_surfaces
    from calm.structure.tutorials import tutorial_structure

    cu = Material.from_ase(tutorial_structure("cu"))
    ni = Material.from_ase(tutorial_structure("ni"))
    return (
        generate_surfaces(cu, miller=(1, 0, 0), layers=2, vacuum=8.).one(),
        generate_surfaces(ni, miller=(1, 0, 0), layers=2, vacuum=8.).one(),
    )


@pytest.fixture(scope="module")
def potential_candidate():
    """Immutable matched Cu/Ni candidate with both bulks optimized under one CPU EMT spec."""
    from calm.bulk.material import Material
    from calm.bulk.optimization import optimize_bulk
    from calm.calculators.potential import Potential
    from calm.interface.search import search_interfaces
    from calm.interface.settings import SearchSettings
    from calm.slab.surface import generate_surfaces
    from calm.structure.tutorials import tutorial_structure

    potential = Potential(family="ase", model="EMT", device="cpu")
    optimizations = [
        optimize_bulk(
            Material.from_ase(tutorial_structure(element)),
            potential=potential,
            relax_cell=False,
            steps=50,
        )
        for element in ("cu", "ni")
    ]
    assert all(item.converged and item.material is not None for item in optimizations)
    surfaces = [
        generate_surfaces(item.material, miller=(1, 0, 0), layers=2, vacuum=8.0).one()
        for item in optimizations
    ]
    result = search_interfaces(
        *surfaces,
        settings=SearchSettings(
            max_principal_strain=0.05,
            max_atoms=100,
            max_supercell_index=2,
            max_candidates=1,
            surface_symmetry_mode="identity_only",
        ),
    )
    assert result.best is not None
    return result.best, potential
