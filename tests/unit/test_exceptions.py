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


def test_workflow_error_covers_public_failures_and_preserves_existing_catches():
    import calm
    from calm.exceptions import CanonicalGaussReductionInvariantError

    cases = {
        calm.AmbiguousSelectionError: LookupError,
        calm.IncompleteSearchError: RuntimeError,
        calm.CalculationError: RuntimeError,
        calm.IncompatibleReferenceError: ValueError,
        calm.UnsupportedOperationError: ValueError,
        calm.UnsupportedReferenceWorkflowError: calm.UnsupportedOperationError,
        calm.ProjectPersistenceError: CalmPublicAPIError,
    }
    for exception, previous in cases.items():
        assert issubclass(exception, previous)
        assert issubclass(exception, calm.WorkflowError)
    for exception in (ValueError, TypeError, FileExistsError, CanonicalGaussReductionInvariantError):
        assert not issubclass(exception, calm.WorkflowError)
