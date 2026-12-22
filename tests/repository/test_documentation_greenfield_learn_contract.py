"""Content contracts for the greenfield Learn tutorials."""

from __future__ import annotations

import json
from pathlib import Path
import re
from textwrap import indent

import pytest

from engineering.documentation.tutorial_snippets import TUTORIALS, excerpts, render_page


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "learn"
EXPECTED = ROOT / "examples" / "recipes" / "expected"
CONTRACT = ROOT / "engineering" / "architecture" / "historical-markdown-site.json"
STUB_MARKER = "Greenfield reconstruction:"
SNIPPET_RE = re.compile(r'--8<-- "(?P<path>[^"]+):(?P<section>[^"]+)"')

PAGES = {
    "first-interface": DOCS / "first-interface.md",
    "compare-candidates": DOCS / "compare-candidates.md",
    "refine-relax-evaluate": DOCS / "refine-relax-evaluate.md",
}
SOURCES = {
    "first-interface": ROOT / "examples" / "recipes" / "ionic_interface.py",
    "compare-candidates": ROOT / "examples" / "recipes" / "compare_ionic_matches.py",
    "refine-relax-evaluate": ROOT / "examples" / "recipes" / "scan_partition.py",
}


# Check each lesson's teaching points independently of the AST boundaries.
REQUIRED_OPERATIONS = {
    "first-interface-inputs": ('calm.tutorial_structure("lif")', 'calm.tutorial_structure("li2o")', "for bulk"),
    "first-interface-materials-surfaces": ("termination_top", "termination_bottom", "for slab"),
    "first-interface-search": ("search_interfaces(", "search.n_admitted", "search.n_retained"),
    "first-interface-build-export": (
        "match = search.require_best()", "match.k_a", "match.k_b", "match.build(", "calm.export(",
    ),
    "first-interface-save": ("calm.open_project(", "project.save(", "project.load("),
    "compare-candidates-search": (
        "calm.generate_surfaces(", 'with calm.verbosity("progress"):', "calm.search_interfaces(", ".require_complete()",
    ),
    "compare-candidates-select": (
        "project.save(", "read_only=True", "project.candidates(", "matches.count()",
        'where("is_pareto", "==", True)', 'front.order_by("rank").limit(5).to_rows()', "if not shortlist:",
        'selected = search.by_occurrence_id(shortlist[0]["occurrence_id"])', "selected.build(",
    ),
    "compare-candidates-export": ("calm.export(", "candidates.write_table(", "search.plot(", "plt.close("),
    "refine-configure-materials": ("Potential(", "optimize_bulk(", "result.require_converged()", "surfaces.append("),
    "refine-build": ("search_interfaces(", "search.pareto.top(", "shortlist[0].build("),
    "refine-strain-registry": (
        "scan_strain_partition(", "strain.require_best_interface()", "search_registry(",
        "registry.require_best_interface()", "registry.write_table(",
    ),
    "refine-relaxation": ("RelaxSettings(", "relax_interface(", "relaxation.require_converged()"),
    "refine-energies": (
        "calm.evaluate_energy(relaxed", "calm.EnergyConvention(", "n_interfaces=2",
        "calm.evaluate_reference_energies(", "reference_vacuum=8.0", "calm.derive_interfacial_energy(",
    ),
    "refine-save": (
        "calm.open_project(project_dir, potential=potential)", 'calm.verbosity("quiet")',
        'project.save(adhesion, name="adhesion")',
    ),
}


def _headings(text: str) -> list[str]:
    return [line[3:].strip() for line in text.splitlines() if line.startswith("## ")]


def test_learn_pages_follow_one_predictable_anatomy() -> None:
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    for page in PAGES.values():
        text = page.read_text(encoding="utf-8")
        assert STUB_MARKER not in text
        headings = _headings(text)
        required = contract["page_anatomy"]["learn"]
        assert [title for title in headings if title in required] == required
        assert text.count("<figure") == text.count("<figcaption>") == 2


def test_learn_pages_use_only_canonical_tested_source_snippets() -> None:
    covered = set()
    for lesson, page in PAGES.items():
        path = SOURCES[lesson]
        relative = path.relative_to(ROOT).as_posix()
        assert relative == TUTORIALS["canonical_sources"][lesson]
        source = path.read_text(encoding="utf-8")
        assert "--8<--" not in source
        markdown = page.read_text(encoding="utf-8")
        snippets = excerpts(lesson, source)
        assert SNIPPET_RE.findall(markdown) == [(relative, name) for name in snippets]
        rendered = render_page(f"learn/{lesson}.md", markdown)
        for name, code in snippets.items():
            covered.add(name)
            assert "show_stage(" not in code
            for operation in REQUIRED_OPERATIONS[name]:
                assert operation in code, f"{name} no longer includes {operation}"
            assert code in source or indent(code, "    ") in source
            assert f"```python\n{code}\n```" in rendered
    assert covered == REQUIRED_OPERATIONS.keys()
    standalone = ROOT / "examples/recipes/deformation_accounting.py"
    assert "--8<--" not in standalone.read_text(encoding="utf-8")


def test_excerpts_follow_source_edits_without_executing_the_script() -> None:
    source = SOURCES["first-interface"].read_text(encoding="utf-8")
    source = 'raise AssertionError("do not execute")\n' + source
    updated = source.replace(
        "    search = calm.search_interfaces(",
        "    if False:\n        search = None\n\n"
        "    # Compare Å and strain.\n    search = calm.search_interfaces(  # keep me",
    )
    snippet = excerpts("first-interface", updated)["first-interface-search"]
    assert snippet.startswith(
        "# Compare Å and strain.\nsearch = calm.search_interfaces(  # keep me\n    surface_a, surface_b,"
    )
    assert snippet.endswith('print(search.n_admitted, "admitted,", search.n_retained, "retained")')


@pytest.mark.parametrize(
    ("before", "after", "error"),
    [
        ("match =", "renamed =", "expected one 'match', found 0"),
        (
            "match =",
            "match = None\n    match =",
            "expected one 'match', found 2",
        ),
        ("def run(", "def run(): pass\n\ndef run(", "expected one top-level run"),
        ("    lif =", "    surface_a = None\n    lif =", "expected one 'surface_a', found 2"),
    ],
)
def test_unreliable_excerpt_boundaries_fail_closed(
    before: str, after: str, error: str
) -> None:
    source = SOURCES["first-interface"].read_text(encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        excerpts("first-interface", source.replace(before, after))


def test_reversed_boundaries_stop_the_build() -> None:
    source = """def run():
    lif = None
    li2o = None
    for bulk in (): pass
    for slab in (): pass
    surface_b = None
    surface_a = None
"""
    with pytest.raises(
        ValueError, match="first-interface-materials-surfaces: reversed"
    ):
        excerpts("first-interface", source)


@pytest.mark.parametrize(
    "replacement",
    [
        "",
        '--8<-- "examples/recipes/compare_ionic_matches.py:first-interface-inputs"',
        '--8<-- "examples/recipes/ionic_interface.py:unknown"',
        '--8<-- "examples/recipes/ionic_interface.py:first-interface-search"',
    ],
)
def test_missing_wrong_or_repeated_references_stop_the_build(replacement: str) -> None:
    text = PAGES["first-interface"].read_text(encoding="utf-8")
    changed = text.replace(
        '--8<-- "examples/recipes/ionic_interface.py:first-interface-inputs"', replacement
    )
    with pytest.raises(
        ValueError, match="first-interface.md: expected tutorial excerpts"
    ):
        render_page("learn/first-interface.md", changed)


def test_documented_outcomes_and_artifacts_match_expected_output_fixtures() -> None:
    for name, page in PAGES.items():
        expected = json.loads((EXPECTED / f"{name}.json").read_text(encoding="utf-8"))
        text = page.read_text(encoding="utf-8")
        assert f"examples/recipes/{SOURCES[name].name}" in text
        for artifact in expected["required_artifacts"]:
            assert artifact in text
        if expected["calculator_required"]:
            assert expected["calculator"] == "ase:EMT"
            assert "ASE EMT" in text
        else:
            assert "without a calculator" in text
        assert "## Inspect the result" in text


def test_first_interface_tutorial_states_the_construction_boundary() -> None:
    text = PAGES["first-interface"].read_text(encoding="utf-8")
    opening = " ".join(text.split("## Run the example")[0].split())
    for phrase in (
        "periodic LiF(100)/Li₂O(100) bicrystal",
        "unrelaxed 88-atom model",
        "oxygen inside the cell and lithium across the boundary",
        "Both gaps start at 1.5 Å",
    ):
        assert phrase in opening
    for phrase in (
        "Geometric feasibility",
        "stage is `built`",
        "does not infer which termination is physically correct",
        "first-interface_0000.vasp",
        "periodic_gap",
        "project.load(",
    ):
        assert phrase in text


def test_candidate_tutorial_separates_pareto_filtering_from_physical_selection() -> None:
    text = PAGES["compare-candidates"].read_text(encoding="utf-8")
    before_plot = " ".join(text.split("candidate-selection.svg")[0].split())
    for phrase in (
        "unstrained",
        "dimensionless",
        r"\varepsilon_i = \ln\lambda_i",
        r"2\sqrt{\varepsilon_1^2+\varepsilon_2^2}",
        r"larger of \(|\varepsilon_1|\) and \(|\varepsilon_2|\)",
    ):
        assert phrase in before_plot
    for phrase in (
        "size–mismatch Pareto front",
        '.where("strain", "<=", strain_limit)',
        "0.08",
        "The search score is not a thermodynamic quantity",
        "occurrence_id",
        "selected_candidate",
        "224 atoms",
        "0.00045",
    ):
        assert phrase in text


def test_calculator_tutorial_states_model_and_reference_limits() -> None:
    text = PAGES["refine-relax-evaluate"].read_text(encoding="utf-8")
    for phrase in (
        "EMT is a workflow demonstration",
        "work_of_adhesion_relaxed_surfaces",
        "n_interfaces=2",
        "fixed-cell",
        "does not prove global stability",
        "report the derived result as unavailable",
    ):
        assert phrase in text
