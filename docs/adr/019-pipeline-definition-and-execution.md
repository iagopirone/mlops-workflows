---
type: ADR
title: "ADR 019 — Definição do pipeline separada de cada execução"
description: Execution identifica cada execução e cria um diretório exclusivo em <raiz>/<shop>/<sensor>/<execution_id>; PipelineBuilder é a definição reutilizável que monta o Pipeline de cada execução com o sensor_data do Event como entrada; PipelineRepository passa a devolver PipelineBuilder.
tags:
- adr
- pipeline
- architecture
- event
- execution
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-10T10:04:35-03:00"
evidence_basis: [approved, verified]
---

# ADR 019 — Definição do pipeline separada de cada execução

- **Status:** Aceito. Aprovado pelo usuário em 10/12/2026 (item 7 do roteiro de melhorias), com o layout `<raiz>/<shop>/<sensor>/<execution_id>`. Implementado e testado no mesmo dia na branch `feature/definicao-execucao`, sem commit.
- **Depende de:** [ADR 018](018-data-flow-validated-on-construction.md) (`Pipeline.inputs` e as regras de fluxo).
- **Afeta:**
  - [ADR 001](001-workflow-architecture.md): o `PipelineRepository` devolve uma definição, não um `Pipeline`;
  - [ADR 016](016-step-execution-and-workflow-runner.md): a limitação 4 (caminhos fixos) passa a ter solução, e o `Event` passa a ter caminho até a primeira etapa.
- **Responde:** pergunta pendente 3 de [riscos e perguntas](../references/risks-and-open-questions.md). É a base das tarefas VISRES-304, 306 e 310, que **não** foram implementadas aqui.

## Contexto

- Um `Pipeline` guarda componentes com destinos fixos. Por isso, **cada execução sobrescrevia a anterior**: não havia histórico, e uma etapa podia ler um arquivo de outra execução.
- O `Event` existia, mas o `Event.sensor_data` **não tinha como chegar à primeira etapa**, porque o `Step` é imutável e tem caminhos fixos.
- A interface `PipelineRepository.get_by_id() -> Pipeline` prometia devolver o objeto de uma execução, com o modelo carregado, e não uma definição reutilizável.
- A análise arquitetural de 10/12/2026 e o roteiro de melhorias apontaram essa separação como a prioridade das tarefas 304, 306 e 310.

## Decisão

1. **`Execution`** (`mlops_workflows/execution/execution.py`), `BaseModel` estrito, `frozen` e com `extra="forbid"`:
   - campos `execution_id`, `event` (`InstanceOf[Event]`) e `output_dir`;
   - `Execution.start(event, output_root: Path, execution_id=None)`:
     - gera um `uuid4` quando o id não é dado;
     - cria `<output_root>/<shop_id>/<sensor_id>/<execution_id>` com `mkdir(exist_ok=False)`. **Um diretório existente levanta `FileExistsError`**, e uma execução nunca grava sobre outra;
   - `shop_id`, `sensor_id` e `execution_id` viram nomes de diretório. Por isso precisam casar com `^[A-Za-z0-9][A-Za-z0-9._-]*$` (Pydantic), o que recusa `..`, `.`, `a/b` e espaços. O `Event` em si não muda: aceita qualquer texto não vazio, e a restrição vale só para virar caminho.
2. **`PipelineBuilder`** (`mlops_workflows/execution/pipeline_builder.py`), uma fábrica abstrata (alternativa E de 04/12/2026):
   - **`pipeline_id`:** abstrato;
   - **`fixed_inputs`:** entradas externas comuns a toda execução, como um arquivo de prompt; padrão `()`;
   - **`create_steps(execution)`:** abstrato. O pipeline concreto cria as referências de saída dentro de `execution.output_path` e os componentes, reaproveitando dependências caras injetadas no construtor do builder, como um detector carregado;
   - **`build(execution)`** (`@validate_call`, estrito):
     - recusa um evento de outro pipeline (`ValueError`);
     - devolve `Pipeline(pipeline_id, inputs=(event.sensor_data, *fixed_inputs), steps=create_steps(execution))`;
     - **o `sensor_data` do evento é sempre entrada do pipeline**, e o [ADR 018](018-data-flow-validated-on-construction.md) confere que as etapas leem só essas entradas ou saídas anteriores, com os tipos que os componentes esperam.
3. **`PipelineRepository.get_by_id() -> PipelineBuilder`** (`domain.py`). Ninguém implementa essa interface ainda (VISRES-306).
4. **Sem mudança:** o `WorkflowRunner` continua executando um `Pipeline` concreto, e o `PipelineSelector` (VISRES-310) continua como esqueleto.

Uso:

```python
execution = Execution.start(event, Path("outputs"))
pipeline = builder.build(execution)
WorkflowRunner().run(pipeline)
```

## Alternativas consideradas

- **C sozinha** (o `Step` lê as saídas do componente): resolve a duplicação, mas não os caminhos por execução. Por isso foi adotada junto com esta decisão ([ADR 018](018-data-flow-validated-on-construction.md)).
- **D** (o componente recebe o destino na execução): continua descartada, porque muda o contrato dos componentes.
- **`<raiz>/<execution_id>`:** mais simples, mas sem a organização por loja e sensor que o `Event` já permite. Foi recusada pelo usuário.
- **Gerar o `execution_id` no `Event`:** o `Event` já estava no PR da VISRES-303, e a identidade é da execução, não do pedido.

## Consequências

- **Positivas:**
  - execuções isoladas, com histórico preservado;
  - o `Event` chega à primeira etapa;
  - um modelo carregado é reaproveitado entre execuções;
  - o repositório guarda definições, não objetos de execução.
- **Limitações e pendências:**
  - o diretório criado fica vazio se o `build` ou a execução falharem; não há limpeza nem *rollback*;
  - não há registro persistido da execução (estado, horários, modelo usado);
  - `PipelineRepository` e `PipelineSelector` continuam sem implementação (VISRES-306 e 310);
  - o builder ainda não tem um pipeline concreto no pacote: o de células sanguíneas existe só nos testes.

## Verificação (10/12/2026)

- **Suíte principal:** 535 passed + 2 skipped. São 25 testes novos: 15 de `Execution`, 7 de `PipelineBuilder` e 3 de integração do fluxo completo `Event` → `Execution` → builder → `WorkflowRunner` com `FakeDetector` (inclusive duas execuções do mesmo builder sem sobrescrita).
- **Experimentos:** 332 passed + 1 skipped.
- **Ruff:** `check` e `format --check` sem problemas, inclusive em `experiments/`.

## Atualização de 14/12/2026 (ADR 022)

O item "`PipelineRepository.get_by_id()` devolve um `PipelineBuilder`" foi **substituído**:

- o worker de execução cria o builder a partir da cópia da configuração gravada em cada execução;
- o `PipelineRepository` passou a guardar o cadastro (`PipelineRecord`: `pipeline_id`, `config`, `active`) e foi para `mlops_workflows/repositories/pipeline_repository.py`, com o `PipelineNotFoundError`;
- `domain.py` foi removido.

`Execution` e `PipelineBuilder` não mudaram. Veja o [ADR 022](022-two-workers-crud-api.md).

## Atualização de 17/12/2026 (ADR 025)

O **`PipelineBuilder` foi removido**, junto com o `BloodCellsPipelineBuilder`:

- a definição passou a ser declarativa, no `PipelineRecord` (etapas, componentes tipados e conexões por nome);
- o Worker 2 monta o `Pipeline` de cada execução com a função genérica `build_pipeline(definition, execution)`, em `worker/pipeline_factory.py`;
- as duas responsabilidades do builder continuam, agora no `build_pipeline`: conferir o `pipeline_id` do evento e usar o `sensor_data` como entrada do `Pipeline`.

O `Execution` não mudou, e a separação entre definição e execução deste ADR continua valendo. Uma falha na construção agora deixa o diretório da execução criado e vazio, porque o modelo é aberto depois do `Execution.start`. Veja o [ADR 025](025-declarative-pipeline-definitions.md).
