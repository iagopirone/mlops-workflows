---
type: ADR
title: "ADR 013 — Seleção de etapas prontas (StepSelector)"
description: O StepSelector fica em pasta própria, não guarda estado, compara etapas por step_name, exige as instâncias do próprio Pipeline, recusa andamento inconsistente com InvalidExecutionStateError e devolve as etapas prontas na ordem de all_steps.
tags:
- adr
- pipeline
- architecture
- orchestration
status: deprecated
generated:
  by: human:iago.pirone
  at: "2026-11-30T13:19:34-03:00"
evidence_basis: [approved, verified]
sources:
- id: jira-visres-308
  resource: https://visio-ai.atlassian.net/browse/VISRES-308 (lida em 30/11/2026)
  title: "VISRES-308 — Implementar a seleção de etapas - StepSelector"
---

# ADR 013 — Seleção de etapas prontas (StepSelector)

> **Substituído** pelo [ADR 016](016-step-execution-and-workflow-runner.md) em 04/12/2026. O `StepSelector` e o `InvalidExecutionStateError` foram removidos; o texto abaixo fica como registro histórico.

- **Status:** Aceito. O plano e os três ajustes (identidade, fixtures locais e tipos das listas) foram aprovados pelo usuário em 30/11/2026. Implementado e testado no mesmo dia. Versionado em 01/12/2026 na branch `feature/selecao-etapas`, em PR empilhado sobre o #12.
- **Tarefa:** VISRES-308, lida no Jira em 30/11/2026.

## Contexto

- **Tarefa no Jira:**
  - organizar o `StepSelector` em pasta própria;
  - selecionar as etapas ainda não iniciadas cujas dependências estejam concluídas, usando `started_steps` e `completed_steps`;
  - **critério de conclusão:** testes para etapas sem dependências, dependências pendentes e concluídas, etapas já iniciadas e várias etapas prontas.
- **Contrato herdado** (`domain.py` e diagrama de sequência do [ADR 001](001-workflow-architecture.md)): `execute(pipeline, started_steps: list[Step], completed_steps: list[Step]) -> list[Step]`. No ADR 001, o runner acrescenta a etapa a `started_steps` antes de executá-la e a `completed_steps` depois do sucesso, sem remover nada.
- **O que a VISRES-305 deixou** ([ADR 012](012-pipeline-structure-validation.md)):
  - `depends_on` guarda nomes;
  - o pipeline já chega validado (nomes únicos, dependências existentes, sem ciclos, finalização por último);
  - `Step` não tem `hash` quando guarda referências de artefatos, então não pode entrar em `set` nem ser chave de `dict`.

## Decisão

Aprovado pelo usuário em 30/11/2026:

1. **Pasta própria:** `mlops_workflows/step_selector/`, com:
   - `step_selector.py` (`StepSelector`);
   - `invalid_execution_state_error.py` (`InvalidExecutionStateError`).

   O esqueleto sai de `domain.py`, que **não** importa o `StepSelector`: nenhum outro esqueleto o usa, e o import ficaria sem uso. O import de `Step` em `domain.py` também sai, pelo mesmo motivo.
2. **Contrato mantido:** `execute(pipeline, started_steps, completed_steps) -> list[Step]`.
3. **Sem estado e sem execução:** a classe não tem atributos nem dependências injetadas, só lê e devolve uma lista nova.
4. **Comparação por `step_name` na seleção:** conjuntos de nomes iniciados e concluídos; uma etapa está pronta quando seu nome não foi iniciado e todos os nomes de `depends_on` foram concluídos.
5. **Identidade obrigatória (`is`):** toda etapa recebida precisa ser a própria instância do `Pipeline` com aquele nome. Uma etapa com nome desconhecido, uma etapa de outro pipeline com o mesmo nome e até uma cópia igual (`==`) são recusadas.
6. **`started_steps` cumulativo:** a etapa continua nele depois de concluída. Por isso toda etapa concluída também precisa constar como iniciada.
7. **Ordem determinística:** a de `pipeline.all_steps` (ordem de declaração, finalização por último), independente da ordem das listas de andamento.
8. **Finalização sem tratamento especial:** as mesmas regras de dependência; as regras do ADR 012 já garantem que ela seja a última.
9. **Validação estrita do andamento**, com `InvalidExecutionStateError(ValueError)`. Só a primeira regra que falha é informada, com todos os nomes envolvidos nela (mesma política do item 10 do ADR 012). Ordem:
   1. etapa que não é instância do pipeline (nome desconhecido ou outra instância);
   2. etapa repetida em `started_steps`;
   3. etapa repetida em `completed_steps`;
   4. etapa concluída que não foi iniciada.
10. **Tipos verificados com `TypeError`** (convenção do item 9 do ADR 012), antes das regras do andamento:
    - `pipeline` precisa ser `Pipeline`;
    - `started_steps` e `completed_steps` precisam ser `list` (o contrato pede listas; tuplas são recusadas);
    - os itens das listas precisam ser `Step`.
11. **Fixtures locais nos testes:** `tests/unit/step_selector/conftest.py` tem o próprio `PlaceholderComponent`. O de `tests/unit/pipeline/conftest.py` não foi movido, para não mudar o escopo das outras suítes.

## Por quê

- **Nomes na seleção:** `Step` sem `hash` impede conjuntos de etapas; os nomes já são o identificador usado em `depends_on`.
- **Identidade em vez de igualdade:** é a verificação mais rígida e barata. O runner sempre recebe do seletor as instâncias do pipeline, então um objeto diferente indica erro de quem chamou. Com `==`, uma etapa de outro pipeline com campos iguais (mesmo componente e mesmas referências) passaria.
- **Estrito em vez de tolerante:** ignorar repetidas ou desconhecidas esconderia erros do runner, e as próximas tarefas (309 e 310) dependem desse estado.
- **Erro próprio:** o pipeline em si é válido, então `InvalidPipelineError` seria enganoso; `ValueError` puro não deixaria o runner distinguir este caso.
- **Sem pré-cálculo do grafo:** o custo é O(E + D + I + C) por chamada (etapas, dependências, iniciadas, concluídas); pipelines têm poucas etapas (YAGNI).
- **Lista vazia ambígua:** o seletor devolve `[]` quando tudo terminou e quando nada pode começar (etapas em andamento ou bloqueio). Quem sabe distinguir esses casos é o `WorkflowRunner` (VISRES-309), que conhece o andamento inteiro.

## Alternativas consideradas

- **Receber nomes (`Collection[str]`) em vez de `Step`:** mais simples e serializável, mas mudaria o contrato do ADR 001 sem necessidade agora.
- **Comparar por `==`:** tolera etapas reconstruídas, mas aceita etapas de outro pipeline com campos iguais. Recusada pelo usuário.
- **Pasta `mlops_workflows/pipeline/`:** precedente da VISRES-305, mas misturaria o modelo com a coordenação e contrariaria o texto da tarefa.
- **Recusar etapa iniciada com dependências não concluídas:** só detectaria um runner que ignora o seletor (YAGNI). Não implementada.
- **Mover o `PlaceholderComponent` para `tests/unit/conftest.py`:** recusada pelo usuário, para não mudar o escopo das outras suítes.

## Consequências

- **Limitação para execução distribuída:** a identidade só vale dentro de um processo. Se o andamento for reconstruído a partir de mensagens (coordenação remota, prevista no ADR 001), o runner terá de mapear cada nome recebido para a instância do pipeline (`all_steps`) antes de chamar o seletor. Mandar objetos `Step` desserializados faz o seletor recusá-los.
- **Falha de etapa não é representada:** uma etapa que falhou fica iniciada e não concluída, e suas dependentes nunca são liberadas. Detectar falha e bloqueio é papel da VISRES-309.
- **Um erro por vez:** problemas de regras diferentes aparecem um de cada vez.
- **Ponto em aberto do ADR 001 resolvido:** o contrato `execute(pipeline, started_steps, completed_steps)` está implementado; o diagrama de classes original continua com `execute(pipeline)`, sem alteração, e a diferença está registrada numa nota do ADR 001.
- **Detalhes:** [Seleção de etapas](../references/step-selector.md).

## Atualização de 01/12/2026 (ADR 014)

- **Item 10 substituído** pelo [ADR 014](014-pydantic-pipeline-layer.md), por decisão do usuário: `_check_types` foi removido, e `execute` usa `@validate_call(config=ConfigDict(strict=True))` com `InstanceOf[Pipeline]` e `list[InstanceOf[Step]]`. Argumentos de tipo errado levantam `pydantic.ValidationError`.
- `InvalidExecutionStateError` e as regras do andamento continuam como descritas acima.

## Atualização de 01/12/2026 (ADR 015)

- **Item 7:** a ordem passa a ser a de declaração de `pipeline.steps`, porque `all_steps` e a finalização foram removidos pelo [ADR 015](015-terminal-steps-without-finalization.md). Etapas terminais não têm tratamento especial.
- A seleção, a identidade, as regras do andamento e o `@validate_call` (ADR 014) não mudam.
- **Retorno vazio:** continua sem indicar conclusão. O workflow só termina com sucesso quando todas as etapas foram concluídas, e o `WorkflowRunner` acompanha esse estado.

## Atualização de 04/12/2026 (ADR 016)

- **Este ADR foi substituído por inteiro** pelo [ADR 016](016-step-execution-and-workflow-runner.md), por decisão do usuário. `mlops_workflows/step_selector/` e `tests/unit/step_selector/` foram removidos.
- **O que continua:** a regra de seleção (itens 4 e 7: não iniciada, dependências concluídas, ordem de declaração de `pipeline.steps`) virou o método privado `WorkflowRunner._ready_steps`.
- **O que deixa de existir:** a identidade obrigatória (item 5), a validação estrita do andamento e o `InvalidExecutionStateError` (item 9) e as listas recebidas de fora (itens 2 e 6). O runner cria o próprio andamento, em conjuntos locais de `step_name`.
- **Consequências deste ADR:**
  - a falha de etapa e a conclusão passaram a ser tratadas pelo runner, que para na primeira falha e confere a conclusão;
  - a limitação para execução distribuída muda de forma, mas **continua em aberto**: não há mais identidade a mapear, e reconstruir o andamento a partir de mensagens segue sem decisão.
- Os testes de seleção foram reaproveitados em `tests/unit/workflow_runner/test_workflow_runner.py`; os do andamento recebido de fora foram descartados.
