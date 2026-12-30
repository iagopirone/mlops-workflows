---
type: ADR
title: "ADR 016 — Execução das etapas pelo Step e coordenação pelo WorkflowRunner"
description: O Step ganha execute(), que chama prepare() e execute() do componente e confere as saídas contra output_artifacts; o WorkflowRunner, em pacote próprio, seleciona as etapas prontas, executa em sequência, para na primeira falha e confere a conclusão; o StepSelector, o InvalidExecutionStateError e o ComponentExecutor são removidos.
tags:
- adr
- pipeline
- architecture
- orchestration
- workflow-runner
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-04T10:32:59-03:00"
evidence_basis: [approved, verified]
---

# ADR 016 — Execução das etapas pelo `Step` e coordenação pelo `WorkflowRunner`

- **Status:** Aceito. O usuário aprovou os resultados do experimento e a adoção definitiva em 04/12/2026, com o plano de migração. Implementado e testado no mesmo dia na branch `feature/workflow-runner`, ainda sem commit.
- **Tarefas:** VISRES-309 (`WorkflowRunner`) e VISRES-307 (execução dos componentes).
- **Substitui:** o [ADR 013](013-step-selection.md) inteiro (`StepSelector` e `InvalidExecutionStateError`).
- **Afeta**, com seções de atualização: [ADR 001](001-workflow-architecture.md) (`ComponentExecutor`, `StepSelector` e `WorkflowRunner` da arquitetura original), [ADR 012](012-pipeline-structure-validation.md) (o `Step` deixa de ser só estrutura), [ADR 014](014-pydantic-pipeline-layer.md) (atualização da VISRES-308 sobre o `StepSelector`) e [ADR 015](015-terminal-steps-without-finalization.md) (conclusão acompanhada pelo runner).
- **Origem:** [plano do experimento](../plans/2026-12-04-plan-step-execution-experiment.md) e [relatório do experimento](../reports/2026-12-04-step-execution-experiment.md).

## Contexto

- A arquitetura do ADR 001 previa três classes para executar um pipeline:
  - o `StepSelector`, implementado na VISRES-308 (ADR 013), que recebia o andamento de fora e o validava (identidade, repetições, concluída sem início);
  - o `ComponentExecutor`, só esqueleto em `domain.py`;
  - o `WorkflowRunner`, só esqueleto em `domain.py`.
- Para chamar um componente, alguém precisava juntar `step.component` e `step.input_artifacts`, papel que ficava sem dono.
- As saídas aparecem em dois lugares: o `output_reference` passado ao construtor do componente e `Step.output_artifacts`. Nada conferia que fossem iguais (pergunta pendente 1).
- O experimento de 04/12/2026 mostrou que um `Step` com `execute()` e um runner que cria o próprio andamento bastam, sem alterar componentes, artefatos nem o `Pipeline`.

## Decisão

Aprovada pelo usuário em 04/12/2026:

1. **`Step.execute() -> list[ArtifactReference]`** (`mlops_workflows/pipeline/step.py`):
   - chama `component.prepare(list(self.input_artifacts))` e entrega o resultado a `component.execute(...)`;
   - as entradas vão como lista, na ordem de declaração;
   - **não altera o `Step`**, que continua `frozen`.
2. **Contratos dos componentes preservados:** a materialização continua no `prepare()` e a desmaterialização no `execute()`. Nenhum componente e nenhum artefato mudam.
3. **Conferência das saídas no `Step.execute()` (alternativa A do experimento):** as referências devolvidas pelo componente precisam ser iguais (`==` do Pydantic: mesmo tipo, `name` e `location`), na mesma ordem e quantidade, a `output_artifacts`. Senão, `ValueError` com o nome da etapa, as esperadas e as recebidas. Instâncias diferentes e equivalentes passam.
4. **`WorkflowRunner.run(pipeline) -> None`** em pacote próprio, `mlops_workflows/workflow_runner/`:
   - `@validate_call(config=ConfigDict(strict=True))` com `InstanceOf[Pipeline]`, como no ADR 014;
   - **estado local:** `started` e `completed` são conjuntos de `step_name` criados a cada `run`; o runner não guarda estado e pode ser reutilizado;
   - **seleção:** etapas não iniciadas com todas as dependências concluídas, na ordem de declaração de `pipeline.steps` (a regra do ADR 013, itens 4 e 7, agora num método privado `_ready_steps`);
   - **execução sequencial**, uma etapa por vez;
   - **para na primeira falha:** a exceção vira `StepExecutionError(step_name)`, subclasse de `RuntimeError`, com a original em `__cause__`; nenhuma etapa nova é iniciada;
   - **conferência explícita de conclusão:** ao fim do laço, as etapas concluídas precisam ser todas as do pipeline; senão, `RuntimeError` com as que faltam. Uma execução incompleta nunca termina em silêncio.
5. **`run(pipeline)`, sem `Event`:** o `Event` e o `PipelineSelector` ficam fora do escopo e continuam esqueletos em `domain.py`.
6. **Removidos:**
   - o `StepSelector` e o `InvalidExecutionStateError` (`mlops_workflows/step_selector/`), com os testes `tests/unit/step_selector/`;
   - os esqueletos `ComponentExecutor` e `WorkflowRunner` de `domain.py`;
   - o subpacote experimental (`mlops_workflows/experimental/` e seus testes). A subclasse `ExecutableStep` deixa de existir porque o método foi para o `Step`.
7. **Testes:**
   - os do experimento migram para `tests/unit/pipeline/test_step_execute.py`, `tests/unit/workflow_runner/` e `tests/integration/workflow_runner/`;
   - os casos de seleção do `StepSelector` (sem dependências, ordem de declaração, cadeia, losango, espera por todas as dependências, ramos) são reaproveitados, verificados pela ordem de execução;
   - os casos sobre andamento recebido de fora (etapa estranha, repetida, concluída sem início, identidade, ordem das listas, tipos das listas) são descartados, porque o runner cria esse estado;
   - os testes que dependiam de `ExecutableStep` (o `Step` comum recusado e o `Pipeline` aceitando a subclasse) são descartados.
8. **Preservados:** o `Pipeline` e suas validações (ADRs 012, 014 e 015), os componentes (YOLO, `ObjectDetectionComponent`, `DetectionVisualizationComponent`, contagem, VQA, parser) e os artefatos.

## Por quê

- **Menos peças com o mesmo resultado:** a seleção do `StepSelector` cabe numa compreensão de lista. A validação do andamento só existia porque o estado vinha de fora; criado pelo próprio runner, ele não pode ter etapas estranhas, repetidas ou concluídas sem início.
- **O `Step` já junta componente e entradas:** executar a partir dele dispensa o `ComponentExecutor` e não muda os contratos dos componentes.
- **Conferência sem mudar interfaces:** as alternativas que detectam a divergência antes da escrita mudam a interface `Component` (B), o `Step` (C) ou o contrato dos componentes (D, descartada pelo usuário). A fábrica de pipeline (E) não impede montagens manuais erradas.
- **Parar na primeira falha** é o comportamento mais simples e não esconde erros; o ADR 015 já define que o workflow só termina com sucesso quando todas as etapas concluem.
- **Conferência de conclusão:** custa uma comparação de conjuntos e transforma um defeito da seleção num erro visível.
- **Verificações manuais permitidas (exceção à regra do Pydantic no `CLAUDE.md`):** a conferência das saídas e a de conclusão não validam dados de entrada. Elas verificam, durante a execução, o que o componente devolveu e o andamento que o próprio runner construiu. O Pydantic não expressa essas regras: elas não são de tipo nem de formato de um campo. Mesmo assim, a comparação das referências usa a igualdade dos modelos Pydantic, e a entrada do runner é validada por `@validate_call`.
- **Equivalência verificada:** no fluxo detecção → visualização + contagem, o runner produz os mesmos arquivos e a mesma ordem que o encadeamento manual dos componentes.

## Alternativas consideradas

- **Manter o `StepSelector` e implementar o `ComponentExecutor`:** três classes para um laço sequencial; a validação do andamento protegeria contra erros que o próprio runner não comete.
- **Subclasse `ExecutableStep`:** usada só no experimento, para não alterar o `Step`. Na adoção, criaria dois tipos de etapa sem necessidade.
- **Conferir as saídas na criação (B), fonte única no componente (C), fonte única no `Step` (D) ou fábrica de pipeline (E):** detalhadas no [plano do experimento](../plans/2026-12-04-plan-step-execution-experiment.md). Não adotadas, pelos motivos em "Por quê".
- **Continuar depois de uma falha** (executar ramos independentes): mais complexo e sem pedido. Não adotado.
- **Runner no pacote `pipeline/`:** misturaria o modelo com a coordenação, como já se evitara no ADR 013. Escolhido o pacote próprio.

## Consequências

- **Limitações registradas e não resolvidas nesta decisão** (verificadas nos testes do experimento, mantidos na migração):
  1. **a conferência das saídas acontece depois da escrita:** com um destino divergente, o arquivo do componente já existe quando o `ValueError` aparece;
  2. **referências compartilhadas são mutáveis:** `ArtifactReference` usa `validate_assignment`, mas não é `frozen`, e a imutabilidade do `Step` é rasa. Se componente e `Step` compartilham a mesma instância, mudar `location` move os dois lados e a conferência passa. Ela só detecta divergências entre instâncias diferentes;
  3. **sem *rollback*:** depois de uma falha, as saídas das etapas concluídas ficam no disco;
  4. **caminhos fixos:** duas execuções do mesmo pipeline gravam nos mesmos arquivos, e uma etapa pode ler um arquivo velho (pergunta pendente 3);
  5. **passagem de artefatos sem conferência:** o `Pipeline` não verifica se as entradas de uma etapa são saídas de outra (pergunta pendente 2).
- **Fora do escopo, não resolvido:** execução distribuída e concorrente (pergunta pendente 4). A comparação por identidade do ADR 013 deixa de existir, mas a forma de reconstruir o andamento a partir de mensagens continua em aberto. O `Event` e o `PipelineSelector` também.
- **Erros de etapa embrulhados:** quem chama o runner recebe `StepExecutionError`; a causa original fica em `__cause__`. `Step.execute()` chamado diretamente propaga a exceção original.
- **Detalhes:** [WorkflowRunner e execução das etapas](../references/workflow-runner.md), [contratos](../references/contracts.md), [pipeline e etapas](../references/pipeline.md) e [arquitetura atual do pipeline](../diagrams/pipeline-architecture.md).

## Atualização de 10/12/2026 (ADRs 017, 018 e 019)

- **Item 2:** as assinaturas de `prepare` e `execute` continuam iguais, mas a interface `Component` ganhou `input_types`, `output_artifacts` e `validate_inputs` ([ADR 017](017-declared-component-contract.md)).
- **Item 3:** a conferência compara o retorno com `component.output_artifacts`, a fonte única. O `Step` não tem mais o campo próprio ([ADR 018](018-data-flow-validated-on-construction.md)).
- **Limitações resolvidas:** referências compartilhadas mutáveis e passagem de artefatos sem conferência ([ADR 018](018-data-flow-validated-on-construction.md)); caminhos fixos entre execuções ([ADR 019](019-pipeline-definition-and-execution.md)).
- **Limitações que continuam:** a conferência depois da escrita e a falta de *rollback*.
