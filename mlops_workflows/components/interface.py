"""Define the contract for processing components."""

from abc import ABC, abstractmethod

from pydantic import InstanceOf, TypeAdapter

from mlops_workflows.artifacts.interface import ArtifactReference


class Component(ABC):
    """Define how a component prepares inputs and produces outputs.

    Besides ``prepare`` and ``execute``, a component declares what it
    consumes and what it writes: ``input_types`` lists the reference types
    it expects, in order, and ``output_artifacts`` lists the references it
    saves. ``validate_inputs`` checks a list of inputs against
    ``input_types``; ``prepare`` and the pipeline steps use it, so the rule
    has a single source.
    """

    @property
    @abstractmethod
    def input_types(self) -> tuple[type[ArtifactReference], ...]:
        """Return the expected input reference types, in order."""
        raise NotImplementedError

    @property
    @abstractmethod
    def output_artifacts(self) -> tuple[ArtifactReference, ...]:
        """Return the references the component writes, in order."""
        raise NotImplementedError

    def validate_inputs(
        self,
        input_artifacts: list[ArtifactReference] | tuple[ArtifactReference, ...],
    ) -> tuple[ArtifactReference, ...]:
        """Check the number, order and type of the inputs.

        Raises ``pydantic.ValidationError`` when the inputs do not match
        ``input_types``.
        """
        expected = tuple(InstanceOf[input_type] for input_type in self.input_types)
        adapter = TypeAdapter(tuple[*expected] if expected else tuple[()])

        # Lax mode only so a list is accepted as the tuple; InstanceOf still
        # checks every element with isinstance.
        return adapter.validate_python(input_artifacts)

    @abstractmethod
    def prepare(
        self,
        input_artifacts: list[ArtifactReference],
    ) -> object:
        """Load and prepare the input data."""
        raise NotImplementedError

    @abstractmethod
    def execute(
        self,
        prepared_data: object,
    ) -> list[ArtifactReference]:
        """Process data, save outputs, and return their references."""
        raise NotImplementedError
