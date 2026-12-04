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

- Configuração Pydantic: `strict=True`, `extra="forbid"` e `validate_assignment=True`.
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
    @abstractmethod
    def prepare(self, input_artifacts: list[ArtifactReference]) -> object: ...

    @abstractmethod
    def execute(self, prepared_data: object) -> list[ArtifactReference]: ...
```

- `prepare()` valida as referências (quantidade, ordem e tipo) e as materializa.
- `execute()` valida o que recebeu, processa, salva as saídas e devolve as referências.
- A anotação `object` foi mantida. Os componentes concretos especializam o retorno de `prepare()` e validam a entrada de `execute()` em tempo de execução. Não foi criado um `Component` genérico com `TypeVar`.

## Convenção aprovada: `prepare()` devolve conteúdos

`prepare()` deve devolver os **objetos `ArtifactContent`**, e o `.data` só é acessado dentro de `execute()`. Situação em cada componente:

| Componente | `prepare()` retorna | Situação |
|---|---|---|
| `DetectionVisualizationComponent` | `tuple[ImageContent, DetectionContent]` | Aplicado em 17/11/2026 |
| `VisualQuestionAnsweringComponent` | `tuple[ImageContent, TextContent]` | Nasceu assim (17/11/2026) |
| `TextDetectionParsingComponent` | `tuple[ImageContent, TextContent]` | Nasceu assim (17/11/2026) |
| `ObjectDetectionComponent` | `np.ndarray` | **Divergente.** Não alterado por decisão do usuário (não refatorar outros componentes automaticamente) |

## `Step` e `Pipeline` (`mlops_workflows/pipeline/`)

```python
class Step(BaseModel):  # strict, extra="forbid", frozen
    step_name: str
    component: Component
    depends_on: tuple[str, ...] = ()
    input_artifacts: tuple[InstanceOf[ArtifactReference], ...] = ()
    output_artifacts: tuple[InstanceOf[ArtifactReference], ...] = ()

    def execute(self) -> list[ArtifactReference]: ...


class Pipeline(BaseModel):  # strict, extra="forbid", frozen
    pipeline_id: str
    steps: tuple[InstanceOf[Step], ...]
```

- Erros de tipo e de estrutura levantam `pydantic.ValidationError` ([ADR 014](../adr/014-pydantic-pipeline-layer.md)).
- `InstanceOf` aceita só instâncias e as guarda sem cópia.
- Não existe `finalization` nem `all_steps`. Todas as etapas estão em `steps`, e pode haver várias etapas terminais ([ADR 015](../adr/015-terminal-steps-without-finalization.md)).
- **`Step.execute()`** ([ADR 016](../adr/016-step-execution-and-workflow-runner.md)):
  - chama `component.execute(component.prepare(list(input_artifacts)))`, com as entradas na ordem de declaração;
  - confere as referências devolvidas contra `output_artifacts` (mesmo tipo, `name` e `location`, na mesma ordem e quantidade) e levanta `ValueError` se divergirem;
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
- Não recebe `Event` nem usa o `PipelineSelector`.
- Substitui o `StepSelector` e o `ComponentExecutor`, removidos. Detalhes em [WorkflowRunner e execução das etapas](workflow-runner.md) e no [ADR 016](../adr/016-step-execution-and-workflow-runner.md).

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
