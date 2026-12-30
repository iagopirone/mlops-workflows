---
type: Reference
title: Definição do pipeline e execuções
description: Definição declarativa (PipelineRecord), catálogo de componentes (specs e fábricas), build_pipeline e Execution — diretório exclusivo por execução, montagem do Pipeline a partir da definição e do Event, validações, uso, limitações e testes.
tags:
- pipeline
- execution
- event
- architecture
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-10T10:04:35-03:00"
evidence_basis: [verified, approved]
---

# Definição do pipeline e execuções

> **Atualização de 17/12/2026 ([ADR 025](../adr/025-declarative-pipeline-definitions.md)):** o `PipelineBuilder`, o `BloodCellsPipelineBuilder` e o `create_builder` foram removidos. A definição passou a ser **declarativa**, no `PipelineRecord`, e o Worker 2 monta o `Pipeline` com a função genérica `build_pipeline`. O `Execution` não mudou. Branch `feature/pipelines-declarativos`, em PR empilhado sobre o #22.

A separação entre definição e execução vem do [ADR 019](../adr/019-pipeline-definition-and-execution.md) (10/12/2026). A forma declarativa vem do [ADR 025](../adr/025-declarative-pipeline-definitions.md).

## Problema resolvido

Um `Pipeline` guarda componentes vivos e destinos fixos, então não pode ser cadastrado nem reaproveitado entre execuções. Por isso:

- a **definição** (`PipelineRecord`) é só dados: etapas, componentes tipados e conexões por nome. É validada inteira no cadastro, sem abrir modelos;
- cada **execução** (`Execution`) tem identificador e diretório próprios;
- o `Pipeline` de cada execução é montado de novo pelo `build_pipeline`, a partir da cópia da definição gravada no `ExecutionRecord`, com o `sensor_data` do evento como entrada.

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `mlops_workflows/repositories/pipeline_record.py` | `PipelineRecord`, `StepDefinition`, `EVENT_SENSOR_DATA` |
| `mlops_workflows/pipelines/component_specs.py` | Specs dos componentes (configuração + portas), `OutputSlot`, `ComponentSpec` |
| `mlops_workflows/pipeline/graph.py` | Regras de grafo comuns ao `PipelineRecord` e ao `Pipeline` |
| `mlops_workflows/execution/execution.py` | `Execution` e o tipo `PathSegment` (nome de diretório simples) |
| `worker/pipeline_factory.py` | `FACTORIES`, `ComponentFactory`, `PipelineFactory` e `build_pipeline` (só o Worker 2) |

## Definição declarativa (`PipelineRecord`)

```json
{
  "pipeline_id": "detection-and-count",
  "steps": [
    {"step_name": "detect",
     "component": {"type": "yolo_object_detection", "model_path": "/models/best.onnx",
                   "confidence_threshold": 0.5},
     "inputs": ["event.sensor_data"]},
    {"step_name": "count",
     "component": {"type": "class_counting", "classes": ["RBC"]},
     "inputs": ["detect.detections"]}
  ]
}
```

- **`StepDefinition`:**
  - `step_name`: `^[A-Za-z0-9][A-Za-z0-9_-]*$`, sem ponto, porque vira prefixo de arquivo;
  - `component`: uma spec, escolhida por `type`;
  - `inputs`: fontes, **na ordem** que o componente espera;
  - `depends_on`: opcional, só para impor ordem sem passar dados. Recusa a própria etapa e nomes repetidos;
  - a propriedade `dependencies` devolve os produtores das entradas mais o `depends_on`, sem repetição.
- **Fontes:** `event.sensor_data` ou `<step>.<saída>`.
- **`PipelineRecord(pipeline_id, steps, active=True)`**, com **1 a 20 etapas** (`MAX_STEPS`). O limite mantém a busca de ciclos, que é recursiva, longe do limite de recursão do Python: uma cadeia de 1200 etapas declarada de trás para frente respondia 500. Ele também limita quantos componentes e modelos uma execução cria de uma vez. O validador confere, nesta ordem:
  1. nomes de etapa únicos;
  2. para cada etapa: o número de entradas, a existência de cada fonte e o tipo de cada fonte contra o que o componente espera;
  3. dependências conhecidas;
  4. ausência de ciclos;
  5. um tipo só para `event.sensor_data`, exposto em `sensor_data_type`.
- **A ordem das etapas na lista não importa.**
- A configuração é gravada normalizada, com os padrões preenchidos (por exemplo, `confidence_threshold: 0.25`).

## Catálogo de componentes

| `type` | Componente | Configuração | Entradas | Saída (nome, tipo, arquivo) |
|---|---|---|---|---|
| `yolo_object_detection` | `ObjectDetectionComponent` + `YoloDetector` | `model_path`, `class_names`, `confidence_threshold`, `iou_threshold` (`YoloDetectorConfig`) | `image` | `detections`, `detection`, `detections.json` |
| `detection_visualization` | `DetectionVisualizationComponent` | — | `image`, `detection` | `annotated_image`, `image`, `annotated.png` |
| `class_counting` | `ClassCountingComponent` | `classes`: lista sem repetição ou `null` | `detection` | `class_counts`, `class_count`, `counts.json` |

- **Specs** (leves, só Pydantic): `strict`, `extra="forbid"`, `frozen`. As portas são `ClassVar` (`inputs`, `outputs`). Usadas pelas APIs e pelos workers.
- **Fábricas** (`FACTORIES`, no Worker 2): `(spec, saídas) -> Component`. Importam o YOLO e o OpenCV.
- **Componente novo:** uma spec, um item na união `ComponentSpec` e uma fábrica. Os testes de sincronia acusam a falta de uma das partes.

## `build_pipeline(definition, execution, factories=FACTORIES)`

- `@validate_call` estrito.
- `ValueError("Definition 'x' cannot build pipeline 'y'.")` quando o `pipeline_id` do evento é outro.
- Cria **todas** as referências de saída primeiro, em `<execution_dir>/<step_name>.<arquivo>`, com o nome `<step_name>.<saída>`. Só depois resolve as entradas, e por isso a ordem de declaração não importa.
- `ValueError("No factory for component type: X")` quando falta a fábrica.
- Devolve `Pipeline(pipeline_id, inputs=(event.sensor_data,), steps)`, que revalida tudo com os componentes reais ([ADR 018](../adr/018-data-flow-validated-on-construction.md)).

## `Execution`

- `BaseModel` com `strict=True`, `extra="forbid"` e `frozen=True`.
- Campos: `execution_id` (`PathSegment`), `event` (`InstanceOf[Event]`) e `output_dir` (texto não vazio). A propriedade `output_path` devolve `Path(output_dir)`.
- **`Execution.start(event, output_root: Path, execution_id=None)`:**
  - gera `uuid4().hex` quando o id não é dado;
  - cria `<output_root>/<shop_id>/<sensor_id>/<execution_id>` com `mkdir(parents=True, exist_ok=False)`;
  - **diretório existente:** `FileExistsError`, e nada é sobrescrito;
  - **`shop_id`, `sensor_id` ou `execution_id` que não são um nome de diretório simples** (`^[A-Za-z0-9][A-Za-z0-9._-]*$`): `ValidationError`, antes de criar qualquer diretório;
  - `output_root` precisa ser `Path`.

## Uso

```python
execution = Execution.start(event, Path("outputs"))
pipeline = build_pipeline(definition, execution)  # abre o modelo aqui
WorkflowRunner().run(pipeline)
```

Nos workers, `definition` é `record.pipeline`, a cópia gravada no `ExecutionRecord` ([worker](worker.md)).

## Limitações e pendências

- **Sem limpeza:** se o `build_pipeline` ou a execução falharem, o diretório fica vazio ou incompleto. Desde 17/12/2026, uma falha na construção (por exemplo, um `class_names` errado) sempre deixa o diretório vazio, porque o modelo é aberto depois do `Execution.start`.
- **O modelo é aberto a cada execução**, uma vez por etapa de detecção, e todos os componentes são criados antes de executar: N detectores = N modelos na memória ao mesmo tempo. O limite de 20 etapas mitiga parcialmente, mas **não garante** que o Worker 2 tenha memória para qualquer combinação de componentes. Cache e gerenciamento de recursos estão fora do escopo.
- **O histórico depende do catálogo atual:** a cópia em cada `ExecutionRecord` é revalidada contra as specs de hoje. Remover um tipo, renomear um campo ou acrescentar um campo obrigatório deixa ilegíveis todas as execuções passadas que o usam. Até existir versionamento, specs só mudam de forma compatível.
- **Registros antigos** (com `config` ou `pipeline_config`) não validam mais. Efeitos e o recadastro pelo `PUT` estão no [ADR 025](../adr/025-declarative-pipeline-definitions.md#consequências-e-limitações).
- **Caminhos recebidos de fora** (`model_path` e a imagem do evento) não são restringidos: o Worker 2 abre qualquer arquivo que consiga ler. Antes de permitir acesso não confiável, é preciso restringi-los a pastas configuradas. Os caminhos de saída são seguros.
- **Sem entradas fixas** (por exemplo, o prompt do VQA): o pipeline de texto ainda não pode ser cadastrado.
- **Specs sem versão.**

## Testes (verificados em 17/12/2026)

| Arquivo | O que cobre |
|---|---|
| `tests/unit/execution/test_execution.py` | layout do diretório; id novo a cada execução; diretório existente recusado; identificadores inválidos como caminho; modelo estrito e imutável |
| `tests/unit/repositories/test_pipeline_record.py` | definições válidas, inclusive em ordem invertida; cada recusa do validador; dependências deduzidas; ida e volta pelo JSON |
| `tests/unit/pipelines/test_component_specs.py` | discriminação por `type`; padrões gravados; configurações inválidas |
| `tests/unit/pipeline/test_graph.py` | duplicados, dependências desconhecidas e ciclos |
| `tests/unit/worker/test_pipeline_factory.py` | sincronia entre specs e fábricas; portas iguais às dos componentes reais; configuração do YOLO; nomes e caminhos das saídas; `depends_on`; id errado; fábrica ausente; fábricas substituíveis |
| `tests/integration/workflow_runner/test_execution_flow.py` | 5 pipelines cadastrados pela API e executados com detector simulado: só detecção, detecção + contagem, células, duas contagens, dois detectores com limiares diferentes; ordem invertida; duas execuções sem sobrescrita |
