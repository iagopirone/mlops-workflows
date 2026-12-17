---
type: Reference
title: Contratos centrais
description: Interfaces ArtifactReference, ArtifactContent, Component e as interfaces de modelo injetadas.
tags:
- architecture
- contracts
- pydantic
- component
status: draft
generated:
  by: human:iago.pirone
  at: "2026-11-18T08:28:27-03:00"
evidence_basis: [verified, approved]
sources:
- id: local-checkout
  resource: Checkout local em feature/integracao-mirage (HEAD d0fb7f2 + alterações não commitadas), inspecionado e testado em 17/11/2026
  title: Código, testes e execuções locais
- id: conversation
  resource: Relatos de desenvolvimento e decisões do usuário, 10–17/11/2026
  title: Evidências da conversa de desenvolvimento
---

# Contratos de software

## `ArtifactReference` (`mlops_workflows/artifacts/interface.py`)

```python
class ArtifactReference(BaseModel, ABC):
    name: str = Field(min_length=1)
    location: str = Field(min_length=1)

    @abstractmethod
    def materialize(self) -> ArtifactContent: ...
```

- Configuração Pydantic: `strict=True`, `extra="forbid"` e `frozen=True` (imutável desde 10/12/2026, [ADR 018](../adr/018-data-flow-validated-on-construction.md)). Uma atribuição levanta `ValidationError` (`frozen_instance`); para outro destino, crie uma referência nova.
- `location` não pode ser só espaços.

## `ArtifactContent` (`mlops_workflows/artifacts/content.py`)

- `data: object` na interface; cada subtipo define o tipo concreto:
  - `np.ndarray` na imagem;
  - `list[np.ndarray]` + `fps` no vídeo;
  - `str` no texto;
  - `list[Detection]` nas detecções.
- `dematerialize(reference) -> str` salva o conteúdo no destino da referência e devolve a localização.

## `Component` (`mlops_workflows/components/interface.py`)

```python
class Component(ABC):
    @property
    @abstractmethod
    def input_types(self) -> tuple[type[ArtifactReference], ...]: ...

    @property
    @abstractmethod
    def output_artifacts(self) -> tuple[ArtifactReference, ...]: ...

    def validate_inputs(
        self, input_artifacts: Sequence[ArtifactReference]
    ) -> tuple[ArtifactReference, ...]: ...

    @abstractmethod
    def prepare(self, input_artifacts: list[ArtifactReference]) -> object: ...

    @abstractmethod
    def execute(self, prepared_data: object) -> list[ArtifactReference]: ...
```

- **Contrato declarado** (desde 10/12/2026, [ADR 017](../adr/017-declared-component-contract.md)):
  - `input_types` diz os tipos de entrada, na ordem;
  - `output_artifacts` diz as referências que o componente grava (hoje, `(self.output_reference,)`). É a **fonte única** das saídas da etapa;
  - `validate_inputs` confere quantidade, ordem e tipo com um `TypeAdapter` montado a partir de `input_types` e levanta `pydantic.ValidationError`. Uma lista ou uma tupla são aceitas.
- `prepare()` valida as referências com `validate_inputs` e as materializa.
- `execute()` valida o que recebeu com um `TypeAdapter`, processa, salva as saídas e devolve as referências.
- Os construtores usam `@validate_call(config=ConfigDict(strict=True))` com `InstanceOf[...]`. Tipo errado levanta `ValidationError`, que é subclasse de `ValueError`.
- A anotação `object` foi mantida. Não foi criado um `Component` genérico com `TypeVar`.

## Convenção aprovada: `prepare()` devolve conteúdos

`prepare()` deve devolver os **objetos `ArtifactContent`**, e o `.data` só é acessado dentro de `execute()`. Situação em cada componente:

| Componente | `prepare()` retorna | Situação |
|---|---|---|
| `DetectionVisualizationComponent` | `tuple[ImageContent, DetectionContent]` | Aplicado em 17/11/2026 |
| `VisualQuestionAnsweringComponent` | `tuple[ImageContent, TextContent]` | Nasceu assim (17/11/2026) |
| `TextDetectionParsingComponent` | `tuple[ImageContent, TextContent]` | Nasceu assim (17/11/2026) |
| `ObjectDetectionComponent` | `ImageContent` | Aplicado em 10/12/2026 ([ADR 017](../adr/017-declared-component-contract.md)); antes devolvia `np.ndarray` |
| `ClassCountingComponent` | `DetectionContent` | Nasceu assim (03/12/2026) |

## `Step` e `Pipeline` (`mlops_workflows/pipeline/`)

```python
class Step(BaseModel):  # strict, extra="forbid", frozen
    step_name: str
    component: Component
    depends_on: tuple[str, ...] = ()
    input_artifacts: tuple[InstanceOf[ArtifactReference], ...] = ()

    @property
    def output_artifacts(self) -> tuple[ArtifactReference, ...]: ...

    def execute(self) -> list[ArtifactReference]: ...


class Pipeline(BaseModel):  # strict, extra="forbid", frozen
    pipeline_id: str
    inputs: tuple[InstanceOf[ArtifactReference], ...] = ()
    steps: tuple[InstanceOf[Step], ...]
```

- **Fluxo de dados validado na criação** ([ADR 018](../adr/018-data-flow-validated-on-construction.md)):
  - `Step.output_artifacts` lê `component.output_artifacts`;
  - `input_artifacts` é conferido com `component.validate_inputs`;
  - o `Pipeline` exige que toda entrada de etapa seja uma entrada declarada em `inputs` ou a saída de uma etapa ancestral, e recusa dois produtores no mesmo `location` e gravação sobre uma entrada.

- Erros de tipo e de estrutura levantam `pydantic.ValidationError` ([ADR 014](../adr/014-pydantic-pipeline-layer.md)).
- `InstanceOf` aceita só instâncias e as guarda sem cópia.
- Não existe `finalization` nem `all_steps`. Todas as etapas estão em `steps`, e pode haver várias etapas terminais ([ADR 015](../adr/015-terminal-steps-without-finalization.md)).
- **`Step.execute()`** ([ADR 016](../adr/016-step-execution-and-workflow-runner.md)):
  - chama `component.execute(component.prepare(list(input_artifacts)))`, com as entradas na ordem de declaração;
  - confere as referências devolvidas contra `output_artifacts`, isto é, contra a declaração do próprio componente (mesmo tipo, `name` e `location`, na mesma ordem e quantidade), e levanta `ValueError` se divergirem;
  - não altera o `Step` e propaga as exceções do componente sem embrulhar.
- A conclusão do workflow não é decidida aqui, e sim no `WorkflowRunner`.
- Regras e testes em [pipeline e etapas](pipeline.md).

## `WorkflowRunner` (`mlops_workflows/workflow_runner/workflow_runner.py`)

```python
class WorkflowRunner:
    @validate_call(config=ConfigDict(strict=True))
    def run(self, pipeline: InstanceOf[Pipeline]) -> None: ...


class StepExecutionError(RuntimeError):
    step_name: str
```

- Executa as etapas não iniciadas cujas dependências estão todas concluídas, na ordem de declaração de `pipeline.steps`, uma por vez, com `step.execute()`. Etapas terminais não têm tratamento especial ([ADR 015](../adr/015-terminal-steps-without-finalization.md)).
- O andamento é local a cada `run`, por `step_name`; o runner não guarda estado.
- A primeira falha vira `StepExecutionError(step_name)`, com a exceção original em `__cause__`, e nenhuma etapa nova é iniciada.
- Ao final, confere que **todas** as etapas foram concluídas; senão, `RuntimeError` com as que faltam.
- Argumento que não é `Pipeline` levanta `pydantic.ValidationError` (`loc` `(1,)`).
- Não recebe `Event`. O `Event` chega à primeira etapa pelo `build_pipeline` (abaixo).
- Substitui o `StepSelector` e o `ComponentExecutor`, removidos. Detalhes em [WorkflowRunner e execução das etapas](workflow-runner.md) e no [ADR 016](../adr/016-step-execution-and-workflow-runner.md).

## `Execution`, definição declarativa e `build_pipeline` (atualizado em 17/12/2026, [ADR 025](../adr/025-declarative-pipeline-definitions.md))

```python
class Execution(BaseModel):  # strict, extra="forbid", frozen
    execution_id: str  # um único nome de diretório
    event: Event
    output_dir: str

    @classmethod
    def start(cls, event, output_root: Path, execution_id=None) -> Execution: ...


class StepDefinition(BaseModel):  # strict, extra="forbid", frozen
    step_name: str  # ^[A-Za-z0-9][A-Za-z0-9_-]*$
    component: ComponentSpec  # união discriminada por "type"
    inputs: tuple[str, ...] = ()  # "event.sensor_data" ou "<step>.<saída>", em ordem
    depends_on: tuple[str, ...] = ()  # só para impor ordem sem passar dados


class PipelineRecord(BaseModel):  # strict, extra="forbid", frozen
    pipeline_id: str
    steps: tuple[StepDefinition, ...]  # não vazio; ordem livre
    active: bool = True


def build_pipeline(
    definition: PipelineRecord,
    execution: Execution,
    factories: Mapping[str, ComponentFactory] = FACTORIES,
) -> Pipeline: ...
```

- `Execution.start` cria `<output_root>/<shop_id>/<sensor_id>/<execution_id>`. Levanta `FileExistsError` se o diretório já existir e `ValidationError` se algum id não for um nome de diretório simples.
- O `PipelineRecord` valida, antes de gravar: nomes únicos, número e tipos das entradas, fontes existentes, dependências conhecidas, ausência de ciclos e um tipo só para `event.sensor_data`.
- Cada spec de componente (`mlops_workflows/pipelines/component_specs.py`) declara a configuração e as portas como `ClassVar`: `inputs` (tipos) e `outputs` (`OutputSlot(name, type, file_name)`). As portas são conferidas por teste contra as dos componentes reais.
- `build_pipeline` (em `worker/pipeline_factory.py`, só no Worker 2) recusa uma definição de outro pipeline (`ValueError`) e um tipo sem fábrica (`ValueError`). Grava as saídas em `<execution_dir>/<step>.<arquivo>` e monta o `Pipeline` com `inputs=(event.sensor_data,)`.
- O `PipelineBuilder` e o `create_builder` foram removidos em 17/12/2026. Detalhes em [definição e execuções](execution.md).

## Gravação, repositórios e workers (11/12/2026; atualizado em 14/12/2026)

```python
class SerializedReference(BaseModel):  # strict, frozen; type: rótulo da classe
    type: Literal[
        "image", "video", "detection", "text", "class_count", "execution_report"
    ]
    name: str
    location: str


class ExecutionRepository(ABC):
    def create(self, record: ExecutionRecord) -> None: ...
    def get(self, execution_id: str) -> ExecutionRecord: ...
    def try_start(self, execution_id: str) -> bool: ...  # queued -> running, uma vez
    def mark_succeeded(self, execution_id: str, outputs) -> None: ...  # de running
    def mark_failed(self, execution_id: str, error: str) -> None: ...  # queued/running


class PipelineRepository(ABC):  # cadastro: PipelineRecord(pipeline_id, steps, active)
    def create(self, record: PipelineRecord) -> None: ...
    def get(self, pipeline_id: str) -> PipelineRecord: ...
    def list(self) -> tuple[PipelineRecord, ...]: ...
    def update(self, record: PipelineRecord) -> None: ...
```

- O `ExecutionRecord` guarda a cópia inteira da definição (`pipeline: PipelineRecord`, desde 17/12/2026) e recusa um `pipeline_id` do evento diferente do da cópia ou um `sensor_data` de tipo diferente do esperado.
- As tags de `SerializedReference.type` ficam em `mlops_workflows/artifacts/reference_types.py` (`ReferenceType`), sem OpenCV.
- `SerializedReference` e `SerializedEvent` fazem ida e volta por JSON mantendo a classe da referência ([ADR 020](../adr/020-reference-serialization.md)).
- Implementações: `JsonFileExecutionRepository` (local), `MongoExecutionRepository` (Execution API) e `MongoPipelineRepository` (Pipeline API), e `HttpExecutionRepository` e `HttpPipelineRepository` (workers, cada um pelo cliente da sua API; [ADR 024](../adr/024-separate-pipeline-and-execution-apis.md)).
- A fila `events` leva um `SerializedEvent`, e a fila `executions` leva um `ExecutionMessage` (só o `execution_id`). `PreparationHandler.handle(body)` e `ExecutionHandler.handle_message(body)` devolvem `ACK`, `RETRY` ou `DEAD_LETTER` ([ADR 021](../adr/021-worker-rabbitmq.md), [ADR 022](../adr/022-two-workers-crud-api.md), [worker](worker.md), [API](api.md)).

## Interfaces de modelo (injetadas pelo construtor)

| Interface | Método | Implementações |
|---|---|---|
| `ObjectDetector` | `detect(image: np.ndarray) -> list[Detection]` | `YoloDetector`; `FakeDetector` nos testes |
| `VisualQuestionAnswerer` | `answer(image: np.ndarray, question: str) -> str` | `FakeAnswerer` nos testes; `MirageAnswerer` **não existe ainda** |

## Classes auxiliares concretas (sem interface)

`TextDetectionParser.parse(text, image_width, image_height) -> list[Detection]` é puro e injetado no `TextDetectionParsingComponent`. Não tem ABC porque só existe uma implementação.

## `Detection.conf`

Desde 17/11/2026 é `float | None`: obrigatório, entre 0 e 1 quando numérico, e `null` quando a fonte não fornece confiança. Veja [detecções](artifact-detection.md).

Veja [ciclo de vida](artifact-lifecycle.md), [injeção de dependência](dependency-injection.md) e [artefatos](artifacts.md).
