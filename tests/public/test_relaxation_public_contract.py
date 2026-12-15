from __future__ import annotations

import inspect
from dataclasses import fields

import calm
from calm.public.inputs.settings import RelaxSettings


def test_relax_settings_are_operational_and_top_level_public() -> None:
    assert calm.RelaxSettings is RelaxSettings
    assert {field.name for field in fields(RelaxSettings)} == {
        "fmax",
        "steps",
        "relax_cell",
    }

    settings = RelaxSettings(fmax=0.025, steps=120, relax_cell=True)
    assert settings.protocol == "ionic_cell_v1"
    assert settings.to_dict() == {
        "fmax": 0.025,
        "steps": 120,
        "relax_cell": True,
    }
    assert settings.to_stage_kwargs() == {
        "protocol": "ionic_cell_v1",
        "convergence": {"force_tol": 0.025},
        "max_steps": 120,
        "payload": {
            "relax_settings": {
                "fmax": 0.025,
                "steps": 120,
                "relax_cell": True,
            }
        },
    }


def test_relax_settings_reject_inert_or_invalid_values() -> None:
    assert "trajectory" not in inspect.signature(RelaxSettings).parameters

    for settings, expected in (
        (RelaxSettings(fmax=0.0), ValueError),
        (RelaxSettings(steps=0), ValueError),
        (RelaxSettings(relax_cell=1), TypeError),
    ):
        try:
            settings.validate()
        except expected:
            pass
        else:  # pragma: no cover - assertion helper
            raise AssertionError(f"{settings!r} did not raise {expected.__name__}")
