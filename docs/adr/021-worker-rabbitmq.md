---
type: ADR
title: "ADR 021 — Worker com RabbitMQ: mensagem, idempotência, novas tentativas e DLQ"
description: O worker consome mensagens com só o execution_id, lê a execução por interfaces de repositório, inicia por try_start (idempotência), tenta de novo só antes do início e manda o resto para a DLQ; repositórios locais em JSON até o MongoDB; remove o esqueleto PipelineSelector.
tags:
- adr
- worker
- rabbitmq
- architecture
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-11T13:19:07-03:00"
evidence_basis: [approved, verified]
---

# ADR 021 — Worker com RabbitMQ: mensagem, idempotência, novas tentativas e DLQ

- **Status:** Aceito. Aprovado pelo usuário em 10 e 11/12/2026 ([plano](../plans/2026-12-10-plan-worker-api-database.md), VISRES-310). Implementado e testado na branch `feature/worker`; verificado com um RabbitMQ 4.4.1 real em 11/12/2026 (veja a atualização no fim).
- **Depende de:** [ADR 019](019-pipeline-definition-and-execution.md) (`Execution`, `PipelineBuilder`) e [ADR 020](020-reference-serialization.md) (evento gravado).
- **Afeta:** [ADR 001](001-workflow-architecture.md) (o `PipelineSelector` sai); [contratos](../references/contracts.md); [worker](../references/worker.md).

## Contexto

- A biblioteca será usada por um worker que consome e produz mensagens no RabbitMQ; depois virão o MongoDB (VISRES-306) e a API com FastAPI (VISRES-376). O usuário, seguindo o líder, começou pelo worker.
- O RabbitMQ entrega cada mensagem **pelo menos uma vez**: a mesma mensagem pode chegar duas vezes.

## Decisão

1. **Mensagem** (`ExecutionMessage`, na biblioteca): JSON com **só o `execution_id`**. O armazenamento é a única fonte do evento e da cópia da configuração. O mesmo id é usado na mensagem, no registro, no diretório de saída e no resultado publicado; o worker nunca gera outro.
2. **Interfaces de repositório** na biblioteca: `PipelineRepository` (já existia) e `ExecutionRepository` (`create`, `get`, `try_start`, `mark_succeeded`, `mark_failed`), com o `ExecutionRecord` (status `queued` → `running` → `succeeded`/`failed`, horários com fuso, saídas, erro, `pipeline_config`). O worker não conhece o armazenamento.
3. **Implementações locais**, até o MongoDB: `JsonFileExecutionRepository` (um JSON por execução; `try_start` cria um marcador com `O_CREAT | O_EXCL`; regravação por arquivo temporário e `os.replace`) e `InMemoryPipelineRepository` (builders criados na inicialização a partir de um catálogo JSON).
4. **`ExecutionHandler.handle(execution_id) -> Outcome`** (`worker/`), sem RabbitMQ. A fronteira entre tentar de novo e desistir é o `try_start`:

| Situação | Outcome | No RabbitMQ |
|---|---|---|
| `try_start` falha por infraestrutura (antes de rodar) | `RETRY` | `basic_reject(requeue=True)` |
| id desconhecido ou inválido; mensagem ilegível | `DEAD_LETTER` | `basic_reject(requeue=False)` |
| `try_start` devolve `False` (outra entrega já iniciou) | `ACK` | `basic_ack` |
| falha depois do início (pipeline, builder, pipeline inexistente) | `DEAD_LETTER`, execução `failed` e publicada | `basic_reject(requeue=False)` |
| sucesso, mas falha ao gravar ou publicar o resultado | `DEAD_LETTER` | `basic_reject(requeue=False)` |
| sucesso | `ACK`, execução `succeeded` e publicada | `basic_ack` |

5. **Filas** (quorum, duráveis): `executions` com `x-delivery-limit: 3` e dead-letter para `executions.dead-letter` pelo exchange padrão; `execution-results` recebe o registro final (sucesso ou falha).
6. **Cliente `pika`** (`BlockingConnection`), dependência opcional `worker`. Cada mensagem roda numa thread; publicar e confirmar voltam à thread da conexão com `add_callback_threadsafe`, para não bloquear o heartbeat; `prefetch_count=1`.
7. **Cópia da configuração:** gravada no registro pela submissão; o worker monta os builders na inicialização com o catálogo local. O modelo de parâmetros por builder fica para a tarefa do Banco de Dados.
8. **O esqueleto `PipelineSelector` sai de `domain.py`:** o `ExecutionHandler` cumpre o papel dele. `domain.py` ganha `PipelineNotFoundError`.
9. **`BloodCellsPipelineBuilder`** passa para a biblioteca (`mlops_workflows/pipelines/`); antes só existia nos testes. O pipeline de pessoas fica de fora até o modelo ser escolhido.

## Alternativas

| Alternativa | Por que não |
|---|---|
| Mensagem com o evento inteiro | Duas fontes da verdade; a configuração copiada ficaria na fila |
| Contador de tentativas no worker (cabeçalho e republicação) | O limite de entregas da fila quorum faz isso no broker |
| `basic_nack(requeue=True)` para tentar de novo | Desde o RabbitMQ 4.3 o `nack` não conta para o limite de entregas; a documentação recomenda `basic_reject` |
| `aio-pika` | Traz async para um código todo síncrono |
| Tentar de novo qualquer falha | Uma nova entrega depois do início encontraria a execução `running` e seria descartada; erro de modelo se repetiria |

## Consequências e limitações

- **Idempotência local só para um worker:** o marcador e a atualização do registro não são uma operação única. Com o MongoDB, `try_start` será uma atualização condicional.
- **Execução interrompida no meio** (worker encerrado, ou falha ao registrar a falha) fica `running`. Pendência registrada; o teste `test_a_failure_that_cannot_be_recorded_stays_running` documenta o caso.
- **O `BlockingConnection` está obsoleto já no pika 1.5.1** (aviso `DeprecationWarning`; sai no pika 2.0). O substituto, `pika.Connection`, roda o laço de E/S numa thread própria e dispensa a thread manual e o `add_callback_threadsafe`. Migração fica como tarefa futura.
- **Testes:** handler com o pipeline real e detector simulado (`tests/integration/worker/test_execution_handler.py`); repositórios locais; catálogo; adaptador com canal e conexão falsos; `tests/integration/worker/test_real_broker.py` com o marcador `real_broker`, pulado sem `RABBITMQ_URL`.

## Atualização de 11/12/2026: verificado com RabbitMQ real

RabbitMQ **4.4.1** em Docker (`rabbitmq:4-management`), na máquina do usuário. Os 3 testes `real_broker` passaram:

- a mensagem é consumida, o pipeline roda e o registro `succeeded` chega em `execution-results`;
- **`x-delivery-limit: 3` com `basic_reject(requeue=True)` entrega 4 vezes no total** (a original e 3 novas tentativas) e depois manda para a DLQ;
- `basic_reject(requeue=False)` manda para a DLQ na primeira entrega;
- o dead-letter pelo exchange padrão funciona.

Uma sondagem à parte, com filas temporárias, confirmou que **`basic_nack(requeue=True)` não conta para o limite**: a mensagem foi entregue 12 vezes, até o teto do script, sem ir para a DLQ. Isso confirma a escolha do `basic_reject`.

## Atualização de 14/12/2026: dois workers (ADR 022)

Continuam valendo:

- a mensagem só com o `execution_id`;
- o `try_start` como fronteira;
- a tabela de `Outcome`, sem as linhas da publicação do resultado;
- as filas quorum com `x-delivery-limit` e DLQ;
- a thread por mensagem.

O que mudou:

- **Fila `execution-results` e `ResultPublisher` removidos:** o resultado fica no registro (`GET /executions/{id}`).
- **`worker/submit.py`** agora publica um evento na fila `events`. Quem grava o registro e publica o id é o Worker 1 (preparação).
- **Catálogo local removido** (`worker/pipeline_catalog.py`, `InMemoryPipelineRepository`): o worker de execução cria o builder a partir da cópia `pipeline_config` do registro (`worker/pipeline_factory.py`).
- **Registros pela API:** o `HttpExecutionRepository` implementa o `ExecutionRepository`. O `JsonFileExecutionRepository` continua nos testes e como implementação local.
- **`mark_failed` aceita `queued`**, para o Worker 1 marcar um pedido não publicado.
- **Entradas:** `python -m worker` virou `python -m worker.execution`; o consumidor recebe `handle(body) -> Outcome` e serve aos dois workers.

Veja o [ADR 022](022-two-workers-crud-api.md).
