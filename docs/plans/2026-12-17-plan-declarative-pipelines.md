---
type: Plan
title: Pipelines declarativos cadastrados pela Pipeline API
description: Plano aprovado em 17/12/2026 (alternativa C com seis ressalvas) para trocar os builders específicos por definições declarativas no PipelineRecord, um catálogo de componentes em duas metades e uma função genérica build_pipeline no Worker 2. Implementado na branch feature/pipelines-declarativos.
tags:
- plan
- pipeline
- api
- worker
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-17T13:42:18-03:00"
evidence_basis: [approved, verified]
---

# Pipelines declarativos cadastrados pela Pipeline API

- **Status:** aprovado pelo usuário em 17/12/2026 e implementado na branch `feature/pipelines-declarativos`, criada a partir da `feature/separa-apis` (`7c15e4d`, PR #22). Revisado e versionado em PR empilhado sobre o #22.
- **Decisão:** [ADR 025](../adr/025-declarative-pipeline-definitions.md).

## Problema

Cada pipeline novo exigia código Python em quatro lugares: um builder, um modelo de parâmetros, `PIPELINE_SETTINGS` e `FACTORIES`. O `pipeline_id` era a chave do builder, então dois pipelines com a mesma topologia não podiam ter ids diferentes. O líder pediu pipelines montados pela API a partir dos componentes existentes.

## Alternativas avaliadas

| | Ideia | Resultado |
|---|---|---|
| A | Uma classe `Pipeline` para definição e execução | Recusada: a API teria de abrir o modelo, e os caminhos só existem numa execução |
| B | `template` no `PipelineRecord`, com os builders mantidos | Linha de base do KISS; não cria topologias novas sem Python |
| **C** | `PipelineRecord` declarativo + specs leves + fábricas no Worker 2 + `build_pipeline` | **Escolhida** |
| D | Orquestrador externo | Desproporcional |

## Decisões do usuário (seção 10 do plano)

Aprovadas as recomendações:

1. reaproveitar o `PipelineRecord` como definição;
2. dependências deduzidas das conexões, com `depends_on` opcional;
3. saídas em `<dir>/<step>.<arquivo>`;
4. `YoloDetectorConfig` com `strict` e `extra="forbid"`;
5. mover o `YoloDetectorConfig` e a `ReferenceType` para módulos leves;
6. extrair as regras de grafo para `graph.py`;
7. o Worker 1 recusa cedo um evento incompatível com a definição;
8. dados antigos no Mongo: **não descartar** (ressalva 1; o descarte depende de autorização específica);
9. catálogo inicial só com os três componentes das células;
10. sem `GET /components`;
11. criar a branch `feature/pipelines-declarativos`.

## Ressalvas (17/12/2026)

1. Não descartar dados do MongoDB nem volumes sem autorização específica.
2. Demonstrar a generalidade com pipelines diferentes (só detecção; detecção + contagem; detecção + visualização + contagem; o mesmo tipo em duas etapas), cadastrados sem alterar código Python.
3. Conexões resolvidas qualquer que seja a ordem de declaração.
4. O "PATCH" da Pipeline API valida a definição completa resultante. **Divergência:** não existe `PATCH`; o `PUT` e o `DELETE` passaram a validar o registro inteiro, sem rota nova.
5. `pipeline_id` do evento igual ao da definição copiada.
6. YOLO mais rigoroso sem regressões.

Fora do escopo: cache de modelos, versionamento de componentes, execução paralela, entradas fixas, `GET /components` e rota `PATCH`.

## Etapas e resultado

| Etapa | O que | Estado |
|---|---|---|
| 1 | `yolo_detector_config.py` e `reference_types.py` (módulos leves) | Feito |
| 2 | `pipeline/graph.py`; `Pipeline` usa as funções, testes antigos sem alteração | Feito |
| 3 | `pipelines/component_specs.py` | Feito |
| 4 | `PipelineRecord` com `steps` e validação do grafo | Feito |
| 5 | `build_pipeline` e `FACTORIES` por tipo; teste de equivalência com o builder antigo | Feito (o teste passou e saiu na etapa 7) |
| 6 | `ExecutionRecord.pipeline`, Pipeline API, Worker 1, Worker 2, teste de importação leve | Feito |
| 7 | Remoção de `pipeline_builder.py`, `blood_cells.py`, `registry.py` e dos testes deles | Feito |
| 8 | Validação real: `real_model`, `real_mongo`, `real_broker`, processos locais e Compose | Feito ([ADR 025](../adr/025-declarative-pipeline-definitions.md#verificação-17122026)) |
| 9 | Documentação viva | Feito |

Linha de base: 657 passed + 12 skipped. Final: 734 passed + 9 skipped (com o YOLO real), mais 9 `real_mongo`/`real_broker` passed.

## Revisão crítica (17/12/2026)

Antes do commit, uma revisão crítica e independente levou a correções aprovadas pelo usuário, sem ampliar o escopo ([ADR 025](../adr/025-declarative-pipeline-definitions.md#revisão-crítica-17122026)):

- limite de 1 a 20 etapas;
- 422 na leitura do pipeline → `DEAD_LETTER` no Worker 1;
- limitações documentadas;
- dois ajustes de teste.

Resultado: 741 passed + 12 skipped. Commit, push e PR empilhado sobre o #22 foram autorizados.
