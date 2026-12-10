---
type: ADR
title: "ADR 014 — Pydantic na camada de pipeline"
description: Step e Pipeline passam de dataclass para BaseModel estrito e imutável, erros de tipo e de estrutura viram ValidationError e InvalidPipelineError é removido.
tags:
- adr
- pipeline
- validation
- pydantic
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-01T10:00:00-03:00"
evidence_basis: [approved, verified]
---

# ADR 014 — Pydantic na camada de pipeline

- **Status:** Aceito. Pedido e decisões aprovados pelo usuário em 01/12/2026. Implementado e testado no mesmo dia. Versionado no PR [#12](https://github.com/iagopirone/mlops-workflows/pull/12) (VISRES-305) em 01/12/2026.
- **Substitui:** itens 3 (só a parte `@dataclass(frozen=True)`), 9 e 11 do [ADR 012](012-pipeline-structure-validation.md) e a menção a `InvalidPipelineError` no item 1 do ADR 012.

## Contexto

- O `CLAUDE.md` ganhou uma regra: **usar o Pydantic para validar dados, em vez de verificações manuais.** `isinstance` e `if ...: raise TypeError` só podem ficar se o Pydantic não expressar a regra, e a exceção precisa ser justificada num ADR.
- A camada de pipeline contrariava a regra:
  - `Step` e `Pipeline` eram `@dataclass(frozen=True)` com `isinstance` e `TypeError` no `__post_init__`, conforme os itens 9 e 11 do ADR 012.
- O item 11 do ADR 012 tinha escolhido dataclass porque, com Pydantic, um `InvalidPipelineError` levantado num validador chega embrulhado em `ValidationError`.

## Decisão

**Aprovado pelo usuário em 01/12/2026:**

1. **Erros de tipo ficam com o Pydantic** e levantam `pydantic.ValidationError` (subclasse de `ValueError`).
2. **Erros de estrutura também levantam `ValidationError`.** `InvalidPipelineError` e o arquivo `invalid_pipeline_error.py` são removidos. As regras levantam `ValueError` dentro dos validadores, com as mensagens que já existiam, e o Pydantic as embrulha.
3. **Seleção de etapas:** fora desta mudança da VISRES-305. A aplicação da mesma regra ao `StepSelector` entra com a VISRES-308, como seção de atualização deste ADR.

**Escolhas de implementação (verificadas em 01/12/2026):**

4. **`Step` e `Pipeline` viram `BaseModel`** com `ConfigDict(strict=True, extra="forbid", frozen=True)`. O `Step` também recebe `arbitrary_types_allowed=True`, porque `Component` é uma ABC comum. O Pydantic confere com `isinstance`, e o erro é do tipo `is_instance_of`.
5. **Regras expressas pelo Pydantic:**
   - nome não pode ser vazio nem só espaços: `Field(pattern=r"\S")` em `step_name` e `pipeline_id`;
   - pelo menos uma etapa de processamento: `Field(min_length=1)` em `steps`;
   - tupla e não lista: o modo estrito só aceita `tuple` em campos `tuple[...]`;
   - campo desconhecido: `extra="forbid"`;
   - alteração depois da criação: `frozen=True` (erro `frozen_instance`).
6. **Regras que o Pydantic não expressa ficam em `model_validator(mode="after")`:**
   - no `Step`: autodependência e dependência repetida;
   - no `Pipeline`: nomes duplicados, dependências externas, dependência da finalização, ciclos e etapa sem caminho até a finalização.

   Os algoritmos e a ordem das regras são os mesmos do ADR 012, e só o primeiro problema é informado.
7. **`InstanceOf` nos campos de modelos:** `tuple[InstanceOf[ArtifactReference], ...]`, `tuple[InstanceOf[Step], ...]` e `InstanceOf[Step]`.
   - **Por quê:** mesmo no modo estrito, o Pydantic aceita um `dict` no lugar de um modelo aninhado e monta uma instância nova. Verificado em 01/12/2026:
     - um `dict` em `input_artifacts` tentava instanciar o `ArtifactReference` abstrato e gerava um `TypeError` cru;
     - um `dict` em `finalization` virava um `Step` novo.
   - Com `InstanceOf`, só instâncias são aceitas, como antes. As instâncias são guardadas sem cópia (`pipeline.steps[0] is step`), o que permite comparar etapas por identidade.

## Por quê

- **Uma só forma de validar no projeto:** os artefatos, o `Event` e o `ExecutionReport` já usam Pydantic estrito. A exceção registrada no ADR 012 deixou de valer com a regra nova do `CLAUDE.md`.
- **Um só tipo de erro para quem monta pipelines:** `ValidationError` traz o campo (`loc`) e o tipo (`type`) de cada problema. Manter `InvalidPipelineError` exigiria que ele deixasse de herdar de `ValueError`, só para o Pydantic não o embrulhar.
- **Menos código manual:** saem cerca de 40 linhas de `isinstance` e `TypeError`, sem mudar as regras de estrutura.

## Consequências

- **Mudança de contrato:**
  - quem capturava `TypeError` ou `InvalidPipelineError` passa a capturar `ValidationError`;
  - `dataclasses.FrozenInstanceError` vira `ValidationError` com `type="frozen_instance"`.

  Nenhum código fora dos testes capturava esses erros (verificado com `grep` em 01/12/2026).
- **Construção só por nome:** `BaseModel` não aceita argumentos posicionais. Todo o código já usava argumentos nomeados.
- **Sem mudança:**
  - imutabilidade rasa (artefatos e componentes continuam mutáveis);
  - ausência de `hash` quando há artefatos;
  - nomes não normalizados;
  - busca recursiva de ciclos.
- **Pendência fora do escopo:** os componentes (`DetectionVisualizationComponent`, `VisualQuestionAnsweringComponent`, `ClassCountingComponent`, `TextDetectionParsingComponent`, `ObjectDetectionComponent`) ainda conferem tipos com `isinstance` e `TypeError`. Mexer neles depende de aprovação, e o YOLO, o detector e o visualizador estão protegidos pelo `CLAUDE.md`.

## Atualização de 01/12/2026 (ADR 015)

- O [ADR 015](015-terminal-steps-without-finalization.md) removeu `finalization` do `Pipeline`. As menções a `finalization` nos itens 6 e 7 ficam como registro histórico.
- A configuração Pydantic, o `InstanceOf` em `steps` e os tipos de erro continuam como decididos aqui. Agora o campo `finalization` é recusado como campo desconhecido (`extra_forbidden`).

## Atualização de 01/12/2026 (VISRES-308: `StepSelector`)

Registrada junto com a VISRES-308, porque o `StepSelector` faz parte daquela tarefa. Decisão aprovada pelo usuário em 01/12/2026, no mesmo pedido do item 1:

- **Substitui também** o item 10 do [ADR 013](013-step-selection.md) (tipos verificados com `TypeError`).
- **Contexto:** o `StepSelector._check_types` conferia os tipos com `isinstance` e `TypeError`, conforme o item 10 do ADR 013.
- **Decisão (item 3 deste ADR):** `_check_types` é removido, e `execute` usa `@validate_call(config=ConfigDict(strict=True))` com `InstanceOf[Pipeline]` e `list[InstanceOf[Step]]`. As etapas recebidas são as próprias instâncias, sem cópia, como a comparação por identidade exige. `InvalidExecutionStateError` continua para as regras do andamento. Elas rodam no corpo do método, fora de validadores, e não são embrulhadas.
- **Consequência:** nos erros do `validate_call`, o `loc` é posicional e conta `self` como argumento 0, então `pipeline` é 1, `started_steps` é 2 e `completed_steps` é 3.

## Atualização de 04/12/2026 (ADR 016)

- **A atualização da VISRES-308 acima perdeu o objeto:** o `StepSelector` foi removido pelo [ADR 016](016-step-execution-and-workflow-runner.md). O texto fica como registro.
- **A mesma convenção vale para o `WorkflowRunner.run`:** `@validate_call(config=ConfigDict(strict=True))` com `InstanceOf[Pipeline]`, sem cópia. Nos erros, `pipeline` tem `loc` `(1,)`.
- O `Step` e o `Pipeline` continuam com a configuração deste ADR; `Step.execute()` não usa validação Pydantic própria, e a conferência das saídas compara referências com o `==` do Pydantic.

## Atualização de 07/12/2026 (VISRES-303: `Event`)

Registrada aqui, sem ADR próprio, a pedido do usuário: é a mesma convenção aplicada a mais um modelo.

- **Contexto:** o `Event` saiu de `domain.py` para `mlops_workflows/event/event.py`. Ele usava `Field(min_length=1)` nos identificadores, que aceita `"  "`, enquanto o `Pipeline` usa `Field(pattern=r"\S")`.
- **Decisão (aprovada pelo usuário em 07/12/2026):** `pipeline_id`, `shop_id` e `sensor_id` passam a usar `Field(pattern=r"\S")`, como o item 5. Erro: `string_pattern_mismatch`. Os nomes continuam sem normalização.
- **Aplicação do item 7 (verificada em 07/12/2026):** com `sensor_data: ArtifactReference`, um `dict` gerava um `TypeError` cru, ao tentar instanciar a classe abstrata. O campo passou a `InstanceOf[ArtifactReference]` (erro `is_instance_of`). O tipo aceito continua o mesmo, e a instância é guardada sem cópia.
- **Sem mudança:** os quatro campos, `strict=True` e `extra="forbid"`. O `Event` não ganhou `frozen`. Veja [evento de entrada](../references/event.md).

## Atualização de 10/12/2026 (ADR 017 e ADR 018)

A convenção chegou aos componentes:
- construtores com `@validate_call` estrito;
- `validate_inputs` e `TypeAdapter` no lugar de `isinstance`;
- `ArtifactReference` passou de `validate_assignment` para `frozen`.

Veja o [ADR 017](017-declared-component-contract.md) e o [ADR 018](018-data-flow-validated-on-construction.md).
