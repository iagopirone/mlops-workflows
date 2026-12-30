---
type: Reference
title: Implantação com Docker Compose
description: Dockerfile único e docker-compose.yml com MongoDB, RabbitMQ, Pipeline API, Execution API e os dois workers; instalação do Compose, variáveis, volumes, caminhos dentro dos contêineres e o fluxo verificado com o YOLO real.
tags:
- docker
- deployment
- api
- worker
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-16T14:08:28-03:00"
evidence_basis: [verified]
---

# Implantação com Docker Compose

Decisão no [ADR 024](../adr/024-separate-pipeline-and-execution-apis.md), com a verificação completa na seção "Verificação". Os serviços estão descritos na [API](api.md) e no [worker](worker.md).

> **Verificado em 17/12/2026 ([ADR 025](../adr/025-declarative-pipeline-definitions.md)):** o mesmo Compose, sem mudanças, com pipelines declarativos. Três cadastros (células, células com limiar 0,5 e duas contagens) deram 3 execuções `succeeded`, e as detecções do limiar padrão são idênticas às de 16/12. O banco era novo (`MONGODB_DATABASE=mlops_workflows_declarative_compose`), e o volume foi mantido. As saídas também ficaram com dono root, e a posse foi devolvida com o mesmo `chown`. O corpo do cadastro abaixo mudou de formato.
>
> **Verificado em 16/12/2026:** `docker compose config`, build, os seis serviços de pé e o fluxo completo com o YOLO real (`succeeded`, 17 detecções, idênticas às do teste sem Docker).

## Instalação do Compose (Debian)

O Docker desta máquina vem do pacote Debian `docker.io` (26.1.5). O Compose é o pacote do mesmo repositório, que instala o plugin `docker compose`:

```bash
sudo apt install docker-compose      # 2.26.1 no Debian trixie
docker compose version
```

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `Dockerfile` | `python:3.12-slim` com o `uv` 0.12.5. Instala as dependências (`uv sync --frozen --no-dev --no-install-project --extra api --extra worker`) antes de copiar o código, e copia `mlops_workflows/`, `api/` e `worker/` para `/app`. O `.venv` vai para o `PATH`. Uma imagem para os quatro serviços de aplicação |
| `.dockerignore` | Deixa de fora `.git`, `.venv`, `experiments`, `outputs`, `data`, `models`, `docs`, `tests` e os caches |
| `docker-compose.yml` | Os seis serviços abaixo |

O projeto não tem `[build-system]` e não é instalado no ambiente virtual. Por isso o código roda de `/app`, com `python -m ...`, e não com `uv run`.

**Dependências de sistema (verificado em 16/12/2026):** nenhuma falta na `python:3.12-slim`.

- O OpenCV 5.0.0 (`opencv-python-headless`) e o ONNX Runtime 1.31.1 importam dentro da imagem.
- A sessão ONNX abre com o `best.onnx`, e o `cv2.imencode`/`imdecode` funciona.
- O `ldd` das bibliotecas `.so` dos dois pacotes não acusa nada faltando.

Por isso o `Dockerfile` não instala nenhum pacote `apt`.

## Serviços

| Serviço | Comando | Porta no host | Variáveis | Depende de |
|---|---|---|---|---|
| `mongo` | `mongo:8` | nenhuma | — (volume `mongo-data`) | — |
| `rabbitmq` | `rabbitmq:4-management` | nenhuma | — | — |
| `pipeline-api` | `python -m api.pipelines` | 8001 | `MONGODB_URL`, `MONGODB_DATABASE`, `API_HOST=0.0.0.0`, `API_PORT=8001` | `mongo` saudável |
| `execution-api` | `python -m api.executions` | 8002 | `MONGODB_URL`, `MONGODB_DATABASE`, `API_HOST=0.0.0.0`, `API_PORT=8002` | `mongo` saudável |
| `worker-preparation` | `python -m worker.preparation` | — | `RABBITMQ_URL`, `PIPELINE_API_URL`, `EXECUTION_API_URL` | `rabbitmq` saudável, as duas APIs iniciadas |
| `worker-execution` | `python -m worker.execution` | — | `RABBITMQ_URL`, `EXECUTION_API_URL`, `DATA_DIR=/data`, `MAX_PARALLEL_STEPS` (padrão 4, [ADR 026](../adr/026-parallel-step-execution.md)) | `rabbitmq` saudável, `execution-api` iniciada |

- As duas APIs usam o mesmo MongoDB e o mesmo banco (`MONGODB_DATABASE`, padrão `mlops_workflows`), cada uma com a sua coleção.
- O `worker-execution` **não recebe** o endereço da Pipeline API. Verificado nos logs: só chamou `execution-api:8002`.
- O MongoDB e o RabbitMQ **não publicam portas no host**. Os serviços os alcançam pela rede do Compose (`mongo:27017`, `rabbitmq:5672`), então o Compose não disputa portas com os contêineres avulsos `mongo` e `rabbitmq` desta máquina. Os nomes dos contêineres (`mlops-workflows-*-1`) também não conflitam. Para abrir o painel do RabbitMQ, publique a 15672 num arquivo de *override*.
- Cada serviço de aplicação pode ser iniciado, reiniciado ou escalado sozinho (`docker compose up -d execution-api`).

## Volumes e caminhos

| No host (variável do Compose) | No contêiner | Usado por |
|---|---|---|
| `HOST_DATA_DIR` (padrão `./data`) | `/data` | `worker-execution`: imagens de entrada e `outputs/<shop>/<sensor>/<execution_id>/` |
| `HOST_MODEL_DIR` (padrão `./models`) | `/models` (só leitura) | `worker-execution`: modelos ONNX |

- Os caminhos gravados no cadastro e no evento são lidos pelo `worker-execution`, então precisam ser caminhos **de dentro do contêiner** (`/models/best.onnx`, `/data/in.jpg`).
- Se as pastas não existirem, o Docker as cria **com dono root**. Na verificação, as duas variáveis apontaram para a pasta de evidências, fora do Git, para não criar `data/` e `models/` dentro do repositório.

## Comandos (os mesmos da verificação)

```bash
export HOST_DATA_DIR=/caminho/data HOST_MODEL_DIR=/caminho/models   # best.onnx em models/, in.jpg em data/
docker compose config
docker compose up -d --build --wait
curl -X POST http://127.0.0.1:8001/pipelines -H 'content-type: application/json' -d '{
  "pipeline_id": "blood-cells",
  "steps": [
    {"step_name": "detect",
     "component": {"type": "yolo_object_detection", "model_path": "/models/best.onnx"},
     "inputs": ["event.sensor_data"]},
    {"step_name": "visualize",
     "component": {"type": "detection_visualization"},
     "inputs": ["event.sensor_data", "detect.detections"]},
    {"step_name": "count",
     "component": {"type": "class_counting", "classes": ["RBC", "WBC", "Platelets"]},
     "inputs": ["detect.detections"]}]}'
docker compose run --rm --no-deps worker-execution python -m worker.submit \
    --pipeline-id blood-cells --image /data/in.jpg --shop shop01 --sensor cam01
docker compose logs worker-preparation        # mostra o execution_id
curl http://127.0.0.1:8002/executions/<execution_id>
docker compose down                           # mantém o volume mongo-data; -v o remove
```

## Limitações observadas

- **Saídas com dono root:** a imagem roda como root, então os arquivos gravados no volume do host ficam com uid 0. Na verificação, a posse foi devolvida com `docker run --rm -v <data>:/data mlops-workflows:local chown -R 1001:1001 /data/outputs`. Rodar a imagem com outro usuário fica como pendência.
- **Datas em UTC no contêiner** (`2026-12-16T17:26:15Z`), porque a imagem não define fuso. Fora do Docker, elas saem no fuso local.
- Os workers só esperam as APIs **iniciarem** (sem `healthcheck` HTTP). Na verificação, as APIs ficaram prontas antes do primeiro evento. Um evento que chegue antes disso cai no `RETRY` que já existe.
- O aviso de obsolescência do `BlockingConnection` do pika aparece nos logs dos workers (limitação já registrada no ADR 021).
