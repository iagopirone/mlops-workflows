"""Test TextContent validation.

Persistence is tested in ``tests/integration/artifacts/text/``.
"""

import pytest
from pydantic import ValidationError

from mlops_workflows.artifacts.text.text_content import TextContent


def test_text_content_rejects_non_string():
    """Require text content to contain a string."""
    with pytest.raises(ValidationError):
        TextContent(data=123)
