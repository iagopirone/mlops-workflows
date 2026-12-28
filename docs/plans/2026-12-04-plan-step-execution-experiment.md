---
type: Plan
title: Experimento Step.execute() e WorkflowRunner sem StepSelector e sem ComponentExecutor
description: Proposta experimental e reversível de simplificar a orquestração. O Step passa a executar o próprio componente, e o WorkflowRunner absorve a seleção de etapas. Inclui análise de impactos, alternativas para a redundância das saídas e decisões do usuário. Não é decisão arquitetural.
tags:
- pipeline
- workflow-runner
- step
- experiment
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-04T09:41:44-03:00"
evidence_basis: [proposal, approved, verified]
---

# Experimento: `Step.execute()` + `WorkflowRunner` sem `StepSelector` e sem `ComponentExecutor`

**Proposta em teste, não decisão arquitetural.** Nenhum ADR foi criado. As páginas vivas ([contratos](../references/contracts.md), [pipeline](../references/pipeline.md), [seleção de etapas](../references/step-selector.md)) continuam descrevendo a arquitetura vigente. Os resultados estão no [relatório](../reports/2026-12-04-step-execution-experiment.md).

## 1. Proposta (pedido do usuário, 04/12/2026)

1. O `StepSelector` deixa de existir como classe independente. A seleção de etapas passa para o `WorkflowRunner`, reaproveitando a lógica atual.
2. O `ComponentExecutor` deixa de existir.
3. O `Step` ganha `execute()`, que chama `component.prepare()` e depois `component.execute()`.
4. **Os contratos dos componentes não mudam:** a materialização continua no `prepare()` e a desmaterialização no `execute()`.
5. É preciso investigar a redundância entre `Step.output_artifacts` e o `output_reference` dos componentes.

## 2. Decisões do usuário para o experimento (aprovadas em 04/12/2026)

| Tema | Decisão |
|---|---|
| Isolamento | Subpacote `mlops_workflows/experimental/step_execution/`, só com arquivos novos; nada existente é alterado |
| Falha | O runner para na primeira falha: nenhuma etapa nova é iniciada |
| `Event` | Fora do escopo: `run(pipeline)`, com referências fixas |
| Consistência das saídas | Conferir em `Step.execute()` (alternativa A) |
| Conclusão (ajuste) | Conferência explícita de que o conjunto concluído é exatamente o conjunto das etapas do pipeline |
| Testes de saída (ajuste) | Instâncias equivalentes diferentes; divergência de nome, localização, tipo, quantidade e ordem; limitações da mutabilidade e da conferência depois da escrita registradas |
| Escopo | A execução distribuída e a concorrente ficam **fora do escopo** e não são dadas como resolvidas |

## 3. Análise de impactos

| Área | Impacto |
|---|---|
| `Component`, `ArtifactReference`, `ArtifactContent` | Nenhum |
| Componentes existentes | Nenhum; usados como estão |
| `Step` | Ganha comportamento e continua `frozen`; `execute()` não muda o `Step`. `input_artifacts` deixa de ser só declarativo: vira a lista entregue ao `prepare()`, na ordem declarada |
| `Pipeline` e ADRs 012, 014 e 015 | Reaproveitados sem cópia: `InstanceOf[Step]` aceita a subclasse `ExecutableStep` |
| `StepSelector` (ADR 013) | A seleção vira método privado do runner. Com o estado criado pelo próprio runner, `_check_progress`, `InvalidExecutionStateError` e a comparação por identidade ficam desnecessários **dentro de uma execução local e sequencial** |
| `ComponentExecutor` | O papel passa ao `Step.execute()` |
| Estado de execução | Fica em variáveis locais de `run()`, por `step_name`; o runner não guarda estado entre execuções |
| ADR 015 | A conclusão acompanhada pelo runner ganha implementação concreta |

**Problemas que continuam ou que surgem:**
1. A redundância das saídas (seção 4).
2. Os caminhos fixos são compartilhados entre execuções ([pergunta pendente 3](../references/risks-and-open-questions.md#perguntas-pendentes)).
3. A passagem de artefatos continua sendo pelas mesmas instâncias de referência (pergunta 2).
4. Numa falha, as saídas das etapas já concluídas ficam no disco, sem *rollback*.
5. A conferência das saídas só acontece depois da escrita.
6. `ExecutableStep` é uma subclasse temporária.

## 4. Redundância entre `output_reference` e `Step.output_artifacts`

| Alternativa | Como | Prós | Contras |
|---|---|---|---|
| **A. Conferir em `Step.execute()` (escolhida)** | Compara as referências devolvidas por `component.execute()` com `output_artifacts` usando `==` (Pydantic: mesmo tipo, `name` e `location`, na mesma ordem) | Não muda nenhuma interface | Só detecta o erro depois de gravar; uma referência compartilhada e mutável passa |
| B. Validar na criação | Propriedade abstrata `output_artifacts` em `Component` e `model_validator` no `Step` | Detecta cedo | Muda a interface e os cinco componentes |
| C. Fonte única no componente | O `Step` lê as saídas do componente, e o campo sai do `Step` | Elimina a duplicação | Muda o `Step` e os testes |
| D. Fonte única no `Step` | O componente recebe o destino na execução | Elimina a duplicação | Muda o contrato dos componentes (descartada pelo item 4 da proposta) |
| E. Fábrica de pipeline | Cria componente e `Step` a partir da mesma referência | Consistente por construção | Não impede montagens manuais erradas |

## 5. Critérios para adotar ou descartar

- **Adotar**, se o usuário aprovar:
  - ADR novo que substitui o ADR 013;
  - `execute()` passa para o `Step`, e o `WorkflowRunner` vai para o `domain.py` ou para um pacote próprio;
  - remover `step_selector/`, os testes dele e o `ComponentExecutor`;
  - atualizar as páginas vivas.
- **Descartar:** apagar `mlops_workflows/experimental/`, `tests/unit/experimental/` e `tests/integration/experimental/` e remover este plano, o relatório e as entradas de documentação.

## Atualização de 04/12/2026: adotado (ADR 016)

O usuário aprovou os resultados e adotou a proposta como decisão definitiva no [ADR 016](../adr/016-step-execution-and-workflow-runner.md), pelo caminho "Adotar" acima: `execute()` passou para o `Step`, o `WorkflowRunner` foi para o pacote próprio `mlops_workflows/workflow_runner/`, `step_selector/` e o `ComponentExecutor` foram removidos, e o subpacote experimental foi apagado. O texto acima fica como registro da proposta.
