---
type: ADR
title: "ADR 022 — Dois workers, duas filas e API só de CRUD"
description: O worker é dividido em preparação (evento → registro queued → execution_id) e execução (o worker do ADR 021); a API FastAPI só expõe os repositórios, com MongoDB; o resultado fica no registro, sem terceira fila; o repositório de pipelines passa a guardar o cadastro e o builder vem da cópia no registro.
tags:
- adr
- worker
- api
- mongodb
- rabbitmq
- architecture
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-14T22:18:17-03:00"
evidence_basis: [approved, verified, hypothesis]
---

# ADR 022 — Dois workers, duas filas e API só de CRUD

- **Status:** Aceito. Requisito do líder trazido pelo usuário em 14/12/2026; plano e decisões aprovados pelo usuário no mesmo dia ([plano](../plans/2026-12-14-plan-two-workers-api.md)). Implementado na branch `feature/dois-workers-api`.
- **Depende de:** [ADR 019](019-pipeline-definition-and-execution.md), [ADR 020](020-reference-serialization.md) e [ADR 021](021-worker-rabbitmq.md).
- **Altera:** o ADR 021 (fila de resultados, submissão e catálogo local) e o ADR 019 (`PipelineRepository` devolvendo um builder). Os dois ganharam seções de atualização.

## Contexto

- O líder pediu **dois workers**, **duas filas**, uma **API REST que só faz CRUD** e o **MongoDB**.
- O worker do ADR 021 já executava pedidos com `execution_id`. A preparação (gravar o registro e publicar o id) estava num script provisório, `worker/submit.py`, e o resultado ia para uma terceira fila (`execution-results`).
- Diretriz do usuário: **o menor aumento de complexidade**. Reaproveitar o que existe; nada de outbox, saga, CQRS ou abstrações para necessidades hipotéticas.

## Decisão

1. **Worker 1 — preparação** (`worker/preparation_handler.py`, `python -m worker.preparation`):
   - consome o `Event` (JSON de `SerializedEvent`) da fila `events`;
   - lê o cadastro do pipeline pela API e recusa pipeline inexistente ou inativo;
   - cria o `ExecutionRecord` `queued` pela API, com o evento e uma **cópia** da configuração;
   - publica `{"execution_id"}` na fila `executions` com **publisher confirms**.
2. **Worker 2 — execução:** o `ExecutionHandler` do ADR 021, com duas mudanças:
   - o builder é criado a partir de `record.pipeline_config` (decisão do usuário);
   - o publicador de resultados sai.

   `try_start`, a tabela de `Outcome`, ack/retry/DLQ e a thread por mensagem não mudam.
3. **Sem terceira fila funcional:** o resultado é o próprio registro (`GET /executions/{id}`). Saem `execution-results`, `ResultPublisher` e `result_queue`. As filas `events.dead-letter` e `executions.dead-letter` são só para inspeção.
4. **API** (`api/`, FastAPI):
   - CRUD de `/pipelines`, com `DELETE` = `active=false`;
   - `/executions` com `POST`, `GET` e `PATCH`, sem `DELETE`.

   A API não seleciona, não executa e não consome filas.
5. **`PATCH /executions/{id}` como atualização condicional:** o corpo é discriminado por `status` (`running`, `succeeded` com `outputs`, `failed` com `error`) e chama `try_start`, `mark_succeeded` ou `mark_failed`. A regra de transição fica no repositório; a API só a expõe. Um `409` no `running` quer dizer "já iniciado".
6. **Acesso aos dados só pela API:**
   - `HttpExecutionRepository` implementa o mesmo `ExecutionRepository`, então o `ExecutionHandler` não mudou de contrato;
   - o mapeamento HTTP → exceções preserva a tabela do ADR 021: 404 → não encontrado, 409/422 → `ValueError`, rede/5xx → erro genérico (nova tentativa).
7. **MongoDB** (`api/mongo.py`):
   - o documento é o JSON do registro, com `_id` = id;
   - `try_start` e as transições são `update_one` com filtro de status, atômicos, então valem para vários workers. **Hipótese até rodar os testes `real_mongo`** (em 14/12/2026 não havia MongoDB disponível).
8. **Repositório de pipelines substituído, não duplicado:**
   - o `PipelineRepository.get_by_id() -> PipelineBuilder` do ADR 019 perdeu o uso;
   - virou o repositório do **cadastro** (`PipelineRecord`: `pipeline_id`, `config`, `active`), com `create`, `get`, `list` e `update`, em `mlops_workflows/repositories/`;
   - `domain.py` e o `InMemoryPipelineRepository` saíram (há um fake em memória só nos testes).
9. **Validação do cadastro sem carregar modelo:** o `BloodCellsSettings` foi para a biblioteca (`mlops_workflows/pipelines/blood_cells.py`), e `PIPELINE_SETTINGS` (`registry.py`) liga cada `pipeline_id` ao modelo de parâmetros. A API recusa um id sem builder (409) e parâmetros inválidos (422).
10. **`mark_failed` também aceita `queued`:** o Worker 1 marca como falha um pedido que não conseguiu publicar. Essa é a única regra nova no `ExecutionRepository`.
11. **Corpo lido como JSON bruto:** o FastAPI valida o corpo no modo Python, em que os modelos estritos recusam datas e enums em texto (`422`, verificado em 14/12/2026). A API usa `model_validate_json` e `model_dump_json`, e o cliente também.

## Alternativas

| Alternativa | Por que não |
|---|---|
| Manter a fila `execution-results` | Terceira fila funcional sem consumidor; o registro já guarda o resultado |
| Worker 2 monta os builders na inicialização, com `GET /pipelines` | Não exige mudar o handler, mas a cópia continuaria só gravada, e um pipeline novo exigiria reiniciar o worker |
| Endpoints de ação (`/executions/{id}/start`) | Fogem do CRUD pedido; o `PATCH` de status expressa o mesmo com um recurso só |
| Transactional outbox entre o registro e a publicação | Pedido explícito do usuário: documentar a limitação, sem infraestrutura nova |
| `mongomock` nos testes | Mais uma dependência, sem reproduzir o comportamento real; os testes com Mongo usam um servidor real (`real_mongo`) |
| `urllib` em vez de `httpx` | O `TestClient` do FastAPI já é um `httpx.Client`; com ele, workers e API são testados juntos sem servidor |

## Princípios e trade-offs

- **DIP/LSP:** o handler depende do `ExecutionRepository`; JSON, HTTP e Mongo cumprem o mesmo contrato e são trocáveis sem mudar o handler.
- **ISP/YAGNI:** o `HttpPipelineRepository` só tem `get`, que é o que o Worker 1 usa. A interface de pipelines não ganhou `deactivate`, que é um `update`.
- **KISS:** um consumidor genérico (`handle(body) -> Outcome`) serve aos dois workers; o publicador "pela thread da conexão" do ADR 021 foi reaproveitado para a fila `executions`.
- **Custo aceito:** o modelo ONNX é carregado a cada execução, porque o builder é criado da cópia. Cache só se for medido como problema.

## Consequências e limitações

- **Registro sem publicação.** Se o Worker 1 cai entre criar o registro e publicar, o registro fica `queued` para sempre, e a nova entrega cria outro id. Quando a falha de publicação é detectada (exceção, confirmação negada), o registro vira `failed` e a mensagem volta à fila. Limitação aceita pelo usuário.
- **Resposta do `try_start` perdida na rede:** o registro fica `running`, e a nova entrega recebe 409 e é confirmada. Isso se soma à pendência "execução interrompida fica `running`".
- **Sem autenticação na API.**
- O `BlockingConnection` continua obsoleto (ADR 021).
- O `TestClient` do Starlette 1.10 avisa que o `httpx` está obsoleto para ele (sugere `httpx2`). Os testes passam; a troca fica para quando o aviso virar erro.

## Atualização de 15/12/2026

Decisões do usuário depois da revisão da branch:

1. **Endpoints síncronos:** os quatro endpoints com corpo passam de `async` para `def`, e o corpo bruto é lido por uma dependência assíncrona (`raw_body`). Motivo: o `pymongo` é síncrono e, chamado dentro de um `async def`, travava o laço de eventos a cada acesso ao banco; num `def`, o FastAPI roda o endpoint numa thread separada. A leitura com `model_validate_json` não mudou. Alternativas descartadas: `run_in_threadpool` em cada chamada, que é mais verboso, e um driver assíncrono, que seria dependência nova.
2. **Mapas sincronizados por teste:** `PIPELINE_SETTINGS` (API) e `FACTORIES` (Worker 2) continuam separados, para a API não depender do código que cria o detector. Um teste confere que as chaves coincidem.
3. **Mantidos, como limitações registradas na [API](../references/api.md#limitações) e no [worker](../references/worker.md#limitações):** qualquer `ValueError` → 409; o `PreparationHandler` depende da classe concreta `HttpPipelineRepository`; a API importa o `onnxruntime` pela cadeia do `YoloDetectorConfig`.
4. O `BloodCellsSettings` sem `strict=True` é anterior à branch e não foi alterado.

## Atualização de 16/12/2026 (ADR 024)

O [ADR 024](024-separate-pipeline-and-execution-apis.md) dividiu a API deste ADR em dois serviços: a **Pipeline API** (`python -m api.pipelines`, 8001, coleção `pipelines`) e a **Execution API** (`python -m api.executions`, 8002, coleção `executions`).

- Os itens 4 e 6 continuam valendo **por serviço**: os endpoints, os corpos, o `PATCH` condicional e o mapeamento HTTP → exceções são os mesmos.
- O Worker 1 usa as duas APIs, e o Worker 2 só a Execution API.
- O `--api-url` deu lugar a `--pipeline-api-url` e `--execution-api-url`.
- `api/app.py`, `api/mongo.py` e `api/__main__.py` foram removidos.

O restante deste ADR não mudou.

## Atualização de 17/12/2026 (ADR 025)

- **O cadastro mudou de formato:** o `PipelineRecord` perdeu o `config` e ganhou `steps`, a definição declarativa do pipeline, validada inteira antes de gravar.
- **A cópia na execução mudou:** o `ExecutionRecord.pipeline_config: dict` virou `pipeline: PipelineRecord`, a cópia inteira da definição. O registro recusa um `pipeline_id` do evento diferente do da cópia.
- **O builder não vem mais de `create_builder`:** `PIPELINE_SETTINGS`, `create_builder` e o `BloodCellsPipelineBuilder` foram removidos. O Worker 2 usa `build_pipeline` com fábricas por **tipo de componente**, e a sincronia entre os dois mapas agora é entre as specs dos componentes e as fábricas.
- Os dois workers, as filas, a tabela de `Outcome` e o princípio "o Worker 2 só lê a cópia" não mudaram.

Veja o [ADR 025](025-declarative-pipeline-definitions.md).
