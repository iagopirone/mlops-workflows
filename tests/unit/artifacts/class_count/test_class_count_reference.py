"""Tests for the class count reference validation.

Reading saved files is tested in ``tests/integration/artifacts/class_count/``.
"""

import pytest
from pydantic import ValidationError

from mlops_workflows.artifacts.class_count.class_count_reference import (
    ClassCountReference,
)


def test_reference_requires_name_and_location():
    """Reject empty or blank reference fields."""
    with pytest.raises(ValidationError):
        ClassCountReference(name="", location="counts.json")

    with pytest.raises(ValidationError):
        ClassCountReference(name="counts", location="   ")
