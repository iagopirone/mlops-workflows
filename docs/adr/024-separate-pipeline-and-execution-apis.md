---
type: ADR
title: "ADR 024 — Pipeline API e Execution API separadas"
description: A API única do ADR 022 vira dois serviços FastAPI independentes, a Pipeline API (cadastro) e a Execution API (registros de execução). O Worker 1 fala com as duas e o Worker 2 só com a Execution API, pelos mesmos clientes HTTP com endereços próprios. O MongoDB é o mesmo, com uma coleção por API. Os endereços vêm de flags ou variáveis de ambiente, e há Docker Compose.
tags:
- adr
- api
- worker
- mongodb
- docker
- architecture
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-16T14:08:28-03:00"
evidence_basis: [approved, verified]
---

# ADR 024 — Pipeline API e Execution API separadas

- **Status:** Aceito. A decisão é do líder e foi trazida pelo usuário em 15/12/2026. O plano e as escolhas (Compose completo, flags com padrão no ambiente, subpacotes em `api/` e branch nova) foram aprovados pelo usuário ([plano](../plans/2026-12-16-plan-split-apis.md)). Implementado na branch `feature/separa-apis`.
- **Altera:** o [ADR 022](022-two-workers-crud-api.md), itens 4 e 6, nos pontos "uma API" e "`--api-url`". Ganhou uma seção de atualização.
- **Não altera:** a construção dos pipelines (`PipelineBuilder`, `pipeline_factory`, `BloodCellsPipelineBuilder`), que será generalizada numa mudança posterior. Também ficam iguais os contratos dos repositórios, os handlers, as filas e a tabela de `Outcome`.

## Contexto

- A API do ADR 022 tinha **duas responsabilidades num processo só**: o cadastro de pipelines e os registros de execução. Era um único `create_app(pipelines, executions)` e um único `python -m api`.
- O líder pediu **dois serviços**, para que cada um seja iniciado, configurado e implantado sem depender do outro.
- O Worker 2 só usa execuções, mas recebia o endereço de uma API que também servia pipelines.
- Situação verificada no código antes da mudança:
  - `HttpPipelineRepository` e `HttpExecutionRepository` **já recebiam cada um o seu `httpx.Client`**, mas os workers criavam um cliente só, a partir de `--api-url`;
  - não havia Docker Compose nem Dockerfile, e a configuração era feita só por flags.

## Decisão

1. **Dois serviços FastAPI, em subpacotes de `api/`:**

   | Serviço | Código | Entrada | Porta padrão | Coleção |
   |---|---|---|---|---|
   | Pipeline API | `api/pipelines/` (`create_pipeline_app(pipelines, pipeline_settings)`, `MongoPipelineRepository`) | `python -m api.pipelines` | 8001 | `pipelines` |
   | Execution API | `api/executions/` (`create_execution_app(executions)`, `MongoExecutionRepository`) | `python -m api.executions` | 8002 | `executions` |

   Os endpoints, os corpos e os códigos de erro são **os mesmos** do ADR 022, divididos por recurso. `api/app.py`, `api/mongo.py` e `api/__main__.py` foram removidos.
2. **Código comum em `api/common.py`:** `RawBody`, `json_response`, `ConflictError`, `add_error_handlers(app, not_found)` (o mesmo mapeamento 404/409/422 de antes), `to_document`/`from_document` e `service_arguments`. É conhecimento que precisa evoluir junto nos dois serviços (DRY). Não é uma camada nova.
3. **A Execution API não conhece pipelines:** `create_execution_app` recebe só o `ExecutionRepository` e não importa o `PIPELINE_SETTINGS`. Verificado num processo à parte: ela **não carrega o `onnxruntime` nem o `registry`**, mas **ainda carrega o OpenCV**, pela cadeia `execution_update` → `reference_serialization` → referências de imagem e vídeo.
4. **Clientes HTTP sem mudança de código.** O endereço é o `base_url` do `httpx.Client` injetado, então adaptar os `Http*Repository` aos dois endereços não exigiu mexer nas classes. A ligação acontece nas entradas:
   - **Worker 1** (`worker/preparation.py`): dois clientes, `--pipeline-api-url` → `HttpPipelineRepository` e `--execution-api-url` → `HttpExecutionRepository`;
   - **Worker 2** (`worker/execution.py`): um cliente, `--execution-api-url` → `HttpExecutionRepository`. **Não existe flag de Pipeline API** (testado).
   - O `--api-url` saiu.
5. **Configuração: flags com padrão no ambiente.** Cada flag lê uma variável e, sem ela, usa um padrão local:

   | Onde | Flag | Variável | Padrão |
   |---|---|---|---|
   | APIs | `--mongo-url` | `MONGODB_URL` | `mongodb://localhost:27017` |
   | APIs | `--database` | `MONGODB_DATABASE` | `mlops_workflows` |
   | APIs | `--host` | `API_HOST` | `127.0.0.1` |
   | APIs | `--port` | `API_PORT` | 8001 ou 8002 |
   | Workers e `submit` | `--amqp-url` | `RABBITMQ_URL` (o mesmo nome do marcador `real_broker`) | `amqp://guest:guest@localhost:5672/%2F` |
   | Worker 1 | `--pipeline-api-url` | `PIPELINE_API_URL` | `http://127.0.0.1:8001` |
   | Workers 1 e 2 | `--execution-api-url` | `EXECUTION_API_URL` | `http://127.0.0.1:8002` |
   | Worker 2 | `--data-dir` | `DATA_DIR` | obrigatório quando a variável não existe |

6. **Mesmo MongoDB e mesmo banco** (decisão do usuário, "inicialmente"). Cada API recebe só a coleção dela.
7. **Docker:**
   - um `Dockerfile` (`python:3.12-slim` com o `uv` 0.12.5, `uv sync --frozen --no-dev --no-install-project --extra api --extra worker`), usado pelos quatro serviços, cada um com o seu `command`;
   - `docker-compose.yml` com `mongo`, `rabbitmq`, `pipeline-api`, `execution-api`, `worker-preparation` e `worker-execution`;
   - o `worker-execution` recebe só a `EXECUTION_API_URL` e não depende da `pipeline-api`.

## Alternativas

| Alternativa | Por que não |
|---|---|
| Manter uma API e separar só as rotas (`APIRouter`) | Não permite iniciar nem implantar cada serviço sozinho, que é o pedido |
| Dois pacotes de topo (`pipeline_api/`, `execution_api/`) | Duplicaria os auxiliares ou exigiria um terceiro pacote. Os subpacotes de `api/` dividem o `common.py` sem acoplar as entradas |
| Parâmetro `base_url` nos `Http*Repository` | Tiraria da entrada a decisão de configuração. O cliente injetado já carrega endereço e timeout (DIP), e os testes usam o `TestClient` no lugar dele |
| `pydantic-settings` para a configuração | Seria dependência nova. Com `os.environ.get` como padrão das flags, a mudança é mínima e cada valor continua validado pelo `argparse` (`type=int`, `type=Path`) |
| Uma imagem por serviço | Os quatro serviços usam as mesmas dependências. Um `Dockerfile` só é mais simples, e a independência vem dos serviços do Compose, não da imagem (KISS/YAGNI) |
| Um extra do `pyproject` por API | O código das duas usa `fastapi`, `uvicorn` e `pymongo`. Separar não traria ganho hoje (YAGNI) |
| Bancos diferentes por API | Fora do escopo: o requisito pede a mesma instância por enquanto. O `--database` de cada serviço já permite separar depois |

## Princípios e trade-offs

- **SRP:** cada serviço tem uma razão de mudança: o cadastro ou o ciclo de vida das execuções.
- **DIP/LSP:** os handlers continuam dependendo de `PipelineRepository`-like e de `ExecutionRepository`. A troca de endereço fica só na composição (`__main__`).
- **ISP:** o Worker 2 recebe só o que usa (Execution API). O `HttpPipelineRepository` continua só com `get`.
- **DRY:** `common.py` evita duas cópias do mapeamento de erros e da leitura do corpo bruto. Os auxiliares dos testes (`post`, `patch`, `CONFIG`) ficaram duplicados de propósito entre os dois arquivos de teste, porque com `--import-mode=importlib` um módulo de teste não importa outro com facilidade.
- **Custo:** mais um processo para operar, e a configuração de cada worker passou a ter dois endereços.

## Consequências e limitações

- **Mesmo MongoDB e mesmo banco:** a separação é de processo e de responsabilidade, não de dados. Uma falha do Mongo derruba as duas APIs.
- **A Execution API ainda importa o OpenCV** (item 3). Tirá-lo exigiria separar a serialização das referências das classes de conteúdo, o que fica fora do escopo.
- **Os arquivos gravados pelo `worker-execution` no volume do host ficam com dono root** (uid 0), porque a imagem roda como root. Rodar como outro usuário seria uma mudança fora do escopo e ficou como pendência.
- **No contêiner, as datas ficam em UTC** (`Z`), porque a imagem não define fuso. Fora do Compose, elas saem no fuso local. Nos dois casos, o valor tem fuso explícito.
- **Caminhos no Compose:** o `model_path` do cadastro e o `--image` do evento precisam ser caminhos de dentro do contêiner (`/models/...`, `/data/...`). O `submit` roda com `docker compose run --rm worker-execution python -m worker.submit ...`.
- **Workers antes das APIs:** o Compose só espera as APIs iniciarem, sem `healthcheck`. Um evento que chegue antes disso cai no `RETRY` que já existe (API indisponível).
- **MongoDB e RabbitMQ do Compose sem portas no host:** os serviços se alcançam pela rede do Compose. Assim não há conflito com os contêineres avulsos `mongo` e `rabbitmq` desta máquina.

## Verificação (16/12/2026)

Tudo verificado na branch `feature/separa-apis`, com os serviços e o modelo reais:

1. **Teste manual com os processos locais:** as duas APIs (`python -m api.pipelines`, `python -m api.executions`), os dois workers, o RabbitMQ 4.4.1, o MongoDB `mongo:8` (banco `mlops_workflows_e2e`) e o YOLO ONNX real. Resultado `succeeded`, 17 detecções (15 RBC, 1 WBC, 1 Platelets), com a imagem conferida.
   - Pelos logs, o Worker 1 chamou `GET :8001/pipelines/blood-cells` e `POST :8002/executions`, e o Worker 2 só chamou a `:8002` (`PATCH`, `GET`, `PATCH`).
   - `GET :8001/executions/x` deu `404 Not Found` (rota inexistente), e `GET :8002/executions/x` deu `404 Execution not found`.
2. **Docker Compose:**
   - instalado pelo pacote Debian `docker-compose` 2.26.1, do mesmo repositório que o `docker.io` 26.1.5. Foi instalado pelo usuário, porque exige `sudo`;
   - `docker compose config` válido;
   - build da imagem e `up -d --build --wait` com os seis serviços (`mongo` e `rabbitmq` *healthy*).
3. **Dependências de sistema:** nenhuma faltou na `python:3.12-slim`, e o risco que estava registrado não se confirmou:
   - o OpenCV 5.0.0 e o ONNX Runtime 1.31.1 importam dentro da imagem;
   - a sessão ONNX abre com o `best.onnx`, e o `cv2.imencode`/`imdecode` funciona;
   - o `ldd` das bibliotecas `.so` do `cv2` e do `onnxruntime` não acusa nada faltando.

   O `Dockerfile` não precisou de pacotes `apt`.
4. **Fluxo completo pelo Compose:**
   - cadastro na `:8001` com `model_path` `/models/best.onnx`;
   - evento publicado com `docker compose run --rm --no-deps worker-execution python -m worker.submit ... --image /data/in.jpg`;
   - resultado `succeeded`, com as 3 saídas e 17 detecções. O `detections.json` é **idêntico byte a byte** ao do teste local;
   - nos logs, o `worker-execution` só chamou `execution-api:8002`;
   - no Mongo do Compose, as coleções `pipelines` (1) e `executions` (1).
5. **Testes:** suíte 657 passed + 12 skipped; com o modelo e os serviços reais (`real_model`, `real_mongo`, `real_broker`), 12 passed; experimentos 332 + 1 skipped.

As evidências ficam fora do Git, em `outputs/e2e/2026-12-16-split-apis-manual/` e `outputs/e2e/2026-12-16-split-apis-compose/`.
- Continuam valendo as limitações do ADR 022: sem autenticação, registro `queued` sem publicação e `try_start` sem resposta.

## Atualização de 17/12/2026 (ADR 025)

- A Pipeline API passou a ser `create_pipeline_app(pipelines)`, sem `pipeline_settings`. O `PipelineRecord` se valida sozinho, e o 409 "sem builder" deixou de existir: uma definição inválida recebe 422.
- **A Pipeline API não importa mais o `onnxruntime` nem o OpenCV.** Um teste em subprocesso garante isso. A limitação "a Pipeline API importa o `onnxruntime` e o OpenCV" deste ADR e do ADR 022 foi resolvida.
- O `DELETE` passou a revalidar o registro desativado.
- A construção dos pipelines, citada em "Não altera" como mudança posterior, foi generalizada pelo [ADR 025](025-declarative-pipeline-definitions.md). Os dois serviços, as portas, o Compose e a divisão por recurso não mudaram, e o fluxo foi repetido pelo Compose com o YOLO real.
