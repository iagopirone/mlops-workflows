---
type: Diagram
title: "Fluxo do workflow (ADR 001)"
description: Fluxo proposto do pedido de processamento até a finalização, conforme o ADR 001.
tags:
- diagram
- adr
- flow
status: draft
generated:
  by: human:iago.pirone
  at: "2026-11-18T08:29:00-03:00"
evidence_basis: [proposal]
sources:
- id: adr-001
  resource: docs/diagrams/01-flow.mmd, commit 6a30f8b (15/10/2026)
  title: Diagrama original do ADR 001
---

# Fluxo do workflow (ADR 001)

> **Origem:** `docs/diagrams/01-flow.mmd` (commit `6a30f8b`), migrado em 18/11/2026 sem alterar o Mermaid. Representa a arquitetura **proposta** no [ADR 001](../adr/001-workflow-architecture.md); o orquestrador **não estava implementado** (`domain.py` só tinha esqueletos) até 04/12/2026, quando o `WorkflowRunner` e o `Step.execute()` foram implementados sem `Event` nem `PipelineSelector` ([ADR 016](../adr/016-step-execution-and-workflow-runner.md), [arquitetura atual do pipeline](pipeline-architecture.md)). Para o fluxo realmente implementado, veja [pipeline atual](current-pipeline.md).
>
> **Divergência (14/12/2026, [ADR 022](../adr/022-two-workers-crud-api.md)):** o pedido de processamento entra pela fila `events`. Ele é preparado pelo Worker 1 e executado pelo Worker 2, que usa o `build_pipeline` (desde 17/12/2026; antes, o `PipelineBuilder`) e o `WorkflowRunner`. Veja [dois workers, duas filas e API](two-workers-architecture.md).
>
> **Divergência (01/12/2026, [ADR 015](../adr/015-terminal-steps-without-finalization.md)):** não existe mais etapa ou componente de finalização especial. Todas as etapas têm a mesma estrutura, e o pipeline pode ter uma ou várias etapas terminais (sem dependentes). O workflow termina com sucesso quando **todas** as etapas foram concluídas, estado acompanhado pelo `WorkflowRunner`. Uma finalização, se existir, é uma etapa comum. O Mermaid abaixo continua sem alteração.

```mermaid
flowchart TD
    entrada["Entrada genérica"] --> seletor["Escolhedor de pipeline"]
    seletor -. Consulta .-> repositorio["Repositório de pipelines"]
    repositorio -. Pipeline selecionado .-> seletor
    seletor -->|Pedido + pipeline| proxima
    subgraph workflow["Workflow"]
        proxima["Definir próxima etapa conforme os pré-requisitos"]
        subgraph ciclo["Execução de componentes — 1 a N"]
            buscar["Buscar e carregar artefatos"]
            executar["Preparar e executar componente"]
            registrar["Registrar saídas"]
            buscar --> executar --> registrar
        end
        proxima -->|Etapas prontas| buscar
        registrar -->|Resultado intermediário| proxima
        subgraph finalizacao["Componente de finalização"]
            finalizar["Organizar resultados finais e salvar/enviar"]
        end
        registrar -->|Saídas finais disponíveis e pré-requisitos atendidos| finalizar
    end
```
