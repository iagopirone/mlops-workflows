---
type: Reference
title: WorkflowRunner e execução das etapas
description: Step.execute() e WorkflowRunner em mlops_workflows/workflow_runner/ — contratos, conferência das saídas, seleção das etapas prontas, falhas, conclusão, limitações e testes.
tags:
- pipeline
- orchestration
- architecture
- workflow-runner
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-04T10:32:59-03:00"
evidence_basis: [verified, approved]
sources:
- id: local-checkout
  resource: Checkout local em feature/workflow-runner (a partir de f75fdfb, alterações não commitadas), inspecionado e testado em 04/12/2026
  title: Código, testes e execuções locais
---

# WorkflowRunner e execução das etapas

Adotado em 04/12/2026 depois do [experimento](../reports/2026-12-04-step-execution-experiment.md). As decisões e os porquês estão no [ADR 016](../adr/016-step-execution-and-workflow-runner.md), que substituiu o [ADR 013](../adr/013-step-selection.md). Tarefas VISRES-309 e VISRES-307.

Duas peças executam um [pipeline](pipeline.md):

- **`Step.execute()`** executa **uma** etapa: chama o componente e confere as saídas;
- **`WorkflowRunner.run(pipeline)`** decide **a ordem**: seleciona as etapas prontas, executa uma por vez, para na primeira falha e confere a conclusão.

Não existem mais `StepSelector`, `InvalidExecutionStateError` nem `ComponentExecutor`. O `PipelineSelector` continua como esqueleto em `mlops_workflows/domain.py`, fora do runner; o `Event` está em `mlops_workflows/event/` desde 07/12/2026 ([evento de entrada](event.md)) e o runner não o recebe.

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `mlops_workflows/pipeline/step.py` | `Step.execute()` |
| `mlops_workflows/workflow_runner/workflow_runner.py` | `WorkflowRunner` |
| `mlops_workflows/workflow_runner/step_execution_error.py` | `StepExecutionError(RuntimeError)` |

## `Step.execute()`

```python
class Step(BaseModel):
    def execute(self) -> list[ArtifactReference]: ...
```

1. `prepared = component.prepare(list(self.input_artifacts))`: as entradas vão como **lista**, na ordem de declaração. O componente materializa o que precisa (contrato preservado; [ciclo de vida](artifact-lifecycle.md)).
2. `references = component.execute(prepared)`: o componente processa e grava as saídas nas próprias referências.
3. **Conferência das saídas:** `tuple(references)` precisa ser igual a `self.output_artifacts`. A igualdade é a do Pydantic (mesmo tipo, `name` e `location`), posição a posição. Instâncias diferentes e equivalentes passam; nome, localização, tipo, quantidade ou ordem diferentes levantam `ValueError`:

   ```text
   Step 'count' expected outputs [...] but the component returned [...].
   ```
4. Devolve `references`. O `Step` continua `frozen` e não é alterado.

Uma exceção do `prepare()` impede o `execute()`. Chamado diretamente, `Step.execute()` propaga a exceção original, sem embrulhar.

## `WorkflowRunner.run(pipeline)`

```python
class WorkflowRunner:
    @validate_call(config=ConfigDict(strict=True))
    def run(self, pipeline: InstanceOf[Pipeline]) -> None: ...
```

1. **Tipo:** o Pydantic recusa o que não for `Pipeline` com `pydantic.ValidationError` (`type` `is_instance_of`, `loc` `(1,)`, porque `self` é o argumento 0). Sem cópia do pipeline.
2. **Estado local:** `started` e `completed` são conjuntos de `step_name` criados em cada chamada. O runner não guarda estado; o mesmo runner e o mesmo pipeline podem ser executados de novo.
3. **Seleção** (`_ready_steps`): etapas cujo nome não foi iniciado e cujas dependências estão todas concluídas, na **ordem de declaração** de `pipeline.steps`. Não é ordem topológica: uma etapa declarada antes da sua dependência roda assim que ela conclui.
4. **Execução sequencial:** enquanto houver etapas prontas, cada uma é marcada como iniciada, executada com `step.execute()` e marcada como concluída.
5. **Primeira falha:** qualquer exceção de `step.execute()` vira `StepExecutionError(step_name)`, com a original em `__cause__`. Nenhuma etapa nova é iniciada, nem as independentes.
6. **Conferência de conclusão:** se o laço terminar com etapas não concluídas, levanta `RuntimeError`:

   ```text
   Workflow 'example' ended with steps not completed: visualize, count.
   ```
   Num pipeline válido, isso só acontece se a seleção tiver defeito; o pipeline validado não tem ciclos nem dependências externas ([ADR 012](../adr/012-pipeline-structure-validation.md)).

Etapas terminais não têm tratamento especial: o workflow termina com sucesso quando **todas** as etapas concluem ([ADR 015](../adr/015-terminal-steps-without-finalization.md)).

## Exemplo

Pipeline `detect → (visualize, count)`:

| Rodada | Prontas | Executadas |
|---|---|---|
| 1 | `detect` | `detect` |
| 2 | `visualize`, `count` | `visualize`, depois `count` |
| 3 | nenhuma | conclusão conferida: as três etapas concluídas |

Se `visualize` falhar, o runner levanta `StepExecutionError` com `step_name == "visualize"`, e `count` não é iniciada.

## Limitações (verificadas nos testes; não resolvidas)

1. **Conferência depois da escrita:** com um destino divergente, o arquivo do componente já existe quando o `ValueError` aparece.
2. **Referências compartilhadas mutáveis:** `ArtifactReference` usa `validate_assignment`, mas não é `frozen`, e a imutabilidade do `Step` é rasa. Quando componente e `Step` compartilham a mesma instância, mudar `location` move os dois lados e a conferência passa. Ela só detecta divergências entre instâncias diferentes.
3. **Sem *rollback*:** depois de uma falha, as saídas das etapas concluídas ficam no disco.
4. **Caminhos fixos:** execuções do mesmo pipeline gravam nos mesmos arquivos; uma etapa pode ler um arquivo de uma execução anterior.
5. **Passagem de artefatos sem conferência:** o `Pipeline` não verifica se as entradas de uma etapa são saídas de outra.
6. **Fora do escopo:** execução distribuída e concorrente, entrada do `Event` e `PipelineSelector`. Não são dadas como resolvidas ([riscos e perguntas](risks-and-open-questions.md)).

## Execução com o modelo real (verificada em 04/12/2026)

Um script fora do repositório executou o pipeline `detect → (visualize, count)` pelo `WorkflowRunner` com o `YoloDetector` real (`best.onnx`, `CPUExecutionProvider`) sobre `BloodImage_00236.jpg`. Resultados:

- ordem `detect → visualize → count`;
- 17 detecções: RBC 15, WBC 1 e Platelets 1, sem exclusões;
- `detections.json`, `class_counts.json` e `annotated.png` idênticos byte a byte (mesmo SHA-256) aos da demonstração manual de 02/12/2026 ([visão geral](../diagrams/architecture-overview.md)).

Esse fluxo não faz parte da suíte automatizada.

## Testes (verificados em 04/12/2026)

Simuladores locais, sem modelo real. Os casos de seleção vêm da antiga suíte do `StepSelector`; os de andamento recebido de fora foram descartados ([ADR 016](../adr/016-step-execution-and-workflow-runner.md), item 7).

| Arquivo | O que cobre |
|---|---|
| `tests/unit/pipeline/test_step_execute.py` (13) | entradas como lista e na ordem; várias entradas e saídas; instância equivalente aceita; divergência de nome, localização, tipo, quantidade (a mais e a menos) e ordem; limitação da conferência depois da escrita; limitação da referência compartilhada mutável; falha no `prepare()` impede o `execute()`; `Step` inalterado e `frozen` |
| `tests/unit/workflow_runner/test_workflow_runner.py` (18) | etapas sem dependências primeiro; independentes na ordem de declaração; cadeia; uma etapa; espera por todas as dependências; losango; dependente liberado só pelo próprio ramo; ordem de declaração e não topológica; cada etapa uma vez (`prepare` e depois `execute`); falha para a execução e nomeia a etapa; irmão não iniciado depois da falha; `StepExecutionError` é `RuntimeError`; execução incompleta nunca silenciosa; argumento que não é `Pipeline` (3, parametrizado); pipeline inalterado; reuso |
| `tests/integration/workflow_runner/test_detection_flow.py` (4) | `ObjectDetectionComponent` com `FakeDetector`, `DetectionVisualizationComponent` e `ClassCountingComponent` reais: fluxo completo; arquivos idênticos ao encadeamento manual dos componentes (bytes dos JSONs e pixels da imagem) e ordem `detect → visualize → count`; imagem ausente falha em `detect` sem saídas; `output_reference` divergente falha em `count` |
