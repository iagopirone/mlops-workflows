---
type: Diagram
title: Dois workers, duas filas e API
description: Componentes e sequência da arquitetura de 14/12/2026, revista em 16/12/2026 — fila de eventos, Worker 1 (preparação), fila de execuções, Worker 2 (execução), Pipeline API, Execution API e MongoDB.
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

Arquitetura implementada em 14/12/2026 ([ADR 022](../adr/022-two-workers-crud-api.md)). Desde 16/12/2026, com **duas APIs** ([ADR 024](../adr/024-separate-pipeline-and-execution-apis.md)). Desde 17/12/2026, o cadastro é a **definição declarativa** do pipeline, e o Worker 2 monta o `Pipeline` com o `build_pipeline` a partir da cópia ([ADR 025](../adr/025-declarative-pipeline-definitions.md)). Descrição do fluxo e dos resultados: [worker](../references/worker.md); endpoints: [APIs](../references/api.md); Compose: [implantação](../references/deployment.md). Os diagramas do ADR 001 ([fluxo](workflow-flow.md), [classes](class-model.md), [sequência](execution-sequence.md)) mostram a proposta original, que não tinha filas nem API.

## Componentes

```mermaid
flowchart LR
    S["Sensor<br/>(worker.submit)"] -->|SerializedEvent| Q1[["fila events"]]
    Q1 --> W1["Worker 1<br/>PreparationHandler"]
    W1 -->|"execution_id<br/>(confirmado)"| Q2[["fila executions"]]
    Q2 --> W2["Worker 2<br/>ExecutionHandler"]
    W2 --> PB["build_pipeline<br/>(cópia da definição + FACTORIES)"] --> WR["WorkflowRunner"]
    W1 -->|"GET /pipelines/{id}"| PAPI["Pipeline API<br/>:8001"]
    W1 -->|"POST /executions"| EAPI["Execution API<br/>:8002"]
    W2 <-->|"PATCH /executions/{id}<br/>GET /executions/{id}"| EAPI
    PAPI <--> DB[("MongoDB<br/>coleção pipelines")]
    EAPI <--> DB2[("MongoDB (mesma instância)<br/>coleção executions")]
    Q1 -.->|rejeitadas| D1[["events.dead-letter"]]
    Q2 -.->|rejeitadas| D2[["executions.dead-letter"]]
```

## Sequência de uma execução bem-sucedida

```mermaid
sequenceDiagram
    participant Q1 as fila events
    participant W1 as Worker 1
    participant PAPI as Pipeline API
    participant EAPI as Execution API
    participant Q2 as fila executions
    participant W2 as Worker 2
    Q1->>W1: SerializedEvent
    W1->>PAPI: GET /pipelines/{pipeline_id}
    PAPI-->>W1: PipelineRecord (ativo)
    W1->>EAPI: POST /executions (queued, evento, cópia da definição)
    W1->>Q2: {"execution_id"} (publisher confirm)
    W1->>Q1: ack
    Q2->>W2: {"execution_id"}
    W2->>EAPI: PATCH status=running (try_start)
    W2->>EAPI: GET /executions/{id}
    Note over W2: Execution → build_pipeline(cópia) → WorkflowRunner.run
    W2->>EAPI: PATCH status=succeeded (outputs)
    W2->>Q2: ack
```
