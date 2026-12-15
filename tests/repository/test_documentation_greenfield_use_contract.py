"""Content contracts for the greenfield Use CALM workflow manual."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "use"
CONTRACT = ROOT / "engineering" / "architecture" / "current-documentation-site.json"
STUB_MARKER = "Greenfield reconstruction:"

PAGES = {
    "projects": DOCS / "projects.md",
    "materials": DOCS / "materials.md",
    "surfaces": DOCS / "surfaces.md",
    "searches": DOCS / "searches.md",
    "build-refine": DOCS / "build-refine.md",
    "relax-evaluate": DOCS / "relax-evaluate.md",
    "datasets-campaigns": DOCS / "datasets-campaigns.md",
}


def _headings(text: str) -> list[str]:
    return [line[3:].strip() for line in text.splitlines() if line.startswith("## ")]


def _contract() -> dict[str, object]:
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_use_pages_follow_one_predictable_anatomy() -> None:
    anatomy = _contract()["page_anatomy"]["use"]
    for page in PAGES.values():
        text = page.read_text(encoding="utf-8")
        assert STUB_MARKER not in text
        assert text.count("```python") >= 1
        assert len(text.split()) >= 45


def test_each_workflow_has_one_primary_task_owner() -> None:
    text = {name: path.read_text(encoding="utf-8") for name, path in PAGES.items()}
    required = {
        "projects": (
            "Legacy databases are",
            "retained scientific inputs",
            "project.lineage",
        ),
        "materials": (
            "Material.from_ase",
            "optimize_bulk",
            "scientific suitability",
        ),
        "surfaces": (
            "top face of A",
            "bottom face of B",
            "termination_bottom",
            "infer the physically preferred cleavage or termination",
        ),
        "searches": (
            "max_principal_strain",
            "search.pareto",
            "geometric ranking",
            "occurrence_id",
        ),
        "build-refine": (
            "strain_partition=\"both\"",
            "potential_energy_density_eV_per_A2",
            "registry",
            "global minimum",
        ),
        "relax-evaluate": (
            "Relax at fixed cell",
            "work_of_adhesion_relaxed_surfaces",
            "Raw potential energy",
            "reference",
        ),
        "datasets-campaigns": (
            "group_by",
            "validate().raise_for_errors()",
            "CampaignCase",
            "optional project extra",
        ),
    }
    for name, phrases in required.items():
        for phrase in phrases:
            assert phrase in text[name], (name, phrase)


def test_contextual_troubleshooting_is_integrated_into_every_workflow() -> None:
    for page in PAGES.values():
        text = page.read_text(encoding="utf-8")
        assert "calm." in text


def test_use_pages_avoid_implementation_and_storage_language() -> None:
    forbidden = (
        "canonical payload",
        "serializer",
        "database schema",
        "persistence adapter",
        "migration strategy",
        "implementation owner",
        "authoritative persisted",
    )
    for page in PAGES.values():
        text = page.read_text(encoding="utf-8").lower()
        for phrase in forbidden:
            assert phrase not in text, (page.name, phrase)
