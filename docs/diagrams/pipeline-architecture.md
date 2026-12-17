---
type: Diagram
title: Arquitetura atual do pipeline
description: Estrutura vigente de Pipeline, Step (com execute) e WorkflowRunner, sem etapa de finalização, com várias etapas terminais e a conclusão conferida pelo runner.
tags:
- mermaid
- architecture
- pipeline
- orchestration
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-01T17:00:00-03:00"
evidence_basis: [verified, approved, proposal]
---

# Arquitetura atual do pipeline

Este diagrama mostra a arquitetura **vigente**: código verificado em 04/12/2026 na branch `feature/workflow-runner`, ainda sem commit. As decisões estão nos ADRs [012](../adr/012-pipeline-structure-validation.md), [014](../adr/014-pydantic-pipeline-layer.md), [015](../adr/015-terminal-steps-without-finalization.md) e [016](../adr/016-step-execution-and-workflow-runner.md). O [ADR 013](../adr/013-step-selection.md) (`StepSelector`) foi substituído pelo 016. Os diagramas históricos do ADR 001 ([fluxo](workflow-flow.md), [classes](class-model.md), [sequência](execution-sequence.md)) continuam preservados, com notas de divergência.

> Para a visão de todas as camadas e o estado de integração de cada peça (rc ou PR aberto), veja a [visão geral da arquitetura](architecture-overview.md) (02/12/2026).

## Pipeline de exemplo: etapas terminais

```mermaid
flowchart LR
    subgraph steps["pipeline.steps — blood-cells"]
        detect["detect<br/>ObjectDetectionComponent"]
        visualize["visualize<br/>DetectionVisualizationComponent<br/>(terminal)"]
        count["count<br/>ClassCountingComponent<br/>(terminal)"]
        detect -->|depends_on| visualize
        detect -->|depends_on| count
    end
```

- A seta vai da dependência para a etapa que depende dela: `visualize` e `count` têm `depends_on=("detect",)`.
- **Todas as etapas pertencem a `pipeline.steps`.** Não existe campo `finalization` nem uma etapa especial de finalização.
- `visualize` e `count` são **etapas terminais**: nenhuma etapa depende delas. Um pipeline pode ter uma ou várias, sem marcação.
- Este é o pipeline `blood-cells` de `tests/integration/workflow_runner/test_execution_flow.py`, cadastrado como definição declarativa e construído pelo `build_pipeline`; o `test_example_pipeline.py`, que o montava à mão, foi removido em 17/12/2026. O mesmo fluxo é executado pelo `WorkflowRunner` em `tests/integration/workflow_runner/test_detection_flow.py`, com componentes reais e o `FakeDetector`. Nenhum modelo real é usado.

## Estrutura e responsabilidades

```mermaid
classDiagram
    direction LR
    class Pipeline {
        <<BaseModel strict frozen>>
        pipeline_id: str
        inputs: tuple[InstanceOf[ArtifactReference], ...]
        steps: tuple[InstanceOf[Step], ...]
        valida nomes únicos, dependências, ciclos e fluxo de dados
    }
    class Step {
        <<BaseModel strict frozen>>
        step_name: str
        component: Component
        depends_on: tuple[str, ...]
        input_artifacts: tuple[InstanceOf[ArtifactReference], ...]
        output_artifacts() lido do componente
        execute() list[ArtifactReference]
    }
    class Component {
        <<interface>>
        input_types: tuple[type, ...]
        output_artifacts: tuple[ArtifactReference, ...]
        validate_inputs(input_artifacts) tuple
        prepare(input_artifacts) object
        execute(prepared_data) list[ArtifactReference]
    }
    class WorkflowRunner {
        <<validate_call strict>>
        run(pipeline) None
        _ready_steps(steps, started, completed) list[Step]
    }
    class Execution {
        <<BaseModel strict frozen>>
        execution_id: str
        event: Event
        output_dir: str
        start(event, output_root)$ Execution
    }
    class PipelineRecord {
        <<BaseModel strict frozen>>
        pipeline_id: str
        steps: tuple[StepDefinition, ...]
        active: bool
    }
    class build_pipeline {
        <<function>>
        build_pipeline(definition, execution, factories) Pipeline
    }
    class StepExecutionError {
        <<RuntimeError>>
        step_name: str
    }
    Pipeline "1" *-- "1..*" Step : steps
    Step --> Component : prepare() e execute()
    WorkflowRunner ..> Pipeline : lê as etapas
    WorkflowRunner ..> Step : execute()
    WorkflowRunner ..> StepExecutionError : levanta na 1ª falha
    build_pipeline ..> PipelineRecord : lê a cópia da definição
    build_pipeline ..> Execution : lê event e output_dir
    build_pipeline ..> Pipeline : monta por execução
```

| Elemento | Responsabilidade | Situação |
|---|---|---|
| `Pipeline` | Guarda as entradas externas e as etapas e valida na criação a estrutura (identificador, pelo menos uma etapa, tipos, nomes únicos, dependências existentes, sem ciclos) e o fluxo de dados (entrada declarada ou saída de ancestral, sem dois produtores no mesmo `location`, sem gravar sobre entrada; [ADR 018](../adr/018-data-flow-validated-on-construction.md)) | Verificado |
| `Step` | Uso de um componente, com dependências por nome e entradas conferidas na criação. As saídas vêm do componente. `execute()` chama `prepare()` e `execute()` do componente e confere o retorno contra a declaração | Verificado |
| `Component` | Declara `input_types` e `output_artifacts`; materializa no `prepare()` e desmaterializa no `execute()`; assinaturas inalteradas ([ADR 017](../adr/017-declared-component-contract.md)) | Verificado |
| `Execution` | Uma execução: id, evento e diretório exclusivo `<raiz>/<shop>/<sensor>/<execution_id>` ([ADR 019](../adr/019-pipeline-definition-and-execution.md)) | Verificado |
| `PipelineRecord` | Definição declarativa: etapas, componentes tipados e conexões por nome; valida o grafo e os tipos sem abrir modelos ([ADR 025](../adr/025-declarative-pipeline-definitions.md)) | Verificado (17/12/2026) |
| `build_pipeline` | Monta o `Pipeline` de cada execução a partir da definição, com uma fábrica por tipo de componente e o `sensor_data` do evento como entrada; substitui o `PipelineBuilder`, removido em 17/12/2026 | Verificado, inclusive com o YOLO real |
| `WorkflowRunner` | Seleciona as etapas não iniciadas com dependências concluídas, na ordem de declaração; executa uma por vez; para na primeira falha; confere que **todas** as etapas concluíram | Verificado |
| `StepExecutionError` | Nomeia a etapa que falhou; a exceção original fica em `__cause__` | Verificado |

Não existem mais `StepSelector`, `InvalidExecutionStateError` nem `ComponentExecutor`. O `PipelineSelector` foi removido em 11/12/2026; quem chama o runner é o worker de execução ([dois workers](two-workers-architecture.md)). O `Event` está em `mlops_workflows/event/` desde 07/12/2026 ([evento de entrada](../references/event.md)) e, desde 10/12/2026, chega à primeira etapa pelo `PipelineBuilder`, substituído pelo `build_pipeline` em 17/12/2026 ([definição e execução](../references/execution.md)).

## Execução do exemplo

```mermaid
sequenceDiagram
    participant R as WorkflowRunner
    participant D as detect (Step)
    participant V as visualize (Step)
    participant C as count (Step)
    R->>D: execute()
    D-->>R: [detections]
    Note over R: prontas: visualize, count (ordem de declaração)
    R->>V: execute()
    V-->>R: [annotated_image]
    R->>C: execute()
    C-->>R: [class_counts]
    Note over R: todas concluídas: sucesso
```

| Rodada | Iniciadas antes | Concluídas antes | Prontas | Workflow concluído? |
|---|---|---|---|---|
| 1 | — | — | `detect` | não |
| 2 | `detect` | `detect` | `visualize`, `count` | não |
| 3 | todas | todas | nenhuma | sim, conferido pelo runner |

Se uma etapa falha, o runner levanta `StepExecutionError` e não inicia nenhuma outra. As limitações (conferência depois da escrita, referências mutáveis, sem *rollback*, caminhos fixos) estão em [WorkflowRunner e execução das etapas](../references/workflow-runner.md).
