"""Shared interface result-record primitive contracts."""

from math import copysign

import numpy as np
import pytest

from calm.interface._result_validation import (
    _canonical_json_value,
    _finite_real,
    _nonnegative_int,
    _optional_finite,
    _optional_nonnegative_int,
    _require_exact_fields,
)


def test_json_native_values_preserve_boolean_and_signed_zero_types():
    result = _canonical_json_value(
        "record", {"values": (True, np.int64(3), np.float32(-0.0), None)}
    )
    values = result["values"]
    assert type(values) is list
    assert values == [True, 3, 0.0, None]
    assert [type(value) for value in values] == [bool, int, float, type(None)]
    assert copysign(1.0, values[2]) == -1.0


@pytest.mark.parametrize(
    ("data", "error", "message"),
    [
        ({"values": [0, float("inf")]}, ValueError, "record.values[1] must be finite."),
        (
            {"values": [0, np.array(1.0)]},
            TypeError,
            "record.values[1] must contain only JSON-native values.",
        ),
        ({" values": 0}, TypeError, "record key must be a non-empty, whitespace-trimmed string."),
    ],
)
def test_json_validation_preserves_contextual_error(data, error, message):
    with pytest.raises(error) as caught:
        _canonical_json_value("record", data)
    assert str(caught.value) == message


def test_exact_field_checks_prioritize_missing_and_sort_field_lists():
    expected = frozenset({"b", "c"})
    with pytest.raises(ValueError) as caught:
        _require_exact_fields("record", {"z": 1, "a": 2}, expected)
    assert str(caught.value) == "record is missing required current field(s): b, c."
    with pytest.raises(ValueError) as caught:
        _require_exact_fields("record", {"b": 0, "c": 0, "z": 1, "a": 2}, expected)
    assert str(caught.value) == "record contains unsupported or historical field(s): a, z."


def test_scalar_validators_do_not_confuse_booleans_with_numbers():
    for validator in (_finite_real, _nonnegative_int, _optional_finite, _optional_nonnegative_int):
        with pytest.raises(TypeError):
            validator("record", True)
    assert _optional_finite("record", None) is None
    assert _optional_nonnegative_int("record", None) is None
    assert type(_nonnegative_int("record", np.uint64(3))) is int
    assert _finite_real("record", -2.0) == -2.0
    assert copysign(1.0, _finite_real("record", -0.0, nonnegative=True)) == -1.0
    with pytest.raises(ValueError) as caught:
        _finite_real("record", -2.0, nonnegative=True)
    assert str(caught.value) == "record must be non-negative."
