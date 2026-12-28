"""Test the text file written by TextContent."""

from mlops_workflows.artifacts.text.text_content import TextContent
from mlops_workflows.artifacts.text.text_reference import TextReference


def test_dematerialize_creates_parent_directory(tmp_path):
    """Create parent directories when saving text."""
    reference = TextReference(
        name="response",
        location=str(tmp_path / "nested" / "response.txt"),
    )

    TextContent(data="Model response").dematerialize(reference)

    assert reference.materialize().data == "Model response"
