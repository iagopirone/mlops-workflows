---
type: Reference
title: Worker (RabbitMQ)
description: Como o worker consome pedidos do RabbitMQ, executa o pipeline e publica o resultado; peças, filas, resultados possíveis, catálogo local, comandos e limitações.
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

# Worker (RabbitMQ)

Decisões em [ADR 021](../adr/021-worker-rabbitmq.md) e [ADR 020](../adr/020-reference-serialization.md). Implementado em 11/12/2026 na `feature/worker` (VISRES-310). **Verificado** com testes sem broker e, em 11/12/2026, com um RabbitMQ 4.4.1 real em Docker (3 testes `real_broker` aprovados).

## Fluxo

1. Quem pede a execução (hoje `python -m worker.submit`; depois a API) grava o `ExecutionRecord` como `queued`, com o evento e uma cópia da configuração do pipeline, e **só então** publica `{"execution_id": ...}` na fila `executions`.
2. O worker recebe a mensagem e chama `ExecutionHandler.handle(execution_id)` numa thread.
3. O handler chama `try_start`, lê o evento, pega o builder pelo `pipeline_id`, cria a `Execution` com o mesmo id, monta e roda o pipeline com o `WorkflowRunner`.
4. Grava o resultado (`succeeded` com as saídas, ou `failed` com o erro) e publica o registro em `execution-results`.
5. Confirma ou rejeita a mensagem conforme o `Outcome` (tabela no [ADR 021](../adr/021-worker-rabbitmq.md#decisão)).

## Peças

| Peça | Onde | Papel |
|---|---|---|
| `ExecutionMessage` | `mlops_workflows/execution/execution_message.py` | Mensagem com só o `execution_id` |
| `ExecutionRecord`, `ExecutionStatus` | `mlops_workflows/repositories/execution_record.py` | Estado gravado de uma execução |
| `ExecutionRepository` | `mlops_workflows/repositories/execution_repository.py` | Interface do armazenamento das execuções |
| `JsonFileExecutionRepository` | `mlops_workflows/repositories/json_file_execution_repository.py` | Implementação local: um JSON por execução |
| `InMemoryPipelineRepository` | `mlops_workflows/repositories/in_memory_pipeline_repository.py` | Builders criados na inicialização |
| `BloodCellsPipelineBuilder` | `mlops_workflows/pipelines/blood_cells.py` | Detectar → desenhar + contar |
| `ExecutionHandler`, `Outcome` | `worker/execution_handler.py`, `worker/outcome.py` | Toda a lógica, sem RabbitMQ |
| Catálogo | `worker/pipeline_catalog.py` | Lê o JSON de pipelines e cria os builders |
| Adaptador RabbitMQ | `worker/rabbitmq.py` | Filas, decodificação, ack/reject, publicação |
| Entradas | `worker/__main__.py`, `worker/submit.py` | Iniciar o worker; pedir uma execução |

## Catálogo local

JSON com uma entrada por pipeline. Hoje só existe `blood-cells`:

```json
{
  "blood-cells": {
    "detector": {"model_path": "/caminho/best.onnx", "class_names": ["Platelets", "RBC", "WBC"]},
    "counted_classes": ["RBC", "WBC", "Platelets"]
  }
}
```

Um `pipeline_id` sem builder no código é recusado na inicialização; campos desconhecidos também.

## Comandos

```bash
uv sync --extra worker                       # instala o pika
uv run python -m worker --catalog pipelines.json --data-dir data
uv run python -m worker.submit --catalog pipelines.json --data-dir data \
    --pipeline-id blood-cells --image foto.jpg --shop shop01 --sensor cam01
```

- `data/executions/` guarda os registros; `data/outputs/<shop>/<sensor>/<execution_id>/` as saídas.
- O RabbitMQ padrão é `amqp://guest:guest@localhost:5672/%2F` (`--amqp-url` muda).
- RabbitMQ local: `docker run -d --name rabbitmq --restart unless-stopped -p 5672:5672 -p 15672:15672 rabbitmq:4-management` (painel em http://localhost:15672, `guest`/`guest`).
- Teste com broker real: `RABBITMQ_URL=amqp://guest:guest@localhost:5672/%2F uv run python -m pytest -m real_broker tests/integration/worker/test_real_broker.py`. Exige o RabbitMQ rodando e autorização, porque sai do sandbox.

## Limitações

- Idempotência local garantida só para **um worker** por diretório.
- Execução interrompida no meio fica `running` (pendência).
- Pipeline de pessoas não implementado (modelo a escolher).
- `x-delivery-limit: 3` dá **4 entregas no total** (1 + 3 novas tentativas) com `basic_reject`; com `basic_nack` a mensagem não iria para a DLQ (medido no RabbitMQ 4.4.1).
- O `BlockingConnection` do pika está obsoleto (sai no pika 2.0); migrar para `pika.Connection` é tarefa futura.
