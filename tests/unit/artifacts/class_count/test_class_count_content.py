"""Tests for the class count content validation.

Persistence is tested in ``tests/integration/artifacts/class_count/``.
"""

import pytest
from pydantic import ValidationError

from mlops_workflows.artifacts.class_count.class_count_content import (
    ClassCountContent,
)


def test_data_must_be_a_class_count():
    """Reject data that is not a ClassCount."""
    with pytest.raises(ValidationError):
        ClassCountContent(data={"RBC": 2})
