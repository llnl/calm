"""Content and coverage contracts for the greenfield public API reference."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
import re

from engineering.documentation import api_reference_manifest as manifest


ROOT = Path(__file__).resolve().parents[2]
OVERVIEW = ROOT / "docs" / "reference" / "public-api.md"
SITE_CONTRACT = ROOT / "engineering" / "architecture" / "historical-markdown-site.json"
PUBLIC_CONTRACT = ROOT / "engineering" / "architecture" / "current-public-contract.json"
STUB_MARKER = "Greenfield reconstruction:"

EXPECTED_PAGES = {
    Path("reference/api/project.md"),
    Path("reference/api/inputs-settings.md"),
    Path("reference/api/returned-objects.md"),
    Path("reference/api/exceptions-utilities.md"),
}


def _site_contract() -> dict[str, object]:
    return json.loads(SITE_CONTRACT.read_text(encoding="utf-8"))


def _public_contract() -> dict[str, object]:
    return json.loads(PUBLIC_CONTRACT.read_text(encoding="utf-8"))


def _pages() -> dict[Path, str]:
    return manifest.rendered_pages()


def test_public_api_overview_is_complete_and_routes_every_lookup_mode() -> None:
    text = OVERVIEW.read_text(encoding="utf-8")
    assert STUB_MARKER not in text
    for target in (
        "api/project.md",
        "api/inputs-settings.md",
        "api/returned-objects.md",
        "api/exceptions-utilities.md",
        "../use/materials.md",
        "../use/projects.md",
    ):
        assert target in text
    for phrase in ("top-level `calm`", "snapshot project is optional"):
        assert phrase in text


def test_public_api_overview_builds_and_documents_one_sided_partitions() -> None:
    from math import isclose

    example, = re.findall(r"```python\n(.*?)\n```", OVERVIEW.read_text(encoding="utf-8"), re.S)
    state = {}
    exec(compile(example, str(OVERVIEW), "exec"), state)

    assert len(state["atoms"]) == 88
    assert all(state["atoms"].pbc)
    candidate = state["candidate"]
    surface_a, surface_b = state["surface_a"], state["surface_b"]
    area_a, area_b = 5 * surface_a.area, 4 * surface_b.area
    assert isclose(state["interface"].area_A2, (area_a * area_b) ** 0.5)
    a_receives = candidate.build(strain_partition="a", alpha=0.25)
    b_receives = candidate.build(strain_partition="b", alpha=0.75)
    assert a_receives.alpha == 1.0 and isclose(a_receives.area_A2, area_b)
    assert b_receives.alpha == 0.0 and isclose(b_receives.area_A2, area_a)
    assert candidate.build(translation=(0.999999999, 0.0)).translation == (0.0, 0.0)


def test_generated_api_shows_public_error_and_literal_parameter_choices() -> None:
    pages = _pages()
    inputs = pages[Path("reference/api/inputs-settings.md")]
    results = pages[Path("reference/api/returned-objects.md")]
    assert "`calm.CalculationError`" in inputs
    assert "CalculatorExecutionError" not in inputs
    assert "scope: Literal['search', 'collection']" in results


def test_api_reference_contract_records_exact_live_coverage() -> None:
    site = _site_contract()["api_reference"]
    public = _public_contract()

    assert site["implemented_phase"] == "G6"
    assert site["authored_overview"] == "docs/reference/public-api.md"
    assert set(site["generated_pages"]) == {path.as_posix() for path in EXPECTED_PAGES}
    expected_coverage = {
        "top_level_exports": len(public["exports"]),
        "project_operations": len(public["project_methods"]),
        "returned_object_types": len(public["workflow_objects"]),
        "supporting_types": len(public["supporting_types"]),
        "table_view_owners": 0,  # Legacy named table views are not on the snapshot API.
    }
    assert site["coverage"] == expected_coverage


def test_generated_reference_has_complete_public_surface_coverage() -> None:
    pages = _pages()
    assert set(pages) == EXPECTED_PAGES
    public = _public_contract()
    combined = "\n".join(pages.values())

    for row in public["exports"]:
        assert f"calm.{row['name']}" in combined
    assert {row["name"] for row in public["project_methods"]} == {"require", "orientations", "compare_searches", "plan_refinement", "revise_refinement", "progress", "record",
                     "save", "load", "names", "lineage", "history", "close",
                     "summary", "materials", "surfaces", "searches", "candidates", "structures",
                     "results", "create_selection", "preview_cleanup", "apply_cleanup", "export_manifest", "check_reuse", "calculate"}
    for row in public["workflow_objects"]:
        assert f"`{row['name']}`" in pages[Path("reference/api/returned-objects.md")]


def test_settings_reference_renders_every_field_meaning() -> None:
    public = _public_contract()
    page = _pages()[Path("reference/api/inputs-settings.md")]
    for row in public["exports"]:
        if not row["name"].endswith("Settings") and row["name"] != "EnergyConvention":
            continue
        cls = manifest._load_symbol(row["implementation"])
        assert dataclasses.is_dataclass(cls)
        section = page.split(f"## `{row['name']}` {{", 1)[1]
        section = section.split("\n## ", 1)[0]
        assert "**Fields**" in section
        for field in dataclasses.fields(cls):
            assert f"| `{field.name}` |" in section


def test_api_families_link_back_to_workflow_and_recovery_guidance() -> None:
    pages = _pages()
    project = pages[Path("reference/api/project.md")]
    inputs = pages[Path("reference/api/inputs-settings.md")]
    returned = pages[Path("reference/api/returned-objects.md")]
    errors = pages[Path("reference/api/exceptions-utilities.md")]

    assert "../../use/projects.md" in project
    assert "Searches and candidates" not in returned
    assert "../../use/datasets-campaigns.md" not in inputs + returned

    assert "| Exception | Meaning | Recovery guidance | Direct bases |" in errors
    assert "../troubleshooting-geometry.md" in errors
    assert "../troubleshooting-calculations.md" in errors
    assert "../../learn/first-interface.md" in errors


def test_generated_reference_omits_implementation_language_and_fields() -> None:
    pages = _pages()
    combined = "\n".join(pages.values())
    lowered = combined.casefold()
    for phrase in (
        "calm.public.",
        "canonical payload",
        "database schema",
        "persistence adapter",
        "serializer",
        "identity-construction",
        "joined-record path",
        "current operational result limit",
        "canonical operational grid",
        "internal workspace state",
    ):
        assert phrase.casefold() not in lowered

    returned = pages[Path("reference/api/returned-objects.md")]
    for field in (
        "`payload`",
        "`authority`",
        "`identity_algorithm`",
        "`pair_identity`",
        "`identity_version`",
        "`pareto_policy`",
    ):
        assert field not in returned

    authoritative_tokens = re.findall(r"authoritative[A-Za-z0-9_]*", combined)
    assert authoritative_tokens
    assert set(authoritative_tokens) == {"authoritative_interface_area"}


def test_generated_pages_remain_compact_lookup_material() -> None:
    pages = _pages()
    limits = {
        "project.md": 4000,
        "inputs-settings.md": 3600,
        "returned-objects.md": 5000,
        "exceptions-utilities.md": 700,
    }
    for path, text in pages.items():
        assert len(text.split()) < limits[path.name], (path, len(text.split()))
