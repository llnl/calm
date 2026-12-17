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
