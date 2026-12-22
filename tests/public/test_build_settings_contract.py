"""Contract tests for basic-facing interface build settings."""

from __future__ import annotations

import pytest

from calm import BuildSettings


def test_build_settings_propagates_both_contact_gaps() -> None:
    _strain_model, build_config = BuildSettings(
        gap=2.25,
        periodic_gap=3.5,
        translation=(0.25, 0.75),
    ).to_internal()

    assert build_config.z_padding == pytest.approx(2.25)
    assert build_config.periodic_gap == pytest.approx(3.5)
    assert build_config.vacuum_padding is None
    assert build_config.translation_frac == pytest.approx((0.25, 0.75))


def test_build_settings_defaults_periodic_gap_to_gap_and_rejects_old_vacuum_keyword() -> None:
    assert BuildSettings(gap=2.75).periodic_gap == pytest.approx(2.75)
    with pytest.raises(TypeError):
        BuildSettings(vacuum=15.0)  # type: ignore[call-arg]


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"alpha": float("nan")}, "alpha must be finite"),
        ({"gap": float("inf")}, "gap must be finite"),
        ({"periodic_gap": float("nan")}, "periodic_gap must be finite"),
        ({"translation": (0.0, float("inf"))}, "two finite fractional"),
    ],
)
def test_build_settings_rejects_nonfinite_geometry(kwargs, message) -> None:
    with pytest.raises(ValueError, match=message):
        BuildSettings(**kwargs).validate()
