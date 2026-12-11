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

Essas responsabilidades ficam no `PipelineSelector` (VISRES-310) e no `PipelineRepository` (VISRES-306), que continuam esqueleto e interface em `mlops_workflows/domain.py`. Desde 10/12/2026, o `Event` é consumido por `Execution.start` (diretório da execução) e pelo `PipelineBuilder.build`, que põe o `sensor_data` como entrada do pipeline ([definição e execução](execution.md), [ADR 019](../adr/019-pipeline-definition-and-execution.md)). O `WorkflowRunner.run(pipeline)` continua sem recebê-lo ([WorkflowRunner](workflow-runner.md)).

## Arquivos

| Arquivo | Papel |
|---|---|
| `mlops_workflows/event/event.py` | Modelo `Event` |
| `mlops_workflows/event/__init__.py` | Vazio, como em `pipeline/` |
| `mlops_workflows/domain.py` | Importa o `Event` para a assinatura do esqueleto `PipelineSelector.execute(event)` |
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

- se o `pipeline_id` existe (papel do `PipelineRepository`);
- se o `sensor_data` aponta para um arquivo existente ou legível (só a materialização descobre);
- se o tipo de `sensor_data` combina com a entrada do pipeline (conferido depois, na montagem pelo `PipelineBuilder`);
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

**Sem testes de integração (decisão confirmada pelo usuário em 07/12/2026):** pelo [critério da suíte](test-suite.md#organização), integração exige colaboração real com outro elemento, e o `Event` não materializa nada nem é consumido por nenhuma camada. Os testes de integração entram quando houver o caminho `Event` → `PipelineRepository`/`PipelineSelector` → `WorkflowRunner` (VISRES-306 e VISRES-310), em `tests/integration/workflow_runner/`.

## Pendências

- Ligar o `Event.sensor_data` às entradas da primeira etapa: **resolvido em 10/12/2026** pelo `PipelineBuilder` ([ADR 019](../adr/019-pipeline-definition-and-execution.md)). O teste de integração `tests/integration/workflow_runner/test_execution_flow.py` cobre `Event` → `Execution` → builder → `WorkflowRunner`; o caminho por `PipelineRepository`/`PipelineSelector` continua pendente.
