---
type: Plan
title: Dois workers, duas filas, API CRUD e MongoDB
description: Plano aprovado em 14/12/2026 para adaptar o worker do ADR 021 à nova arquitetura do líder (preparação + execução, duas filas, API só de CRUD, MongoDB), com o menor aumento de complexidade.
tags:
- worker
- api
- mongodb
- rabbitmq
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-14T22:18:17-03:00"
evidence_basis: [approved, verified]
---

# Dois workers, duas filas, API CRUD e MongoDB

**Aprovado pelo usuário em 14/12/2026 e implementado no mesmo dia** na branch `feature/dois-workers-api`, criada a partir da `feature/worker` (PR #20). As decisões e as justificativas estão no [ADR 022](../adr/022-two-workers-crud-api.md); o estado atual, no [worker](../references/worker.md) e na [API](../references/api.md).

## Decisões do usuário

| Tema | Decisão |
|---|---|
| Dependências | `fastapi`, `uvicorn` e `pymongo` (extra `api`); `httpx` (extra `worker` e grupo `dev`); sem `mongomock` |
| Origem do builder no Worker 2 | A cópia `pipeline_config` do registro |
| Branch | Nova, `feature/dois-workers-api`, a partir da `feature/worker` |
| Testes reais | RabbitMQ e MongoDB em Docker |

## Passos

1. Dependências e o marcador `real_mongo`. Verificar se os modelos estritos passam pelo FastAPI (não passaram: a API lê o JSON bruto).
2. Biblioteca: `PipelineRecord` e o novo `PipelineRepository`; `mark_failed` também a partir de `queued`; `BloodCellsSettings` e `PIPELINE_SETTINGS`; remover `domain.py` e o `InMemoryPipelineRepository`.
3. API: `create_app` com repositórios injetados, os repositórios Mongo e `python -m api`.
4. Cliente HTTP nos workers, com o mapeamento de erros que preserva a tabela do ADR 021.
5. Worker 2: builder a partir da cópia; sem publicador de resultados nem fila `execution-results`.
6. Worker 1: `PreparationHandler`, publicador da fila `executions` com confirmação, consumidor genérico e `worker/submit.py` publicando eventos.
7. Testes, documentação e validação.

## Limitações aceitas

O registro pode ficar sem publicação e o `try_start` pode se perder na rede (veja o [ADR 022](../adr/022-two-workers-crud-api.md#consequências-e-limitações)). Elas ficam documentadas, sem infraestrutura nova para resolvê-las.
