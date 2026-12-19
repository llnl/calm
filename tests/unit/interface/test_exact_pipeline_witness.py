"""Exact inverse and build-to-source projection arithmetic at storage bounds."""

from types import SimpleNamespace

import numpy as np
import pytest

from calm.interface.pipeline import (
    _build_to_source_right_factor,
    _prototype_from_primitive_match_class,
)
from calm.math2d._exact_rank2 import (
    exact_matrix2_tuple,
    exact_matrix4x2_tuple,
    inverse_unimodular2_tuple,
    tuple_to_int_array,
)


LIMITS = np.iinfo(np.int_)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (((1, 2), (0, 1)), ((1, -2), (0, 1))),
        (((0, 1), (1, 0)), ((0, 1), (1, 0))),
        (
            ((LIMITS.max, LIMITS.max - 1), (1, 1)),
            ((1, 1 - LIMITS.max), (-1, LIMITS.max)),
        ),
        (
            ((LIMITS.max - 1, LIMITS.max), (1, 1)),
            ((-1, LIMITS.max), (1, 1 - LIMITS.max)),
        ),
    ],
)
def test_inverse_witness_is_two_sided_even_with_large_cancellation(source, expected):
    matrix = np.array(source, dtype=np.int_)
    inverse = inverse_unimodular2_tuple(exact_matrix2_tuple(matrix, name="matrix"))
    checked = tuple_to_int_array(inverse, shape=(2, 2), name="inverse")
    assert checked.dtype == np.dtype(np.int_)
    assert checked.tolist() == [list(row) for row in expected]
    a, b = matrix.astype(object), checked.astype(object)
    np.testing.assert_array_equal(a @ b, np.eye(2, dtype=object))
    np.testing.assert_array_equal(b @ a, np.eye(2, dtype=object))


def test_unrepresentable_inverse_never_wraps_but_exact_composition_can_fit():
    source = np.array([[LIMITS.min, 1], [1, 0]], dtype=np.int_)
    inverse = inverse_unimodular2_tuple(exact_matrix2_tuple(source, name="source"))
    assert inverse == (0, 1, 1, -LIMITS.min)
    with pytest.raises(OverflowError, match="inverse.*out of range"):
        tuple_to_int_array(inverse, shape=(2, 2), name="inverse")
    # A fixed-width product would also claim an invalid wrapped inverse is
    # correct. The oracle computes in Python integers, not modulo 2**bits.
    wrapped = np.array([[0, 1], [1, LIMITS.min]], dtype=object)
    assert (source.astype(object) @ wrapped)[0, 1] == 2 * LIMITS.min
    # The intermediate inverse need not be representable if only the final
    # product is stored in a build-to-source witness.
    np.testing.assert_array_equal(
        _build_to_source_right_factor(source, source), np.eye(2, dtype=np.int_)
    )


def test_prototype_projection_rejects_unrepresentable_off_diagonal_witness():
    # Both inputs, including the inverse, fit. Their product does not.
    transform = np.array([[0, 1], [1, -LIMITS.max]], dtype=np.int_)
    factor = np.array([[1, 1], [0, 1]], dtype=np.int_)
    inverse = np.array([[LIMITS.max, 1], [1, 0]], dtype=object)
    assert (inverse @ factor.astype(object))[0, 1] == LIMITS.max + 1
    representative = SimpleNamespace(
        pair_identity_policy=None,
        build_common_right_transform=transform,
        source_provenance=SimpleNamespace(source_right_factor=factor),
    )
    with pytest.raises(
        OverflowError, match="build-to-source right factor.*out of range"
    ):
        _prototype_from_primitive_match_class(
            SimpleNamespace(representative=representative),
            slab_a=None,
            slab_b=None,
            slab_a_uid="a",
            slab_b_uid="b",
        )


@pytest.mark.parametrize(
    ("matrix", "error", "message"),
    [
        ([[True, 0], [0, 1]], TypeError, "exact integers"),
        (((1, 0), (0, np.bool_(True))), TypeError, "exact integers"),
        (np.array([[True, 0], [0, 1]], dtype=object), TypeError, "exact integers"),
        (np.array([[True, False], [False, True]]), TypeError, "boolean entries"),
        ([[1.0, 0], [0, 1]], TypeError, "exact integers"),
        ([[1, 0], [0, 0.5]], TypeError, "exact integers"),
        ([[1, 0, 0], [0, 1, 0]], ValueError, "expected shape"),
        ([[1 << 70, 0], [0, 1]], OverflowError, "out of range"),
        (
            np.array([[LIMITS.max + 1, 0], [0, 1]], dtype=np.uint64),
            OverflowError,
            "out of range",
        ),
    ],
)
def test_invalid_matrix_cannot_be_cast_to_an_integer_witness(matrix, error, message):
    with pytest.raises(error, match=message):
        _build_to_source_right_factor(matrix, np.eye(2, dtype=np.int_))


@pytest.mark.parametrize("source", [((1, 2), (2, 4)), ((1, 0), (0, 2))])
def test_nonunimodular_map_is_not_inverted(source):
    with pytest.raises(ValueError, match="unimodular"):
        _build_to_source_right_factor(source, np.eye(2, dtype=np.int_))


def test_raw_container_type_validation_survives_for_paired_lattices():
    valid = ((1, 0), (0, 1), (2, 0), (0, 2))
    assert exact_matrix4x2_tuple(valid, name="paired") == (1, 0, 0, 1, 2, 0, 0, 2)
    invalid = (*valid[:3], (False, 2))
    with pytest.raises(TypeError, match="exact integers"):
        exact_matrix4x2_tuple(invalid, name="paired")
