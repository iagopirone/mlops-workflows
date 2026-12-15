---
type: Reference
title: Definição do pipeline e execuções
description: Execution e PipelineBuilder em mlops_workflows/execution/ — diretório exclusivo por execução, montagem do Pipeline a partir do Event, validações, uso, limitações e testes.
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

Implementado em 10/12/2026 (item 7 do roteiro de melhorias), na branch `feature/definicao-execucao`, ainda sem commit. A decisão e as alternativas estão no [ADR 019](../adr/019-pipeline-definition-and-execution.md).

## Problema resolvido

Um `Pipeline` guarda componentes com destinos fixos. Antes desta mudança, executar o mesmo pipeline duas vezes sobrescrevia os arquivos da execução anterior, e o `Event.sensor_data` não tinha como chegar à primeira etapa. Agora:

- a **definição** (`PipelineBuilder`) é reutilizável e guarda as dependências caras, como um detector carregado;
- cada **execução** (`Execution`) tem identificador e diretório próprios;
- o `Pipeline` de cada execução é montado de novo, com o `sensor_data` do evento como entrada.

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `mlops_workflows/execution/execution.py` | `Execution` e o tipo `PathSegment` (nome de diretório simples) |
| `mlops_workflows/execution/pipeline_builder.py` | `PipelineBuilder` (fábrica abstrata) |
| `mlops_workflows/pipelines/blood_cells.py` | `BloodCellsPipelineBuilder` e `BloodCellsSettings` (desde 11/12 e 14/12/2026) |
| `worker/pipeline_factory.py` | `create_builder(pipeline_id, config)`: builder a partir da cópia da configuração ([ADR 022](../adr/022-two-workers-crud-api.md)) |

## `Execution`

- `BaseModel` com `strict=True`, `extra="forbid"` e `frozen=True`.
- Campos: `execution_id` (`PathSegment`), `event` (`InstanceOf[Event]`) e `output_dir` (texto não vazio). A propriedade `output_path` devolve `Path(output_dir)`.
- **`Execution.start(event, output_root: Path, execution_id=None)`:**
  - gera `uuid4().hex` quando o id não é dado;
  - cria `<output_root>/<shop_id>/<sensor_id>/<execution_id>` com `mkdir(parents=True, exist_ok=False)`;
  - **diretório existente:** `FileExistsError`, e nada é sobrescrito;
  - **`shop_id`, `sensor_id` ou `execution_id` que não são um nome de diretório simples** (`^[A-Za-z0-9][A-Za-z0-9._-]*$`), como `..`, `.`, `a/b`, `-x` ou nomes com espaço: `ValidationError`, antes de criar qualquer diretório. Isso impede escapar de `output_root`;
  - `output_root` precisa ser `Path` (texto é recusado).
- O `Event` não mudou: aceita qualquer identificador não vazio. A restrição vale só para virar caminho.

## `PipelineBuilder`

| Membro | Tipo | Papel |
|---|---|---|
| `pipeline_id` | propriedade abstrata | identificador que o builder atende |
| `fixed_inputs` | propriedade, padrão `()` | entradas externas comuns a todas as execuções (por exemplo, um prompt) |
| `create_steps(execution)` | abstrato | cria os componentes e as referências de saída dentro de `execution.output_path` |
| `build(execution)` | concreto, `@validate_call` estrito | confere o `pipeline_id` do evento e devolve o `Pipeline` |

`build` levanta:
- `ValueError` quando `execution.event.pipeline_id` não é o do builder;
- `ValidationError` quando o argumento não é `Execution`, ou quando as etapas não formam um pipeline válido com `inputs=(event.sensor_data, *fixed_inputs)`. Por exemplo: `sensor_data` de tipo que a primeira etapa não aceita, ou etapa que lê um arquivo fora das entradas ([ADR 018](../adr/018-data-flow-validated-on-construction.md)).

## Uso

```python
builder = BloodCellsBuilder(detector)  # uma vez, com o modelo carregado

execution = Execution.start(event, Path("outputs"))
pipeline = builder.build(execution)
WorkflowRunner().run(pipeline)
```

O `BloodCellsBuilder` dos testes (`tests/integration/workflow_runner/test_execution_flow.py`) tem um equivalente no pacote desde 11/12/2026, o `BloodCellsPipelineBuilder`. Nos workers, o builder vem da cópia da configuração de cada execução ([worker](worker.md)).

## Limitações e pendências

- **Sem limpeza:** se `build` ou a execução falharem, o diretório criado fica vazio ou incompleto. Não há *rollback*.
- **Registro da execução:** desde 11/12/2026, o `ExecutionRecord` guarda estado, horários, saídas e a cópia da configuração ([worker](worker.md)).

## Testes (verificados em 10/12/2026)

| Arquivo | Testes | O que cobre |
|---|---:|---|
| `tests/unit/execution/test_execution.py` | 15 | layout do diretório; id novo a cada execução; diretório existente recusado; `shop_id`/`sensor_id` inválidos como caminho (5); `execution_id` inválido (5); `output_root` como texto recusado; modelo estrito e imutável |
| `tests/unit/execution/test_pipeline_builder.py` | 7 | `sensor_data` e entradas fixas como `inputs`; saídas diferentes por execução; evento de outro pipeline; `sensor_data` de tipo errado; etapas que ignoram o `sensor_data`; argumento que não é `Execution`; builder sem `create_steps` |
| `tests/integration/workflow_runner/test_execution_flow.py` | 3 | fluxo completo com `FakeDetector`; duas execuções sem sobrescrita; cada sensor com a própria imagem |
