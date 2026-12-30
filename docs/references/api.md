---
type: Reference
title: APIs REST (Pipeline API e Execution API)
description: Os dois serviços FastAPI — Pipeline API (cadastro de pipelines) e Execution API (registros de execução) — com endpoints, corpos, códigos de erro, repositórios MongoDB, configuração e comandos.
tags:
- api
- fastapi
- mongodb
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-14T22:18:17-03:00"
evidence_basis: [verified, hypothesis]
---

> **Atualização de 17/12/2026 ([ADR 025](../adr/025-declarative-pipeline-definitions.md)):** o cadastro passou a ser a **definição declarativa** do pipeline (`steps`), validada inteira antes de gravar. `PIPELINE_SETTINGS` saiu, o 409 "sem builder" deixou de existir (uma definição inválida recebe 422), o `DELETE` passou a revalidar o registro, e a Pipeline API não importa mais o OpenCV nem o ONNX. **Verificado** com 7 pipelines cadastrados por JSON e executados com o YOLO real ([worker](worker.md#teste-manual-com-pipelines-declarativos-17122026)).
>
> **Atualização de 16/12/2026 ([ADR 024](../adr/024-separate-pipeline-and-execution-apis.md)):** a API única do ADR 022 virou **dois serviços independentes**. Os endpoints, os corpos e os códigos de erro não mudaram; só foram divididos por recurso. `python -m api` não existe mais. **Verificado** com os serviços e o YOLO reais, por processos locais e pelo Docker Compose ([worker](worker.md#teste-manual-de-ponta-a-ponta-com-as-duas-apis-16122026), [implantação](deployment.md)).
>
> **Atualização de 15/12/2026:** os testes `real_mongo` passaram, e o fluxo completo foi testado à mão com o MongoDB, o RabbitMQ e o YOLO reais, ainda com a API única ([worker](worker.md#teste-manual-de-ponta-a-ponta-15122026)). O exemplo de cadastro foi corrigido (`class_names`).

# APIs REST (Pipeline API e Execution API)

Decisões no [ADR 022](../adr/022-two-workers-crud-api.md) (API só de CRUD) e no [ADR 024](../adr/024-separate-pipeline-and-execution-apis.md) (dois serviços). O fluxo com os workers está no [worker](worker.md); o Compose, na [implantação](deployment.md).

**Responsabilidade:** cada serviço lê e grava os registros de **um** repositório. Nenhum dos dois seleciona pipelines, executa workflows ou consome e publica mensagens.

| Serviço | Responsável por | Entrada | Porta padrão | Coleção | Quem chama |
|---|---|---|---|---|---|
| **Pipeline API** | Cadastro de pipelines | `python -m api.pipelines` | 8001 | `pipelines` | Worker 1; quem cadastra pipelines |
| **Execution API** | `ExecutionRecord`: criação, estado, saídas, erro | `python -m api.executions` | 8002 | `executions` | Worker 1 (criar), Worker 2 (estado e resultado); quem consulta resultados |

## Peças

| Peça | Onde | Papel |
|---|---|---|
| `create_pipeline_app(pipelines)` | `api/pipelines/app.py` | Pipeline API sobre o `PipelineRepository` injetado |
| `MongoPipelineRepository` | `api/pipelines/mongo.py` | Coleção `pipelines`; `_id` = `pipeline_id` |
| `create_execution_app(executions)` | `api/executions/app.py` | Execution API sobre o `ExecutionRepository` injetado; não conhece pipelines |
| `MongoExecutionRepository` | `api/executions/mongo.py` | Coleção `executions`; `_id` = `execution_id` |
| `RawBody`, `json_response`, `ConflictError`, `add_error_handlers`, `to_document`/`from_document`, `service_arguments` | `api/common.py` | Código comum: corpo bruto, respostas, erros → HTTP, documentos e configuração |
| Entradas | `api/pipelines/__main__.py`, `api/executions/__main__.py` | uvicorn + MongoDB, uma coleção cada |
| `PipelineRecord`, `PipelineRepository` | `mlops_workflows/repositories/` | Cadastro: `pipeline_id`, `steps` (definição declarativa), `active` ([definição e execuções](execution.md#definição-declarativa-pipelinerecord)) |
| Specs dos componentes | `mlops_workflows/pipelines/component_specs.py` | Tipos de componente aceitos, configuração e portas (só Pydantic) |
| `ExecutionRecord`, `ExecutionRepository` | `mlops_workflows/repositories/` | Execuções ([worker](worker.md)) |
| `StartExecution`, `SucceedExecution`, `FailExecution` | `mlops_workflows/repositories/execution_update.py` | Corpos do `PATCH`, compartilhados com o cliente HTTP |

## Pipeline API — endpoints

| Método e caminho | Faz | Respostas |
|---|---|---|
| `POST /pipelines` | Cadastra (`PipelineRecord`) | 201; 409 se o id existe; 422 se a definição é inválida |
| `GET /pipelines` | Lista todos, ativos ou não | 200 |
| `GET /pipelines/{id}` | Lê um | 200; 404 |
| `PUT /pipelines/{id}` | Substitui pela definição completa (o id do corpo deve ser o da URL) | 200; 404; 409; 422 (nada muda) |
| `DELETE /pipelines/{id}` | **Só desativa** (`active=false`); o histórico fica. Revalida o registro resultante | 200; 404; 422 se o registro guardado não for válido |

**Não existe `PATCH`** (decisão do usuário, 17/12/2026). Toda escrita valida o registro completo resultante, inclusive o grafo: nomes, tipos das entradas, fontes, dependências e ciclos. Uma definição pode ter de 1 a 20 etapas; acima disso, 422. Exemplos de 422: `type` desconhecido, campo a mais na configuração, `"count"` lendo `"visualize.annotated_image"` (tipo `image` onde se espera `detection`), uma fonte que nenhuma etapa grava, ciclo e nome de etapa repetido.

`/executions` não existe neste serviço (404, testado).

## Execution API — endpoints

| Método e caminho | Faz | Respostas |
|---|---|---|
| `POST /executions` | Cria uma execução `queued` (`ExecutionRecord`) | 201; 409 se o id existe ou o status não é `queued`; 422 |
| `GET /executions/{id}` | Lê o registro: é assim que se consulta o resultado | 200; 404 |
| `PATCH /executions/{id}` | Troca de status, discriminada por `status` (abaixo) | 200 com o registro; 404; 409; 422 |

Execuções não têm `DELETE`, e `/pipelines` não existe neste serviço (404, testado).

### `PATCH /executions/{id}`

| Corpo | Repositório | Permitido a partir de |
|---|---|---|
| `{"status": "running"}` | `try_start` | `queued` (senão **409**, que o worker lê como "já iniciada") |
| `{"status": "succeeded", "outputs": [{"type", "name", "location"}]}` | `mark_succeeded` | `running` |
| `{"status": "failed", "error": "..."}` | `mark_failed` | `queued` ou `running` |

A regra de transição fica no repositório; a API só a expõe como atualização de estado.

**Antes de qualquer escrita, o `PATCH` lê o registro** (desde 17/12/2026). Um registro inexistente dá 404, e um que não valida mais (formato antigo) dá **422, sem mudar nada**. Antes, o Mongo trocava o status sem ler o registro, e só a resposta falhava: uma execução antiga ficava presa em `running` ([ADR 025, atualização](../adr/025-declarative-pipeline-definitions.md#atualização-de-17122026-auditoria-de-testes)). Isso é testado na API com um repositório simulado e com o MongoDB real.

## Detalhes (valem para os dois serviços)

- **Corpos como JSON bruto:** os registros são modelos Pydantic estritos. O FastAPI valida o corpo no modo Python, que recusa datas e enums em texto (422, verificado em 14/12/2026). Por isso as APIs leem com `model_validate_json` e respondem com `model_dump_json`.
- **Endpoints síncronos (desde 15/12/2026):**
  - todos os endpoints são `def`, e o FastAPI os roda num conjunto de threads, onde as chamadas bloqueantes do `pymongo` não travam o laço de eventos;
  - o corpo bruto é lido pela dependência assíncrona `raw_body` (`RawBody`), e a validação continua com `model_validate_json`.
- **MongoDB:**
  - mesma instância e mesmo banco para os dois serviços; cada um recebe só a sua coleção;
  - o documento é o JSON do registro (datas em texto ISO), relido pelo mesmo modelo estrito;
  - `try_start` e as transições são `update_one` com filtro de status, atômicos no servidor, então valem para vários workers de execução.
- **Erros de domínio → HTTP** (`add_error_handlers`): não encontrado → 404; `FileExistsError` e `ValueError` (transição inválida) → 409; `ValidationError` → 422.
- **Importações:**
  - a **Pipeline API** não carrega o OpenCV, o `onnxruntime` nem o NumPy. Desde 17/12/2026, um teste em subprocesso garante isso (`test_pipeline_app.py`);
  - a **Execution API** (verificado em 16/12/2026) não carrega o `onnxruntime`, mas carrega o OpenCV, pela serialização das referências.
- **Separação verificada nos serviços reais (16/12/2026):** `GET :8001/executions/x` → `404 {"detail": "Not Found"}` (a rota não existe), e `GET :8002/executions/x` → `404 {"detail": "Execution not found: x"}`.

## Configuração

Cada flag lê uma variável de ambiente e, sem ela, usa o padrão local (`service_arguments`):

| Flag | Variável | Padrão |
|---|---|---|
| `--mongo-url` | `MONGODB_URL` | `mongodb://localhost:27017` |
| `--database` | `MONGODB_DATABASE` | `mlops_workflows` |
| `--host` | `API_HOST` | `127.0.0.1` |
| `--port` | `API_PORT` | 8001 (Pipeline API) ou 8002 (Execution API) |

## Comandos

```bash
uv sync --extra worker --extra api        # sincronizar só "api" removeria o pika
docker run -d --name mongo -p 27017:27017 mongo:8
# um terminal para cada serviço
uv run python -m api.pipelines            # http://127.0.0.1:8001
uv run python -m api.executions           # http://127.0.0.1:8002
curl -X POST http://127.0.0.1:8001/pipelines -H 'content-type: application/json' -d '{
  "pipeline_id": "blood-cells",
  "steps": [
    {"step_name": "detect",
     "component": {"type": "yolo_object_detection", "model_path": "/caminho/best.onnx"},
     "inputs": ["event.sensor_data"]},
    {"step_name": "visualize",
     "component": {"type": "detection_visualization"},
     "inputs": ["event.sensor_data", "detect.detections"]},
    {"step_name": "count",
     "component": {"type": "class_counting", "classes": ["RBC", "WBC", "Platelets"]},
     "inputs": ["detect.detections"]}]}'
curl http://127.0.0.1:8002/executions/<execution_id>
```

Com o Compose, veja a [implantação](deployment.md).

Outros pipelines usam os mesmos componentes, sem código novo: só detecção, detecção + contagem, duas contagens (`count_all` com `"classes": null` e `count_rbc` com `["RBC"]`) sobre a mesma detecção, ou dois detectores com `confidence_threshold` diferentes. O catálogo está em [definição e execuções](execution.md#catálogo-de-componentes).

**Configuração do detector:** desde 17/12/2026, o `YoloDetectorConfig` recusa campos desconhecidos (um `confidence_treshold` escrito errado dá 422, em vez de ser ignorado). **`class_names` é opcional.** Sem ele, o detector lê os nomes dos metadados do ONNX. Com o `best.onnx` do BCCD, a ordem `["Platelets", "RBC", "WBC"]`, que estava neste exemplo até 15/12/2026, rotulou as hemácias como plaquetas, sem erro (teste manual de 15/12/2026). Desde o [ADR 023](../adr/023-yolo-class-names-checked-against-metadata.md), o detector recusa um `class_names` diferente dos metadados. A Pipeline API não carrega o modelo, então ainda aceita esse cadastro (201); o erro aparece na execução, que termina `failed` com a mensagem.

A documentação interativa do FastAPI fica em `/docs` de cada serviço (`http://127.0.0.1:8001/docs`, `http://127.0.0.1:8002/docs`). Ela não mostra os corpos, porque as APIs leem o JSON bruto.

## Testes

- `tests/unit/api/test_pipeline_app.py` e `tests/unit/api/test_execution_app.py`: CRUD, códigos de erro, desativação, ida e volta do registro estrito, e cada serviço sem as rotas do outro. Desde 17/12/2026, também: 7 definições inválidas (422), definições com 21 e 1200 etapas (422, nunca 500), `PUT` com definição inválida que não muda nada, `DELETE` que revalida, importação leve da Pipeline API e uma execução com a cópia de outro pipeline (422). Usam o fixture `local_apis` de `tests/conftest.py`: dois `TestClient`, cada um com o seu `base_url`, sobre um fake de pipelines em memória e o `JsonFileExecutionRepository`.
- `tests/unit/api/test_service_arguments.py`: portas padrão de cada serviço, variáveis de ambiente e precedência das flags.
- `tests/integration/api/test_mongo_repositories.py` (`real_mongo`): CRUD, transições e `try_start` concorrente com 8 threads. É pulado sem `MONGODB_URL`. **Verificado com o `mongo:8` em Docker: 5 passed** em 15/12/2026 e de novo em 16/12/2026, depois da separação.

  ```bash
  MONGODB_URL=mongodb://localhost:27017 uv run python -m pytest -m real_mongo tests/integration/api
  ```

## Limitações

- Sem autenticação nem paginação.
- **Mesmo MongoDB e mesmo banco** para os dois serviços ([ADR 024](../adr/024-separate-pipeline-and-execution-apis.md#consequências-e-limitações)).
- **Qualquer `ValueError` vira 409.** Um erro interno que levante `ValueError` aparece como conflito, não como 500. Mantido por decisão do usuário em 15/12/2026.
- A Execution API importa o OpenCV. A importação do `onnxruntime` e do OpenCV pela Pipeline API foi resolvida em 17/12/2026 ([ADR 025](../adr/025-declarative-pipeline-definitions.md)).
- As specs (APIs) e as `FACTORIES` (Worker 2) têm os mesmos tipos de componente. `test_pipeline_factory.py` confere que coincidem.
- **Documentos no formato antigo** (com `config`) não validam mais. Não foram migrados nem descartados. Um único documento antigo faz o `GET /pipelines` responder 422, e o `GET` e o `DELETE` desse pipeline também respondem 422. **Migração:** recadastrar cada pipeline com `PUT`, que substitui o documento sem ler o anterior. Na Execution API, execuções antigas respondem 422 no `GET` ([ADR 025](../adr/025-declarative-pipeline-definitions.md#consequências-e-limitações)).
- **Leituras de dados inválidos respondem 422**, que é o código de corpo inválido, mesmo quando quem está inválido é o documento guardado. O comportamento já existia e foi mantido.
- **Caminhos sem restrição:** o `model_path` do cadastro e o caminho da imagem do evento são aceitos como vierem, e o Worker 2 abre qualquer arquivo que consiga ler. Sem autenticação, quem pode cadastrar escolhe esse arquivo. **Antes de permitir acesso não confiável**, os caminhos precisam ser restringidos a pastas configuradas no worker.
- **Até 20 etapas** por definição: o limite evita a recursão profunda na validação e mitiga parcialmente o consumo de memória do Worker 2, mas não o garante.
- O `/docs` do FastAPI não descreve os corpos.
- O `TestClient` do Starlette 1.10 avisa que o `httpx` está obsoleto para ele; os testes passam.
