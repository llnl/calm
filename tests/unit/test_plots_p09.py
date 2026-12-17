"""Plotting consumes retained scientific evidence on a headless backend."""

from dataclasses import replace
import subprocess
import sys

import numpy as np
import pytest

import calm
from tests.unit.interface import test_standalone_strain_partition_m05a1 as strain

potential_candidate = strain.potential_candidate


@pytest.fixture
def plt():
    matplotlib = pytest.importorskip("matplotlib")
    with matplotlib.rc_context():
        matplotlib.use("Agg")
        from matplotlib import pyplot

        yield pyplot
        pyplot.close("all")


def test_optional_backend_import_is_local():
    script = """
import sys
sys.modules['matplotlib']=None
import calm
c=calm.Material.from_ase(calm.tutorial_structure('cu'))
assert c.formula
for fn in (lambda: calm.plot(c), c.plot):
    try: fn()
    except ImportError as exc: assert 'calm[plot]' in str(exc)
    else: raise AssertionError()
"""
    subprocess.run([sys.executable, "-c", script], check=True)


@pytest.fixture(scope="module")
def search():
    a, b = [
        calm.generate_surfaces(
            calm.tutorial_structure(el), miller=(1, 0, 0), layers=2
        ).one()
        for el in ("cu", "ni")
    ]
    return calm.search_interfaces(
        a, b, max_supercell_index=4, max_principal_strain=0.35, max_candidates=100
    )


@pytest.mark.parametrize(
    "kind",
    [
        "pareto",
        "tradeoff",
        "strain",
        "mismatch",
        "orientations",
        "terminations",
        "systems",
    ],
)
def test_matching_plot_uses_retained_occurrences(plt, search, kind, tmp_path):
    fig, ax = plt.subplots()
    before = plt.rcParams["axes.facecolor"]
    view = search.plot(kind, ax=ax, style={"axes.facecolor": "#eeffee"})
    assert plt.rcParams["axes.facecolor"] == before
    assert tuple(view) == (fig, ax) and view.population == len(search)
    other = calm.plot(search.candidates, kind)
    np.testing.assert_allclose(other.points, view.points)
    assert [r["occurrence_id"] for r in view.rows] == [
        item.occurrence_id for item in search
    ]
    assert ax.get_xlabel() and ax.get_ylabel()
    if kind == "pareto":
        assert [r["is_pareto"] for r in view.rows] == [c.is_pareto for c in search]
        np.testing.assert_allclose(
            view.points, [(c.n_atoms_estimate, c.d_cell) for c in search]
        )
    elif kind == "tradeoff":
        np.testing.assert_allclose(
            view.points[:, 1], [max(map(abs, c.principal_strains)) for c in search]
        )
    elif kind == "orientations":
        assert ax.images[0].get_array().sum() == len(search)
    (path,) = calm.export(fig, tmp_path / f"{kind}.png")
    assert path.stat().st_size > 500


def test_refinement_evidence_and_missing_samples(plt, potential_candidate):
    c, p = potential_candidate
    item = c.build()
    reg = calm.search_registry(item, potential=p, steps=5, seed=23)
    view = reg.plot()
    np.testing.assert_allclose(view.points, [s.translation for s in reg.samples])
    np.testing.assert_allclose(
        view.axes.collections[0].get_array(),
        [s.total_energy_eV / s.area_A2 for s in reg.samples],
    )
    assert "Sampled" in view.axes.get_title(loc="left")
    history = reg.plot("registry_history")
    np.testing.assert_allclose(history.points, [s[:2] for s in reg.score_trace])
    np.testing.assert_allclose(
        history.axes.lines[-1].get_ydata(), [s[2] for s in reg.score_trace]
    )
    scan = calm.scan_strain_partition(
        item,
        potential=p,
        target_metric="potential_energy_density_eV_per_A2",
        alphas=(0.0, 0.5, 1.0),
    )
    graph = scan.plot()
    np.testing.assert_allclose(
        graph.points, [(s.alpha, s.objective_value) for s in scan.points]
    )
    assert "eV/Å²" in graph.axes.get_ylabel()
    incomplete = replace(
        scan,
        points=(
            scan.points[0],
            replace(scan.points[1], status="failed", objective_value=None),
            scan.points[2],
        ),
    )
    assert incomplete.plot().missing == (1,)


def test_convergence_and_energetic_compatibility(plt, potential_candidate, tmp_path):
    c, p = potential_candidate
    interface = c.build(gap=1.5)
    final = calm.relax_interface(interface, potential=p, steps=1)
    with pytest.raises(ValueError, match="retention"):
        final.plot()
    relaxation = calm.relax_interface(
        interface, potential=p, retention="history", fmax=0.03, steps=100
    )
    graph = relaxation.plot()
    np.testing.assert_allclose(
        graph.points,
        [(s.step, s.max_force_eV_per_A) for s in relaxation.retained.history],
    )
    assert "eV/Å" in graph.axes.get_ylabel()
    assert "energy" in relaxation.plot(y="energy_eV").axes.get_ylabel()
    initial = calm.evaluate_energy(interface, potential=p)
    raw = calm.evaluate_energy(relaxation.interface, potential=p)
    for x in ("area_A2", "strain", "thickness_A", "system"):
        view = calm.plot([initial, raw], x=x)
        assert len(view.groups) == 2
        assert view.units["energy"] == "eV"
        np.testing.assert_allclose(
            view.points[:, 1], [initial.total_energy_eV, raw.total_energy_eV]
        )
    convention = calm.EnergyConvention(
        "work_of_adhesion_relaxed_surfaces", n_interfaces=2
    )
    refs = calm.evaluate_reference_energies(
        relaxation,
        convention=convention,
        potential=p,
        surface_relaxation=calm.RelaxSettings(fmax=0.03, steps=100),
    )
    derived = calm.derive_interfacial_energy(raw, refs, convention=convention)
    value = derived.plot()
    assert (
        value.units["energy"] == "J/m²" and value.points[0, 1] == derived.value_J_per_m2
    )
    with pytest.raises(ValueError, match="quantity"):
        calm.plot([raw, derived])
    (path,) = calm.export(value.figure, tmp_path / "energy.pdf")
    assert path.read_bytes().startswith(b"%PDF")


def test_inspection_and_campaign(plt, search, tmp_path):
    pytest.importorskip("sqlalchemy")
    interface = search[0].build()
    for item in (interface, interface.surface_a, interface.surface_a.material):
        view = item.plot()
        np.testing.assert_allclose(view.points, item.to_ase().positions[:, [0, 2]])
    cut = calm.generate_surfaces(
        interface.surface_a.material, miller=(1, 0, 0), layers=2
    )
    assert cut.plot().population == len(cut)
    p = calm.Potential("ase", "EMT")
    with calm.open_project(tmp_path, potential=p) as project:
        project.save(interface, name="interface")
        graph = project.lineage("interface")
        assert graph.plot().population == len(graph.nodes)
        campaign = project.create_campaign(
            name="study",
            cases=(
                calm.CampaignCase(
                    "one",
                    interface.surface_a,
                    interface.surface_b,
                    initial_interfaces=(interface,),
                ),
            ),
            settings=calm.CampaignSettings(stages=("energy",), potential=p),
        )
        report = campaign.run()
        assert report.plot().points[0, 1] == 1
        assert (
            report.comparison().plot(y="energy_n_completed").rows[0]["case_name"]
            == "one"
        )


def test_search_context_and_material_grouping(plt, search, tmp_path):
    pytest.importorskip("sqlalchemy")
    with calm.open_project(tmp_path) as p:
        p.save(search, name="found")
        view = p.lineage(search[0]).plot()
        assert any(row["context"] for row in view.rows)
    s = search[0].surface_a
    same = calm.search_interfaces(s, s, max_supercell_index=1, max_candidates=1)
    pair = [search[0], same[0]]
    matrix = calm.plot(pair, "orientations").axes.images[0].get_array()
    assert matrix.size == 2 and matrix.max() == 1


def test_two_fixed_cell_force_targets_are_separate(plt, potential_candidate):
    c, p = potential_candidate
    values = []
    for fmax in (0.03, 0.04):
        r = calm.relax_interface(c.build(gap=1.5), potential=p, fmax=fmax, steps=100)
        values.append(calm.evaluate_energy(r.interface, potential=p))
    view = calm.plot(values, x="thickness_A")
    assert (
        len(view.groups) == 2 and "0.03" in view.groups[0] and "0.04" in view.groups[1]
    )
    atoms = values[0].interface.to_ase()
    assert view.points[0, 0] < np.linalg.norm(atoms.cell[2])


def test_project_linked_order_saved_version_and_builds(plt, search, tmp_path):
    with calm.open_project(tmp_path) as p:
        p.save(search, name="s")
        source = p.candidates(search="s").order_by("rank", descending=True)
        figure, (left, right, table) = plt.subplots(3, 1, figsize=(7, 10))
        trade = source.plot(ax=left)
        front = calm.plot(source, "pareto", ax=right)
        expected = tuple(reversed(tuple(search)))
        np.testing.assert_array_equal(trade.points, calm.plot(expected).points)
        np.testing.assert_array_equal(
            front.points, calm.plot(expected, "pareto").points
        )
        trade.link(front).enable_selection(table_ax=table)
        front.axes.set_xlim(-2, -1)
        positions = np.flatnonzero(front.points[:, 0] <= np.median(front.points[:, 0]))
        front.select_rectangle(np.median(front.points[:, 0]), 2, 0, 0)
        assert trade.selected_indices == tuple(positions)
        assert [r["position"] for r in trade.table] == list(positions)
        assert table.tables[0][1, 0].get_text().get_text() == str(positions[0])
        assert front.selected == trade.selected
        fixed = trade.save_selection(p, "visual")
        assert not fixed.dynamic
        again = fixed.plot()
        np.testing.assert_array_equal(again.points, trade.points[positions])
        for i, entry in zip(positions, fixed.page(), strict=True):
            assert entry.exact_id() == trade.data.sources[i].exact_id()
            assert (
                p.load(entry).build().candidate.occurrence_id
                == expected[i].occurrence_id
            )
        trade.enable_selection("lasso")
        front.clear_selection()
        assert not trade.table and not table.tables
        with pytest.raises(ValueError, match="same ordered"):
            front.link(p.candidates(search="s").plot())
        with pytest.raises(ValueError, match="candidate inventory"):
            p.materials().plot()
        with pytest.raises(ValueError, match="Select points"):
            trade.save_selection(p, "empty")


def test_lasso_and_exact_coincident_pick(plt, search, tmp_path):
    with calm.open_project(tmp_path) as p:
        p.save(search, name="s")
        page = p.candidates(search="s").page()
        fixed = p.create_selection("repeated", [page[5], page[0], page[5], page[2]])
        plot = fixed.plot()
        x, y = plot.points.T
        plot.axes.set_ylim(-1, -0.5)
        plot.select_point(x[0], y[0])
        assert plot.selected_indices == tuple(np.flatnonzero((x == x[0]) & (y == y[0])))
        assert {0, 2} <= set(plot.selected_indices)
        restored = plot.save_selection(p, "again")
        assert [r.exact_id() for r in restored.page()] == [
            r.exact_id() for r in plot.selected
        ]
        plot.select_lasso([(0, 0), (40, 0), (0, 0.2)])
        assert plot.selected_indices == tuple(np.flatnonzero(x / 40 + y / 0.2 <= 1))
        plot.select_lasso([(0, 0), (x[0], 0), (x[0], y[0]), (0, y[0])])
        assert plot.selected_indices == tuple(np.flatnonzero((x <= x[0]) & (y <= y[0])))
        with pytest.raises(ValueError, match="vertices"):
            plot.select_lasso([(0, 0), (1, 1)])
        with pytest.raises(ValueError, match="finite"):
            plot.select_point(np.nan, 0)
        with pytest.raises(ValueError, match="point view"):
            fixed.plot("strain").select_point(1, 2)


def test_mouse_selection_zoom_and_detach(plt, search):
    from matplotlib.backend_bases import MouseEvent

    view = search.plot("tradeoff").enable_selection()
    canvas = view.figure.canvas
    canvas.draw()
    point = view.points[0]
    x, y = view.axes.transData.transform(point)

    def emit(name, **kwargs):
        canvas.callbacks.process(name, MouseEvent(name, canvas, x, y, **kwargs))

    emit("motion_notify_event")
    assert view._tooltip.get_visible()
    emit("button_press_event", button=1)
    assert 0 in view.selected_indices
    width = np.ptp(view.axes.get_xlim())
    emit("scroll_event", step=1)
    assert np.ptp(view.axes.get_xlim()) < width
    for mode in ("rectangle", "lasso"):
        view.enable_selection(mode)
        assert view._selector.active
    view.disconnect()
    view.clear_selection()
    emit("button_press_event", button=1)
    assert not view.selected


def test_large_view_selects_undisplayed_points_and_exports(plt, search, tmp_path):
    candidates = [search[0]] * 5001
    candidates[4] = search[4]
    view = calm.plot(candidates, "tradeoff")
    assert view.displayed == 4000
    assert not np.any(
        np.all(view.axes.collections[0].get_offsets() == view.points[4], axis=1)
    )
    assert view.select_point(*view.points[4]) == (candidates[4],)
    x, y = view.points[4]
    view.axes.set_xlim(x - 0.01, x + 0.01)
    view.axes.set_ylim(y - 1e-5, y + 1e-5)
    assert view.displayed == 1
    assert len(view.select_rectangle(0, 0, 1000, 1)) == len(candidates)
    (path,) = view.export(tmp_path / "full.svg")
    assert path.read_text().count("<use ") >= len(candidates)
    assert view.displayed == 1
    assert calm.plot(candidates, full=True).displayed == len(candidates)


def test_sloping_lasso_includes_roundoff_at_boundary():
    from calm.viz.interaction import _polygon_mask

    points = np.array([[104 - 8 * i, i / 100] for i in range(8)] + [[96, 0.01000001]])
    np.testing.assert_array_equal(
        _polygon_mask(points, [(4, 0), (104, 0), (4, 0.125)]), np.arange(8)
    )


def test_orientation_events_resolve_cells_and_leave_empty_cells_unpicked(plt, search):
    from matplotlib.backend_bases import MouseEvent
    from calm.viz.plot import Plot
    from calm.viz.observations import matching_rows

    entries = tuple(search)
    rows = [
        dict(
            search="s",
            system="Cu / Ni",
            occurrence_id=i,
            miller_a=i % 2,
            miller_b=i % 2,
        )
        for i in range(len(search))
    ]
    _, ax = plt.subplots()
    view = Plot(matching_rows(entries, rows, "orientations", None, None), ax, False)
    view.enable_selection()
    canvas = ax.figure.canvas
    canvas.draw()
    for point, expected in (
        ((0.39, 0.39), tuple(range(0, len(search), 2))),
        ((0.6, 0.39), ()),
    ):
        view.clear_selection()
        x, y = ax.transData.transform(point)
        canvas.callbacks.process(
            "button_press_event",
            MouseEvent("button_press_event", canvas, x, y, button=1),
        )
        assert view.selected_indices == expected
