---
type: Reference
title: Workers (RabbitMQ)
description: Os dois workers — preparação (evento → registro queued → execution_id) e execução (pipeline → registro final) —, as duas filas, os resultados possíveis, o acesso pela API, comandos e limitações.
tags:
- worker
- rabbitmq
- execution
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-11T13:19:07-03:00"
evidence_basis: [verified, hypothesis]
---

# Workers (RabbitMQ)

Decisões no [ADR 022](../adr/022-two-workers-crud-api.md) (dois workers, desde 14/12/2026), no [ADR 021](../adr/021-worker-rabbitmq.md) (idempotência, novas tentativas e DLQ) e no [ADR 020](../adr/020-reference-serialization.md) (serialização). Diagrama: [dois workers e API](../diagrams/two-workers-architecture.md). Endpoints: [API](api.md).

## Fluxo

1. Um evento (`SerializedEvent` em JSON) chega à fila **`events`** (hoje por `python -m worker.submit`).
2. **Worker 1 (preparação)**, `PreparationHandler.handle(body)`:
   - lê o cadastro do pipeline pela API (`GET /pipelines/{id}`) e recusa pipeline inexistente ou inativo;
   - gera o `execution_id` e grava o `ExecutionRecord` `queued` pela API (`POST /executions`), com o evento e uma **cópia** da configuração;
   - publica `{"execution_id": ...}` na fila **`executions`**, com confirmação do broker, e só então confirma o evento.
3. **Worker 2 (execução)**, `ExecutionHandler.handle_message(body)`:
   - chama `try_start` (`PATCH status=running`) e lê o registro;
   - cria o builder a partir da cópia da configuração e a `Execution` com o mesmo id;
   - monta o pipeline com o `PipelineBuilder` e roda com o `WorkflowRunner`.
4. O Worker 2 grava o resultado (`succeeded` com as saídas, ou `failed` com o erro) pela API e confirma ou rejeita a mensagem conforme o `Outcome`.
5. **O resultado é o registro:** `GET /executions/{id}`. Não há fila de resultados.

Os dois workers só acessam os dados pela API; nenhum fala com o MongoDB.

## Resultados (`Outcome`)

| Worker | Situação | Outcome |
|---|---|---|
| 1 | Evento ilegível; pipeline inexistente ou inativo; registro recusado pela API (409/422) | `DEAD_LETTER` |
| 1 | API indisponível antes de gravar | `RETRY` |
| 1 | Registro gravado, publicação falhou | registro → `failed`; `RETRY` (a nova entrega cria outro id) |
| 1 | Publicado | `ACK` |
| 2 | Tabela do [ADR 021](../adr/021-worker-rabbitmq.md#decisão), sem as linhas da publicação do resultado | — |
| 2 | Sucesso que não foi gravado | `DEAD_LETTER` (registro fica `running`) |

`RETRY` = `basic_reject(requeue=True)`, até `x-delivery-limit: 3` (4 entregas); `DEAD_LETTER` = `basic_reject(requeue=False)`.

## Peças

| Peça | Onde | Papel |
|---|---|---|
| `PreparationHandler` | `worker/preparation_handler.py` | Worker 1, sem RabbitMQ |
| `ExecutionHandler`, `Outcome` | `worker/execution_handler.py`, `worker/outcome.py` | Worker 2, sem RabbitMQ |
| `HttpExecutionRepository`, `HttpPipelineRepository` | `worker/api_client.py` | Registros pela API (`httpx`); erros HTTP traduzidos para as exceções do contrato |
| `create_builder`, `FACTORIES` | `worker/pipeline_factory.py` | Builder a partir da cópia da configuração |
| `ExecutionPublisher`, `RabbitMqExecutionPublisher` | `worker/execution_publisher.py`, `worker/rabbitmq.py` | Publicação na fila `executions` pela thread da conexão |
| `RabbitMqConsumer`, `declare_work_queue`, `settle` | `worker/rabbitmq.py` | Consumidor genérico `handle(body) -> Outcome`, filas e ack/reject |
| Entradas | `worker/preparation.py`, `worker/execution.py`, `worker/submit.py` | Iniciar cada worker; publicar um evento |
| `ExecutionMessage`, `ExecutionRecord`, `ExecutionRepository` | `mlops_workflows/` | Mensagem, registro e interface |
| `BloodCellsPipelineBuilder`, `BloodCellsSettings` | `mlops_workflows/pipelines/blood_cells.py` | Detectar → desenhar + contar |

## Filas

Quorum e duráveis, cada uma com a sua DLQ (`<fila>.dead-letter`), declaradas por `declare_work_queue`:

| Fila | Mensagem | Publica | Consome |
|---|---|---|---|
| `events` | `SerializedEvent` | sensor (`worker.submit`) | Worker 1 |
| `executions` | `{"execution_id"}` | Worker 1 (com confirmação) | Worker 2 |

## Comandos

```bash
uv sync --extra worker --extra api
# RabbitMQ e MongoDB (Docker)
docker run -d --name rabbitmq --restart unless-stopped -p 5672:5672 -p 15672:15672 rabbitmq:4-management
docker run -d --name mongo -p 27017:27017 mongo:8
# um terminal para cada
uv run python -m api
uv run python -m worker.preparation
uv run python -m worker.execution --data-dir data
# cadastrar o pipeline (corpo na página da API), publicar um evento e consultar
uv run python -m worker.submit --pipeline-id blood-cells --image foto.jpg --shop shop01 --sensor cam01
curl http://127.0.0.1:8000/executions/<execution_id>   # o id aparece no log do Worker 1
```

- `data/outputs/<shop>/<sensor>/<execution_id>/` guarda as saídas.
- `--amqp-url` (padrão `amqp://guest:guest@localhost:5672/%2F`) e `--api-url` (padrão `http://127.0.0.1:8000`) mudam os endereços.
- Painel do RabbitMQ: http://localhost:15672 (`guest`/`guest`).
- Teste com o broker real: `RABBITMQ_URL=amqp://guest:guest@localhost:5672/%2F uv run python -m pytest -m real_broker tests/integration/worker/test_real_broker.py`. Exige o RabbitMQ rodando e sai do sandbox.

## Teste manual de ponta a ponta (15/12/2026)

**Verificado**, com os comandos acima, fora do sandbox: API sobre o MongoDB `mongo:8` (banco `mlops_workflows_e2e`), RabbitMQ 4.4.1, os dois workers e o YOLO ONNX real (`best.onnx`, `BloodImage_00236.jpg`).

- Cadastro `POST /pipelines` → 201. O evento foi publicado com `worker.submit`. O Worker 1 leu o pipeline, criou o registro e o enfileirou. O Worker 2 executou e gravou `succeeded` com as 3 saídas (`detections.json`, `annotated.png`, `counts.json`). Entre a criação do registro e o fim da execução, cerca de 0,2 s.
- Primeira execução: **rótulos trocados**, porque o cadastro informava `class_names` numa ordem diferente da do modelo (o erro vinha do exemplo da [API](api.md#comandos)).
- Cadastro substituído (`PUT`, 200) sem `class_names`, com os nomes lidos dos metadados do ONNX: **17 detecções (15 RBC, 1 WBC, 1 Platelets)**, iguais às das validações anteriores; imagem conferida.
- Depois disso, o detector passou a recusar um `class_names` diferente dos metadados ([ADR 023](../adr/023-yolo-class-names-checked-against-metadata.md)), e os endpoints da API passaram a `def`.
- **Repetição (verificada)**, com os mesmos serviços reais:
  - cadastro com a ordem errada → `failed`, com `ValueError: class_names ['Platelets', 'RBC', 'WBC'] do not match the model metadata ['RBC', 'WBC', 'Platelets']: names and order must be the same.` e sem saídas;
  - cadastro sem `class_names` → `succeeded`, 17 detecções (15 RBC, 1 WBC, 1 Platelets);
  - `PATCH` com campo extra → 422.

  As evidências estão em `outputs/e2e/2026-12-15-two-workers-rerun/`, e o banco de teste foi removido de novo.
- **Evidências** (fora do Git, com `SHA256SUMS`): `outputs/e2e/2026-12-15-two-workers-manual/`, com as saídas das duas execuções, os logs dos três serviços e a cópia do banco de teste. O banco `mlops_workflows_e2e` foi removido depois da cópia; só ele.

## Testes

- `tests/unit/worker/test_preparation_handler.py`: tabela do Worker 1, cópia da configuração, falha na publicação.
- `tests/integration/worker/test_execution_handler.py`: tabela do Worker 2 com o pipeline real e detector simulado.
- `tests/integration/worker/test_two_workers_flow.py`: evento → Worker 1 → fila (lista) → Worker 2 → registro `succeeded`, tudo pela API em processo.
- `tests/unit/worker/test_api_client.py`, `test_rabbitmq.py` e `test_pipeline_factory.py`.
- `tests/integration/worker/test_real_broker.py` (`real_broker`), **verificado em 14/12/2026 com o RabbitMQ 4.4.1**:
  - o fluxo pelas duas filas reais;
  - 4 entregas com `RETRY`;
  - DLQ imediata;
  - publicação para fila inexistente recusada em modo de confirmação.

## Limitações

- **Registro sem publicação:** se o Worker 1 cai entre gravar e publicar, o registro fica `queued`, e a nova entrega cria outro id ([ADR 022](../adr/022-two-workers-crud-api.md#consequências-e-limitações)).
- **Execução presa em `running`:** acontece se o worker cai no meio, se a falha não pôde ser gravada ou se a resposta do `try_start` se perdeu na rede (pendência).
- O modelo ONNX é carregado a cada execução.
- O `PreparationHandler` depende da classe concreta `HttpPipelineRepository`, só de leitura, e não de uma interface. Isso foi mantido por decisão do usuário em 15/12/2026: uma interface só teria uma implementação hoje.
- Um `class_names` fora da ordem do modelo é aceito no cadastro (201) e falha na execução ([ADR 023](../adr/023-yolo-class-names-checked-against-metadata.md)).
- Pipeline de pessoas não implementado (modelo a escolher).
- O `BlockingConnection` do pika está obsoleto (sai no pika 2.0).
