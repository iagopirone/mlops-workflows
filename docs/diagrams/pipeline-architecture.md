---
type: Diagram
title: Arquitetura atual do pipeline
description: Estrutura vigente de Pipeline, Step e StepSelector, sem etapa de finalização, com várias etapas terminais e a conclusão a cargo do futuro WorkflowRunner.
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

Este diagrama mostra a arquitetura **vigente**: código verificado e versionado em 01/12/2026 (PR #12 e PR da VISRES-308). As decisões estão nos ADRs [012](../adr/012-pipeline-structure-validation.md), [013](../adr/013-step-selection.md), [014](../adr/014-pydantic-pipeline-layer.md) e [015](../adr/015-terminal-steps-without-finalization.md). Os diagramas históricos do ADR 001 ([fluxo](workflow-flow.md), [classes](class-model.md), [sequência](execution-sequence.md)) continuam preservados, com notas de divergência.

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
- Este é o pipeline de `tests/unit/pipeline/test_example_pipeline.py`, que só é construído e validado. Nenhum modelo real é usado.

## Estrutura e responsabilidades

```mermaid
classDiagram
    direction LR
    class Pipeline {
        <<BaseModel strict frozen>>
        pipeline_id: str
        steps: tuple[InstanceOf[Step], ...]
        valida nomes únicos, dependências e ciclos
    }
    class Step {
        <<BaseModel strict frozen>>
        step_name: str
        component: Component
        depends_on: tuple[str, ...]
        input_artifacts: tuple[InstanceOf[ArtifactReference], ...]
        output_artifacts: tuple[InstanceOf[ArtifactReference], ...]
    }
    class StepSelector {
        <<validate_call strict>>
        execute(pipeline, started_steps, completed_steps) list[Step]
    }
    class WorkflowRunner {
        <<esqueleto: não implementado>>
        run(event, pipeline) None
    }
    Pipeline "1" *-- "1..*" Step : steps
    StepSelector ..> Pipeline : lê
    StepSelector ..> Step : devolve as prontas
    WorkflowRunner ..> StepSelector : consultará
    WorkflowRunner ..> Pipeline : acompanhará a conclusão
```

| Elemento | Responsabilidade | Situação |
|---|---|---|
| `Pipeline` | Guarda as etapas e valida a estrutura na criação: identificador, pelo menos uma etapa, tipos, nomes únicos, dependências existentes, sem ciclos | Verificado |
| `Step` | Uso de um componente, com dependências por nome e artefatos | Verificado |
| `StepSelector` | Devolve as etapas não iniciadas cujas dependências estão concluídas, na ordem de declaração. Etapas terminais não têm tratamento especial, e ele **não** decide a conclusão | Verificado |
| `WorkflowRunner` | Vai coordenar a execução e acompanhar a conclusão: sucesso só quando **todas** as etapas foram efetivamente concluídas, com andamento consistente e sem etapas pendentes ou falhas. Nem a contagem nem o retorno vazio do seletor bastam | **Proposta**: só esqueleto com docstring (ADR 015, item 9) |

## Andamento do exemplo

| Iniciadas | Concluídas | `StepSelector` devolve | Workflow concluído? |
|---|---|---|---|
| — | — | `detect` | não |
| `detect` | `detect` | `visualize`, `count` | não |
| `detect`, `visualize`, `count` | `detect`, `count` | nada | **não** (`visualize` em andamento) |
| todas | todas | nada | sim, pela regra do `WorkflowRunner` |
