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
- **`WorkflowRunner.run(pipeline)`** decide **a ordem**: seleciona as etapas prontas, executa as independentes ao mesmo tempo (até `max_workers`, desde 23/12/2026, [ADR 026](../adr/026-parallel-step-execution.md)), para na primeira falha e confere a conclusão.

Não existem mais `StepSelector`, `InvalidExecutionStateError` nem `ComponentExecutor`. O `PipelineSelector` foi removido em 11/12/2026; quem chama o runner é o worker de execução ([worker](worker.md)). O `Event` está em `mlops_workflows/event/` ([evento de entrada](event.md)), e o runner não o recebe.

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
3. **Conferência das saídas:** `tuple(references)` precisa ser igual a `self.output_artifacts`, que desde 10/12/2026 é a declaração do próprio componente ([ADR 018](../adr/018-data-flow-validated-on-construction.md)); uma divergência só vem de um componente que grava fora do que declara. A igualdade é a do Pydantic (mesmo tipo, `name` e `location`), posição a posição. Instâncias diferentes e equivalentes passam; nome, localização, tipo, quantidade ou ordem diferentes levantam `ValueError`:

   ```text
   Step 'count' expected outputs [...] but the component returned [...].
   ```
4. Devolve `references`. O `Step` continua `frozen` e não é alterado.

Uma exceção do `prepare()` impede o `execute()`. Chamado diretamente, `Step.execute()` propaga a exceção original, sem embrulhar.

## `WorkflowRunner.run(pipeline)`

```python
class WorkflowRunner:
    @validate_call(config=ConfigDict(strict=True))
    def __init__(self, max_workers: Annotated[int, Field(ge=1)] = 4) -> None: ...

    @validate_call(config=ConfigDict(strict=True))
    def run(self, pipeline: InstanceOf[Pipeline]) -> None: ...
```

> **Desde 23/12/2026 ([ADR 026](../adr/026-parallel-step-execution.md)), os itens 4 e 5 abaixo valem como descritos só com `max_workers=1`.** Com mais threads:
>
> - as etapas prontas vão para um `ThreadPoolExecutor`, no máximo `max_workers` ao mesmo tempo; o runner nunca envia mais etapas do que tem threads livres;
> - `wait(FIRST_COMPLETED)` acorda o runner quando qualquer etapa termina, e as etapas que acabaram de ficar prontas são enviadas na hora, sem esperar etapas não relacionadas;
> - o andamento (`started`, `completed`, os `Future`) só é alterado pela thread que chamou `run`; as threads do pool só executam `step.execute`;
> - na primeira falha, nenhuma etapa nova é enviada, as que já rodam terminam, e `StepExecutionError` nomeia a primeira que falhou;
> - a ordem entre etapas independentes deixa de ser fixa; a ordem das dependências continua garantida.
>
> O padrão é `DEFAULT_MAX_WORKERS = 4`; no Worker 2, `--max-parallel-steps` ou `MAX_PARALLEL_STEPS` ([worker](worker.md)).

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

| Rodada | Prontas | Executadas (`max_workers=1`) | Executadas (padrão, 4 threads) |
|---|---|---|---|
| 1 | `detect` | `detect` | `detect` |
| 2 | `visualize`, `count` | `visualize`, depois `count` | `visualize` e `count` ao mesmo tempo |
| 3 | nenhuma | conclusão conferida | conclusão conferida |

Se `visualize` falhar, o runner levanta `StepExecutionError` com `step_name == "visualize"`. Com `max_workers=1`, `count` não é iniciada; com mais threads, `count` já está rodando e termina.

**Ganho medido (23/12/2026, YOLO real em CPU):** nenhum neste pipeline (114,5 ms contra 114,1 ms), porque a contagem leva 0,6 ms e a detecção, que domina, roda antes, sozinha (Lei de Amdahl). Com duas detecções independentes, 128,0 ms contra 89,0 ms. Detalhes no [ADR 026](../adr/026-parallel-step-execution.md#verificação-23122026).

## Limitações (verificadas nos testes; não resolvidas)

1. **Conferência depois da escrita:** se um componente gravar fora do que declara, o arquivo já existe quando o `ValueError` aparece.
2. **Sem *rollback*:** depois de uma falha, as saídas das etapas concluídas ficam no disco.
3. **Fora do escopo do runner:** execução distribuída (a distribuição entre máquinas é feita pelos workers e pelas filas, [worker](worker.md)). Não é dada como resolvida ([riscos e perguntas](risks-and-open-questions.md)). A execução concorrente **dentro** de uma execução existe desde 23/12/2026 ([ADR 026](../adr/026-parallel-step-execution.md)).

**Resolvidas em 10/12/2026:**
- referências compartilhadas mutáveis: `ArtifactReference` ficou `frozen` ([ADR 018](../adr/018-data-flow-validated-on-construction.md));
- passagem de artefatos sem conferência: o `Pipeline` confere o fluxo de dados na criação ([ADR 018](../adr/018-data-flow-validated-on-construction.md));
- caminhos fixos entre execuções: cada `Execution` tem diretório próprio e o `build_pipeline` (antes de 17/12/2026, o `PipelineBuilder`) monta um `Pipeline` por execução, com o `sensor_data` do `Event` como entrada ([ADR 019](../adr/019-pipeline-definition-and-execution.md), [definição e execução](execution.md)). O runner continua recebendo um `Pipeline` concreto.

## Execução com o modelo real (verificada em 04/12/2026)

Um script fora do repositório executou o pipeline `detect → (visualize, count)` pelo `WorkflowRunner` com o `YoloDetector` real (`best.onnx`, `CPUExecutionProvider`) sobre `BloodImage_00236.jpg`. Resultados:

- ordem `detect → visualize → count`;
- 17 detecções: RBC 15, WBC 1 e Platelets 1, sem exclusões;
- `detections.json`, `class_counts.json` e `annotated.png` idênticos byte a byte (mesmo SHA-256) aos da demonstração manual de 02/12/2026 ([visão geral](../diagrams/architecture-overview.md)).

Esse fluxo não faz parte da suíte automatizada.

## Testes (verificados em 10/12/2026)

Simuladores locais, sem modelo real. Os casos de seleção vêm da antiga suíte do `StepSelector`; os de andamento recebido de fora foram descartados ([ADR 016](../adr/016-step-execution-and-workflow-runner.md), item 7).

| Arquivo | O que cobre |
|---|---|
| `tests/unit/pipeline/test_step_execute.py` (15) | entradas como lista e na ordem; várias entradas e saídas; saídas lidas do componente; instância equivalente aceita; divergência de nome, localização, tipo, quantidade (a mais e a menos) e ordem; declaração quebrada só detectada depois da escrita; referência compartilhada imutável; falha no `prepare()` impede o `execute()`; `Step` inalterado e `frozen` |
| `tests/unit/workflow_runner/test_workflow_runner.py` (18) | etapas sem dependências primeiro; independentes na ordem de declaração; cadeia; uma etapa; espera por todas as dependências; losango; dependente liberado só pelo próprio ramo; ordem de declaração e não topológica; cada etapa uma vez (`prepare` e depois `execute`); falha para a execução e nomeia a etapa; irmão não iniciado depois da falha; `StepExecutionError` é `RuntimeError`; execução incompleta nunca silenciosa; argumento que não é `Pipeline` (3, parametrizado); pipeline inalterado; reuso |
| `tests/integration/workflow_runner/test_detection_flow.py` (7) | `ObjectDetectionComponent` com `FakeDetector`, `DetectionVisualizationComponent` e `ClassCountingComponent` reais: fluxo completo; arquivos idênticos ao encadeamento manual dos componentes (bytes dos JSONs e pixels da imagem) e `detect` antes de `visualize` e `count` (em qualquer ordem entre elas, desde o ADR 026); imagem ausente falha em `detect` sem saídas; a saída de `count` segue o componente; duas etapas no mesmo arquivo recusadas antes de executar; zero detecções; entrada JPEG |
| `tests/integration/workflow_runner/test_artifact_passing.py` (5) | referências equivalentes em instâncias diferentes ligam as etapas; recusados na montagem, sem arquivos gravados: entradas trocadas, arquivo antigo que nenhuma etapa grava, leitura sem dependência, referência divergente do produtor |
| `tests/unit/workflow_runner/test_parallel_execution.py` (17) | Desde 23/12/2026 ([ADR 026](../adr/026-parallel-step-execution.md)), com `Barrier` e `Event` em vez de `sleep`: ramos simultâneos; cinco etapas juntas; dependências com várias threads; etapa liberada sem esperar ramo não relacionado; threads livres preenchidas na hora quando duas etapas terminam juntas; falha com irmã em execução; etapa sem thread livre que não começa depois da falha; `SystemExit` sem embrulho (2); 1 thread sem sobreposição; nenhuma thread sobrando; `max_workers` padrão e inválidos (5). Os testes de ordem acima usam `max_workers=1` e ganharam 3 regressões da ordem por rodadas |
| `tests/integration/workflow_runner/test_execution_flow.py` | Desde 17/12/2026: cadastro pela Pipeline API → `Event` → `Execution` → `build_pipeline` → `WorkflowRunner`, com 5 pipelines declarativos diferentes, ordem invertida e duas execuções sem sobrescrita |
