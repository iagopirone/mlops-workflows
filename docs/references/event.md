---
type: Reference
title: Evento de entrada (Event)
description: Event em mlops_workflows/event/ — campos, validações Pydantic, tipos de erro, fronteira de responsabilidade e testes.
tags:
- event
- validation
- pydantic
- architecture
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-07T13:15:39-03:00"
evidence_basis: [verified, approved]
sources:
- id: local-checkout
  resource: Checkout local em test/integracao-workflow (a partir de a1571fd, alterações não commitadas), inspecionado e testado em 07/12/2026
  title: Código, testes e execuções locais
---

# Evento de entrada (`Event`)

Tarefa VISRES-303, implementada em 07/12/2026 (plano e padronização dos identificadores aprovados pelo usuário). A convenção de validação é a do [ADR 014](../adr/014-pydantic-pipeline-layer.md#atualização-de-07122026-visres-303-event).

O `Event` é o pedido de processamento: diz **qual pipeline** rodar, **qual dado de sensor** ele recebe e **de onde** esse dado veio. Ele é **só um modelo de dados com validação**:

- não materializa o `sensor_data`;
- não seleciona pipeline nem consulta repositório;
- não executa nada.

Desde 14/12/2026, essas responsabilidades ficam nos workers. O Worker 1 recebe o evento da fila `events` como `SerializedEvent` e consulta o cadastro do pipeline pela API. O Worker 2 monta e executa o pipeline ([worker](worker.md), [ADR 022](../adr/022-two-workers-crud-api.md)). Desde 10/12/2026, o `Event` é consumido por `Execution.start` (diretório da execução) e pelo `build_pipeline` (antes de 17/12/2026, `PipelineBuilder.build`), que põe o `sensor_data` como entrada do pipeline. Desde 17/12/2026, o `ExecutionRecord` recusa um evento cujo `pipeline_id` ou tipo de `sensor_data` não combine com a cópia da definição ([definição e execução](execution.md), [ADR 019](../adr/019-pipeline-definition-and-execution.md)). O `WorkflowRunner.run(pipeline)` continua sem recebê-lo ([WorkflowRunner](workflow-runner.md)).

## Arquivos

| Arquivo | Papel |
|---|---|
| `mlops_workflows/event/event.py` | Modelo `Event` |
| `mlops_workflows/event/__init__.py` | Vazio, como em `pipeline/` |
| `mlops_workflows/event/serialized_event.py` | `SerializedEvent`, a forma gravada e enviada pela fila `events` ([ADR 020](../adr/020-reference-serialization.md)) |
| `tests/unit/event/test_event.py` | 28 testes coletados |

## Campos

`ConfigDict(strict=True, extra="forbid")`. Os quatro campos são obrigatórios.

| Campo | Tipo | Regra | Erro (`type`) |
|---|---|---|---|
| `pipeline_id` | `str` | `Field(pattern=r"\S")`: pelo menos um caractere que não seja espaço | `string_pattern_mismatch`; `string_type` se não for `str` |
| `sensor_data` | `InstanceOf[ArtifactReference]` | só instâncias de `ArtifactReference` (de qualquer subclasse), guardadas sem cópia | `is_instance_of` |
| `shop_id` | `str` | igual a `pipeline_id` | igual a `pipeline_id` |
| `sensor_id` | `str` | igual a `pipeline_id` | igual a `pipeline_id` |

Também se aplicam:

- campo ausente: `missing`;
- campo desconhecido: `extra_forbidden`;
- modo estrito: sem coerção (`1` ou `b"id"` não viram `str`).

Todos os erros chegam como `pydantic.ValidationError`. Os identificadores **não são normalizados**: `" blood-cells "` é aceito como veio, igual ao `Pipeline.pipeline_id`.

### Por que `InstanceOf` em `sensor_data`

Verificado em 07/12/2026: com o tipo `ArtifactReference` puro, o modo estrito ainda aceitava um `dict`, tentava instanciar a classe abstrata e levantava um `TypeError` cru em vez de `ValidationError`. O mesmo problema já tinha aparecido no `Step` e foi resolvido do mesmo jeito (item 7 do [ADR 014](../adr/014-pydantic-pipeline-layer.md)). O tipo do campo continua `ArtifactReference`.

### O que não é validado

- se o `pipeline_id` existe e está ativo (papel do Worker 1, pela API);
- se o `sensor_data` aponta para um arquivo existente ou legível (só a materialização descobre);
- se o tipo de `sensor_data` combina com a entrada do pipeline (conferido depois, pelo `ExecutionRecord` contra a cópia da definição, desde 17/12/2026);
- se `shop_id` e `sensor_id` servem como nome de diretório (conferido só em `Execution.start`);
- imutabilidade: o `Event` **não** é `frozen` (não fazia parte da tarefa).

## Testes

`tests/unit/event/test_event.py`, sem modelos e sem acesso a arquivos (o `ImageReference` usado nunca é materializado):

- evento válido, com o `sensor_data` guardado por identidade;
- identificadores com espaços ao redor aceitos sem alteração;
- cada um dos quatro campos ausente;
- cada identificador vazio, só com espaços ou com `\t\n`;
- cada identificador com `int`, `None` ou `bytes`;
- `sensor_data` como `dict`, `str` ou `None`;
- campo desconhecido.

Comando e resultados: [testes automatizados](test-suite.md) e [log](../log.md#2026-12-07).

**Sem testes de integração (decisão confirmada pelo usuário em 07/12/2026):** pelo [critério da suíte](test-suite.md#organização), integração exige colaboração real com outro elemento, e o `Event` não materializa nada nem é consumido por nenhuma camada. Os testes de integração entrariam quando houvesse o caminho completo até o `WorkflowRunner`. Esse caminho existe desde 14/12/2026 e é coberto por `tests/integration/worker/test_two_workers_flow.py`.

## Pendências

- Ligar o `Event.sensor_data` às entradas da primeira etapa: **resolvido em 10/12/2026** pelo `PipelineBuilder` ([ADR 019](../adr/019-pipeline-definition-and-execution.md)), substituído pelo `build_pipeline` em 17/12/2026 ([ADR 025](../adr/025-declarative-pipeline-definitions.md)). O teste de integração `tests/integration/workflow_runner/test_execution_flow.py` cobre `Event` → `Execution` → builder → `WorkflowRunner`; o caminho pelos dois workers e pela API está em `tests/integration/worker/test_two_workers_flow.py` (14/12/2026).
