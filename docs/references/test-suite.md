---
type: Reference
title: Testes automatizados
description: Suítes, organização, comandos e resultados reais.
tags:
- tests
- pytest
- quality
status: draft
generated:
  by: human:iago.pirone
  at: "2026-11-18T08:28:27-03:00"
evidence_basis: [verified]
sources:
- id: local-checkout
  resource: Checkout local em feature/integracao-mirage (HEAD d0fb7f2 + alterações não commitadas), inspecionado e testado em 17/11/2026
  title: Código, testes e execuções locais
- id: conversation
  resource: Relatos de desenvolvimento e decisões do usuário, 10–17/11/2026
  title: Evidências da conversa de desenvolvimento
---

# Organização

- **`tests/unit/`:** classes e métodos isolados (Pydantic, arquivos, caixas, erros), com simuladores (`Fake*`) no lugar dos modelos.
- **`tests/integration/`:** artefatos com arquivos reais (`tmp_path`) e componentes encadeados.
- **Teste com ONNX real:** pulado se `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` não estiverem definidas.
- **Marcador `real_model` (04/12/2026, decisão do usuário):** registrado em `pyproject.toml` e aplicado aos testes que usam um modelo real (o do detector, em `tests/integration/components/object_detection/`, e o do fluxo pelo runner, `tests/integration/workflow_runner/test_real_detection_flow.py`). Eles continuam opcionais, em CPU e sem downloads. `-m real_model` roda só esses testes; `-m "not real_model"` os exclui.
- **Marcadores de serviços reais:**
  - `real_broker` (11/12/2026, RabbitMQ, `RABBITMQ_URL`);
  - `real_mongo` (14/12/2026, MongoDB, `MONGODB_URL`).

  São pulados sem a variável e só verificam a presença dela pelo nome. Comandos no [worker](worker.md#comandos) e na [API](api.md#testes).
- **Extras obrigatórios para os testes de API e workers:** `uv sync --extra worker --extra api`. Sem eles, esses testes são **pulados em silêncio** pelo `importorskip` (fastapi, httpx, pika, pymongo), e a suíte continua verde. Confira os `SKIPPED` no `-rs`.
- **Critério unidade × integração (04/12/2026):** vale o que a asserção verifica, não o uso de `tmp_path`. É **integração** quando depende da colaboração real com outro elemento (o formato efetivamente gravado ou lido no disco, inclusive erros reais do sistema ou do decodificador; dois ou mais componentes ou camadas; um runtime de modelo real). É **unidade** quando verifica uma regra da própria classe, com o recurso simulado ou usado só como preparação. Um componente isolado com arquivos em disco e modelo simulado continua unitário. Detalhes e análise individual no [plano](../plans/2026-12-04-plan-integration-tests.md#4-critério-de-classificação-r1).
- **Fluxos pelo `WorkflowRunner`:** `tests/integration/workflow_runner/conftest.py` expõe como fixtures o `FakeDetector`, o salvamento da imagem e o construtor do pipeline `detect → (visualize, count)`.
- **Artefatos (19/11/2026, decisão do usuário):** os testes espelham a separação do código. Para cada `<tipo>`, há `test_<tipo>_content.py` (validação de `data` e `dematerialize()`) e `test_<tipo>_reference.py` (validação da referência e `materialize()`), em `tests/unit/artifacts/<tipo>/` e, quando há arquivo real, em `tests/integration/artifacts/<tipo>/`. Desde a reclassificação R1 (04/12/2026), os testes que verificam o arquivo gravado ou lido de detecção, texto, contagem e relatório ficam em `tests/integration/artifacts/`, como os de imagem e vídeo já ficavam. Testes de ida e volta (`dematerialize` → `materialize`) ficam no arquivo de **reference**. Modelos com arquivo próprio também têm teste próprio: `detection/test_detection.py` (`Detection`) e `report/test_execution_report.py` (`ExecutionReport`).
- **Dados de exemplo compartilhados:** quando dois arquivos precisam dos mesmos objetos de exemplo, eles ficam no `conftest.py` do menor escopo comum aos dois e são expostos como fixtures (sem `__init__.py`, os testes não importam módulos irmãos). Nenhuma fixture compartilhada é `autouse`. Exemplos:
  - `tests/conftest.py` (desde a reclassificação de 04/12/2026; antes em `tests/unit/artifacts/report/conftest.py`): `make_run`, `make_evaluation` e `make_report` (fábricas que devolvem objetos válidos e aceitam só os campos que o teste muda), `yolo_model`, `qwen_model`, `passed_checks` e `sha256`, usados pelos testes de unidade e de integração do relatório, e `detections`, usada pelos dois arquivos `test_detection_content.py`;
  - `tests/integration/workflow_runner/conftest.py`: o pipeline de detecção dos testes do runner;
  - `tests/conftest.py` (14/12/2026; desde 16/12/2026, `local_apis`): **as duas APIs em processo**, cada uma com o seu `TestClient` (que é um `httpx.Client`) e o seu `base_url` (`http://pipeline-api`, `http://execution-api`). Elas rodam sobre o `InMemoryPipelineRepository` de teste e o `JsonFileExecutionRepository`. O fixture expõe `pipeline_client`, `execution_client`, `pipelines` e `executions` e é usado pelos testes de `api/` e `worker/`. Um repositório apontado para o serviço errado recebe 404.
- **Configuração:** `pyproject.toml` define `testpaths = ["tests"]` e `--import-mode=importlib`; não há `__init__.py` nos testes.
- **`tests/unit/scripts/`** (18/11/2026): testes do validador `scripts/okf_lint.py`. Um deles (`test_real_docs_bundle_is_valid`) valida o `docs/` real, então **uma documentação quebrada (link, índice ou frontmatter) faz a suíte falhar**.
- **Regra:** nunca carregar o MIRAGE em testes automatizados. Um teste real futuro deverá ser pulado quando não estiver configurado, como o do ONNX.

## Resultados verificados em 17/12/2026 (pipelines declarativos, ADR 025)

Branch `feature/pipelines-declarativos`, sem commit. Comandos canônicos do ambiente local, com autorização para os modelos e serviços reais.

| Comando | Resultado |
|---|---|
| Suíte principal com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` | **734 passed, 9 skipped** (antes 657 + 12). Pulados: 5 `real_mongo`, 4 `real_broker` |
| `-m "real_mongo or real_broker"` com o `mongo:8` e o RabbitMQ 4.4.1 | **9 passed** |
| Experimentos | 332 passed, 1 skipped (inalterado) |
| `experiments/e2e/tests` com `E2E_ALLOW_REAL_MODELS=1` e o YOLO real | **107 passed** |
| Ruff `check --no-fix` e `format --check` (`mlops_workflows tests scripts examples docs api worker` e `experiments`) | OK |

- **Novos:**
  - `tests/unit/repositories/test_pipeline_record.py`;
  - `tests/unit/pipelines/test_component_specs.py`;
  - `tests/unit/components/object_detection/detectors/test_yolo_detector_config.py`;
  - `tests/unit/pipeline/test_graph.py`;
  - o teste de importação leve em `tests/unit/api/test_pipeline_app.py`.
- **Reescritos:**
  - `tests/unit/worker/test_pipeline_factory.py`;
  - `tests/unit/api/test_pipeline_app.py`;
  - `tests/integration/workflow_runner/test_execution_flow.py`, com 5 pipelines cadastrados pela API: só detecção, detecção + contagem, células, duas contagens e dois detectores.
- **Removidos:** `tests/unit/execution/test_pipeline_builder.py` e `tests/unit/pipelines/test_blood_cells.py`, junto com o código. O teste de equivalência entre `build_pipeline` e o builder antigo passou antes da remoção.
- **Construtores compartilhados** em `tests/conftest.py`: `pipeline_record(detector=None, **changes)` e `execution_record(**changes)`, com as fixtures `make_pipeline_record` e `make_execution_record`. Os registros são montados por JSON (`model_validate_json`), porque o modo estrito recusa listas onde se esperam tuplas.
- Os testes existentes de `tests/unit/pipeline/` passaram sem alteração depois da extração para `graph.py`.
- **Depois da revisão crítica (mesmo dia):** **741 passed, 12 skipped** na suíte canônica, sem modelos nem serviços reais, e Ruff com `api` e `worker` OK. São 10 testes novos:
  - 3 do limite de etapas em `test_pipeline_record.py`: 20 aceitas, 21 recusadas e a cadeia de 1200 recusada pelo tamanho;
  - 2 do 422 em `test_pipeline_app.py`: 21 e 1200 etapas, nunca 500;
  - 5 do Worker 1 em `test_preparation_handler.py`: um 422 e uma resposta inválida vão para o `DEAD_LETTER`, e os erros 500, 502 e 503 ficam em `RETRY`.

  O teste `test_the_execution_api_needs_no_pipeline_settings` foi renomeado para `test_the_execution_api_depends_only_on_the_execution_repository`, com a mesma conferência, e um parâmetro de fixture sem uso foi removido. Os testes com modelos e serviços reais não foram repetidos, porque as mudanças não os afetam.
- **Auditoria de testes (mesmo dia, aprovada pelo usuário):** **744 passed, 14 skipped** na suíte canônica, Ruff OK, e `real_mongo` **7 passed** com o `mongo:8`.
  - **Regressão escrita antes da correção:** com o simulador `UnreadableExecutionRepository` (fixture `unreadable_execution_api` em `tests/conftest.py`), que troca o status sem ler o registro, como o Mongo, e só valida na leitura. Os 4 testes falharam antes da correção e passaram depois:
    - `test_an_unreadable_execution_is_not_changed`, para as 3 transições;
    - `test_an_unreadable_execution_is_dead_lettered_without_starting`, no Worker 2.
  - **`real_mongo`:**
    - `test_an_old_pipeline_document_is_refused_until_replaced_by_put`: 422 no `GET` e na lista, recuperado pelo `PUT`;
    - `test_an_old_execution_document_is_never_started`: 422 no `PATCH`, e o documento continua `queued`.
  - **`tests/unit/repositories/test_execution_record.py`:** o `sensor_data` de texto é recusado por uma definição que lê imagem.
  - **Removido:** o `tests/unit/pipeline/test_example_pipeline.py`. O grafo dele já é cadastrado, construído e executado em `test_execution_flow.py`.

## Resultados verificados em 16/12/2026 (Pipeline API e Execution API, ADR 024)

Branch `feature/separa-apis`, sem commit. Comandos canônicos do ambiente local.

| Comando | Resultado |
|---|---|
| Suíte principal | **657 passed, 12 skipped** (antes 645 + 12). Pulados: 5 `real_mongo`, 4 `real_broker`, 3 `real_model` |
| Experimentos | 332 passed, 1 skipped (inalterado) |
| Ruff `check --no-fix` e `format --check` (`mlops_workflows tests scripts examples docs api worker`) | OK |
| `-m "real_mongo or real_broker"` (contêineres `mongo:8` e RabbitMQ de 15/12/2026, autorizado, fora do sandbox) | **9 passed** (5 `real_mongo`, 4 `real_broker`), inclusive o fluxo pelas duas filas reais com o `local_apis` |
| `-m "real_model or real_mongo or real_broker"` com o `best.onnx`, o Mongo e o RabbitMQ (repetido depois do Compose) | **12 passed** (3 `real_model`, 5 `real_mongo`, 4 `real_broker`) |
| `docker compose config` (Compose 2.26.1, pacote Debian) | Válido |
| Teste manual (processos locais e Docker Compose, YOLO real) | `succeeded` nos dois, 17 detecções; `detections.json` idêntico ([ADR 024](../adr/024-separate-pipeline-and-execution-apis.md#verificação-16122026)) |

Arquivos de teste:

- **substituído:** `tests/unit/api/test_app.py`, dividido em `test_pipeline_app.py` (10 casos) e `test_execution_app.py` (13 casos). Os casos antigos estão nos dois, e entraram três novos: cada serviço sem as rotas do outro (um em cada arquivo) e a Execution API criada só com o repositório de execuções;
- **novos:** `tests/unit/api/test_service_arguments.py` (3), `tests/unit/worker/test_entry_points.py` (5) e `test_each_repository_needs_its_own_service`, em `test_api_client.py`;
- **adaptados ao `local_apis`:** `test_api_client.py`, `test_preparation_handler.py`, `test_two_workers_flow.py` e `test_real_broker.py`. Em `test_mongo_repositories.py`, só as importações mudaram.

## Resultados verificados em 15/12/2026 (antes do commit)

Depois dos endpoints `def`, do teste dos mapas e do teste do Worker 2 com `class_names` errado.

| Comando | Resultado |
|---|---|
| Suíte principal | **645 passed, 12 skipped** (+2: `test_the_api_accepts_only_pipelines_the_worker_can_build`, `test_class_names_out_of_metadata_order_fail_the_execution`) |
| `-m real_mongo` (MongoDB `mongo:8`) | **5 passed** |
| `-m real_broker` (RabbitMQ 4.4.1) | **4 passed** |
| `-m real_model` (`best.onnx`) | **3 passed** |
| Experimentos | 332 passed, 1 skipped |
| Ruff `check --no-fix` e `format --check` (com `worker` e `api`) | OK |
| Teste manual repetido (API real sobre o MongoDB, dois workers, YOLO real) | `failed` com a mensagem do ADR 023; `succeeded` com 17 detecções; `PATCH` inválido → 422 |

## Resultados verificados em 15/12/2026 (`class_names`, ADR 023)

Mesma branch, sem commit. Comandos canônicos do ambiente local.

| Comando | Resultado |
|---|---|
| Suíte principal | **643 passed, 12 skipped** (antes 634 + 11). +9 unitários do detector; +1 `real_model`, pulado sem o ONNX |
| `-m real_model` com o `best.onnx` real (autorizado) | **3 passed**, inclusive o novo `test_real_model_checks_configured_class_names` |
| Experimentos | 332 passed, 1 skipped (inalterado) |
| Ruff `check --no-fix` e `format --check` (`mlops_workflows tests scripts examples docs worker api`) | OK |

Os três dublês de sessão ONNX que não tinham `get_modelmeta` ganharam metadados vazios, porque o detector passou a ler os metadados em todo carregamento.

## Resultados verificados em 14/12/2026 (dois workers e API, ADR 022)

Branch `feature/dois-workers-api`, sem commit. Comandos canônicos do ambiente local.

| Comando | Resultado |
|---|---|
| Suíte principal | **634 passed, 11 skipped** (antes 596 + 3). Pulados: 5 `real_mongo`, 4 `real_broker`, 2 `real_model` |
| Experimentos | 332 passed, 1 skipped (inalterado) |
| `-m real_broker` com o RabbitMQ 4.4.1 e `RABBITMQ_URL` | **4 passed** |
| `-m real_mongo` | **Atualizado em 15/12/2026: 5 passed** com o `mongo:8` em Docker (`MONGODB_URL=mongodb://localhost:27017 … -m real_mongo tests/integration/api`, fora do sandbox). Em 14/12/2026, não executado (sem MongoDB) |
| Ruff `check --no-fix` e `format --check` (`mlops_workflows tests scripts examples docs worker api`) | OK |

Novos: `tests/unit/api/test_app.py`, `tests/unit/worker/test_api_client.py`, `test_preparation_handler.py`, `test_pipeline_factory.py`, `tests/integration/worker/test_two_workers_flow.py` e `tests/integration/api/test_mongo_repositories.py`. Reescritos com a mesma intenção: `test_execution_handler.py`, `test_rabbitmq.py` e `test_real_broker.py`. Removidos com as classes: `test_in_memory_pipeline_repository.py` e `test_pipeline_catalog.py`.

## Resultados verificados em 10/12/2026 (itens 6, 8 e 7: ADRs 017–019)

Branch `feature/definicao-execucao`, sem commit. Comandos canônicos do ambiente local (`UV_NO_CACHE=1 uv run --offline --no-sync …`).

| Etapa | Suíte principal | Experimentos |
|---|---|---|
| Antes das mudanças | 476 passed, 2 skipped | 332 passed, 1 skipped |
| Item 6 (componentes com Pydantic, [ADR 017](../adr/017-declared-component-contract.md)) | 488 passed, 2 skipped | 332 passed, 1 skipped |
| Item 8 (fluxo de dados, [ADR 018](../adr/018-data-flow-validated-on-construction.md)) | 510 passed, 2 skipped | 332 passed, 1 skipped |
| Item 7 (definição × execução, [ADR 019](../adr/019-pipeline-definition-and-execution.md)) | **535 passed, 2 skipped** (os dois `real_model`) | **332 passed, 1 skipped** |

- **Novos:** `tests/unit/components/test_component_interface.py` (10), `tests/unit/pipeline/test_pipeline_data_flow.py` (14), `tests/unit/execution/` (22: `test_execution.py` 15, `test_pipeline_builder.py` 7) e `tests/integration/workflow_runner/test_execution_flow.py` (3).
- **Ajustados:**
  - `TypeError` virou `ValidationError` nos testes dos componentes;
  - `Step(...)` sem `output_artifacts`;
  - `Pipeline(...)` com `inputs`;
  - os componentes simulados dos `conftest` declaram entradas e saídas;
  - `test_artifact_passing.py` testa a recusa na montagem, e não mais as limitações de 04/12/2026;
  - `test_image_reference.py` testa a referência imutável.
- Ruff (`check --no-fix` e `format --check`) sem problemas em `mlops_workflows tests scripts examples docs` e em `experiments`.
- **Teste com o YOLO real** (`-m real_model`, `best.onnx` e `BloodImage_00236.jpg`, com autorização do usuário em 10/12/2026): **2 passed, 535 deselected**.

## Resultados verificados em 07/12/2026 (VISRES-303: `Event`)

Executado na `test/integracao-workflow` (a partir de `a1571fd`, antes do commit) e versionado na `feature/evento-entrada`. Comandos canônicos do ambiente local (`UV_NO_CACHE=1 uv run --offline --no-sync …`).

| Comando | Resultado |
|---|---|
| `python -m pytest -q -rs -p no:cacheprovider` | **476 passed, 2 skipped** (os dois testes `real_model`); antes, 448 + 2 |
| `python -m pytest … experiments/{mirage,e2e,florence2,qwen3vl}/tests` | 332 passed, 1 skipped (inalterado) |

`tests/unit/event/test_event.py` tem 28 casos coletados ([evento de entrada](event.md#testes)). Na primeira execução, o caso do `dict` em `sensor_data` falhou com `TypeError` cru; a correção (`InstanceOf`) está no [ADR 014](../adr/014-pydantic-pipeline-layer.md#atualização-de-07122026-visres-303-event). O YOLO real não foi executado: a mudança não toca componentes nem modelos.

## Resultados verificados em 04/12/2026 (reclassificação R1)

Branch `test/integracao-workflow`, depois do commit `cd7ef1e`; versionada no commit `fedec66` (conferido com `git log` em 07/12/2026). Critério na seção [Organização](#organização) e no [plano](../plans/2026-12-04-plan-integration-tests.md#4-critério-de-classificação-r1). Nenhum teste foi removido, nenhuma asserção mudou e o total continua 450.

**Movidos para `tests/integration/artifacts/` (30 casos coletados, em 7 arquivos):**

| Origem em `tests/unit/artifacts/` | Destino em `tests/integration/artifacts/` | Casos |
|---|---|---:|
| `detection/test_detection_reference.py` (inteiro) | `detection/test_detection_reference.py` | 7 |
| `detection/test_detection_content.py` (5 testes; ficaram 7 funções, 12 casos) | `detection/test_detection_content.py` | 5 |
| `text/test_text_reference.py` (inteiro) | `text/test_text_reference.py` | 5 |
| `text/test_text_content.py` (1 teste; ficou a rejeição de não texto) | `text/test_text_content.py` | 1 |
| `class_count/test_class_count_content.py` (2 testes; ficou a validação de `data`) | `class_count/test_class_count_content.py` | 2 |
| `class_count/test_class_count_reference.py` (3 testes; ficou a validação de `name` e `location`) | `class_count/test_class_count_reference.py` | 5 |
| `report/test_execution_report_reference.py` (inteiro) | `report/test_execution_report_reference.py` | 5 |

**Fixtures:**
- `tests/unit/artifacts/report/conftest.py` foi movido sem alteração para `tests/conftest.py`, o menor escopo comum entre `tests/unit/artifacts/report/` e `tests/integration/artifacts/report/`. Só a docstring do módulo mudou. Antes de mover, conferimos que o destino não existia, que nenhuma fixture era `autouse` nem havia hooks `pytest_*`, e que nenhum outro teste pedia fixtures com os mesmos nomes.
- A fixture `detections` saiu de `tests/unit/artifacts/detection/test_detection_content.py` e foi para `tests/conftest.py`, porque os dois arquivos `test_detection_content.py` a usam.
- **Duplicação registrada:** o ajudante `_reference(path)`, uma função de duas linhas e não uma fixture, ficou nos dois `test_detection_content.py`, porque o teste unitário que confere a localização devolvida também o usa. Os ajudantes `_saved` e `make_class_count` foram junto com os únicos testes que os usam.

**Verificações:**
- A coleta antes e depois tem os mesmos 450 IDs, desconsiderando a pasta, e 30 mudaram de lugar.
- A árvore sintática (`ast.dump`) de cada função e fixture movida é idêntica à do `HEAD`, com os decoradores.

| Execução | Resultado |
|---|---|
| `uv run --offline --no-sync python -m pytest -q -rs` | **448 passed, 2 skipped** |
| A mesma, com o YOLO real (`DETECTION_MODEL_PATH`, `DETECTION_IMAGE_PATH`) | **450 passed** |
| Só `-m real_model`, com o YOLO real | **2 passed, 448 deselected** |
| Testes de `experiments/` | **332 passed, 1 skipped** |
| `ruff check` e `ruff format --check` em `mlops_workflows tests scripts examples docs` | OK (192 arquivos) |
| `okf_lint` (`--offline --no-sync`) e `git diff --check` | OK |

**Ficam em unidade, pelo critério:**
- `image/test_image_content.py::test_dematerialize_reports_a_write_failure` (falha simulada);
- `detection/test_detection_content.py::test_dematerialize_returns_the_reference_location` (confere o valor devolvido);
- os testes unitários de componentes, de `Step.execute()` e do `YoloDetector`.

`tests/unit/scripts/test_okf_lint.py::test_real_docs_bundle_is_valid` lê o `docs/` real, mas é da ferramenta de documentação e ficou fora do escopo do R1.

## Resultados verificados em 04/12/2026 (testes de integração do fluxo pelo runner)

Branch `test/integracao-workflow` (a partir de `e17aa11`), versionada no commit `cd7ef1e`. [Plano aprovado](../plans/2026-12-04-plan-integration-tests.md). Comandos com `UV_NO_CACHE=1` (sandbox). Nenhum código de produção foi alterado.

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q -rs` (sem ONNX) | **448 passed, 2 skipped** (os dois testes `real_model`) |
| `uv run --offline --no-sync python -m pytest -q -rs -m real_model`, com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` (`best.onnx` e `BloodImage_00236.jpg`, locais) | **2 passed, 448 deselected** |
| A suíte inteira com as mesmas variáveis (`--offline --no-sync`) | **450 passed**, nenhum pulado |
| Testes de `experiments/` (mirage, e2e, florence2, qwen3vl) | **332 passed, 1 skipped** (o skip exige `E2E_ALLOW_REAL_MODELS=1`, não autorizado) |
| `uv run ruff check mlops_workflows tests scripts examples docs` | OK |
| `uv run ruff format --check mlops_workflows tests scripts examples docs` | OK (188 arquivos), depois de juntar duas assinaturas à mão |
| `uv run python scripts/okf_lint.py`; `git diff --check` | OK |

**Novos (14 testes, de 436 para 450: 13 determinísticos e 1 `real_model`; mais 1 arquivo de fixtures):**
- `tests/integration/workflow_runner/conftest.py`: `FakeDetector` (com detecções configuráveis), imagem de exemplo e construtor do pipeline, antes locais em `test_detection_flow.py`;
- `test_text_flow.py` (2): T1, VQA simulado → parser → (visualização, contagem); T2, resposta inválida para no `parse`, mantém `answer.txt` e não grava nada depois;
- `test_artifact_passing.py` (3): T3, referências iguais em instâncias diferentes ligam as etapas; T4, entradas na ordem errada só falham na execução (`ValueError`), depois de `detect` gravar; T5, entrada que nenhuma etapa produz (`FileNotFoundError`);
- `test_failures_and_reruns.py` (4): T6, falha em `visualize` (diretório no lugar do arquivo, `OSError`) impede `count`; T7a, repetibilidade (mesmos bytes); T7b, depois de trocar a imagem de entrada, os três arquivos mudam e correspondem à nova entrada (é este teste que comprova a sobrescrita; o T7a sozinho não comprova); T8, reexecução que falha em `detect` deixa as saídas antigas;
- `test_detection_flow.py` (+2, 6 no total): T9, zero detecções (imagem anotada igual à original, contagens zeradas); T11, entrada JPEG (formato e quantidade, não pixels). T9b: o teste de saída divergente em `count` confere também `annotated.png`;
- `test_real_detection_flow.py` (1, `real_model`): T10, o YOLO real pelo runner, comparado byte a byte com o encadeamento manual dos mesmos componentes;
- `tests/integration/examples/test_demo_class_counting.py` (2): T12, `python -m examples.demo_class_counting --detections` com e sem `--classes`, sobre um JSON gravado pelo teste.

## Resultados verificados em 04/12/2026 (`Step.execute()` e `WorkflowRunner`, ADR 016)

Branch `feature/workflow-runner`, commit `e17aa11` (PR #16). Comandos com `UV_NO_CACHE=1` (sandbox).

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q -rs` (sem ONNX) | **435 passed, 1 skipped** (o skip é o teste do YOLO real) |
| Com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` (`best.onnx` e `BloodImage_00236.jpg`, locais e não versionados; `CPUExecutionProvider`) | **436 passed**. O modelo real só roda no teste de integração do detector, que já existia; o teste do fluxo pelo runner usa o `FakeDetector` |
| Fluxo completo com o YOLO real pelo `WorkflowRunner`, num script fora do repositório (`uv run --offline --no-sync`, saída no scratchpad da sessão, autorizado pelo usuário) | Provedor `CPUExecutionProvider`; ordem `detect → visualize → count`; 17 detecções (RBC 15, WBC 1, Platelets 1; nada excluído); imagem anotada 480×640×3. `detections.json`, `class_counts.json` e `annotated.png` têm o **mesmo SHA-256** dos arquivos da demonstração manual de 02/12/2026 |
| `uv run python -m pytest -q -rs experiments/mirage/tests experiments/e2e/tests experiments/florence2/tests experiments/qwen3vl/tests` | **332 passed, 1 skipped** (o skip é o teste do YOLO real do `experiments/e2e`, que exige também `E2E_ALLOW_REAL_MODELS=1`, não autorizado nesta tarefa) |
| `uv run ruff check mlops_workflows tests scripts`; `ruff check` em `experiments/e2e`, nos testes dos experimentos e em `docs` | OK |
| `uv run ruff format --check mlops_workflows tests scripts docs` | OK (178 arquivos), depois de juntar duas linhas em `test_workflow_runner.py` |
| `uv run python scripts/okf_lint.py` | OK |

- **Novos:** `tests/unit/pipeline/test_step_execute.py` (13), `tests/unit/workflow_runner/test_workflow_runner.py` (18) e `tests/integration/workflow_runner/test_detection_flow.py` (4), migrados do experimento.
- **Removidos:** `tests/unit/step_selector/` (32). Os casos de seleção foram reaproveitados na suíte do runner; os do andamento recebido de fora foram descartados ([ADR 016](../adr/016-step-execution-and-workflow-runner.md), item 7).
- `tests/unit/pipeline/conftest.py` ganhou `RecordingComponent` e `WritingComponent`; `tests/unit/workflow_runner/conftest.py` tem o próprio `RecordingComponent`, sem saídas.

## Resultados verificados em 01/12/2026 (VISRES-305: Pydantic e etapas terminais)

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q -rs tests/unit/pipeline` | **43 passed** (`test_step.py` 19, `test_pipeline.py` 22, `test_example_pipeline.py` 2) |
| `uv run python -m pytest -q -rs` (sem ONNX), no estado do PR #12 | **400 passed, 1 skipped** (o skip é o teste do YOLO real) |
| Com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` | **Não executado** (sem modelos reais) |
| Ruff (`ruff_files`), `scripts/okf_lint.py` | OK |

- Erros de tipo e de estrutura conferidos por `loc` e `type` do `ValidationError` (ADR 014).
- `test_pipeline.py` sem finalização (ADR 015): uma etapa, sequencial, várias etapas terminais, ramos independentes, ramos paralelos, etapas desconectadas, declaração fora da ordem topológica, preservação das instâncias, `finalization` recusado, nomes duplicados, dependência inexistente e ciclos.

## Resultados verificados em 01/12/2026 (revisão final das camadas Pipeline e StepSelector)

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q -rs tests/unit/pipeline tests/unit/step_selector` | **75 passed** (`test_pipeline.py` 22, +1: ramos independentes) |
| `uv run python -m pytest -q -rs` (sem ONNX) | **432 passed, 1 skipped** (o skip é o teste do YOLO real) |
| Estado intermediário só com a VISRES-305 (HEAD `54a8bb4` + código e testes da 305, montado com `git archive` no scratchpad, sem mexer no Git) | **400 passed, 1 skipped**; `okf_lint`, `ruff check` e `ruff format --check` OK |

## Resultados verificados em 01/12/2026 (etapas terminais, ADR 015)

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q -rs tests/unit/pipeline tests/unit/step_selector` | **74 passed**: `test_step.py` 19, `test_pipeline.py` 21, `test_example_pipeline.py` 2, `test_step_selector.py` 32 |
| `uv run python -m pytest -q -rs` (sem ONNX) | **431 passed, 1 skipped** (o skip é o teste do YOLO real) |
| Com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` | **Não executado** (sem modelos reais) |
| `uv run python -m pytest -q -rs experiments/...` (quatro pastas) | **Nenhum teste coletado** (as pastas locais só têm `__pycache__`) |
| `ruff check` e `ruff format --check` em `mlops_workflows tests scripts`; `ruff format --check docs`; `scripts/okf_lint.py`; `git diff --check` | OK |

- `test_pipeline.py` foi reescrito sem a finalização. Cobre uma etapa, sequencial, várias etapas terminais, ramos paralelos, etapas desconectadas, declaração fora da ordem topológica, preservação das instâncias, o campo `finalization` recusado, nomes duplicados, dependência inexistente e ciclos.
- `test_step_selector.py`: +2 testes (pipeline de uma etapa e declaração fora da ordem topológica). Os testes da finalização foram trocados por "retorno vazio com etapa terminal em andamento" e "ramo concluído enquanto outro segue pendente".

## Resultados verificados em 01/12/2026 (Pydantic na camada de pipeline, ADR 014)

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q -rs tests/unit/pipeline` | **42 passed** (19 de `Step`, 21 de `Pipeline`, 2 do pipeline de exemplo) |
| `uv run python -m pytest -q -rs tests/unit/step_selector` | **30 passed** |
| `uv run python -m pytest -q -rs` (sem ONNX) | **429 passed, 1 skipped** (o skip é o teste do YOLO real) |
| Com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` | **Não executado** (sem modelos reais nesta tarefa) |
| `uv run python -m pytest -q -rs experiments/...` (quatro pastas) | **Nenhum teste coletado**: as pastas `experiments/*/tests` locais só têm `__pycache__` |
| `ruff check` e `ruff format --check` em `mlops_workflows tests scripts`; `ruff format --check docs`; `scripts/okf_lint.py` | OK. `ruff check .` continua com 492 erros, todos em arquivos de terceiros não versionados de `experiments/` (situação já registrada em 27/11/2026) |

- Os testes de tipo deixaram de conferir o texto da mensagem. Eles conferem o `loc` e o `type` do erro informado pelo Pydantic.
- Testes novos: `dict` no lugar de artefato (2) e campo desconhecido no `Step`; `dict` no lugar de `Step` e preservação das instâncias no `Pipeline`.

## Resultados verificados em 30/11/2026 (seleção de etapas, VISRES-308)

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q -rs tests/unit/step_selector` | **30 passed** |
| `uv run python -m pytest -q -rs` (sem ONNX) | **424 passed, 1 skipped** (394 + 30; o skip é o teste do YOLO real) |
| Com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` | **Não executado** (sem modelos reais nesta tarefa) |
| `uv run python -m pytest -q -rs experiments/...` (quatro pastas) | **Nenhum teste coletado**: nesta branch os testes dos experimentos não são versionados (ficam nas branches dos PRs #9–#11); o `experiments/` local, não versionado, só tem `__pycache__` |
| `ruff check` e `ruff format --check` nos arquivos versionados e novos (comandos do handoff §3); `scripts/okf_lint.py` | OK |

- `tests/unit/step_selector/conftest.py` tem um `PlaceholderComponent` próprio, de propósito (decisão do usuário, ADR 013): o de `tests/unit/pipeline/conftest.py` não foi movido, para não mudar o escopo das outras suítes.

## Resultados verificados em 26/11/2026 (Pipeline, VISRES-305)

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q -rs tests/unit/pipeline` | **37 passed** (16 de `Step`, 19 de `Pipeline`, 2 do pipeline de exemplo) |
| `uv run python -m pytest -q -rs` (sem ONNX) | **394 passed, 1 skipped** (357 + 37; o skip é o teste do YOLO real) |
| Com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` | **391 passed** antes do ajuste final (roda uma inferência real do YOLO no teste de integração já existente); **não repetido** depois do ajuste, por decisão do usuário (sem modelos reais) |
| `uv run python -m pytest -q -rs experiments/mirage/tests experiments/e2e/tests experiments/florence2/tests experiments/qwen3vl/tests` | **332 passed, 1 skipped** (inalterado) |
| `ruff check .`, `ruff format --check .`, `scripts/okf_lint.py` | OK |

## Resultados verificados em 23/11/2026 (contagem de classes, VISRES-337)

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q -rs` (sem ONNX) | **357 passed, 1 skipped** (309 + 48 novos; o skip é o teste do YOLO real) |
| `uv run python -m pytest -q -rs experiments/mirage/tests experiments/e2e/tests experiments/florence2/tests experiments/qwen3vl/tests` | **332 passed, 1 skipped** (inalterado) |
| Testes novos isolados (`tests/unit/artifacts/class_count`, `tests/unit/components/class_counting`, `tests/integration/components/class_counting`) | **48 passed** (24 do artefato, 22 do componente, 2 de integração) |
| Com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` | **Não executado** (a tarefa não autorizou executar modelos) |
| `ruff check .`, `ruff format --check .`, `scripts/okf_lint.py` | OK |

## Resultados verificados (18/11/2026)

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q experiments/mirage/tests` (fora da suíte principal) | **81 passed** (34 do `run_poc` + 47 do avaliador; Python 3.12.14). Eram 69 antes da validação do nome do checkpoint (E3) |
| `uv run --no-project --python 3.10 --with pytest --with "pydantic>=2,<3" python -m pytest experiments/mirage/tests` | **81 passed** (Python 3.10 + Pydantic 2, ambiente temporário do `uv`) |
| `uv run python -m pytest -q experiments/mirage/tests experiments/e2e/tests experiments/florence2/tests` (fora da suíte principal) | **188 passed, 1 skipped** (18/11/2026, noite: 84 + 85 + 19; o skip é o teste do YOLO real, que exige `E2E_ALLOW_REAL_MODELS=1`). Antes, só `experiments/e2e`: **35 passed, 1 skipped** (o skip é o teste com o ONNX real). Uma execução com o ONNX configurado deu 36 passed, mas rodou o YOLO numa etapa em que os modelos não deviam ser executados (registrado no log) |
| `uv run python -m pytest -q -rs` (sem ONNX) | **286 passed, 1 skipped** (18/11/2026, noite). Antes: 277 + 1 skipped. Motivo do skip: `Detection model and image paths are not configured.` |
| Com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` | 253 passed antes do artefato de relatório; **não executado** depois, porque esta etapa não autorizou executar modelos |
| `uv run python scripts/okf_lint.py` | `OK: no problems found.` |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 134 files already formatted (inclui `experiments/`, `scripts/` e os blocos Python dos `.md`) |

A contagem por arquivo está em [status](status.md#resultados-de-testes-por-arquivo-17112026-validador-acrescentado-em-18112026).

## Evolução da contagem

| Data | Total | Mudança |
|---|---:|---|
| 16/11/2026 (relato) | 92 | Suíte com texto, visualizador e integração com `FakeDetector` |
| 17/11/2026 | 92 | Refatoração do visualizador: 6 testes adaptados ao novo contrato, sem testes novos |
| 17/11/2026 | 102 | +10 do VQA (1 da interface, 8 do componente, 1 de integração) |
| 17/11/2026 | 171 | +69 do parser de texto: 55 do parser, 7 do componente, 2 de integração, +4 de `Detection` e +1 do visualizador |
| 17/11/2026 | 218 | +47 de regressão P1–P3: +44 do parser e +3 do componente |
| 18/11/2026 | 250 | +32 do validador da documentação (`tests/unit/scripts/test_okf_lint.py`), incluindo um teste que valida o `docs/` real |
| 19/11/2026 (tarde) | 309 | +17 de `DetectionContent` (`tests/unit/artifacts/detection/test_detection_content.py`); os construtores duplicados do relatório passaram para `tests/unit/artifacts/report/conftest.py` |
| 19/11/2026 | 292 | Testes de artefatos separados em content e reference: os 69 testes foram só movidos, sem mudar o corpo (conferido pela árvore sintática); total inalterado |
| 18/11/2026 (tarde) | 253 | Validador com links relativos (ADR 008): 3 testes trocados e 3 novos, 35 no total |
| 18/11/2026 (tarde) | 278 | +25 do artefato de relatório (`tests/unit/artifacts/report/`). Fora da suíte: +12 do `run_poc` (81) e +36 de `experiments/e2e/` |
| 18/11/2026 (noite) | 287 | +9 do artefato de relatório (34 no total). Fora da suíte: `run_poc` 37, `experiments/e2e` 86, `experiments/florence2` 19 |
| 18/11/2026 (noite, Qwen3-VL) | 287 | Suíte principal inalterada. Fora da suíte: +26 de `experiments/qwen3vl` |
| 18/11/2026 (Fase 1 BCCD) | 292 | +5 do relatório (Qwen, avaliação). Fora da suíte: `experiments/mirage` 168 (+84, pareamento ótimo), `experiments/e2e` 105 (+19), `experiments/qwen3vl` 39 |
| 23/11/2026 | 357 | +48 da contagem de classes: 24 do artefato `class_count`, 22 do `ClassCountingComponent`, 2 de integração. Fora da suíte: 332 (inalterado) |
| 17/12/2026 (auditoria de testes) | 758 | +7: regressão da execução antiga presa em `running` (3 transições na API e 1 no Worker 2), 2 `real_mongo` (cadastro antigo recuperado pelo `PUT`, execução antiga que nunca sai de `queued`) e 1 do `sensor_data` no `ExecutionRecord`; −2 do `test_example_pipeline.py`, removido; 744 passed + 14 skipped |
| 17/12/2026 (revisão do ADR 025) | 753 | +10: limite de etapas (3), 422 da API para definições grandes (2), saídas do Worker 1 para 422, resposta inválida e 5xx (5); 741 passed + 12 skipped sem modelos e serviços reais |
| 17/12/2026 (ADR 025) | 743 | Pipelines declarativos: testes da definição, das specs, do grafo, do `YoloDetectorConfig`, da fábrica genérica e do fluxo com 5 pipelines; saíram os testes do `PipelineBuilder` e do `BloodCellsPipelineBuilder`; 734 passed + 9 skipped com o YOLO real |
| 16/12/2026 (ADR 024) | 669 | Duas APIs: +1 caso em cada serviço (sem as rotas do outro), +1 da Execution API só com execuções, +3 de flags e variáveis das APIs, +5 das entradas dos workers e +1 do cliente apontado para o serviço errado; 657 passed + 12 skipped |
| 15/12/2026 (antes do commit) | 657 | +1 dos mapas `PIPELINE_SETTINGS`/`FACTORIES` e +1 do Worker 2 com `class_names` errado; 645 passed + 12 skipped |
| 15/12/2026 (ADR 023) | 655 | +9 unitários do `YoloDetector` (`class_names` contra os metadados) e +1 `real_model`; 643 passed + 12 skipped |
| 14/12/2026 (ADR 022) | 645 | Dois workers e API: testes de API, cliente HTTP, Worker 1, fábrica de builders, fluxo dos dois workers e MongoDB real; 634 passed + 11 skipped |
| 07/12/2026 (VISRES-303) | 478 | +28 do `Event` (`tests/unit/event/`); 476 passed + 2 skipped sem ONNX |
| 04/12/2026 (reclassificação R1) | 450 | 30 casos movidos de `tests/unit/artifacts/` para `tests/integration/artifacts/`, sem mudar o corpo (conferido pela árvore sintática); total inalterado |
| 04/12/2026 (manhã) | 450 | +14 de integração (T1–T12): 13 determinísticos e 1 com o YOLO real (`real_model`); 448 passed + 2 skipped sem ONNX. Fora da suíte: 332 + 1 skipped (inalterado) |
| 04/12/2026 | 436 | ADR 016: −32 do `StepSelector`, +13 de `Step.execute()`, +18 do `WorkflowRunner`, +4 de integração do runner (435 passed + 1 skipped sem ONNX). Fora da suíte: 332 + 1 skipped (inalterado) |
| 01/12/2026 (noite) | 432 | +1 de `Pipeline` (ramos independentes) |
| 01/12/2026 (tarde) | 431 | Etapas terminais (ADR 015): `test_pipeline.py` reescrito (21, mesmo total), +2 no `StepSelector` (32) |
| 01/12/2026 | 429 | +5 do pipeline com Pydantic (3 de `Step`, 2 de `Pipeline`), depois dos 30 do `StepSelector` (30/11/2026, 424) |
| 26/11/2026 | 394 | +37 do pipeline (`tests/unit/pipeline/`): 16 de `Step`, 19 de `Pipeline`, 2 do pipeline de exemplo. Fora da suíte: 332 (inalterado) |
| 18/11/2026 (piloto BCCD) | 293 | +1 do relatório (`completed_inferences`). Fora da suíte: `experiments/e2e` 107 (+1 `draw_ground_truth`, +1 `completed_inferences`) |

## Casos cobertos nos componentes recentes

- **Visualizador:**
  - `prepare()` retorna `ImageContent` e `DetectionContent`;
  - desenho e pixel verde;
  - imagem original preservada;
  - zero detecções;
  - `prepare()` e `execute()` rejeitam entradas inválidas (incluindo dados crus no lugar de conteúdos).
- **VQA:**
  - interface abstrata;
  - `prepare()` retorna conteúdos e rejeita entradas inválidas;
  - pixels e pergunta são repassados;
  - resposta UTF-8 salva;
  - imagem protegida contra um answerer que a altera;
  - prompt vazio, resposta que não é texto e falha de inferência não geram saída;
  - integração com arquivos reais.

- **Pipeline:** cada inconsistência da VISRES-305 (IDs duplicados ou vazios, dependência externa, ciclo, autodependência, dependência repetida, nenhuma etapa), coleções mutáveis recusadas, imutabilidade e pipeline de exemplo aceito. Desde 01/12/2026, os erros são `ValidationError`, conferidos por `loc` e `type`, e há testes de `dict` no lugar de instâncias. Também desde 01/12/2026 não há finalização (ADR 015), e os testes cobrem várias etapas terminais e declaração fora da ordem topológica. Detalhes em [pipeline](pipeline.md#testes-verificados-em-10122026).

- **Execução das etapas (04/12/2026, ADR 016):** `Step.execute()` (ordem das entradas, conferência das saídas por tipo, nome, localização, quantidade e ordem, e as limitações dessa conferência) e `WorkflowRunner` (seleção por dependências e ordem de declaração, parada na primeira falha, conclusão conferida, reuso). A integração compara o runner com o encadeamento manual dos mesmos componentes. Detalhes em [WorkflowRunner](workflow-runner.md).

- **Contagem de classes:** modos genérico, restrito e `[]`; zeros; exclusões; zero detecções; confiança não filtrada; nomes não normalizados; detecções preservadas; entradas inválidas sem saída; ida e volta e revalidação do JSON. Detalhes em [contagem](component-class-counting.md#testes-verificados-em-23112026) e [artefato](artifact-class-count.md#testes-verificados-em-23112026).

## Comandos

```bash
ruff_files | xargs uv run ruff check            # função ruff_files no CLAUDE.md
ruff_files | xargs uv run ruff format --check
uv run python -m pytest -q -rs
DETECTION_MODEL_PATH="/caminho/best.onnx" \
DETECTION_IMAGE_PATH="/caminho/exemplo.jpg" \
uv run python -m pytest -q -rs
uv run python -m pytest -q -rs -m real_model       # só os testes com modelo real
uv run python -m pytest -q -rs -m "not real_model" # exclui os testes com modelo real
```

- **Parser de texto e componente:** só JSON; `[]` versus resposta malformada; três convenções de coordenadas; números não finitos; ordem e limites; rejeição total; `conf=None`; nenhum arquivo parcial. Detalhes em [interpretação](component-text-detection-parsing.md#testes-verificados-em-17112026).
- **Integração completa simulada:** `FakeAnswerer` → VQA → parser → visualizador (`tests/integration/components/text_detection_parsing/`).
