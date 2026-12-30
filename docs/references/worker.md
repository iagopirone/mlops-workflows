---
type: Reference
title: Workers (RabbitMQ)
description: Os dois workers — preparação (evento → registro queued → execution_id) e execução (pipeline → registro final) —, as duas filas, os resultados possíveis, o acesso pelas APIs (Worker 1: Pipeline e Execution API; Worker 2: só Execution API), comandos e limitações.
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

> **Atualização de 17/12/2026 ([ADR 025](../adr/025-declarative-pipeline-definitions.md)):** o Worker 1 copia a **definição inteira** (`ExecutionRecord.pipeline`), e o Worker 2 monta o pipeline com `build_pipeline` a partir dela. O `create_builder` e o `BloodCellsPipelineBuilder` saíram. O `ExecutionHandler` recebe `pipeline_factory` (antes `builder_factory`). As filas e os `Outcome` não mudaram.
>
> **Atualização de 16/12/2026 ([ADR 024](../adr/024-separate-pipeline-and-execution-apis.md)):** a API foi separada em **Pipeline API** (8001) e **Execution API** (8002). O Worker 1 fala com as duas e o Worker 2 só com a Execution API. O `--api-url` deu lugar a `--pipeline-api-url` (só no Worker 1) e `--execution-api-url`, e as flags passaram a ler variáveis de ambiente. Os handlers, as filas e os `Outcome` não mudaram.

Decisões no [ADR 024](../adr/024-separate-pipeline-and-execution-apis.md) (duas APIs), no [ADR 022](../adr/022-two-workers-crud-api.md) (dois workers, desde 14/12/2026), no [ADR 021](../adr/021-worker-rabbitmq.md) (idempotência, novas tentativas e DLQ) e no [ADR 020](../adr/020-reference-serialization.md) (serialização). Diagrama: [dois workers e API](../diagrams/two-workers-architecture.md). Endpoints: [API](api.md).

## Fluxo

1. Um evento (`SerializedEvent` em JSON) chega à fila **`events`** (hoje por `python -m worker.submit`).
2. **Worker 1 (preparação)**, `PreparationHandler.handle(body)`:
   - lê o cadastro do pipeline pela **Pipeline API** (`GET /pipelines/{id}`) e recusa pipeline inexistente ou inativo;
   - gera o `execution_id` e grava o `ExecutionRecord` `queued` pela **Execution API** (`POST /executions`), com o evento e uma **cópia** da definição (`pipeline`). O registro recusa uma cópia de outro pipeline ou um `sensor_data` de tipo diferente do esperado, e o evento vai para o `DEAD_LETTER`;
   - publica `{"execution_id": ...}` na fila **`executions`**, com confirmação do broker, e só então confirma o evento.
3. **Worker 2 (execução)**, `ExecutionHandler.handle_message(body)`:
   - chama `try_start` (`PATCH status=running`) e lê o registro;
   - cria a `Execution` com o mesmo id;
   - monta o pipeline com `build_pipeline(record.pipeline, execution)`, que abre o modelo, e roda com o `WorkflowRunner`. As saídas ficam em `<step>.<arquivo>` ([definição e execuções](execution.md)).
4. O Worker 2 grava o resultado (`succeeded` com as saídas, ou `failed` com o erro) pela Execution API e confirma ou rejeita a mensagem conforme o `Outcome`.
5. **O resultado é o registro:** `GET /executions/{id}` na Execution API. Não há fila de resultados.

Os dois workers só acessam os dados pelas APIs; nenhum fala com o MongoDB. O Worker 2 só conhece a Execution API: ele lê a definição da cópia gravada no registro, não do cadastro.

## Resultados (`Outcome`)

| Worker | Situação | Outcome |
|---|---|---|
| 1 | Evento ilegível; pipeline inexistente ou inativo; evento incompatível com a definição; registro recusado pela API (409/422) | `DEAD_LETTER` |
| 1 | Leitura do pipeline com 422 (cadastro guardado que não valida mais, como um documento antigo) ou com registro inválido na resposta (desde 17/12/2026; antes era `RETRY`) | `DEAD_LETTER` |
| 1 | API indisponível ou erro 5xx antes de gravar | `RETRY` |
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
| `HttpExecutionRepository`, `HttpPipelineRepository` | `worker/api_client.py` | Registros pelas APIs (`httpx`), cada um com o cliente do seu serviço (o endereço é o `base_url` do cliente injetado); erros HTTP traduzidos para as exceções do contrato |
| `build_pipeline`, `FACTORIES` | `worker/pipeline_factory.py` | `Pipeline` a partir da cópia da definição, com uma fábrica por tipo de componente |
| `ExecutionPublisher`, `RabbitMqExecutionPublisher` | `worker/execution_publisher.py`, `worker/rabbitmq.py` | Publicação na fila `executions` pela thread da conexão |
| `RabbitMqConsumer`, `declare_work_queue`, `settle` | `worker/rabbitmq.py` | Consumidor genérico `handle(body) -> Outcome`, filas e ack/reject |
| Entradas | `worker/preparation.py`, `worker/execution.py`, `worker/submit.py` | Iniciar cada worker (com `parse_args`, que liga cada cliente ao endereço do seu serviço); publicar um evento |
| `common_arguments`, `amqp_url_argument`, `consume` | `worker/connection.py` | Flags comuns (`--amqp-url`, `--execution-api-url`) e laço de consumo |
| `ExecutionMessage`, `ExecutionRecord`, `ExecutionRepository` | `mlops_workflows/` | Mensagem, registro e interface |
| `PipelineRecord`, specs dos componentes | `mlops_workflows/repositories/pipeline_record.py`, `mlops_workflows/pipelines/component_specs.py` | Definição declarativa copiada para o registro |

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
uv run python -m api.pipelines            # Pipeline API, 8001
uv run python -m api.executions           # Execution API, 8002
uv run python -m worker.preparation       # as duas APIs
uv run python -m worker.execution --data-dir data   # só a Execution API
# cadastrar o pipeline (corpo na página da API), publicar um evento e consultar
uv run python -m worker.submit --pipeline-id blood-cells --image foto.jpg --shop shop01 --sensor cam01
curl http://127.0.0.1:8002/executions/<execution_id>   # o id aparece no log do Worker 1
```

- `data/outputs/<shop>/<sensor>/<execution_id>/` guarda as saídas.
- Endereços (flag, variável de ambiente, padrão):

  | Flag | Variável | Padrão | Worker |
  |---|---|---|---|
  | `--amqp-url` | `RABBITMQ_URL` | `amqp://guest:guest@localhost:5672/%2F` | 1, 2 e `submit` |
  | `--pipeline-api-url` | `PIPELINE_API_URL` | `http://127.0.0.1:8001` | só o 1 |
  | `--execution-api-url` | `EXECUTION_API_URL` | `http://127.0.0.1:8002` | 1 e 2 |
  | `--data-dir` | `DATA_DIR` | obrigatório sem a variável | só o 2 |
  | `--max-parallel-steps` | `MAX_PARALLEL_STEPS` | `4` (`DEFAULT_MAX_WORKERS`); `1` executa uma etapa por vez | só o 2 ([ADR 026](../adr/026-parallel-step-execution.md)) |

- Com Docker Compose, veja a [implantação](deployment.md).
- Painel do RabbitMQ: http://localhost:15672 (`guest`/`guest`).
- Teste com o broker real: `RABBITMQ_URL=amqp://guest:guest@localhost:5672/%2F uv run python -m pytest -m real_broker tests/integration/worker/test_real_broker.py`. Exige o RabbitMQ rodando e sai do sandbox.

## Teste manual com pipelines declarativos (17/12/2026)

**Verificado**, fora do sandbox, com os serviços e o YOLO reais ([ADR 025](../adr/025-declarative-pipeline-definitions.md#verificação-17122026)):

- **Processos locais** (banco novo `mlops_workflows_declarative_e2e`): 7 pipelines cadastrados só por JSON, todos `succeeded`.

  | Pipeline | Etapas | Resultado |
  |---|---|---|
  | `detection-only` | detect | 17 detecções |
  | `detection-and-count` | detect, count | 15 RBC, 1 WBC, 1 Platelets |
  | `blood-cells` | detect, visualize, count | igual, mais a imagem anotada |
  | `blood-cells-strict` | o mesmo, com `confidence_threshold: 0.5` | 10 detecções (8 RBC, 1 WBC, 1 Platelets) |
  | `two-counts` | detect, `count_all`, `count_rbc` | `count_rbc`: 15 RBC, exclui 1 WBC e 1 Platelets |
  | `two-detectors` | `detect_loose`, `detect_strict` (0,5) e uma contagem para cada | 17 e 10; as 10 são exatamente as de confiança > 0,5 entre as 17 |
  | `blood-cells-reversed` | count, visualize, detect (ordem invertida) | igual ao `blood-cells` |

  - Com o limiar padrão, o `detect.detections.json` tem conteúdo idêntico ao `detections.json` de 16/12/2026.
  - Um cadastro com `count` lendo `visualize.detections` foi recusado com 422.
  - O Worker 2 só chamou a `:8002`.
- **Docker Compose** (banco novo `mlops_workflows_declarative_compose`): 3 pipelines `succeeded`, detecções idênticas às de 16/12. O `worker-execution` só chamou `execution-api:8002`.
- Evidências fora do Git, com `SHA256SUMS` e os scripts usados: `outputs/e2e/2026-12-17-declarative-pipelines-manual/` e `outputs/e2e/2026-12-17-declarative-pipelines-compose/`. Depois de conferidos com os dumps, os dois bancos de teste foram removidos, com autorização. Os bancos anteriores e o volume foram mantidos.

## Teste manual de ponta a ponta com as duas APIs (16/12/2026)

**Verificado**, fora do sandbox, com os serviços e o YOLO reais ([ADR 024](../adr/024-separate-pipeline-and-execution-apis.md#verificação-16122026)):

- **Processos locais**, com os comandos acima: as duas APIs, os dois workers, o RabbitMQ 4.4.1, o `mongo:8` (banco `mlops_workflows_e2e`) e o `best.onnx`.
  - Resultado `succeeded`: 17 detecções (15 RBC, 1 WBC, 1 Platelets), imagem conferida.
  - Pelos logs, o Worker 1 chamou `GET :8001/pipelines/blood-cells` e `POST :8002/executions`, e o Worker 2 só a `:8002`.
- **Docker Compose**, os seis serviços ([implantação](deployment.md)): `succeeded`, com o `detections.json` idêntico byte a byte ao da execução local. O `worker-execution` só chamou `execution-api:8002`.
- As evidências ficam fora do Git, em `outputs/e2e/2026-12-16-split-apis-manual/` e `outputs/e2e/2026-12-16-split-apis-compose/`. O banco `mlops_workflows_e2e` e o volume `mlops-workflows_mongo-data` foram mantidos.

## Teste manual de ponta a ponta (15/12/2026)

**Verificado**, com a API única de antes do [ADR 024](../adr/024-separate-pipeline-and-execution-apis.md) (`python -m api`, porta 8000), fora do sandbox. Repetido com as duas APIs em 16/12/2026 (seção acima). API sobre o MongoDB `mongo:8` (banco `mlops_workflows_e2e`), RabbitMQ 4.4.1, os dois workers e o YOLO ONNX real (`best.onnx`, `BloodImage_00236.jpg`).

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

- `tests/unit/worker/test_preparation_handler.py`: tabela do Worker 1, cópia da definição, falha na publicação, e `DEAD_LETTER` para uma definição de outro pipeline, um `sensor_data` de texto, um 422 na leitura do pipeline e uma resposta com registro inválido. Os erros 500, 502 e 503 continuam em `RETRY`.
- `tests/integration/worker/test_execution_handler.py`: tabela do Worker 2 com o pipeline real e detector simulado (`partial(build_pipeline, factories=...)`). Um `class_names` errado termina `failed` e deixa o diretório da execução vazio.
- `tests/integration/worker/test_two_workers_flow.py`: evento → Worker 1 → fila (lista) → Worker 2 → registro `succeeded`, pelas duas APIs em processo (fixture `local_apis`); o Worker 2 recebe só o cliente da Execution API.
- `tests/unit/worker/test_api_client.py` (inclusive um repositório apontado para o serviço errado → não encontrado), `test_rabbitmq.py` e `test_pipeline_factory.py`.
- `tests/unit/worker/test_entry_points.py` (16/12/2026): o Worker 1 tem as duas URLs, o Worker 2 só a da Execution API (e recusa `--pipeline-api-url`), os padrões vêm das variáveis, e as flags têm precedência.
- `tests/integration/worker/test_real_broker.py` (`real_broker`), **verificado em 14/12/2026 com o RabbitMQ 4.4.1** e de novo em 16/12/2026, depois da separação das APIs (4 passed):
  - o fluxo pelas duas filas reais;
  - 4 entregas com `RETRY`;
  - DLQ imediata;
  - publicação para fila inexistente recusada em modo de confirmação.

## Limitações

- **Registro sem publicação:** se o Worker 1 cai entre gravar e publicar, o registro fica `queued`, e a nova entrega cria outro id ([ADR 022](../adr/022-two-workers-crud-api.md#consequências-e-limitações)).
- **Execução presa em `running`:** acontece se o worker cai no meio, se a falha não pôde ser gravada ou se a resposta do `try_start` se perdeu na rede (pendência).
- O modelo ONNX é carregado a cada execução, uma vez por etapa de detecção, e todos os componentes são criados antes de executar. O limite de 20 etapas por pipeline mitiga parcialmente, mas não garante memória suficiente para qualquer combinação; cache e gerenciamento de recursos estão fora do escopo.
- **Caminhos sem restrição:** o Worker 2 abre o `model_path` do cadastro e a imagem do evento onde quer que apontem, desde que consiga ler. Antes de permitir acesso não confiável às APIs ou à fila `events`, é preciso restringi-los a pastas configuradas ([ADR 025](../adr/025-declarative-pipeline-definitions.md#consequências-e-limitações)).
- **Execuções antigas** (com `pipeline_config`) ainda na fila: a Execution API recusa o `PATCH` com 422 antes de escrever, e o Worker 2 manda a mensagem para o `DEAD_LETTER`. O registro fica `queued`, nunca `running`. Até a correção de 17/12/2026, ele ficava preso em `running` ([ADR 025, atualização](../adr/025-declarative-pipeline-definitions.md#atualização-de-17122026-auditoria-de-testes)). Precisa ser descartado ou recriado à mão.
- Uma falha na construção do pipeline deixa o diretório da execução vazio ([ADR 025](../adr/025-declarative-pipeline-definitions.md#consequências-e-limitações)).
- Specs sem versão: a cópia de cada execução é revalidada contra as specs de hoje. Uma mudança incompatível (remover um tipo, renomear um campo, acrescentar um campo obrigatório) deixa ilegíveis as execuções da fila **e** as já terminadas que usam aquele componente.
- O `PreparationHandler` depende da classe concreta `HttpPipelineRepository`, só de leitura, e não de uma interface. Isso foi mantido por decisão do usuário em 15/12/2026: uma interface só teria uma implementação hoje.
- Um `class_names` fora da ordem do modelo é aceito no cadastro (201) e falha na execução ([ADR 023](../adr/023-yolo-class-names-checked-against-metadata.md)).
- Pipeline de pessoas não implementado (modelo a escolher). Com um componente novo, ele seria só um cadastro.
- O `BlockingConnection` do pika está obsoleto (sai no pika 2.0).
