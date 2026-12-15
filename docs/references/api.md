---
type: Reference
title: API REST (CRUD de pipelines e execuções)
description: Endpoints, corpos, códigos de erro, repositórios MongoDB e comandos da API FastAPI que só intermedeia o acesso aos repositórios.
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

> **Atualização de 15/12/2026:** os testes `real_mongo` passaram, e o fluxo completo foi testado à mão com o MongoDB, o RabbitMQ e o YOLO reais ([worker](worker.md#teste-manual-de-ponta-a-ponta-15122026)). O exemplo de cadastro foi corrigido (`class_names`).

# API REST (CRUD de pipelines e execuções)

Decisões no [ADR 022](../adr/022-two-workers-crud-api.md). O fluxo completo com os workers está no [worker](worker.md).

**Responsabilidade única:** ler e gravar registros pelos repositórios. A API **não** seleciona pipelines, não executa workflows e não consome nem publica mensagens.

## Peças

| Peça | Onde | Papel |
|---|---|---|
| `create_app(pipelines, executions, pipeline_settings)` | `api/app.py` | Cria a API sobre os repositórios injetados |
| `MongoPipelineRepository`, `MongoExecutionRepository` | `api/mongo.py` | Coleções `pipelines` e `executions`; `_id` = id do registro |
| Entrada | `api/__main__.py` | `python -m api` (uvicorn + MongoDB) |
| `PipelineRecord`, `PipelineRepository` | `mlops_workflows/repositories/` | Cadastro: `pipeline_id`, `config`, `active` |
| `ExecutionRecord`, `ExecutionRepository` | `mlops_workflows/repositories/` | Execuções ([worker](worker.md)) |
| `StartExecution`, `SucceedExecution`, `FailExecution` | `mlops_workflows/repositories/execution_update.py` | Corpos do `PATCH`, compartilhados com o cliente HTTP |
| `PIPELINE_SETTINGS` | `mlops_workflows/pipelines/registry.py` | Pipelines que têm código e o modelo de parâmetros de cada um |

## Endpoints

| Método e caminho | Faz | Respostas |
|---|---|---|
| `POST /pipelines` | Cadastra (`PipelineRecord`) | 201; 409 se o id existe ou não tem builder; 422 se os parâmetros são inválidos |
| `GET /pipelines` | Lista todos, ativos ou não | 200 |
| `GET /pipelines/{id}` | Lê um | 200; 404 |
| `PUT /pipelines/{id}` | Substitui (o id do corpo deve ser o da URL) | 200; 404; 409; 422 |
| `DELETE /pipelines/{id}` | **Só desativa** (`active=false`); o histórico fica | 200; 404 |
| `POST /executions` | Cria uma execução `queued` (`ExecutionRecord`) | 201; 409 se o id existe ou o status não é `queued`; 422 |
| `GET /executions/{id}` | Lê o registro: é assim que se consulta o resultado | 200; 404 |
| `PATCH /executions/{id}` | Troca de status, discriminada por `status` (abaixo) | 200 com o registro; 404; 409; 422 |

Execuções não têm `DELETE`.

### `PATCH /executions/{id}`

| Corpo | Repositório | Permitido a partir de |
|---|---|---|
| `{"status": "running"}` | `try_start` | `queued` (senão **409**, que o worker lê como "já iniciada") |
| `{"status": "succeeded", "outputs": [{"type", "name", "location"}]}` | `mark_succeeded` | `running` |
| `{"status": "failed", "error": "..."}` | `mark_failed` | `queued` ou `running` |

A regra de transição fica no repositório; a API só a expõe como atualização de estado.

## Detalhes

- **Corpos como JSON bruto:** os registros são modelos Pydantic estritos. O FastAPI valida o corpo no modo Python, que recusa datas e enums em texto (422, verificado em 14/12/2026). Por isso a API lê com `model_validate_json` e responde com `model_dump_json`.
- **Endpoints síncronos (desde 15/12/2026):**
  - todos os endpoints são `def`, e o FastAPI os roda num conjunto de threads, onde as chamadas bloqueantes do `pymongo` não travam o laço de eventos;
  - o corpo bruto é lido pela dependência assíncrona `raw_body` (`RawBody`), e a validação continua com `model_validate_json`;
  - antes, os quatro endpoints com corpo eram `async` e chamavam o `pymongo` direto;
  - verificado pela suíte (`tests/unit/api/test_app.py`) e pela [repetição do teste manual](worker.md#teste-manual-de-ponta-a-ponta-15122026): `PATCH` com campo extra → 422.
- **MongoDB:**
  - o documento é o JSON do registro (datas em texto ISO), relido pelo mesmo modelo estrito;
  - `try_start` e as transições são `update_one` com filtro de status, atômicos no servidor, então valem para vários workers de execução.
- **Erros de domínio → HTTP:** não encontrado → 404; `FileExistsError` e `ValueError` (transição inválida) → 409; `ValidationError` → 422.

## Comandos

```bash
uv sync --extra worker --extra api        # sincronizar só "api" removeria o pika
docker run -d --name mongo -p 27017:27017 mongo:8
uv run python -m api --mongo-url mongodb://localhost:27017 --database mlops_workflows
curl -X POST http://127.0.0.1:8000/pipelines -H 'content-type: application/json' -d '{
  "pipeline_id": "blood-cells",
  "config": {"detector": {"model_path": "/caminho/best.onnx"},
             "counted_classes": ["RBC", "WBC", "Platelets"]}}'
curl http://127.0.0.1:8000/executions/<execution_id>
```

**`class_names` é opcional.** Sem ele, o detector lê os nomes dos metadados do ONNX. Com o `best.onnx` do BCCD, a ordem `["Platelets", "RBC", "WBC"]`, que estava neste exemplo até 15/12/2026, rotulou as hemácias como plaquetas, sem erro (teste manual de 15/12/2026). Desde o [ADR 023](../adr/023-yolo-class-names-checked-against-metadata.md), o detector recusa um `class_names` diferente dos metadados. A API não carrega o modelo, então ainda aceita esse cadastro (201); o erro aparece na execução, que termina `failed` com a mensagem.

A documentação interativa do FastAPI fica em `http://127.0.0.1:8000/docs`. Ela não mostra os corpos, porque a API lê o JSON bruto.

## Testes

- `tests/unit/api/test_app.py`: CRUD, códigos de erro, desativação, validação dos parâmetros e ida e volta do registro estrito. Usa `TestClient`, um fake de pipelines em memória e o `JsonFileExecutionRepository` (fixture `local_api` em `tests/conftest.py`).
- `tests/integration/api/test_mongo_repositories.py` (`real_mongo`): CRUD, transições e `try_start` concorrente com 8 threads. Pulado sem `MONGODB_URL`. **Verificado em 15/12/2026 com o `mongo:8` em Docker: 5 passed.**

  ```bash
  MONGODB_URL=mongodb://localhost:27017 uv run python -m pytest -m real_mongo tests/integration/api
  ```

## Limitações

- Sem autenticação nem paginação.
- **Qualquer `ValueError` vira 409.** Um erro interno que levante `ValueError` aparece como conflito, não como 500. Mantido por decisão do usuário em 15/12/2026.
- **A API importa o `onnxruntime` e o OpenCV**, sem carregar modelo, pela cadeia `registry` → `blood_cells` → `yolo_detector` (para usar o `YoloDetectorConfig`). Mantido por decisão do usuário em 15/12/2026.
- `PIPELINE_SETTINGS` (API) e `FACTORIES` (Worker 2) são dois mapas com as mesmas chaves. Desde 15/12/2026, `test_the_api_accepts_only_pipelines_the_worker_can_build` confere que elas coincidem.
- O `/docs` do FastAPI não descreve os corpos.
- O `TestClient` do Starlette 1.10 avisa que o `httpx` está obsoleto para ele; os testes passam.
