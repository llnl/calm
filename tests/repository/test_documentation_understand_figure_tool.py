"""Contracts for public figures owned by the greenfield Understand chapters."""

from __future__ import annotations

import importlib.util
from math import hypot, isclose, log
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
TOOL = (
    ROOT
    / "engineering"
    / "documentation"
    / "figures"
    / "generate_understand_figures.py"
)
PUBLIC_ROOT = ROOT / "docs" / "assets" / "figures" / "understand"
SVG_NAMESPACE = "http://www.w3.org/2000/svg"


def _load_tool():
    spec = importlib.util.spec_from_file_location("calm_understand_figures", TOOL)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_understand_figure_inventory_and_page_ownership_are_exact() -> None:
    tool = _load_tool()
    expected = {
        "target-frames.svg",
        "square-coincidence.svg",
        "lif-100-plane.svg",
        "oxide-neighbours.svg",
        "equal-count-mismatch.svg",
        "cu-ni-reference-states.svg",
        "lif-li2o-build.svg",
        "lif-li2o-supercells.svg",
        "surface-construction-workflow.svg",
        "carbonate-cleavage.svg",
        "cell-map-types.svg",
        "coupled-common-cell.svg",
        "coherent-misfit-principal-strain.svg",
        "pareto-strain-size.svg",
        "strain-partition-path.svg",
        "lif-li2o-pairings.svg",
        "registry-translation-torus.svg",
        "oblique-edges.svg",
        "oblique-directions.svg",
        "oblique-partition.svg",
        "square-oblique-strains.svg",
        "square-oblique-registry.svg",
        "registry-energy-landscapes.svg",
        "interface-energy-reference-cycles.svg",
    }
    assert {figure.filename for figure in tool.FIGURES} == expected
    assert {path.name for path in PUBLIC_ROOT.glob("*.svg")} == expected

    for figure in tool.FIGURES:
        owner = ROOT / figure.owner
        text = owner.read_text(encoding="utf-8")
        # Older slideshows remain reproducible reference assets.
        unembedded = {"lif-li2o-build.svg", "coherent-misfit-principal-strain.svg"}
        assert text.count(figure.filename) == (0 if figure.filename in unembedded else 2)
        assert "<figcaption>" in text
        assert "[![" in text
        assert "<img " not in text


def test_drawn_supercells_reproduce_the_logarithmic_strain() -> None:
    root = ET.parse(PUBLIC_ROOT / "lif-li2o-supercells.svg").getroot()
    squares = root.findall(f".//{{{SVG_NAMESPACE}}}polygon")
    assert len(squares) == 4
    edges = []
    for square in squares:
        origin, a, _, b = [
            tuple(map(float, point.split(",")))
            for point in square.attrib["points"].split()
        ]
        u = (a[0] - origin[0], a[1] - origin[1])
        v = (b[0] - origin[0], b[1] - origin[1])
        # The SVG y axis increases downwards. Both bases must be right handed.
        assert u[0] * v[1] < u[1] * v[0]
        assert isclose(hypot(*u), hypot(*v), rel_tol=1e-5)
        assert abs(u[0] * v[0] + u[1] * v[1]) < 1e-5 * hypot(*u) ** 2
        edges.append(hypot(*u))
    assert isclose(edges[0], edges[1], rel_tol=1e-5)
    assert isclose(edges[2], edges[3], rel_tol=1e-5)
    assert round(log(edges[2] / edges[0]), 5) == 0.01916


def test_understand_figures_are_deterministic_accessible_vector_assets(
    tmp_path: Path,
) -> None:
    tool = _load_tool()
    first = tool.rendered_figures()
    import matplotlib as mpl

    with mpl.rc_context(
        {
            "font.family": "monospace",
            "svg.fonttype": "none",
            "figure.dpi": 82,
            "savefig.pad_inches": 0.4,
        }
    ):
        second = tool.rendered_figures()
        assert mpl.rcParams["svg.fonttype"] == "none"
    assert first == second

    assert tool.main(["--output-dir", str(tmp_path)]) == 0
    assert tool.main(["--check", "--output-dir", str(tmp_path)]) == 0
    assert tool.main(["--check"]) == 0

    namespace = {"svg": SVG_NAMESPACE}
    for figure in tool.FIGURES:
        path = tmp_path / figure.filename
        root = ET.parse(path).getroot()
        assert root.attrib["role"] == "img"
        assert root.attrib["aria-labelledby"] == "title desc"
        assert (root.find("svg:title", namespace).text or "").strip()
        assert (root.find("svg:desc", namespace).text or "").strip()
        assert root.find(".//svg:image", namespace) is None


def test_lower_level_generators_do_not_write_committed_understand_assets() -> None:
    scientific = (
        ROOT
        / "engineering"
        / "documentation"
        / "figures"
        / "generate_scientific_figures.py"
    )
    lattice = (
        ROOT
        / "engineering"
        / "documentation"
        / "figures"
        / "generate_lattice_figures.py"
    )
    for path in (scientific, lattice):
        text = path.read_text(encoding="utf-8")
        assert "docs/assets/figures/understand" not in text


def _frames(filename: str) -> list[ET.Element]:
    return ET.parse(PUBLIC_ROOT / filename).findall(".//*[@data-frame]")


def test_animated_layers_have_a_static_view_and_distinct_descriptions() -> None:
    counts = {
        "lif-li2o-build.svg": 8,
        "cell-map-types.svg": 8,
        "coupled-common-cell.svg": 11,
        "coherent-misfit-principal-strain.svg": 3,
        "pareto-strain-size.svg": 20,
        "lif-li2o-pairings.svg": 3,
        "oblique-edges.svg": 4,
        "oblique-directions.svg": 42,
        "oblique-partition.svg": 21,
        "square-oblique-strains.svg": 21,
        "registry-translation-torus.svg": 17,
    }
    for filename, count in counts.items():
        layers = _frames(filename)
        assert (
            len(layers)
            == len({layer.attrib["data-frame"] for layer in layers})
            == count
        )
        assert sum(layer.attrib["display"] == "inline" for layer in layers) == 1
        assert all(layer.attrib["data-summary"] for layer in layers)
    assert "javascripts/figures.js" in (ROOT / "archive/documentation-notes/mkdocs.yml.txt").read_text()


def test_cut_lines_bisect_interplane_gaps_even_for_unequal_plane_populations() -> None:
    root = ET.parse(PUBLIC_ROOT / "surface-construction-workflow.svg")
    groups = root.findall(f"{{{SVG_NAMESPACE}}}g")
    excluded = [g for g in groups if g.get("data-excluded")]
    groups = [g for g in groups if not g.get("data-excluded")]
    assert len(groups) == len(excluded) == 2
    # Nine identical projected bulk planes, with different end planes excluded.
    def sites_in(*layers):
        return sorted((el.get("data-element"), float(el.get("cy")))
                      for layer in layers for el in layer.findall(".//*[@data-element]"))

    assert sites_in(groups[0], excluded[0]) == sites_in(groups[1], excluded[1])
    for group, first in zip(groups, ("O", "Li")):
        sites = group.findall(".//*[@data-element]")
        planes = {
            float(site.attrib["cy"]): site.attrib["data-element"] for site in sites
        }
        heights = sorted(planes)
        assert len(heights) == 8
        assert planes[heights[0]] == first
        assert all(planes[x] != planes[y] for x, y in zip(heights, heights[1:]))
        cuts = sorted(
            float(line.attrib["y1"]) for line in group.findall(".//*[@class='guide']")
        )
        half = (heights[1] - heights[0]) / 2
        assert isclose(heights[0] - cuts[0], half, abs_tol=1e-3)
        assert isclose(cuts[1] - heights[-1], half, abs_tol=1e-3)


def test_rectangle_column_bounds_and_strain_cutoff_are_separate() -> None:
    import numpy as np
    from itertools import product

    for layer in _frames("coupled-common-cell.svg"):
        limit = float(layer.attrib["data-frame"].split()[-1])
        # Brute-force the example with physical lengths and singular values.
        basis = np.diag([2.0, 3.0])
        columns = [
            [
                v
                for v in product(range(-3, 4), repeat=2)
                if v != (0, 0) and abs(log(hypot(*(basis @ v)) / length)) <= limit
            ]
            for length in (2, 3)
        ]
        maps = [
            np.column_stack([u, v])
            for u, v in product(*columns)
            if u[0] * v[1] - u[1] * v[0] == 1
        ]
        passed = sum(
            max(
                abs(
                    np.log(
                        np.linalg.svd(
                            basis @ m @ np.linalg.inv(basis), compute_uv=False
                        )
                    )
                )
            )
            <= limit
            for m in maps
        )
        assert layer.attrib["data-summary"] == (
            f"{len(columns[0]) * len(columns[1])} column pairs, {len(maps)} "
            f"with determinant +1, {passed} pass strain."
        )


def test_square_partition_layers_follow_geometric_edge_interpolation() -> None:
    a = (5 * 8.337188635203164) ** 0.5
    b = (4 * 10.828502629302319) ** 0.5
    root = ET.parse(PUBLIC_ROOT / "strain-partition-path.svg")
    assert not _frames("strain-partition-path.svg")
    # Read the actual paths against the plotted tick positions, including all 21 builds.
    curves = root.findall(f"{{{SVG_NAMESPACE}}}path")
    assert len(curves) == 2
    for curve, initial in zip(curves, (a, b), strict=True):
        points = curve.get("d").removeprefix("M").split("L")
        assert len(points) == 21
        for k, point in enumerate(points):
            x, y = map(float, point.split())
            alpha = k / 20
            length = a ** (1 - alpha) * b**alpha
            assert isclose((x - 118) / 364, alpha, abs_tol=1e-6)
            assert isclose((430 - y) * 0.02 / 82, log(length / initial), abs_tol=2e-7)
    marked = root.findall(".//*[@data-edge]")
    assert [g.get("data-edge") for g in marked] == [
        f"{length:.4f}" for length in (a, (a*b)**0.5, b)
    ]


def test_registry_frames_match_the_metropolis_decisions_and_the_best_sample() -> None:
    import json
    from math import exp

    data = json.loads((TOOL.parent / "cu_ni.json").read_text())
    walk = data["walk_eV_per_A2"]
    layers = _frames("registry-translation-torus.svg")
    assert len(walk) == len(layers)
    rejected = []
    current = best = 0
    for i, row in enumerate(walk[1:], 1):
        delta = row["density"] - walk[current]["density"]
        accepted = delta <= 0 or row["draw"] < exp(
            -delta / data["temperature_eV_per_A2"]
        )
        assert accepted == row["accepted"]
        if accepted:
            current = i
        else:
            rejected.append(i)
        if row["density"] < walk[best]["density"]:
            best = i
        assert row["current"] == walk[current]["q"]
        assert row["best"] == walk[best]["q"]
        assert (
            f"Current step {current}. Lowest energy at step {best}."
            in layers[i].attrib["data-summary"]
        )
    assert (rejected, best, current) == ([6, 11], 14, 16)
    # The boundary crossing at step ten must not draw a chord across the cell.
    for line in layers[10].findall(".//*[@clip-path]/*"):
        assert abs(float(line.attrib["x2"]) - float(line.attrib["x1"])) < 220 / 2


def test_energy_intervals_use_the_same_joined_cell_and_two_contacts() -> None:
    import json

    data = json.loads((TOOL.parent / "cu_ni.json").read_text())
    assert data["n_interfaces"] == 2
    assert isclose(data["area_A2"], 6.1952)
    chart = (PUBLIC_ROOT / "interface-energy-reference-cycles.svg").read_text()
    for formula, record in data["references"].items():
        values = record["components_eV"]
        joined = values["interface_total_energy_eV"]
        assert isclose(joined, 0.6922122, abs_tol=1e-7)
        if formula == "interface_excess_strained_bulk":
            difference = (
                joined
                - values["bulk_a_reference_total_eV"]
                - values["bulk_b_reference_total_eV"]
            )
        else:
            difference = (
                values["surface_a_total_energy_eV"]
                + values["surface_b_total_energy_eV"]
                - joined
            )
        density = 16.02176634 * difference / (2 * data["area_A2"])
        assert isclose(record["value_J_per_m2"], density)
        assert f"{density:.4f}" in chart


def _run_derivation(capsys) -> dict:
    import re

    page = ROOT / "docs" / "understand" / "index.md"
    blocks = re.findall(r"```(python|text)\n(.*?)\n```", page.read_text(), re.S)
    assert [kind for kind, _ in blocks] == ["python", "text"] * 6
    session = {}
    for (_, code), (_, expected) in zip(blocks[::2], blocks[1::2]):
        exec(compile(code, str(page), "exec"), session)
        assert capsys.readouterr().out.strip() == expected
    return session


def test_worked_example_runs_in_order_and_draws_the_selected_occurrence(capsys) -> None:
    from collections import Counter

    session = _run_derivation(capsys)
    model = session["interface"]
    atoms = session["atoms"]
    candidate = model.candidate
    assert candidate.occurrence_id == session["search"].top(1)[0].occurrence_id
    assert candidate.supercell_a.tolist() == [[2, -1], [1, 2]]
    assert candidate.supercell_b.tolist() == [[-2, 0], [0, -2]]
    assert candidate.source_provenance["source_index_pairs"] == [[5, 4], [10, 8]]
    assert model.stage == "built"
    assert model.area_A2 > 0 and atoms.cell.volume > 0
    a, b = list(model.side_a_indices), list(model.side_b_indices)
    heights = atoms.positions[:, 2]
    assert isclose(min(heights[b]) - max(heights[a]), 1.5)
    assert isclose(atoms.cell[2, 2] + min(heights[a]) - max(heights[b]), 1.5)

    # Compare the independently tiled contact planes with the realized atom blocks.
    frames = _frames("lif-li2o-build.svg")
    overlay, final = frames[-2:]
    outline = overlay.find(f"{{{SVG_NAMESPACE}}}rect")
    x, y, edge = (float(outline.attrib[key]) for key in ("x", "y", "width"))
    expected = set()
    fractions = atoms.get_scaled_positions()
    for indices, level in ((a, max(heights[a])), (b, min(heights[b]))):
        for i in indices:
            if isclose(heights[i], level):
                u, v = fractions[i, :2].round(4) % 1
                expected.add((atoms[i].symbol, u, v))
    drawn = set()
    for marker in overlay.findall(".//*[@data-from]/*[@data-site]"):
        u = round((float(marker.attrib["cx"]) - x) / edge, 4) % 1
        v = round(1 - (float(marker.attrib["cy"]) - y) / edge, 4) % 1
        drawn.add((marker.attrib["data-site"], u, v))
    assert len(expected) == 14 and drawn == expected
    for side, composition in (("A", {"Li": 20, "F": 20}), ("B", {"Li": 32, "O": 16})):
        sites = final.findall(f".//*[@data-side='{side}']/*[@data-site]")
        assert Counter(site.attrib["data-site"] for site in sites) == composition
    assert len(final.findall(".//*[@data-image='next']/*[@data-site]")) == 10


def test_each_chapter_reproduces_its_results_from_the_same_worked_example(
    capsys,
) -> None:
    import re

    derivation = _run_derivation(capsys)
    match = derivation["match"]
    chapters = {
        "surface-models": 2,
        "molecular-cuts": 1,
        "surface-supercells": 1,
        "coherent-matching": 2,
        "strain-registry": 2,
        "oblique-matching": 5,
        "energetics": 1,
    }
    for name, count in chapters.items():
        page = ROOT / "docs" / "understand" / f"{name}.md"
        # A paired output block identifies a calculation in the LiF/Li₂O example.
        # Stop at the first closing fence so an optional calculator example
        # can't consume the next calculation and its output.
        blocks = re.findall(
            r"```python\n((?:(?!\n```).)*)\n```\s+```text\n(.*?)\n```",
            page.read_text(),
            re.S,
        )
        assert len(blocks) == count, name
        session = derivation.copy()
        for code, output in blocks:
            exec(compile(code, str(page), "exec"), session)
            assert capsys.readouterr().out.strip() == output, name
        assert session["match"] is match
        assert session["interface"].candidate.occurrence_id == match.occurrence_id
        assert session["interface"].translation == (0.0, 0.0)


def test_oblique_chapter_runs_from_the_two_setup_blocks(capsys) -> None:
    import re

    theory = ROOT / "docs" / "understand"
    page = theory / "oblique-matching.md"
    text = page.read_text()
    assert "index.md#cut-the-two-crystals" in text
    assert "match = search.top(1)[0]" in text
    session = {}
    for source, count in ((theory / "index.md", 2), (page, 5)):
        blocks = re.findall(
            r"```python\n(.*?)\n```\s+```text\n(.*?)\n```", source.read_text(), re.S
        )
        if source == page:
            assert len(blocks) == count
        for code, expected in blocks[:count]:
            exec(compile(code, str(source), "exec"), session)
            assert capsys.readouterr().out.strip() == expected
    assert session["match"].n_atoms_estimate == 88
    assert session["oblique"].n_atoms_estimate == 136


def test_registry_checkpoint_matches_the_published_environment() -> None:
    import json

    data = json.loads(_load_tool().registry_energy.DATA.read_text())
    page = (ROOT / "docs" / "understand" / "energetics.md").read_text()
    section = page.split("### Reproduce one point")[1].split(
        "## Calculating compatible references"
    )[0]
    for name, digest in data["model_sha256"].items():
        assert f"{digest}  {name}" in section
    prose = " ".join(section.lower().split())
    for package, version in data["versions"].items():
        assert f"{package} {version}" in prose


def test_index_five_reduction_preserves_the_selected_lattice_sites() -> None:
    frames = _frames("cell-map-types.svg")
    for i, frame in enumerate(frames):
        # In the first form y is a multiple of five. Each remaining form
        # advances by r along x on every row. The last two return to r=2.
        offset = i - 1 if i < 6 else 2
        sites = frame.findall(f"{{{SVG_NAMESPACE}}}circle")
        assert len(sites) == 12 * 7
        for site in sites:
            x = (int(site.attrib["cx"]) - 102) // 44
            y = (280 - int(site.attrib["cy"])) // 44
            in_lattice = (y if i == 0 else x - offset * y) % 5 == 0
            assert (site.attrib["fill"] != "white") == in_lattice
        edges = frame.findall(".//*[@marker-end]")
        u, v = [
            (
                (int(edge.attrib["x2"]) - int(edge.attrib["x1"])) // 44,
                (int(edge.attrib["y1"]) - int(edge.attrib["y2"])) // 44,
            )
            for edge in edges
        ]
        assert u[0] * v[1] - u[1] * v[0] == 5
        if i == 7:
            assert (u, v) == ((2, 1), (-1, 2))


def test_area_filter_and_pareto_sweep_use_the_index_twelve_population() -> None:
    from collections import Counter
    from itertools import product
    from math import sqrt

    result = _load_tool().theory_views.lesson_search()
    indices = range(1, 13)
    forms = {k: sum(p for p in indices if k % p == 0) for k in indices}
    area_a, area_b = result.surface_a.area, result.surface_b.area
    pairs = [
        (a, b)
        for a, b in product(indices, repeat=2)
        if abs(log(b * area_b / (a * area_a))) <= 2 * 0.15
    ]
    assert [b for a, b in pairs if a == 5] == [3, 4, 5]
    assert sum(forms.values()) == 127 and len(pairs) == 40
    assert sum(forms[a] * forms[b] for a, b in pairs) == 6632
    assert result.audit["search_space"]["area_admissible_hnf_pairs"] == 6632
    counts = result.audit["identity_reduction"]
    assert counts["unique_admitted_primitive_pairs"] == 1024
    assert counts["unique_admitted_common_right_classes"] == 792
    assert sum(c.source_provenance["source_count"] for c in result.candidates) == 1392

    plot = ET.parse(PUBLIC_ROOT / "pareto-strain-size.svg")
    dots = plot.findall(".//*[@data-match]")
    assert len(dots) == result.n_admitted == result.n_retained == 60
    assert Counter(round((float(c.attrib["cx"]) - 64) / 2.05) for c in dots) == Counter(
        c.n_atoms_estimate for c in result.candidates
    )
    # Both five-to-four matches have the same area strain but different shapes.
    distance = sorted(
        (284 - float(dot.attrib["cy"])) / 550
        for dot in dots
        if isclose(float(dot.attrib["cx"]), 64 + 88 * 2.05)
    )
    ratio = sqrt(area_b / area_a)
    assert len(distance) == 2
    assert isclose(distance[0], 2 * sqrt(2) * log(2 * ratio / sqrt(5)), abs_tol=1e-6)
    assert isclose(distance[1], 2 * hypot(log(ratio), log(4 * ratio / 5)), abs_tol=1e-6)


def test_paired_contact_planes_reproduce_both_cells_and_boundary_images() -> None:
    from collections import Counter
    from math import sqrt

    a = sqrt(8.337188635203164)
    b = sqrt(10.828502629302319)
    for layer, alpha in zip(_frames("lif-li2o-pairings.svg"), (0, 0.5, 1), strict=True):
        edge = (sqrt(5) * a) ** (1 - alpha) * (2 * b) ** alpha
        short = a ** (1 - alpha) * b**alpha
        for shape, width, height in (
            ("square", edge, edge),
            ("rectangle", edge**2 / short, short),
        ):
            group = layer.find(f".//*[@data-shape='{shape}']")
            outline = group.find(f"{{{SVG_NAMESPACE}}}rect")
            x, y, w, h = (
                float(outline.attrib[k]) for k in ("x", "y", "width", "height")
            )
            # At 24 SVG units per Å the six-significant-digit coordinates round
            # to within 0.0005 units. Fold the upper and right edges back once.
            assert isclose(w, width * 24, abs_tol=0.0005)
            assert isclose(h, height * 24, abs_tol=0.0005)
            sites = set()
            for dot in group.findall(".//*[@data-element]"):
                u = round((float(dot.attrib["cx"]) - x) / w, 4) % 1
                v = round(1 - (float(dot.attrib["cy"]) - y) / h, 4) % 1
                sites.add((dot.attrib["data-element"], u, v))
            assert Counter(e for e, _, _ in sites) == {"Li": 5, "F": 5, "O": 4}
            oxygen = {(u, v) for e, u, v in sites if e == "O"}
            if shape == "square":
                assert oxygen == {(u, v) for u in (0.25, 0.75) for v in (0.25, 0.75)}
            else:
                assert oxygen == {(i / 8, 0.5) for i in (1, 3, 5, 7)}


def _oblique_metrics():
    """Reconstruct the reference geometry from the square surface nets alone."""
    import numpy as np

    gram_a = 8.337188635203164 * np.array([[5, 1], [1, 13]])
    gram_b = 10.828502629302319 * np.array([[4, 2], [2, 10]])
    # Upper triangular bases align the first vector with positive x.
    a = np.linalg.cholesky(gram_a).T
    inverse = np.linalg.inv(a)
    values, axes = np.linalg.eigh(inverse.T @ gram_b @ inverse)
    return a, np.linalg.cholesky(gram_b).T, values, axes


def test_oblique_edges_and_diagonals_join_corresponding_corners() -> None:
    import numpy as np

    a, b, _, _ = _oblique_metrics()
    lines = ([1, 0], [0, 1], [1, 1], [-1, 1])
    for frame, line in zip(_frames("oblique-edges.svg"), lines, strict=True):
        markers = frame.findall(f"{{{SVG_NAMESPACE}}}circle")
        points = np.array([[float(p.get("cx")), float(p.get("cy"))] for p in markers])
        # Six significant digits per endpoint, with 23 SVG units per Å.
        segments = (points[1::2] - points[::2]) / [23, -23]
        expected = np.array([a @ line, b @ line])
        np.testing.assert_allclose(segments, expected, atol=5e-5)
        la, lb = np.linalg.norm(expected, axis=1)
        assert f"{log(lb / la):+.5f}".replace("-", "−") in frame.attrib["data-summary"]


def test_oblique_direction_sweep_links_each_radius_to_its_log_length() -> None:
    import numpy as np

    _, _, values, axes = _oblique_metrics()
    stretch = (axes * np.sqrt(values)) @ axes.T
    changes = []
    for frame in _frames("oblique-directions.svg"):
        initial, final, _ = frame.findall(f"{{{SVG_NAMESPACE}}}line")
        theta = float(frame.attrib["data-frame"].split()[-1].rstrip("°"))
        angle = np.radians(theta)
        unit = np.array([np.cos(angle), np.sin(angle)])
        for ray, vector in ((initial, unit), (final, stretch @ unit)):
            tip = [float(ray.get("x2")), float(ray.get("y2"))]
            np.testing.assert_allclose(
                tip, [139, 161] + vector * [105, -105], atol=0.002
            )
        change = log(np.linalg.norm(stretch @ unit))
        changes.append(change)
        # The second diamond path starts eight units above its center.
        diamond = frame.findall(f"{{{SVG_NAMESPACE}}}path")[-1]
        x, y = map(float, diamond.attrib["d"][1:].split("l")[0].split())
        assert isclose(x, 336 + 1.3 * theta, abs_tol=0.002)
        assert isclose(y + 8, 149 - 860 * change, abs_tol=0.003)
    np.testing.assert_allclose(
        [min(changes), max(changes)], 0.5 * np.log(values), atol=1e-10
    )


def test_oblique_partition_preserves_sites_and_shares_each_principal_strain() -> None:
    import numpy as np

    a, _, values, axes = _oblique_metrics()

    def site_key(symbol, fractional):
        # The LiF sites fall on sixteenths and the oxide sites on sixths.
        # Fold periodic copies on the common grid after checking the rounding.
        grid = np.rint(48 * fractional)
        np.testing.assert_allclose(fractional, grid / 48, atol=5e-6)
        return symbol, *grid.astype(int) % 48

    # Stepping along the second primitive vector visits all cosets for both maps.
    ka, kb = [[1, -3], [2, 2]], [[-2, -1], [0, -3]]
    expected = set()
    for symbol, mapping, offset, count in (
        ("Li", ka, 0, 8),
        ("F", ka, 0.5, 8),
        ("O", kb, 0.5, 6),
    ):
        for j in range(count):
            fractional = np.linalg.solve(mapping, [offset, offset + j])
            expected.add(site_key(symbol, fractional))
    assert len(expected) == 22

    for step, frame in enumerate(_frames("oblique-partition.svg")):
        alpha = step / 20
        assert frame.attrib["data-frame"] == f"α = {alpha:.2f}"
        gram = a.T @ (axes * values**alpha) @ axes.T @ a
        basis = np.linalg.cholesky(gram).T
        polygon = frame.find(f"{{{SVG_NAMESPACE}}}polygon")
        corners = np.array(
            [list(map(float, p.split(","))) for p in polygon.get("points").split()]
        )
        drawn = (corners - corners[0]) / [25, -25]
        np.testing.assert_allclose(
            drawn, [[0, 0], basis[:, 0], basis.sum(axis=1), basis[:, 1]], atol=3e-5
        )
        sites = set()
        for dot in frame.findall(".//*[@data-element]"):
            point = [float(dot.get("cx")), float(dot.get("cy"))]
            fractional = np.linalg.solve(basis, (point - corners[0]) / [25, -25])
            sites.add(site_key(dot.get("data-element"), fractional))
        assert sites == expected

        for side, factor in (("A", alpha), ("B", alpha - 1)):
            for mode, value in enumerate(values[::-1]):
                bar = frame.find(f".//*[@data-side='{side}'][@data-mode='{mode}']")
                strain = 0.5 * factor * log(value)
                assert isclose(
                    float(bar.get("x")), 418 + 510 * min(0, strain), abs_tol=0.0005
                )
                assert isclose(
                    float(bar.get("width")), 510 * abs(strain), abs_tol=0.00005
                )


def test_synchronized_contacts_follow_both_metrics_at_the_same_scale() -> None:
    from collections import Counter
    import numpy as np

    a, b, values, axes = _oblique_metrics()
    # The square has the same first-edge lengths at the endpoints only.
    frames = _frames("square-oblique-strains.svg")
    assert frames[10].get("display") == "inline"
    for step, frame in enumerate(frames):
        alpha = step / 20
        assert frame.get("data-frame") == f"α = {alpha:.2f}"
        length = a[0, 0] ** (1 - alpha) * b[0, 0] ** alpha
        gram = a.T @ (axes * values**alpha) @ axes.T @ a
        for shape, basis, counts in (
            ("square", length * np.eye(2), {"Li": 5, "F": 5, "O": 4}),
            ("oblique", np.linalg.cholesky(gram).T, {"Li": 8, "F": 8, "O": 6}),
        ):
            cell = frame.find(f".//*[@data-cell='{shape}']")
            polygon = cell.find(f"{{{SVG_NAMESPACE}}}polygon")
            points = np.array(
                [list(map(float, p.split(","))) for p in polygon.get("points").split()]
            )
            drawn = (points - points[0]) / [17, -17]
            np.testing.assert_allclose(
                drawn, [[0, 0], basis[:, 0], basis.sum(axis=1), basis[:, 1]], atol=3e-5
            )
            label = cell.findtext(f"{{{SVG_NAMESPACE}}}text")
            angle = np.degrees(np.arctan2(basis[1, 1], basis[0, 1]))
            assert label.split() == [
                f"{angle:.2f}°",
                "·",
                f"{np.linalg.det(basis):.2f}",
                "Å²",
            ]

            # Test site membership in the two primitive nets after undoing
            # the oblique or square integer maps. Fold edge images once.
            maps = (
                ([[2, -1], [1, 2]], [[-2, 0], [0, -2]])
                if shape == "square"
                else ([[1, -3], [2, 2]], [[-2, -1], [0, -3]])
            )
            sites = set()
            for atom in cell.findall(".//*[@data-element]"):
                symbol = atom.get("data-element")
                point = [float(atom.get("cx")), float(atom.get("cy"))]
                fractional = np.linalg.solve(basis, (point - points[0]) / [17, -17])
                lattice = maps[symbol == "O"] @ fractional - (
                    0 if symbol == "Li" else 0.5
                )
                np.testing.assert_allclose(lattice, np.rint(lattice), atol=2e-5)
                sites.add((symbol, *np.round(fractional, 4) % 1))
            assert Counter(site[0] for site in sites) == counts


def test_comparison_curves_and_cursors_preserve_paired_axes_on_both_slabs() -> None:
    import numpy as np

    a, b, values, _ = _oblique_metrics()
    # Use a scalar edge ratio for the square and the metric eigenvalues for
    # the oblique pair. B keeps A's mode order even though the signs reverse.
    name = "square-oblique-strains.svg"
    root = ET.parse(PUBLIC_ROOT / name)
    frames = _frames(name)
    ns = {"svg": SVG_NAMESPACE}
    groups = root.findall("./svg:g[svg:path]", ns)
    assert len(groups) == 2
    for group, shape, origin, logs in (
        (groups[0], "square", 65, [log(b[0, 0] / a[0, 0])]),
        (groups[1], "oblique", 340, 0.5 * np.log(values[::-1])),
    ):
        for material, zero, start, style in (
            ("LiF", 408, 0, "line-a"),
            ("Li₂O", 576, 1, "line-red"),
        ):
            for mode, strain in enumerate(logs):
                cls = style + (" dash" if mode else "")
                line = group.find(f"svg:path[@class='{cls}']", ns)
                points = line.get("d")[1:].split("L")
                for step, (frame, point) in enumerate(zip(frames, points, strict=True)):
                    alpha = step / 20
                    x = origin + 220 * alpha
                    value = (alpha - start) * strain
                    y = zero - 500 * value
                    row = frame.find(
                        f".//*[@data-cell='{shape}']/*[@data-material='{material}']"
                    )
                    cursor = row.find("svg:line", ns)
                    assert float(cursor.get("x1")) == float(cursor.get("x2")) == x
                    marker = (
                        row
                        if shape == "square"
                        else row.find(f"./*[@data-mode='{mode}']")
                    )
                    dot = marker.find("svg:circle", ns)
                    assert (dot.get("fill") == "white") == bool(mode)
                    # Six significant digits in the SVG paths and markers.
                    for actual in (point.split(), [dot.get("cx"), dot.get("cy")]):
                        np.testing.assert_allclose(
                            list(map(float, actual)), [x, y], rtol=0, atol=0.0005
                        )
                    label = f"{value:+.5f}".replace("-", "−") if value else "0.00000"
                    assert (
                        marker.findtext("svg:text", namespaces=ns).split()[0] == label
                    )
                    assert label in frame.get("data-summary")


def test_registry_pair_maps_one_fraction_to_two_cartesian_displacements() -> None:
    import numpy as np

    root = ET.parse(PUBLIC_ROOT / "square-oblique-registry.svg")
    assert root.find(".//*[@data-fractions]").get("data-fractions") == "0 0.25"
    a, b, values, axes = _oblique_metrics()
    gram = a.T @ (axes * np.sqrt(values)) @ axes.T @ a
    square = np.sqrt(a[0, 0] * b[0, 0]) * np.eye(2)
    oblique = np.linalg.cholesky(gram).T
    for panel, basis in zip(
        root.findall(".//*[@data-basis]"), (square, oblique), strict=True
    ):
        columns = np.fromstring(panel.get("data-basis"), sep=" ").reshape(2, 2).T
        np.testing.assert_allclose(columns, basis, atol=1e-11, rtol=0)
        shift = basis @ [0, 0.25]
        vector = panel.find(".//*[@data-vector-scale]")
        tip = vector.findall(f"{{{SVG_NAMESPACE}}}circle")[-1]
        end = [float(tip.get("cx")), float(tip.get("cy"))]
        np.testing.assert_allclose(end, shift * [10, -10], atol=0.00005)
        for axis, component in zip("xy", shift, strict=True):
            assert (
                panel.find(f".//*[@data-component='{axis}']").text
                == f"{component:.3f} Å"
            )


def test_tiled_registry_planes_agree_with_wrapped_builds() -> None:
    from itertools import product
    import numpy as np

    tool = _load_tool().oblique
    square, oblique = tool._square_match(), tool._match()
    # Compare visible centres including periodic neighbours, not just sites
    # inside the outline. CALM wraps the inputs at 1, the SVG keeps moving.
    for q in (
        (0, 0),
        (0, 0.25),
        (0, 0.5),
        (0.5, 0),
        (0.37, 0.81),
        (1, 0),
        (0, 1),
        (1, 1),
    ):
        root = ET.fromstring(tool.compare_registry(*q).render())
        for panel, pair, cx in zip(
            root.findall("./*[@data-basis]"), (square, oblique), (150, 450), strict=True
        ):
            model = pair.build(alpha=0.5, gap=1.5, translation=q)
            assert model.candidate.occurrence_id == pair.occurrence_id
            assert model.translation == tuple(np.array(q) % 1)
            assert model.gap == model.periodic_gap == 1.5
            atoms = model.to_ase()
            basis = atoms.cell.array[:2, :2].T
            edges = np.diag([25, -25]) @ basis
            origin = np.array([cx, 200]) - edges.sum(axis=1) / 2
            overlay = panel.find(".//*[@data-oxide-scale]")
            shift = np.fromstring(overlay.get("transform")[10:-1], sep=" ")
            np.testing.assert_allclose(shift, edges @ q, rtol=0, atol=1e-7)
            z = atoms.positions[:, 2]
            images = np.array(list(product(range(-2, 3), repeat=2)))
            for symbol, plane in (
                ("Li", z[model.side_a_indices].max()),
                ("F", z[model.side_a_indices].max()),
                ("O", z[model.side_b_indices].min()),
            ):
                positions = [
                    atom.position[:2]
                    for atom in atoms
                    if atom.symbol == symbol and abs(atom.z - plane) < 1e-6
                ]
                expected = np.vstack(
                    [
                        origin + point * [25, -25] + images @ edges.T
                        for point in positions
                    ]
                )
                layer = overlay if symbol == "O" else panel.find(".//*[@clip-path]")[0]
                drawn = np.array(
                    [
                        [float(p.get("cx")), float(p.get("cy"))]
                        for p in layer.findall(f"./*[@data-element='{symbol}']")
                    ]
                )
                if symbol == "O":
                    drawn += shift

                def visible(points):
                    return points[(np.abs(points - [cx, 200]) < [141, 153]).all(axis=1)]

                expected, drawn = visible(expected), visible(drawn)
                assert len(expected) == len(drawn) > 0
                distances = np.linalg.norm(expected[:, None] - drawn, axis=2)
                # Six significant digits per SVG coordinate.
                assert np.max(distances.min(axis=1)) < 0.0008


def test_registry_scan_symmetries_preserve_every_layer_and_energy() -> None:
    import json
    import numpy as np

    tool = _load_tool()
    energy = tool.registry_energy
    data = json.loads(energy.DATA.read_text())
    assert data["model"] == "GRACE-1L-OMAT" and data["precision"] == "fp64"
    assert data["model_sha256"]["variables/variables.data-00000-of-00001"] == (
        "f7b6bd23d6f17270f9edec9f335985b41253182930ad97c507aee872c711c94d"
    )
    # Independent generators in hundredths of a cell. Each translation
    # must preserve all planes of the indicated slab, including species.
    for shape, pair, count, generators, span in (
        (
            "square",
            tool.oblique._square_match(),
            252,
            [(0, 40, 80), (1, 50, 0), (1, 0, 50)],
            9.517660,
        ),
        ("oblique", tool.oblique._match(), 626, [(0, 25, 75), (1, 50, 0)], 3.539252),
    ):
        model = pair.build(alpha=0.5, gap=1.5, translation=(0, 0))
        atoms = model.to_ase()
        table = energy.total_energies(model, data, shape)
        scan = data[shape]
        assert len(scan["samples_eV"]) == count
        assert len(scan["checks_eV"]) == 8
        for i, j, e in scan["samples_eV"] + scan["checks_eV"]:
            assert abs(table[j % 100, i % 100] - e) < 1e-7
        assert isclose(np.ptp(table) * 500 / model.area_A2, span, abs_tol=1e-6)
        for side, indices in enumerate((model.side_a_indices, model.side_b_indices)):
            coords = atoms.get_scaled_positions()[indices]
            numbers = atoms.numbers[indices]

            def sites(points):
                return {
                    (z, *point)
                    for z, point in zip(
                        numbers, np.rint(points * 1e8).astype(int) % 10**8, strict=True
                    )
                }

            assert sites(coords) == sites(coords * [-1, -1, 1])
            for slab, i, j in generators:
                if side == slab:
                    assert sites(coords) == sites(coords + [i / 100, j / 100, 0])
                    np.testing.assert_array_equal(
                        table, np.roll(table, (j, i), axis=(0, 1))
                    )
        j, i = np.indices(table.shape)
        np.testing.assert_array_equal(table, table[-j, -i])
        patch = scan["minimum_patch_q1_q2_eV"]
        assert len(patch) == 9 and abs(patch[4][2] - table.min()) < 1e-7
        improvement = (table.min() - min(row[2] for row in patch)) * 500 / model.area_A2
        assert round(improvement, 3) == (0.011 if shape == "oblique" else 0.0)


def test_energy_map_pixels_and_readouts_follow_fractional_axes() -> None:
    import json
    import re
    import numpy as np

    tool = _load_tool()
    energy = tool.registry_energy
    data = json.loads(energy.DATA.read_text())
    svg = ET.parse(PUBLIC_ROOT / "registry-energy-landscapes.svg")
    assert svg.find(".//*[@data-fractions]").get("data-fractions") == "0.25 0.25"
    panels = svg.findall("./*[@data-basis]")
    for panel, pair, shape in zip(
        panels,
        (tool.oblique._square_match(), tool.oblique._match()),
        ("square", "oblique"),
        strict=True,
    ):
        model = pair.build(alpha=0.5, gap=1.5, translation=(0, 0))
        raw = energy.total_energies(model, data, shape)
        values = 1000 * (raw - raw.min()) / (2 * model.area_A2)
        chart = panel.find("./*[@data-map]")
        x, y, width = map(int, chart.get("data-map").split())
        assert (
            chart.find("./*[@data-cursor]").get("transform")
            == f"translate({x + width // 4} {y - width // 4})"
        )
        assert chart.findtext("./*[@data-energy]") == f"{values[25, 25]:.3f} meV/Å²"
        lookup = np.fromstring(chart.get("data-values"), sep=" ").reshape(100, 100)
        np.testing.assert_allclose(lookup / 1000, values, rtol=0, atol=0.000501)

        # Unpack every colour run, including the periodic half tiles at 1.
        raster, legend = panel.findall("./*[@shape-rendering='crispEdges']")
        assert raster.get("transform") == f"translate({x} {y}) scale(1 -1)"
        pixels = np.full((width, width), -1)
        assert len(raster) == len(legend) == 32
        for level, (path, swatch) in enumerate(zip(raster, legend, strict=True)):
            assert path.get("fill") == swatch.get("fill")
            for start, bottom, w, h in re.findall(
                r"M(\d+) (\d+)h(\d+)v(\d+)h-\d+Z", path.get("d")
            ):
                px, py = int(start), int(bottom)
                pixels[py : py + int(h), px : px + int(w)] = level
        nodes = ((np.arange(width) + 1) // 2) % 100
        expected = np.minimum((32 * values / values.max()).astype(int), 31)
        np.testing.assert_array_equal(pixels, expected[np.ix_(nodes, nodes)])


def test_printed_registries_and_turning_points_match_the_interactive_maps() -> None:
    import numpy as np

    svg = ET.parse(PUBLIC_ROOT / "registry-energy-landscapes.svg")
    square, oblique = [
        np.fromstring(chart.get("data-values"), sep=" ", dtype=int).reshape(100, 100)
        for chart in svg.findall(".//*[@data-map]")
    ]
    # Follow the quarter-cell line cut from the chapter on the shared grid.
    assert square[25, :26].argmin() == 10
    assert oblique[25, :26].argmin() == 14
    page = (ROOT / "docs" / "understand" / "energetics.md").read_text()
    for i, j in [(0, 0), (0, 25), (10, 25), (14, 25), (25, 25), (40, 2), (0, 50)]:
        row = (
            f"| {i / 100:.2f} | {j / 100:.2f} | "
            f"{square[j, i] / 1000:.3f} | {oblique[j, i] / 1000:.3f} |"
        )
        assert row in page


def test_energy_map_rejects_a_stale_or_partial_scan() -> None:
    import json
    import pytest

    tool = _load_tool()
    energy = tool.registry_energy
    data = json.loads(energy.DATA.read_text())
    pair = tool.oblique._square_match()
    wrong = pair.build(alpha=0.5, gap=1.5, periodic_gap=1.7)
    with pytest.raises(ValueError, match="geometry or protocol"):
        energy.total_energies(wrong, data, "square")
    model = pair.build(alpha=0.5, gap=1.5, translation=(0, 0))
    data["square"]["samples_eV"].pop()
    with pytest.raises(ValueError, match="Incomplete"):
        energy.total_energies(model, data, "square")


def test_target_drawing_preserves_metrics_and_marked_sites() -> None:
    import numpy as np

    root = ET.parse(PUBLIC_ROOT / "target-frames.svg").getroot()
    cells = root.findall(f".//{{{SVG_NAMESPACE}}}polygon")
    assert len(cells) == 9
    dots = root.findall(f"./{{{SVG_NAMESPACE}}}circle")
    assert len(dots) == 9
    for i, alpha in enumerate((0, 0.5, 1)):
        t = alpha / 4
        symmetric = np.array([[np.cosh(t), np.sinh(t)], [np.sinh(t), np.cosh(t)]])
        angle = -np.arctan(np.tanh(t))
        rotation = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
        for row, expected in enumerate((np.exp(t)*np.eye(2), symmetric, rotation @ symmetric)):
            n = 3*i + row
            pts = np.array([list(map(float, p.split(","))) for p in cells[n].get("points").split()])
            basis = ((pts[[1, 3]] - pts[0]) / [88, -88]).T
            np.testing.assert_allclose(basis, expected, atol=2e-5)
            dot = [float(dots[n].get(k)) for k in ("cx", "cy")]
            np.testing.assert_allclose((dot-pts[0])/[88,-88], expected@[.23,.31], atol=2e-5)


def test_square_pairing_arrows_follow_primitive_directions() -> None:
    import numpy as np

    root = ET.parse(PUBLIC_ROOT / "square-coincidence.svg").getroot()
    arrows = root.findall(".//*[@marker-end]")
    assert len(arrows) == 4
    vectors = [[float(a.get(axis+"2"))-float(a.get(axis+"1")) for axis in "xy"] for a in arrows]
    np.testing.assert_allclose(np.array(vectors)/[38,-38], [[1,0],[1,0],[1,0],[.8,-.6]])
