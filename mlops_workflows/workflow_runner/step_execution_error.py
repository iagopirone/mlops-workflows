"""Define the error raised when a step of a workflow fails."""


class StepExecutionError(RuntimeError):
    """Signal that a step failed; the original error is its cause."""

    def __init__(self, step_name: str):
        super().__init__(f"Step '{step_name}' failed.")
        self.step_name = step_name
