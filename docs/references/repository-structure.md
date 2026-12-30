---
type: Reference
title: Estrutura do repositório
description: Mapa real dos diretórios e módulos no checkout local.
tags:
- repository
- files
- structure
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

# Árvore real (17/11/2026; `docs/`, `scripts/`, `experiments/e2e/` e `artifacts/report/` atualizados em 18/11/2026)

`(nc)` = ainda não commitado.

```text
mlops-workflows/
├── CLAUDE.md                          # instruções para agentes (nc)
├── mlops_workflows/
│   ├── pipelines/                     # component_specs.py: specs leves do catálogo de componentes (ADR 025, 17/12/2026); builders e registry.py removidos
│   ├── repositories/                  # ExecutionRecord/Repository, JsonFileExecutionRepository, execution_update.py; PipelineRecord (definição declarativa, ADR 025)/Repository
│   ├── event/                         # Event: modelo Pydantic do pedido de processamento (VISRES-303, 07/12/2026, nc)
│   ├── execution/                     # Execution (diretório por execução, ADR 019); PipelineBuilder removido em 17/12/2026 (ADR 025)
│   ├── pipeline/                      # Step (com execute(), ADR 016), Pipeline (Pydantic, validados na criação; PR #12 + ADR 014; fluxo de dados, ADR 018), graph.py (regras de grafo, ADR 025)
│   ├── workflow_runner/               # WorkflowRunner, StepExecutionError (ADR 016, commit e17aa11); substitui o step_selector/ removido
│   ├── artifacts/
│   │   ├── interface.py               # ArtifactReference
│   │   ├── content.py                 # ArtifactContent
│   │   ├── image/                     # ImageReference / ImageContent
│   │   ├── video/                     # VideoReference / VideoContent
│   │   ├── detection/                 # detection.py, detection_content.py, detection_reference.py
│   │   ├── text/                      # TextReference / TextContent (nc)
│   │   ├── report/                    # ExecutionReport + Reference/Content (nc, 18/11/2026)
│   │   └── class_count/               # ClassCount + Reference/Content (nc, 23/11/2026)
│   └── components/
│       ├── interface.py               # Component
│       ├── object_detection/
│       │   ├── object_detector.py     # ObjectDetector
│       │   ├── object_detection_component.py
│       │   └── detectors/yolo_detector.py
│       ├── detection_visualization/   # DetectionVisualizationComponent (nc)
│       ├── visual_question_answering/ # VisualQuestionAnswerer + component (nc)
│       ├── text_detection_parsing/    # TextDetectionParser + component (nc)
│       └── class_counting/            # ClassCountingComponent (nc, 23/11/2026)
├── worker/                            # dois workers (ADR 022): preparation_handler/preparation (Worker 1: duas APIs), execution_handler/execution (Worker 2: só Execution API), api_client, connection (flags e variáveis), pipeline_factory (FACTORIES e build_pipeline, ADR 025), rabbitmq, submit
├── api/                               # duas APIs FastAPI (ADR 024, 16/12/2026; antes uma só, ADR 022)
│   ├── common.py                      # corpo bruto, respostas, erros → HTTP, documentos Mongo, flags/variáveis
│   ├── pipelines/                     # Pipeline API: app.py, mongo.py (coleção pipelines), __main__.py (porta 8001)
│   └── executions/                    # Execution API: app.py, mongo.py (coleção executions), __main__.py (porta 8002)
├── Dockerfile, .dockerignore          # uma imagem para as duas APIs e os dois workers (ADR 024)
├── docker-compose.yml                 # mongo, rabbitmq, pipeline-api, execution-api, worker-preparation, worker-execution (ADR 024)
├── examples/demo_detection.py
├── examples/demo_class_counting.py    # contagem a partir de um JSON de detecções ou do YOLO (nc, 23/11/2026)
├── experiments/mirage/              # prova de conceito isolada: run_poc.py, evaluate_detections.py, prompts/, tests/, ruff.toml, README (nc)
├── experiments/e2e/                 # drivers, anotações BCCD, formato do treino, avaliação, build_report, tests/ (nc, 18/11/2026)
├── experiments/qwen3vl/             # Qwen3-VL-2B GGUF com llama.cpp: run_qwen.py (stdlib, teto de memória), render.py, adaptador, tests/ (nc, 18/11/2026)
├── experiments/florence2/           # Florence-2 isolado: venv próprio, run_florence.py, render.py, adaptador, tests/ (nc, 18/11/2026)
├── tests/
│   ├── conftest.py                    # fixtures comuns: relatório e detections (R1, 04/12/2026); local_apis (as duas APIs em processo, 16/12/2026) e InMemoryPipelineRepository (14/12/2026)
│   ├── unit/api/, integration/api/    # Pipeline API e Execution API em processo, flags/variáveis; repositórios MongoDB reais (real_mongo)
│   ├── unit/worker/, integration/worker/   # handlers, cliente HTTP, adaptador pika, fluxo dos dois workers, RabbitMQ real (real_broker)
│   ├── unit/artifacts/{image,video,text,detection,report,class_count}/   # regras das classes (validação, retorno)
│   ├── unit/components/{object_detection,detection_visualization,visual_question_answering,text_detection_parsing,class_counting}/
│   ├── unit/event/                    # validações do Event (VISRES-303, 07/12/2026, nc)
│   ├── unit/execution/                # Execution (ADR 019); os testes do PipelineBuilder saíram em 17/12/2026
│   ├── unit/pipeline/                 # Step, Pipeline, pipeline de exemplo (PR #12) e Step.execute (test_step_execute.py, e17aa11)
│   ├── unit/workflow_runner/          # WorkflowRunner, com RecordingComponent local (ADR 016, e17aa11)
│   ├── integration/workflow_runner/   # fluxos pelo runner com componentes reais: detecção (FakeDetector no conftest.py), texto (FakeAnswerer), passagem de artefatos, falhas e reexecuções, YOLO real (real_model) (e17aa11; ampliado em cd7ef1e)
│   ├── integration/examples/          # demo_class_counting --detections como comando (cd7ef1e)
│   ├── unit/scripts/test_okf_lint.py  # testes do validador da documentação (nc)
│   ├── integration/artifacts/{image,video,text,detection,report,class_count}/   # arquivos gravados e lidos de verdade (text, detection, report e class_count desde o R1, 04/12/2026, nc)
│   └── integration/components/{object_detection,detection_visualization,visual_question_answering,text_detection_parsing,class_counting}/
├── scripts/okf_lint.py                # validador do bundle docs/, só biblioteca padrão (nc)
├── docs/                              # bundle OKF (reorganizado em 18/11/2026; nc)
│   ├── index.md, log.md, CLAUDE.md, handoff.md
│   ├── playbooks/, references/, diagrams/   # documentos vivos
│   └── adr/, plans/, reports/               # documentos temporais
├── outputs/                           # saídas locais (ignorado pelo Git)
├── .pre-commit-config.yaml, pyproject.toml, uv.lock, .python-version (3.12)
```

## Planejado, ainda não existe


## Observações

- Os testes não têm `__init__.py`. O pytest usa `--import-mode=importlib`, o que permite arquivos com o mesmo nome em `unit/` e `integration/`.
- Os testes de artefatos ficam em `tests/{unit,integration}/artifacts/<tipo>/`, separados em `test_<tipo>_content.py` e `test_<tipo>_reference.py` (19/11/2026).
- Os modelos `.onnx` e as imagens de teste ficam fora do repositório, em caminhos locais.
