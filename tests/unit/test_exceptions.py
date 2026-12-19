"""Catch behavior for CALM API errors."""

import pytest

from calm import ProjectPersistenceError
from calm.exceptions import CalmDependencyError, CalmNoCandidatesError, CalmPublicAPIError


@pytest.mark.parametrize(
    ("error_type", "specific_catch"),
    [
        (CalmDependencyError, ImportError),
        (CalmNoCandidatesError, CalmNoCandidatesError),
        (ProjectPersistenceError, ProjectPersistenceError),
    ],
)
def test_public_api_error_preserves_specific_catches(error_type, specific_catch):
    error = error_type("example")
    with pytest.raises(CalmPublicAPIError) as caught:
        raise error
    assert type(caught.value) is error_type
    with pytest.raises(specific_catch):
        raise caught.value
