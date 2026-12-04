---
type: Reference
title: Seleção de etapas (descontinuada)
description: StepSelector, removido em 04/12/2026 pelo ADR 016; a seleção está no WorkflowRunner. Conteúdo mantido como registro.
tags:
- pipeline
- orchestration
- architecture
status: deprecated
generated:
  by: human:iago.pirone
  at: "2026-11-30T13:19:34-03:00"
evidence_basis: [verified, approved]
sources:
- id: local-checkout
  resource: Checkout local em feature/selecao-etapas (a partir de 54a8bb4, alterações não commitadas), inspecionado e testado em 30/11/2026
  title: Código, testes e execuções locais
---

# Seleção de etapas

> **Descontinuada em 04/12/2026.** O `StepSelector` e o `InvalidExecutionStateError` foram removidos pelo [ADR 016](../adr/016-step-execution-and-workflow-runner.md), que substituiu o ADR 013. A mesma regra de seleção está no `WorkflowRunner`: veja [WorkflowRunner e execução das etapas](workflow-runner.md). O texto abaixo descreve o código **até 04/12/2026** e fica como registro; `mlops_workflows/step_selector/` e `tests/unit/step_selector/` não existem mais.

Implementado na VISRES-308 (30/11/2026). As decisões e os porquês estão no [ADR 013](../adr/013-step-selection.md), aceito em 30/11/2026. Versionado em 01/12/2026 na `feature/selecao-etapas`, em PR empilhado sobre o #12, com as adaptações dos ADRs [014](../adr/014-pydantic-pipeline-layer.md) e [015](../adr/015-terminal-steps-without-finalization.md).

O `StepSelector` responde a uma pergunta: **quais etapas podem começar agora?** Ele não executa etapas, não guarda andamento e não decide se a execução terminou ou travou. Usa o [pipeline e as etapas](pipeline.md) da VISRES-305. Os outros elementos do orquestrador (`ComponentExecutor`, `WorkflowRunner`, `PipelineSelector`) continuam como esqueletos em `mlops_workflows/domain.py`.

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `mlops_workflows/step_selector/step_selector.py` | `StepSelector` |
| `mlops_workflows/step_selector/invalid_execution_state_error.py` | `InvalidExecutionStateError(ValueError)` |

## Contrato

```python
class StepSelector:
    @validate_call(config=ConfigDict(strict=True))
    def execute(
        self,
        pipeline: InstanceOf[Pipeline],
        started_steps: list[InstanceOf[Step]],
        completed_steps: list[InstanceOf[Step]],
    ) -> list[Step]: ...
```

- **`started_steps` é cumulativo:** a etapa continua nele depois de concluída.
- **As etapas recebidas são as próprias instâncias do pipeline** (`pipeline.steps`), comparadas por identidade.
- **Retorno:** lista nova, na ordem de declaração de `pipeline.steps`, com as próprias instâncias do pipeline (não cópias). Desde 01/12/2026 não existe `all_steps` nem finalização ([ADR 015](../adr/015-terminal-steps-without-finalization.md)).
- **`[]` tem dois sentidos:** tudo concluído, ou nada pode começar agora (etapas em andamento ou bloqueio). Quem distingue é o chamador.
- Não altera o pipeline nem as listas recebidas.

## Algoritmo

1. O Pydantic confere os tipos com `@validate_call(config=ConfigDict(strict=True))` e levanta `pydantic.ValidationError` ([ADR 014](../adr/014-pydantic-pipeline-layer.md)): `pipeline` é instância de `Pipeline`; `started_steps` e `completed_steps` são `list`; os itens são instâncias de `Step` (`InstanceOf`, sem cópia). No `loc` do erro, `self` é o argumento 0, então `pipeline` é 1, `started_steps` é 2 e `completed_steps` é 3.
2. Confere o andamento (`InvalidExecutionStateError`), na ordem da tabela abaixo. A primeira regra que falha gera o erro, com todos os nomes envolvidos nela.
3. Monta os conjuntos de nomes iniciados e concluídos.
4. Percorre `pipeline.steps` e mantém cada etapa cujo nome não foi iniciado e cujas dependências estão todas concluídas.

Etapas terminais não têm tratamento especial: passam pelas mesmas regras que as outras.

**O retorno vazio não indica conclusão.** O workflow só termina com sucesso quando todas as etapas foram concluídas, e quem acompanha isso é o `WorkflowRunner` ([ADR 015](../adr/015-terminal-steps-without-finalization.md)).

## Regras do andamento

| # | Regra | Mensagem de exemplo |
|---|---|---|
| 1 | Toda etapa é a instância do pipeline com aquele nome | `Steps not taken from the pipeline: unknown.` |
| 2 | Nenhuma etapa repetida em `started_steps` | `Steps repeated in started_steps: detect.` |
| 3 | Nenhuma etapa repetida em `completed_steps` | `Steps repeated in completed_steps: detect.` |
| 4 | Toda etapa concluída também foi iniciada | `Completed steps that were never started: detect.` |

A regra 1 recusa nome desconhecido, etapa de outro pipeline com o mesmo nome e cópia igual (`==`) de uma etapa do pipeline.

## Exemplo

Pipeline `detect → (visualize, count)`, com duas etapas terminais:

| Iniciadas | Concluídas | Seleção |
|---|---|---|
| — | — | `detect` |
| `detect` | — | nada (em andamento) |
| `detect` | `detect` | `visualize`, `count` |
| `detect`, `visualize`, `count` | `detect`, `count` | nada (`visualize` em andamento; workflow **não** concluído) |
| todas | todas | nada (concluído: todas as etapas concluídas) |

## Limitações

- **Identidade só vale num processo.** Numa coordenação remota (ADR 001), o runner terá de mapear os nomes recebidos para as instâncias de `pipeline.steps` antes de chamar o seletor; objetos `Step` desserializados são recusados.
- **Falha de etapa não é representada:** a etapa fica iniciada e não concluída, e as dependentes não são liberadas. Detectar falha e bloqueio cabe ao `WorkflowRunner` (VISRES-309).
- **Um erro por vez:** problemas de regras diferentes aparecem um de cada vez.
- **Uma etapa iniciada com dependências não concluídas não é recusada** (fora do escopo; ADR 013).

## Testes (verificados em 01/12/2026)

`tests/unit/step_selector/test_step_selector.py`: 32 testes, com `PlaceholderComponent` local (`tests/unit/step_selector/conftest.py`). Nenhum componente real nem modelo.

| Grupo | O que cobre |
|---|---|
| Seleção (15) | estado inicial (uma e várias etapas sem dependências); pipeline sequencial; pipeline de uma etapa; várias etapas terminais liberadas juntas; dependências múltiplas; etapa iniciada e não concluída; etapas concluídas; retorno vazio com etapa terminal em andamento; ramo concluído enquanto outro segue pendente; declaração fora da ordem topológica; pipeline concluído; ciclo completo sem repetição; ordem independente das listas; instâncias do pipeline no retorno |
| Andamento inválido (8) | nome desconhecido; mesmo nome de outra instância; nome repetido uma vez só na mensagem; cópia igual; repetida em iniciadas; repetida em concluídas; concluída sem ter sido iniciada; `InvalidExecutionStateError` é `ValueError` |
| Tipos (7, parametrizado) | pipeline errado ou `None`; tupla ou `None` nas listas; itens que não são `Step` (`ValidationError`, conferido por `loc` e `type`) |
| Preservação (2) | listas e pipeline inalterados, com os mesmos objetos (`is`); lista devolvida independente |
