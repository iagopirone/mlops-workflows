---
type: Plan
title: Separar a API em Pipeline API e Execution API
description: Plano aprovado em 15/12/2026 para dividir a API do ADR 022 em dois serviços FastAPI independentes, ligar o Worker 1 às duas APIs e o Worker 2 só à Execution API, configurar os endereços por flags ou variáveis de ambiente e criar o Docker Compose.
tags:
- api
- worker
- docker
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-16T14:08:28-03:00"
evidence_basis: [approved, verified]
---

# Separar a API em Pipeline API e Execution API

O plano foi **aprovado pelo usuário em 15/12/2026** e implementado entre 15 e 16/12/2026 na branch `feature/separa-apis`, criada a partir da `feature/dois-workers-api` (`d086d16`). As decisões e as justificativas estão no [ADR 024](../adr/024-separate-pipeline-and-execution-apis.md). O estado atual está na [API](../references/api.md), no [worker](../references/worker.md) e na [implantação](../references/deployment.md).

## Pedido

Decisão do líder: separar a API em dois serviços independentes, a **Pipeline API** (cadastro) e a **Execution API** (registros, estados, saídas e falhas). O Worker 1 fala com as duas; o Worker 2, só com a Execution API. O MongoDB continua o mesmo, com uma coleção por API. A construção dos pipelines (`PipelineBuilder`, fábrica e builders concretos) não deve ser alterada agora.

## Decisões do usuário

| Tema | Decisão |
|---|---|
| Docker Compose | Completo: `Dockerfile` e `docker-compose.yml` com Mongo, RabbitMQ, as duas APIs e os dois workers |
| Configuração | Flags mantidas, com o padrão lido de variáveis de ambiente |
| Pacotes | Subpacotes `api/pipelines/` e `api/executions/`, com `api/common.py` |
| Git | Branch nova `feature/separa-apis`, sem commit no fim |

## Passos

1. APIs: `common.py`, `pipelines/{app,mongo,__main__}.py` e `executions/{app,mongo,__main__}.py`. Remover `app.py`, `mongo.py` e `__main__.py`.
2. Workers: `--pipeline-api-url` só no Worker 1, `--execution-api-url` nos dois, e as variáveis `RABBITMQ_URL` e `DATA_DIR`. O `api_client.py` fica sem mudança de código.
3. `Dockerfile`, `.dockerignore` e `docker-compose.yml`.
4. Testes:
   - o fixture `local_apis` com dois `TestClient` e `base_url` diferentes;
   - o `test_app.py` dividido em `test_pipeline_app.py` e `test_execution_app.py`;
   - testes das entradas (`test_entry_points.py`, `test_service_arguments.py`) e do cliente apontado para o serviço errado.
5. Documentação: ADR 024, este plano, atualização do ADR 022, API, worker, implantação (nova), diagrama, estrutura, suíte, status, log e handoff.

## Ajustes da revisão do plano (antes da aprovação)

- O nome `RABBITMQ_URL` foi escolhido no lugar de `AMQP_URL`, porque o marcador `real_broker` já o usa.
- Ficou decidido não afirmar, antes de medir, que a Execution API deixa de carregar o `onnxruntime` e o OpenCV. O resultado medido está no ADR 024, item 3.
- O `Dockerfile` não usa `uv run`, porque o projeto não tem `[build-system]`.
