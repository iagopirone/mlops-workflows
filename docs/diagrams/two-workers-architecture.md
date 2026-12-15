---
type: Diagram
title: Dois workers, duas filas e API
description: Componentes e sequência da arquitetura de 14/12/2026 — fila de eventos, Worker 1 (preparação), fila de execuções, Worker 2 (execução), API CRUD e MongoDB.
tags:
- diagram
- worker
- api
- architecture
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-14T22:18:17-03:00"
evidence_basis: [verified]
---

# Dois workers, duas filas e API

Arquitetura implementada em 14/12/2026 ([ADR 022](../adr/022-two-workers-crud-api.md)). Descrição do fluxo e dos resultados: [worker](../references/worker.md); endpoints: [API](../references/api.md). Os diagramas do ADR 001 ([fluxo](workflow-flow.md), [classes](class-model.md), [sequência](execution-sequence.md)) mostram a proposta original, que não tinha filas nem API.

## Componentes

```mermaid
flowchart LR
    S["Sensor<br/>(worker.submit)"] -->|SerializedEvent| Q1[["fila events"]]
    Q1 --> W1["Worker 1<br/>PreparationHandler"]
    W1 -->|"execution_id<br/>(confirmado)"| Q2[["fila executions"]]
    Q2 --> W2["Worker 2<br/>ExecutionHandler"]
    W2 --> PB["PipelineBuilder"] --> WR["WorkflowRunner"]
    W1 <-->|"GET /pipelines/{id}<br/>POST /executions"| API["API REST<br/>(só CRUD)"]
    W2 <-->|"PATCH /executions/{id}<br/>GET /executions/{id}"| API
    API <--> DB[("MongoDB<br/>pipelines · executions")]
    Q1 -.->|rejeitadas| D1[["events.dead-letter"]]
    Q2 -.->|rejeitadas| D2[["executions.dead-letter"]]
```

## Sequência de uma execução bem-sucedida

```mermaid
sequenceDiagram
    participant Q1 as fila events
    participant W1 as Worker 1
    participant API as API
    participant Q2 as fila executions
    participant W2 as Worker 2
    Q1->>W1: SerializedEvent
    W1->>API: GET /pipelines/{pipeline_id}
    API-->>W1: PipelineRecord (ativo)
    W1->>API: POST /executions (queued, evento, cópia da config)
    W1->>Q2: {"execution_id"} (publisher confirm)
    W1->>Q1: ack
    Q2->>W2: {"execution_id"}
    W2->>API: PATCH status=running (try_start)
    W2->>API: GET /executions/{id}
    Note over W2: builder da cópia → Execution → build → WorkflowRunner.run
    W2->>API: PATCH status=succeeded (outputs)
    W2->>Q2: ack
```
