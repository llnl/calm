"""Public thickness estimates against analytical spacings and realized cuts."""

import numpy as np
import pytest
from ase import Atoms
from ase.constraints import FixAtoms

import calm
from tests.slab.crystal_inputs import carbonate


def _check_generated(rows, surfaces):
    for row, surface in zip(rows, surfaces, strict=True):
        assert row["termination_shift"] == surface.termination_shift
        assert row["termination_top"] == surface.termination_top
        assert row["termination_bottom"] == surface.termination_bottom
        construction = surface.generation["construction"]
        assert row["cut_fractional"] == construction["cut_fractional"]
        assert row["parent_normal_repeat_order"] == construction["parent_normal_repeat_order"]
        size = row["generation"]
        assert size["within_layer_limit"]
        assert (size["layers"], size["n_atoms"]) == (surface.layers, surface.n_atoms)
        assert size["parent_phase_steps"] == construction["parent_phase_steps"]
        assert size["parent_bulk_closes"] == construction["parent_bulk_closes"]
        assert size["thickness_A"] == pytest.approx(surface.thickness, abs=2e-8)


@pytest.mark.parametrize("hkl", [(1, 1, 1), (-2, -2, -2)])
@pytest.mark.parametrize("target", [5.7, 7.0])
def test_antifluorite_minimum_exact_and_shared_counts(hkl, target):
    source = calm.tutorial_structure("li2o")
    material = calm.Material.from_ase(source)
    d = source.cell[0, 0] / np.sqrt(3)
    rows = calm.preview_thickness(material, miller=hkl, thickness=target)
    assert [row["termination_shift"] for row in rows] == [0, 1, 2]
    if hkl == (1, 1, 1):
        assert [(r["termination_top"], r["termination_bottom"]) for r in rows] == [
            ("O", "Li"), ("Li", "Li"), ("Li", "O")
        ]
    # Li planes flank O at ±d/4. The Li/Li cut needs an extra step
    # only at 7 Å. At 5.7 Å the conventional floor alone imposes four.
    for row, width in zip(rows, (0.75, 0.5, 0.75), strict=True):
        assert row["miller"] == hkl
        assert row["parent_normal_repeat_order"] == 3
        minimum = 4 if width == 0.5 and target == 7 else 3
        for key, count in (("minimum", minimum), ("exact", 6 if minimum == 4 else 3),
                           ("generation", 4)):
            size = row[key]
            span = (width + count - 1) * d
            assert size["layers"] == count
            assert size["n_atoms"] == 3 * count
            assert size["thickness_A"] == pytest.approx(span, abs=1e-10)
            assert size["overshoot_A"] == pytest.approx(span - target, abs=1e-10)
            assert size["parent_phase_steps"] == count % 3
            assert size["parent_bulk_closes"] is (count % 3 == 0)
    _check_generated(rows, calm.generate_surfaces(material, miller=hkl, thickness=target))


def test_generation_can_exceed_the_cap_even_when_each_minimum_fits():
    source = calm.tutorial_structure("li2o")
    d = source.cell[0, 0] / np.sqrt(3)
    request = {"miller": (1, 1, 1), "thickness": 9.25 * d}
    rows = calm.preview_thickness(source, **request)
    assert [r["minimum"]["layers"] for r in rows] == [10, 10, 10]
    for row in rows:
        assert row["minimum"]["within_layer_limit"]
        assert row["generation"]["layers"] == 11
        assert not row["generation"]["within_layer_limit"]
        assert row["exact"]["layers"] == 12
    with pytest.raises(ValueError, match="requires at least 11 layers"):
        calm.generate_surfaces(source, **request)


def test_corrugated_faces_measured_at_sites_and_results_detached():
    source = Atoms(
        "LiFO", positions=[[0.4, 0.5, 0], [0.7, 1.3, 0.2], [0.6, 0.5, 4]],
        cell=[4, 5, 8], pbc=True,
    )
    original = source.copy()
    rows = calm.preview_thickness(source, miller=(0, 0, 1), thickness=4.1)
    assert source == original
    assert [r["minimum"]["layers"] for r in rows] == [1, 2]
    np.testing.assert_allclose(
        [r["minimum"]["thickness_A"] for r in rows], [4.2, 12], rtol=0, atol=1e-10
    )
    assert [r["generation"]["n_atoms"] for r in rows] == [6, 6]
    rows[1]["minimum"]["n_atoms"] = 0
    _check_generated(rows, calm.generate_surfaces(source, miller=(0, 0, 1), thickness=4.1))


@pytest.mark.parametrize("target", [1e-4, 9.0251 - 1e-8, 9.0251, 9.0251 + 1e-8])
def test_preview_agrees_with_generation_at_width_boundaries(target):
    source = calm.tutorial_structure("cu")
    rows = calm.preview_thickness(source, miller=(1, 0, 0), thickness=target)
    assert rows[0]["width_tolerance_A"] == 1e-4
    _check_generated(rows, calm.generate_surfaces(source, miller=(1, 0, 0), thickness=target))
    if target == 1e-4:
        assert rows[0]["minimum"]["thickness_A"] == rows[0]["minimum"]["overshoot_A"] == 0


def test_rejected_width_still_reports_both_counts_and_spans():
    source = calm.tutorial_structure("cu")
    request = {"miller": (2, 1, 0), "thickness": 7.5}
    row, = calm.preview_thickness(source, **request)
    assert row["max_n_layers"] == row["parent_normal_repeat_order"] == 10
    for key, count in (("minimum", 11), ("exact", 20), ("generation", 11)):
        size = row[key]
        assert not size["within_layer_limit"]
        assert size["layers"] == size["n_atoms"] == count
        span = (count - 1) * 3.61 / (2 * np.sqrt(5))
        assert size["thickness_A"] == pytest.approx(span, abs=1e-10)
    with pytest.raises(ValueError, match="11 steps.*max_n_layers=10"):
        calm.generate_surfaces(source, **request)


@pytest.mark.parametrize(("hkl", "target", "error"), [
    ((0, 0, 0), 1, ValueError), ((1.0, 0, 0), 1, TypeError), ((True, 0, 0), 1, TypeError),
    ((1, 0, 0), True, TypeError), ((1, 0, 0), 0, ValueError),
    ((1, 0, 0), np.inf, ValueError), ((1, 0, 0), np.nan, ValueError),
])
def test_preview_rejects_invalid_inputs(hkl, target, error):
    with pytest.raises(error):
        calm.preview_thickness(calm.tutorial_structure("cu"), miller=hkl, thickness=target)


def test_preview_preserves_site_and_classification_guards():
    source = calm.tutorial_structure("cu")
    source.set_constraint(FixAtoms(indices=[0]))
    with pytest.raises(ValueError, match="properties or constraints"):
        calm.preview_thickness(source, miller=(1, 0, 0), thickness=3)
    with pytest.raises(ValueError, match="classification exhausted.*max_order=96"):
        calm.preview_thickness(carbonate(), miller=(1, 0, 0), thickness=3)


def test_preview_rejects_targets_that_cannot_resolve_stacking_phase():
    with pytest.raises(ValueError, match="adjacent stacking steps"):
        calm.preview_thickness(calm.tutorial_structure("cu"), miller=(1, 0, 0), thickness=2**55)
