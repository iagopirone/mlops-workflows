---
type: ADR
title: "ADR 015 — Pipeline sem etapa de finalização: etapas terminais"
description: O Pipeline perde o campo finalization e a propriedade all_steps; todas as etapas têm a mesma estrutura, pode haver uma ou várias etapas terminais, e o workflow só termina com sucesso quando todas as etapas foram concluídas, estado acompanhado pelo WorkflowRunner.
tags:
- adr
- pipeline
- architecture
- orchestration
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-01T15:00:00-03:00"
evidence_basis: [approved, verified]
---

# ADR 015 — Pipeline sem etapa de finalização: etapas terminais

- **Status:** Aceito. Itens 1–7 decididos pelo usuário em 01/12/2026. Itens 8–11 propostos e confirmados pelo usuário no mesmo dia, com o item 9 corrigido por ele. Implementado e testado em 01/12/2026. Versionado no PR [#12](https://github.com/iagopirone/mlops-workflows/pull/12) (VISRES-305) em 01/12/2026.
- **Tarefa:** evolução da VISRES-305 (`Pipeline`). O reflexo na VISRES-308 (`StepSelector`) é registrado como seção de atualização junto com aquela tarefa.
- **Substitui:**
  - no [ADR 012](012-pipeline-structure-validation.md): o item 4 (finalização num campo separado) e, no item 5, as regras "ausência de etapas de processamento", "dependência da finalização" e "etapa sem caminho até a finalização";
  - no [ADR 014](014-pydantic-pipeline-layer.md): as menções a `finalization` nos itens 6 e 7.
- **Revisa** a ideia de "componente de finalização" do [ADR 001](001-workflow-architecture.md), que continua sem alteração no texto e recebe uma nota.

## Contexto

- Desde o ADR 012, o `Pipeline` tinha `steps` (processamento) e `finalization` (um `Step` comum num campo próprio), com duas regras para garantir que a finalização fosse a última: nenhuma etapa dependia dela, e todas tinham caminho até ela.
- Isso obrigava todo pipeline a ter **exatamente uma** etapa terminal. No pipeline de exemplo, `visualize` e `count` precisavam de um `finalize` simulado só para satisfazer a estrutura, porque não existe componente de finalização.

## Decisão

**Aprovada pelo usuário em 01/12/2026:**

1. **Nenhuma etapa especial.** Todas as `Step` têm a mesma estrutura. O `Pipeline` perde o campo `finalization` e a propriedade `all_steps`, e só tem `pipeline_id` e `steps`.
2. **Etapas terminais pela estrutura.** Uma etapa terminal é aquela da qual nenhuma outra depende. Um pipeline pode ter uma ou várias. Elas não são marcadas e não há número obrigatório delas.
3. **Finalização é uma etapa comum.** Se um dia existir um componente que organiza ou envia resultados, ele entra como qualquer `Step`, com as dependências que precisar.
4. **Validações mantidas** (todas com `pydantic.ValidationError`, como no ADR 014):
   - identificador válido;
   - pelo menos uma etapa;
   - tipos corretos;
   - nomes únicos;
   - dependências existentes no pipeline;
   - ausência de ciclos.

   **Removidas:** dependência da finalização, etapa sem caminho até a finalização e "pelo menos uma etapa de processamento" (que passa a ser "pelo menos uma etapa").
5. **Ordem de declaração livre.** As etapas não precisam estar em ordem topológica. Uma etapa pode ser declarada antes das suas dependências.
6. **Seleção de etapas:** a adaptação do `StepSelector` faz parte da VISRES-308 e é registrada lá, como seção de atualização deste ADR.
7. **Conclusão do workflow:** a execução termina com sucesso quando todas as etapas obrigatórias foram concluídas com sucesso.
   - O `WorkflowRunner` acompanha esse estado.
   - **Uma lista vazia do `StepSelector` não basta para concluir**, porque ela também aparece com etapas em andamento ou bloqueadas.
   - O `WorkflowRunner` não é implementado agora.

**Escolhas de implementação (propostas em 01/12/2026 e confirmadas pelo usuário no mesmo dia; o item 9 foi corrigido pelo usuário):**

8. **Todas as etapas são obrigatórias.** Ainda não existe o conceito de etapa opcional. A docstring de `WorkflowRunner.run` em `domain.py` diz "every step of the pipeline". Etapas opcionais exigirão um campo novo e outra decisão.
9. **Conclusão bem-sucedida, a cargo do futuro `WorkflowRunner`:** o sucesso exige que **todas** as etapas do pipeline tenham sido efetivamente concluídas com sucesso, num andamento consistente e sem etapas pendentes, em andamento ou com falha não resolvida.
   - **Não basta contar:** `len(completed_steps) == len(pipeline.steps)`, sugerido na primeira versão deste ADR, foi **rejeitado pelo usuário** porque pode dar falso positivo. A contagem bate mesmo com etapas repetidas ou estranhas ao pipeline, se o andamento não for validado antes.
   - **Também não basta** o retorno vazio do `StepSelector`.
   - A regra está só na docstring de `WorkflowRunner.run`. O `WorkflowRunner` **não** é implementado nesta tarefa. A forma exata de conferir (por exemplo, comparar os conjuntos de nomes depois de validar o andamento, e representar falhas) fica para a VISRES-309.
   - **Sem lógica de conclusão no `Pipeline` nem no `StepSelector`.**
10. **Ramos independentes são válidos.** Não é obrigatório que todas as etapas tenham caminho até uma mesma etapa terminal. Isso decorre da remoção da regra "caminho até a finalização": ramos que nunca se juntam e etapas desconectadas são aceitos, cada um com a sua etapa terminal. Testes: `test_accepts_independent_branches`, `test_accepts_unconnected_steps` e `test_accepts_several_terminal_steps`.
11. **`finalization=` é recusado pelo Pydantic** como campo desconhecido (`ValidationError` com `type="extra_forbidden"`), porque não faz parte do modelo atual. Teste: `test_rejects_finalization_field`.

## Por quê

- **Pipelines com vários resultados finais independentes**, como imagem anotada e contagem, deixam de precisar de uma etapa artificial que só os junte.
- **Menos regras e menos código:** duas validações, um campo e uma propriedade saem.
- **A garantia que a finalização dava muda de lugar:** "terminar só depois de tudo" deixa de ser uma propriedade da estrutura e passa a ser responsabilidade do `WorkflowRunner`, que é quem acompanha o andamento (ADR 001).
- **Ordem livre:** quem seleciona as etapas decide pelas dependências, então exigir ordem topológica na declaração seria uma restrição sem uso.

## Consequências

- **Mudança de contrato:** `Pipeline(pipeline_id, steps, finalization)` vira `Pipeline(pipeline_id, steps)`. Passar `finalization` agora gera `ValidationError` (`extra_forbidden`). Código que usava `all_steps` passa a usar `steps`.
- **Ramos independentes e etapas desconectadas são válidos** (item 10): antes, a regra "caminho até a finalização" recusava esses casos.
- **Nenhuma etapa reúne os resultados finais.** Se o destino precisar de todos eles juntos, isso será uma etapa comum ou responsabilidade do `WorkflowRunner`. A decisão fica para a VISRES-309.
- **Sem mudança:**
  - `Step`, migração para Pydantic (ADR 014), `InstanceOf` e preservação das instâncias;
  - imutabilidade rasa;
  - busca recursiva de ciclos.
- **Diagramas do ADR 001** (fluxo e sequência) continuam mostrando o componente de finalização e recebem uma nota de divergência, sem alterar o Mermaid original.

## Atualização de 01/12/2026 (VISRES-308: `StepSelector`)

Registrada junto com a VISRES-308. Decisão do usuário em 01/12/2026, no mesmo pedido dos itens 1–7:

- **Substitui também** a ordem de `pipeline.all_steps` do item 7 do [ADR 013](013-step-selection.md), que passa a ser a de `pipeline.steps`.
- **Contexto:** o `StepSelector` dependia de `all_steps` (`(*steps, finalization)`) para percorrer as etapas.
- **Decisão (item 6 deste ADR):** o `StepSelector` troca `pipeline.all_steps` por `pipeline.steps`. O resto não muda:
  - continua com o `@validate_call` estrito e com a validação do andamento;
  - seleciona as etapas não iniciadas com todas as dependências concluídas, na ordem de declaração;
  - devolve as próprias instâncias do pipeline;
  - não trata etapas terminais de forma especial e não decide a conclusão do workflow (item 9).
- **Por quê:** o seletor passa a percorrer uma única tupla. Detalhes em [seleção de etapas](../references/step-selector.md) e no diagrama [arquitetura atual do pipeline](../diagrams/pipeline-architecture.md).

## Atualização de 04/12/2026 (ADR 016)

- **A conclusão agora tem implementação:** o `WorkflowRunner` ([ADR 016](016-step-execution-and-workflow-runner.md)) confere, ao fim da execução, que as etapas concluídas são todas as do pipeline; se não forem, levanta `RuntimeError` com as que faltam. Uma falha de etapa interrompe a execução com `StepExecutionError`.
- **O `StepSelector` citado na atualização acima foi removido;** a mesma seleção, na ordem de `pipeline.steps`, ficou no runner.
- Etapas terminais continuam sem tratamento especial.
