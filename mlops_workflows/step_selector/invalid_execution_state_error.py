"""Define the error raised for inconsistent execution progress."""


class InvalidExecutionStateError(ValueError):
    """Signal that the started or completed steps do not fit the pipeline."""
