---
type: Diagram
title: "Modelo de classes (ADR 001)"
description: Classes propostas do orquestrador, artefatos e componentes, conforme o ADR 001.
tags:
- diagram
- adr
- classes
status: draft
generated:
  by: human:iago.pirone
  at: "2026-11-18T08:29:00-03:00"
evidence_basis: [proposal]
sources:
- id: adr-001
  resource: docs/diagrams/02-class-diagram.mmd, commit 6a30f8b (15/10/2026)
  title: Diagrama original do ADR 001
---

# Modelo de classes (ADR 001)

> **Origem:** `docs/diagrams/02-class-diagram.mmd` (commit `6a30f8b`), migrado em 18/11/2026 sem alterar o Mermaid. Representa a arquitetura **proposta** no [ADR 001](../adr/001-workflow-architecture.md); o orquestrador **não estava implementado** (`domain.py` só tinha esqueletos) até 04/12/2026; veja a divergência de 04/12/2026 abaixo. Para o fluxo realmente implementado, veja [pipeline atual](current-pipeline.md).
>
> **Divergência (14/12/2026, [ADR 022](../adr/022-two-workers-crud-api.md)):** o `PipelineSelector` não existe (removido em 11/12/2026), e o `PipelineRepository` não contém pipelines: guarda o cadastro (`PipelineRecord`), e cada execução monta o seu `Pipeline` a partir da cópia dessa definição, com o `build_pipeline` (desde 17/12/2026, [ADR 025](../adr/025-declarative-pipeline-definitions.md); antes, um `PipelineBuilder`). Veja [dois workers, duas filas e API](two-workers-architecture.md).
>
> **Divergência (26/11/2026, [ADR 012](../adr/012-pipeline-structure-validation.md)):** no código, `Step.depends_on` guarda os **identificadores** das etapas (`tuple[str, ...]`), não objetos `Step`, e o `Pipeline` tem a finalização num campo próprio (`finalization`). Veja [pipeline e etapas](../references/pipeline.md).
>
> **Divergência (30/11/2026, [ADR 013](../adr/013-step-selection.md)):** o `StepSelector` está implementado em `mlops_workflows/step_selector/` com o contrato da sequência, `execute(pipeline, started_steps, completed_steps) -> list[Step]`, e não `execute(pipeline)` como no diagrama abaixo, que continua sem alteração. Veja [seleção de etapas](../references/step-selector.md).
>
> **Divergência (01/12/2026, [ADR 015](../adr/015-terminal-steps-without-finalization.md)):** o `Pipeline` não tem mais o campo `finalization` nem `all_steps`; não existe etapa ou componente de finalização especial. Todas as etapas têm a mesma estrutura, e o pipeline pode ter uma ou várias etapas terminais (sem dependentes). O workflow termina com sucesso quando **todas** as etapas foram concluídas, estado acompanhado pelo `WorkflowRunner`. Uma finalização, se existir, é uma etapa comum. O Mermaid abaixo continua sem alteração.
>
> **Divergência (04/12/2026, [ADR 016](../adr/016-step-execution-and-workflow-runner.md)):** o `StepSelector` e o `ComponentExecutor` do diagrama abaixo foram **removidos** do código. O `Step` ganhou `execute()`, que chama `prepare()` e `execute()` do componente e confere as saídas, e o `WorkflowRunner` está implementado em `mlops_workflows/workflow_runner/` com `run(pipeline)`, sem `Event`: seleciona as etapas prontas, executa em sequência, para na primeira falha e confere a conclusão. O Mermaid abaixo continua sem alteração. Veja [arquitetura atual do pipeline](pipeline-architecture.md) e [WorkflowRunner e execução das etapas](../references/workflow-runner.md).

```mermaid
classDiagram
    direction TB
    class WorkflowRunner {
        run(event, pipeline)
    }
    class ComponentExecutor {
        execute(component, contents)
    }
    class PipelineSelector {
        execute(event) Pipeline
    }
    class StepSelector {
        execute(pipeline)
    }
    class Event {
        pipeline_id
        sensor_data
        shop_id
        sensor_id
    }
    class PipelineRepository {
        get_by_id(pipeline_id)
    }
    class Pipeline {
        pipeline_id
        steps
    }
    class Step {
        step_name
        depends_on
        input_artifacts
        component
        output_artifacts
    }
    class Component {
        prepare(Artifact)
        execute(prepared_data) Artifact
    }
    class Artifact {
        name
        location
        materialize() content
        dematerialize(content)
    }
    WorkflowRunner ..> Event : utiliza
    WorkflowRunner ..> Pipeline : utiliza
    WorkflowRunner ..> ComponentExecutor : utiliza
    WorkflowRunner ..> StepSelector : utiliza
    PipelineSelector ..> WorkflowRunner : utiliza
    PipelineSelector ..> Event : lê
    PipelineSelector ..> PipelineRepository : consulta
    PipelineRepository --> "1..*" Pipeline : contém
    StepSelector ..> Pipeline : consulta
    StepSelector ..> Step : seleciona
    Pipeline --> "2..*" Step : contém
    Step --> "0..*" Step : depende
    Event --> "1" Artifact : sensor_data
    Step --> "1" Component : component
    Step --> "1..*" Artifact : input_artifacts
    Step --> "1..*" Artifact : output_artifacts
    ComponentExecutor ..> Component : utiliza
    Component ..> Artifact : utiliza
```
