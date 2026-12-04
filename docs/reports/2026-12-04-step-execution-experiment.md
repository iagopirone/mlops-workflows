---
type: Report
title: Experimento Step.execute() e WorkflowRunner (04/12/2026)
description: Resultados da implementação experimental e isolada em que o Step executa o próprio componente e o WorkflowRunner seleciona as etapas, com testes de dependências, entradas e saídas múltiplas, falhas, consistência das saídas e equivalência com a arquitetura atual, usando modelos simulados.
tags:
- pipeline
- workflow-runner
- step
- experiment
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-04T09:41:44-03:00"
evidence_basis: [verified, proposal]
sources:
- id: local-checkout
  resource: Checkout local em feature/selecao-etapas (HEAD 529d428 + arquivos novos não commitados), executado em 04/12/2026
  title: Código e testes do experimento
---

# Experimento `Step.execute()` + `WorkflowRunner` (04/12/2026)

Plano e análise: [plano do experimento](../plans/2026-12-04-plan-step-execution-experiment.md). **Ainda não é decisão arquitetural.** Nenhum modelo real foi executado: só o `FakeDetector` e componentes simulados.

## 1. O que foi implementado (verificado)

Só arquivos novos; **nenhum arquivo existente foi alterado**.

| Arquivo | Responsabilidade |
|---|---|
| `mlops_workflows/experimental/step_execution/executable_step.py` | `ExecutableStep(Step)`: `execute()` chama `component.prepare(list(input_artifacts))` e depois `component.execute(...)`, e confere as referências devolvidas contra `output_artifacts`, com `ValueError` se divergirem. Campos, validadores e `frozen` vêm do `Step` |
| `mlops_workflows/experimental/step_execution/workflow_runner.py` | `WorkflowRunner.run(pipeline)`: `validate_call` com `InstanceOf[Pipeline]`; `TypeAdapter` exige `ExecutableStep` antes de executar qualquer etapa. O laço seleciona as etapas prontas com a mesma regra do `StepSelector`, na ordem de declaração. A primeira falha vira `StepExecutionError` e interrompe a execução. Ao final, uma conferência explícita exige que as etapas concluídas sejam exatamente as do pipeline; se não forem, levanta `RuntimeError` |
| `mlops_workflows/experimental/step_execution/step_execution_error.py` | `StepExecutionError(RuntimeError)` com `step_name`; a exceção original fica em `__cause__` |
| `tests/unit/experimental/step_execution/` | 23 testes, com simuladores locais (`RecordingComponent`, `WritingComponent`) |
| `tests/integration/experimental/step_execution/test_detection_flow.py` | 4 testes com os componentes reais de detecção, visualização e contagem e o `FakeDetector` |

## 2. Cobertura dos testes

| Tema | Testes |
|---|---|
| Dependências | declaração fora da ordem topológica; losango (a → b, c → d); ramos independentes; equivalência da ordem com a arquitetura atual |
| Entradas e saídas múltiplas | duas entradas e duas saídas; a visualização com duas entradas reais |
| Consistência das saídas | instância diferente e equivalente aceita; divergência de nome, localização, tipo (`TextReference` × `DetectionReference`), quantidade (a mais e a menos) e ordem rejeitada |
| Falhas | erro no `prepare()` interrompe o `execute()`; falha na primeira etapa (com `step_name` e `__cause__`, e nenhuma dependente roda); irmão independente não iniciado depois da falha; imagem ausente → falha em `detect` sem nenhuma saída; `output_reference` divergente → falha em `count` |
| Conclusão | seleção forçada a não devolver nada → `RuntimeError` com as etapas não concluídas, sem conclusão silenciosa |
| Tipos | `Step` comum rejeitado antes de qualquer execução; argumento que não é `Pipeline` rejeitado |
| Imutabilidade e reuso | `Step` igual antes e depois de `execute()`; atribuição recusada; mesmo runner e mesmo pipeline executados duas vezes |
| Equivalência | arquitetura atual (`StepSelector` + `prepare`/`execute` chamados à mão, já que o `ComponentExecutor` é só esqueleto) × experimento, em diretórios separados: `detections.json` e `counts.json` idênticos byte a byte, imagem anotada com pixels idênticos, mesma ordem `detect → visualize → count` |

## 3. Resultados (executados em 04/12/2026)

| Comando | Resultado |
|---|---|
| `UV_NO_CACHE=1 uv run python -m pytest -q -rs`, antes | 432 passed, 1 skipped (linha de base) |
| `UV_NO_CACHE=1 uv run python -m pytest -q -p no:cacheprovider tests/unit/experimental` | 23 passed |
| `UV_NO_CACHE=1 uv run python -m pytest -q -p no:cacheprovider tests/integration/experimental` | 4 passed |
| `UV_NO_CACHE=1 uv run python -m pytest -q -rs`, depois | 459 passed, 1 skipped (o skip é o teste do ONNX real, sem caminhos configurados) |
| `UV_NO_CACHE=1 uv run ruff check mlops_workflows tests scripts` | OK |
| `UV_NO_CACHE=1 uv run ruff format --check mlops_workflows tests scripts` | OK (100 arquivos), depois de quebrar duas linhas longas |

## 4. Limitações observadas (verificado nos testes)

1. **A conferência das saídas acontece depois da escrita.** Com um destino divergente, o arquivo do componente já foi gravado quando o `ValueError` aparece (`test_mismatch_is_detected_only_after_the_component_wrote_its_file`, `test_component_output_divergent_from_the_step_fails_that_step`).
2. **As referências compartilhadas são mutáveis.**
   - `ArtifactReference` usa `validate_assignment`, mas não `frozen`, e a imutabilidade do `Step` é rasa.
   - Quando componente e `Step` compartilham a mesma instância, mudar `location` depois de montar o pipeline move os dois lados, e a conferência continua passando (`test_shared_reference_can_be_changed_after_the_step_is_built`).
   - A conferência só detecta divergências entre instâncias **diferentes**.
3. **Ao falhar, nada é desfeito:** as saídas das etapas concluídas ficam no disco.
4. **A conferência de conclusão é defensiva.** Num pipeline válido e sem falha, ela só falha se a seleção tiver defeito, e por isso o teste a força substituindo `_ready_steps`.
5. **Fora do escopo, não resolvido:**
   - execução distribuída e concorrente;
   - caminhos fixos compartilhados entre execuções;
   - entrada do `Event`;
   - passagem de artefatos sem conferência no `Pipeline`.

## 5. Leitura

- **Viável**, com os componentes e o `Pipeline` intactos.
- O runner é curto: a seleção é uma compreensão de lista de 6 linhas, a mesma regra do `StepSelector`.
- A validação de andamento do `StepSelector` (identidade, repetição, concluída sem início) deixa de ser necessária porque o próprio runner cria o estado. Isso vale só para a execução local e sequencial testada aqui.
- A equivalência com a arquitetura atual foi confirmada no fluxo detecção → visualização + contagem, mas **só para a orquestração**: mesma ordem das etapas e arquivos idênticos. Os dois lados usam as mesmas classes de componente, e o lado "atual" é um *helper* do teste, porque o `ComponentExecutor` é só esqueleto. O teste não compara dois caminhos de processamento diferentes.
- **A decisão de adotar ou descartar é do usuário** (critérios na seção 5 do [plano](../plans/2026-12-04-plan-step-execution-experiment.md)).

## Atualização de 04/12/2026: adotado (ADR 016)

O usuário aprovou estes resultados e adotou a arquitetura no [ADR 016](../adr/016-step-execution-and-workflow-runner.md). Os arquivos da seção 1 foram migrados para `mlops_workflows/pipeline/step.py` e `mlops_workflows/workflow_runner/`, e os testes para `tests/unit/pipeline/test_step_execute.py`, `tests/unit/workflow_runner/` e `tests/integration/workflow_runner/`. Os testes que dependiam de `ExecutableStep` e o lado `StepSelector` da equivalência foram descartados ou adaptados, porque essas classes deixaram de existir. As limitações da seção 4 continuam valendo e estão em [WorkflowRunner e execução das etapas](../references/workflow-runner.md). O texto acima fica como registro do experimento.
