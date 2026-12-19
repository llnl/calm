"""Cut-specific span, allocation, image and shared-work controls."""

from copy import deepcopy

from ase import Atoms
import numpy as np
import pytest

import calm
from calm.bulk.bulk import Bulk
from calm.slab.oriented import _finite_cut
from calm.slab.oriented import builder, terminations
from calm.slab.oriented._thickness import _SlabSizing, SlabThicknessLimitError
from calm.slab.oriented.transforms import ORIENTED_SLAB_TRANSFORMS_INFO_KEY
from calm.slab.slab import Slab, SlabSpec


@pytest.fixture
def builds(monkeypatch):
    original = builder.build_oriented_slab
    counts = []

    def record(*args, **kwargs):
        counts.append(kwargs["layers"])
        return original(*args, **kwargs)

    monkeypatch.setattr(builder, "build_oriented_slab", record)
    return counts


@pytest.mark.parametrize("vacuum", [0, 5])
def test_exact_antifluorite_cut_order_and_sites(builds, vacuum):
    source = calm.tutorial_structure("li2o")
    d = source.cell[0, 0] / np.sqrt(3)
    cuts = terminations._build_terminations(
        Bulk(source),
        (1, 1, 1),
        _SlabSizing(target_width_A=7, exact_closure=True),
        vacuum=vacuum,
    )
    assert builds == [1, 3, 6]
    assert [cut.shift for cut in cuts] == [0, 1, 2]
    # Anti-fluorite oxygen planes are flanked by Li at ±d/4.
    expected = [
        (3, ["Li", "Li", "O"], [1, 5, 7]),
        (6, ["Li", "O", "Li"], [2, 4, 6]),
        (3, ["O", "Li", "Li"], [1, 3, 7]),
    ]
    for cut, (n, motif, eighths) in zip(cuts, expected, strict=True):
        atoms = cut.slab
        z = atoms.positions[:, 2]
        heights = d * (np.arange(n)[:, None] + np.array(eighths) / 8).ravel()
        span = np.ptp(heights)
        assert cut.metadata["layers"] == n
        assert cut.metadata["overshoot_A"] == pytest.approx(span - 7, abs=1e-10)
        assert span >= 7 and span - 3 * d < 7
        assert cut.label == motif[-1] and cut.metadata["bottom_composition"] == motif[0]
        assert [atoms.symbols[i] for i in np.argsort(z)] == motif * n
        np.testing.assert_allclose(
            np.sort(z) - z.min(), heights - heights[0], atol=1e-10, rtol=0
        )
        height = span + 2 * vacuum if vacuum else n * d
        np.testing.assert_allclose(atoms.cell[2], [0, 0, height], atol=1e-10, rtol=0)
        assert len(atoms) == 3 * n
    # Shared precursor blocks cannot expose mutable sibling state.
    other = cuts[2].slab
    original = deepcopy(other.info)
    cuts[0].slab.info[ORIENTED_SLAB_TRANSFORMS_INFO_KEY].clear()
    assert other.info == original
    assert not np.shares_memory(cuts[0].slab.positions, other.positions)


@pytest.mark.parametrize(
    "limits,match",
    [
        ({"max_span_A": 10}, "Shift 1.*14.77751.*max_span_A=10"),
        ({"max_n_layers": 5}, "Shift 1.*6 steps.*max_n_layers=5"),
        ({"max_atoms": 17}, "Shift 1.*18 atoms.*max_atoms=17"),
    ],
)
def test_all_limits_checked_before_any_repeated_allocation(builds, limits, match):
    with pytest.raises(SlabThicknessLimitError, match=match):
        terminations._build_terminations(
            Bulk(calm.tutorial_structure("li2o")),
            (1, 1, 1),
            _SlabSizing(target_width_A=7, exact_closure=True, **limits),
        )
    assert builds == [1]


def test_corrugated_layer_uses_site_extrema_including_one_step_reuse(builds):
    # Li and F are grouped into one layer at 0.1 Å. The two cuts have
    # spans 4.2 and 4.0 Å, even though both layer-centre spans are 4.1 Å.
    atoms = Atoms(
        "LiFO",
        positions=[[0.4, 0.5, 0], [0.7, 1.3, 0.2], [0.6, 0.5, 4]],
        cell=[4, 5, 8],
        pbc=True,
    )
    cuts = terminations._build_terminations(
        Bulk(atoms, no_idealize=True),
        (0, 0, 1),
        _SlabSizing(target_width_A=4.1, exact_closure=True),
        vacuum=0,
    )
    assert builds == [1, 2]
    assert [item.metadata["layers"] for item in cuts] == [1, 2]
    np.testing.assert_allclose(
        [np.ptp(item.slab.positions[:, 2]) for item in cuts],
        [4.2, 12.0],
        atol=1e-10,
        rtol=0,
    )


def test_public_width_keeps_shared_count_and_conventional_floor(builds):
    source = calm.tutorial_structure("li2o")
    cuts = calm.generate_surfaces(source, miller=(1, 1, 1), thickness=7, vacuum=0)
    assert builds == [1, 4]
    assert [(s.termination_shift, s.layers) for s in cuts] == [(0, 4), (1, 4), (2, 4)]
    # All spans already exceed 0.5 Å at one step. The version-1 floor
    # remains two until the public policy changes.
    cuts = calm.generate_surfaces(source, miller=(1, 1, 1), thickness=0.5, vacuum=0)
    assert [s.layers for s in cuts] == [2, 2, 2]
    assert builds == [1, 4, 1, 2]


def test_preview_only_builds_a_repeated_block_to_resolve_a_rounding_tie(builds):
    source = calm.tutorial_structure("cu")
    for hkl, target, minimum, exact in (
        ((1, 1, 1), 8, 5, 6),
        ((2, 1, 0), 7.5, 11, 20),
        ((1, 0, 0), 100, 57, 58),
        ((1, 0, 0), 9.0251, 7, 8),
    ):
        row, = calm.preview_thickness(source, miller=hkl, thickness=target)
        assert row["minimum"]["layers"] == row["generation"]["layers"] == minimum
        assert row["exact"]["layers"] == exact
        assert row["generation"]["within_layer_limit"] is (minimum <= 10)
        assert row["exact"]["within_layer_limit"] is (exact <= 10)
    # The final target misses at six by ~4e-12 Å. No seven-step
    # materialization or over-limit allocation is needed to preview it.
    assert builds == [1, 1, 1, 1, 6]


def test_preview_distinguishes_a_short_return_from_the_stored_metric(builds):
    source = Atoms("Si", cell=[[3, 0, 0], [0.5, 4, 0], [0.875, 1, 5]], pbc=True)
    row, = calm.preview_thickness(source, miller=(0, 0, 1), thickness=12)
    # c advances by (a + b) / 4 within the classification tolerance.
    # Standardizing the cell can perturb that rational relation.
    assert row["stacking_translation_order"] == 4
    assert row["minimum"]["layers"] == 4
    assert builds == [1]
    surface = calm.generate_surfaces(source, miller=(0, 0, 1), layers=4).one()
    order = surface.generation["construction"]["parent_normal_repeat_order"]
    assert row["parent_normal_repeat_order"] == order
    assert row["exact"]["layers"] == row["exact"]["n_atoms"] == order
    assert row["minimum"]["parent_bulk_closes"] is (order == 4)
    assert row["exact"]["within_layer_limit"] is (order <= 10)


@pytest.mark.parametrize("internal", [True, False])
def test_width_skips_intermediate_blocks(builds, internal):
    cu = calm.tutorial_structure("cu")
    if internal:
        slab = Slab(Bulk(cu), SlabSpec(miller=(1, 0, 0), target_width=14, vacuum=5))
        n, span = slab.Nlay, slab.slab_width
    else:
        surface = calm.generate_surfaces(
            cu, miller=(1, 0, 0), thickness=14, vacuum=5
        ).one()
        n, span = surface.layers, surface.thickness
    assert builds == [1, 9]
    assert n == 9
    assert span == pytest.approx(8 * 3.61 / 2, abs=1e-10)


def test_measurement_breaks_roundoff_tie_without_relaxing_the_limit(builds):
    # The six-step span rounds about 4e-12 Å below the threshold at
    # the builder's 12-decimal fractional precision.
    source = calm.tutorial_structure("cu")
    target = 9.0251
    six = calm.generate_surfaces(source, miller=(1, 0, 0), layers=6, vacuum=0).one()
    assert 0 < target - (six.thickness + 1e-4) < 1e-10
    builds.clear()
    actual = calm.generate_surfaces(
        source, miller=(1, 0, 0), thickness=target, vacuum=0
    ).one()
    assert builds == [1, 6, 7]
    assert actual.layers == 7 and actual.thickness + 1e-4 >= target


def test_cap_failure_does_not_build_rejected_sizes(builds):
    source = calm.tutorial_structure("cu")
    with pytest.raises(SlabThicknessLimitError, match="11 steps.*max_n_layers=10"):
        calm.generate_surfaces(source, miller=(2, 1, 0), thickness=7.5, vacuum=0)
    assert builds == [1]
    with pytest.raises(SlabThicknessLimitError, match="20 steps.*max_n_layers=10"):
        terminations._build_terminations(
            Bulk(source), (2, 1, 0), _SlabSizing(target_width_A=7.5, exact_closure=True)
        )
    assert builds == [1, 1]


def test_explicit_count_cannot_be_rounded_for_closure(builds):
    with pytest.raises(ValueError, match="layers=4.*normal order 3"):
        terminations._build_terminations(
            Bulk(calm.tutorial_structure("cu")),
            (1, 1, 1),
            _SlabSizing(layers=4, exact_closure=True),
        )
    assert builds == [1]


@pytest.mark.parametrize("corrupt", ["species", "lateral", "step", "swap"])
def test_wrong_images_rejected_before_boundary_replacement(monkeypatch, corrupt):
    original = _finite_cut._shift_periodic_cut

    def broken(*args, **kwargs):
        block = original(*args, **kwargs)
        if corrupt == "species":
            block.numbers[0] = 1
        elif corrupt == "lateral":
            block.positions[0, :2] += block.cell[0, :2] / 3
        elif corrupt == "swap":
            block.positions[[0, 1]] = block.positions[[1, 0]]
        else:
            block.positions[0] = block.positions[1]
        return block

    monkeypatch.setattr(_finite_cut, "_shift_periodic_cut", broken)
    monkeypatch.setattr(
        terminations,
        "_add_boundary_vacuum",
        lambda *a, **kw: pytest.fail("unverified cut"),
    )
    with pytest.raises(
        ValueError, match="primitive species|site images|stacking images"
    ):
        calm.generate_surfaces(
            calm.tutorial_structure("cu"), miller=(1, 1, 1), layers=3
        )


def test_single_selected_cut_ignores_ineligible_sibling(builds):
    (cut,) = terminations._build_terminations(
        Bulk(calm.tutorial_structure("li2o")),
        (1, 1, 1),
        _SlabSizing(target_width_A=7, exact_closure=True, max_n_layers=3),
        termination_shift=0,
    )
    assert builds == [1, 3]
    assert (cut.shift, cut.label, cut.metadata["bottom_composition"]) == (0, "O", "Li")
    assert cut.metadata["layers"] == 3


def test_shared_width_preserves_selected_images_and_transform_provenance():
    source = calm.tutorial_structure("li2o")
    width = calm.generate_surfaces(source, miller=(1, 1, 1), thickness=7, vacuum=5)
    fixed = calm.generate_surfaces(source, miller=(1, 1, 1), layers=4, vacuum=5)
    for a, b in zip(width, fixed, strict=True):
        assert a.termination_pair_identity == b.termination_pair_identity
        assert a.termination_shift == b.termination_shift
        assert a.scientific_id != b.scientific_id
        assert a.transforms == b.transforms
        np.testing.assert_array_equal(a.to_ase().positions, b.to_ase().positions)
        np.testing.assert_array_equal(a.to_ase().numbers, b.to_ase().numbers)
        np.testing.assert_array_equal(a.to_ase().cell, b.to_ase().cell)


def test_upper_tie_uses_measured_span_and_overshoot():
    source = Bulk(calm.tutorial_structure("cu"))
    # The ideal span at six (100) steps is 9.025 Å. Fractional
    # rounding puts the actual span just below that value.
    limit = 9.025 - 1e-12
    (cut,) = terminations._build_terminations(
        source,
        (1, 0, 0),
        _SlabSizing(target_width_A=9, exact_closure=True, max_span_A=limit),
        vacuum=0,
    )
    actual = float(np.ptp(cut.slab.positions[:, 2]))
    assert actual <= limit
    assert cut.metadata["overshoot_A"] == actual - 9
    with pytest.raises(SlabThicknessLimitError, match="max_span_A"):
        terminations._build_terminations(
            source,
            (1, 0, 0),
            _SlabSizing(
                target_width_A=9, exact_closure=True, max_span_A=actual - 1e-12
            ),
            vacuum=0,
        )


def test_near_seam_image_keeps_the_whole_tilted_translation():
    block = Atoms(
        "Cu", positions=[[0, 0, 0]], cell=[[4, 0, 0], [0, 4, 0], [1, 0, 5]], pbc=True
    )
    shifted = _finite_cut._shift_periodic_cut(block, 1e-6, repeat_count=1)
    np.testing.assert_allclose(
        shifted.positions[0], 0.999999 * block.cell[2], atol=1e-12, rtol=0
    )


def test_internal_final_wrap_preserves_tiny_padded_span():
    slab = Slab(
        Bulk(calm.tutorial_structure("cu")),
        SlabSpec(miller=(1, 1, 1), target_width=2, vacuum=1e-7),
    )
    assert slab.Nlay == 2
    assert slab.slab_width == pytest.approx(3.61 / np.sqrt(3), abs=1e-10)
    assert np.ptp(slab.atoms.positions[:, 2]) == pytest.approx(
        slab.slab_width, abs=1e-10
    )


def test_near_repeat_is_never_an_exact_size_or_an_allocation_bound(builds):
    # The step advances by 1/4 + 2^-34 of a. A four-step tolerance
    # hit cannot be used as the exact order, even at a tiny target.
    atoms = Atoms(
        "SiO",
        cell=[[4, 0, 0], [0, 5, 0], [1 + 2**-32, 0, 6]],
        scaled_positions=[[0.1, 0.11, 0.1], [0.2, 0.28, 0.53]],
        pbc=True,
    )
    with pytest.raises(
        SlabThicknessLimitError, match="17179869184 steps.*max_n_layers=10"
    ):
        terminations._build_terminations(
            Bulk(atoms, symprec=1e-8, no_idealize=True),
            (0, 0, 1),
            _SlabSizing(target_width_A=1, exact_closure=True),
            surface_symmetry_mode="identity_only",
        )
    assert builds == [1]
