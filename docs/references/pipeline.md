---
type: Reference
title: Pipeline e etapas
description: Step e Pipeline em mlops_workflows/pipeline/ — campos, imutabilidade, etapas terminais, regras de validação da estrutura, pipeline de exemplo e testes.
tags:
- pipeline
- architecture
- validation
status: draft
generated:
  by: human:iago.pirone
  at: "2026-11-26T15:54:23-03:00"
evidence_basis: [verified, approved]
sources:
- id: local-checkout
  resource: Checkout local em feature/organizar-pipeline (a partir de dd2b50e), inspecionado e testado em 26/11/2026; versionado em feature/estrutura-pipeline (9810163, PR #12)
  title: Código, testes e execuções locais
---

# Pipeline e etapas

Implementado na VISRES-305 (26/11/2026). As decisões e os porquês estão no [ADR 012](../adr/012-pipeline-structure-validation.md), aceito em 26/11/2026. Versionado em 27/11/2026 no PR [#12](https://github.com/iagopirone/mlops-workflows/pull/12). Revisto em 01/12/2026 e versionado no mesmo PR: modelos Pydantic ([ADR 014](../adr/014-pydantic-pipeline-layer.md)) e **sem etapa de finalização** ([ADR 015](../adr/015-terminal-steps-without-finalization.md)).

Este módulo **define e valida** a estrutura de um pipeline. Ele não executa nada. A escolha das etapas prontas fica no `StepSelector` ([seleção de etapas](step-selector.md), VISRES-308); `WorkflowRunner` e os outros elementos do orquestrador continuam como esqueletos em `mlops_workflows/domain.py` ([ADR 001](../adr/001-workflow-architecture.md)).

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `mlops_workflows/pipeline/step.py` | `Step`: uso de um componente no pipeline |
| `mlops_workflows/pipeline/pipeline.py` | `Pipeline`: identificador e etapas, validados na criação |
| `mlops_workflows/domain.py` | Importa `Step` e `Pipeline` de `pipeline/`; o resto não mudou |

## `Step`

```python
class Step(BaseModel):
    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        frozen=True,
        arbitrary_types_allowed=True,
    )

    step_name: str = Field(pattern=r"\S")
    component: Component
    depends_on: tuple[str, ...] = ()
    input_artifacts: tuple[InstanceOf[ArtifactReference], ...] = ()
    output_artifacts: tuple[InstanceOf[ArtifactReference], ...] = ()
```

- `step_name` identifica a etapa dentro do pipeline.
- `depends_on` lista os `step_name` das etapas que precisam terminar antes desta começar.
- A etapa é imutável **na estrutura**: nome, dependências e as tuplas de artefatos. A imutabilidade é rasa: as referências de artefatos e o componente guardados nela continuam mutáveis (ADR 012).
- **Recusa, sempre com `pydantic.ValidationError`** ([ADR 014](../adr/014-pydantic-pipeline-layer.md)). Entre parênteses, o `type` do erro:
  - `component` que não é instância de `Component` (`is_instance_of`);
  - item de `input_artifacts` ou `output_artifacts` que não é instância de `ArtifactReference`, inclusive `dict` (`is_instance_of`);
  - nome que não é texto (`string_type`);
  - nome vazio ou em branco (`string_pattern_mismatch`);
  - lista no lugar de tupla (`tuple_type`);
  - dependência que não é texto (`string_type`);
  - campo desconhecido (`extra_forbidden`);
  - alteração depois da criação (`frozen_instance`);
  - autodependência e dependência repetida (`value_error`, no `model_validator`).

## `Pipeline`

```python
class Pipeline(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    pipeline_id: str = Field(pattern=r"\S")
    steps: tuple[InstanceOf[Step], ...] = Field(min_length=1)
```

- **Todas as etapas têm a mesma estrutura** ([ADR 015](../adr/015-terminal-steps-without-finalization.md)). Não há campo `finalization` nem propriedade `all_steps`.
- **Etapa terminal:** aquela da qual nenhuma outra depende. Pode haver uma ou várias, sem marcação e sem número obrigatório. Uma etapa de finalização, se existir, é uma `Step` comum.
- **Ordem de declaração livre:** uma etapa pode vir antes das suas dependências. A ordem de `steps` é preservada e usada pelo `StepSelector`.
- `InstanceOf` aceita só instâncias de `Step`, nunca `dict`, e as guarda sem cópia (`pipeline.steps[0] is step`), como o `StepSelector` exige.
- **Regras verificadas na criação, nesta ordem.** Todas levantam `pydantic.ValidationError`. As regras 1–3 são conferidas pelo Pydantic nos campos. As 4–6 ficam num `model_validator(mode="after")`, que só roda se os campos forem válidos, e a primeira que falhar gera o erro, com os nomes envolvidos.

| # | Regra | `type` ou mensagem de exemplo |
|---|---|---|
| 1 | `steps` é tupla de instâncias de `Step`; campos desconhecidos (inclusive o antigo `finalization`) são recusados | `tuple_type` / `is_instance_of` / `extra_forbidden` |
| 2 | `pipeline_id` é texto e não está em branco | `string_type` / `string_pattern_mismatch` |
| 3 | Pelo menos uma etapa | `too_short` |
| 4 | Nomes únicos | `Duplicated step names: a.` |
| 5 | Toda dependência existe no pipeline | `Dependencies outside the pipeline: b -> missing.` |
| 6 | Sem ciclos | `Circular dependency: a -> c -> b -> a.` |

- **Removidas em 01/12/2026** (ADR 015): "nenhuma etapa depende da finalização" e "toda etapa tem caminho até a finalização". Uma etapa sem dependências e sem dependentes agora é válida e é terminal.

**O que não é verificado:**
- quantidade mínima de entradas e saídas de cada etapa;
- ligação entre a saída de uma etapa e a entrada de outra.

## Conclusão do workflow

- **Fora do `Pipeline` e do `StepSelector`:** nenhum dos dois tem lógica de conclusão. Quem vai acompanhar a conclusão é o `WorkflowRunner`, ainda um esqueleto. A regra está na docstring de `WorkflowRunner.run` ([ADR 015](../adr/015-terminal-steps-without-finalization.md), itens 7–9).
- **Sucesso:** **todas** as etapas do pipeline foram efetivamente concluídas com sucesso, num andamento consistente e sem etapas pendentes, em andamento ou com falha não resolvida. Todas as etapas são obrigatórias, porque não existe etapa opcional.
- **Não bastam:**
  - contar etapas (`len(completed_steps) == len(pipeline.steps)`), que pode dar falso positivo com etapas repetidas ou estranhas;
  - receber uma lista vazia do `StepSelector`, que também aparece com etapas em andamento ou bloqueadas ([seleção de etapas](step-selector.md)).
- Visão geral no diagrama [arquitetura atual do pipeline](../diagrams/pipeline-architecture.md).

## Limitações

Aprovadas ou registradas pelo usuário em 26/11/2026 (ADR 012):

- **Imutabilidade só da estrutura.** Nome, dependências, lista de etapas e as tuplas de artefatos não mudam. Mas:
  - as referências de artefatos aceitam atribuição, então `step.input_artifacts[0].location = "x"` funciona;
  - os atributos dos componentes também podem ser alterados, como `ClassCountingComponent.classes`.

  Uma execução ainda pode alterar uma referência ou um componente compartilhado.
- **Sem `hash` com artefatos:** um `Step` que guarda referências de artefatos não pode ser chave de `dict` ou `set`. O `StepSelector` acompanha as etapas pelo `step_name` ([ADR 013](../adr/013-step-selection.md)).
- **Nomes não normalizados:** `"a"` e `" a"` são etapas diferentes.
- **Busca de ciclos recursiva:** em cadeias muito longas, da ordem de mil etapas, deve falhar. Isso é **hipótese**, não testada.

## Pipeline de exemplo

Definido em `tests/unit/pipeline/test_example_pipeline.py` (`build_example_pipeline`). Ele só é construído e validado: nada é executado e nenhum arquivo é lido ou gravado.

```text
detect ──┬──> visualize   (terminal)
         └──> count       (terminal)
```

| Etapa | Componente | Entradas | Saídas |
|---|---|---|---|
| `detect` | `ObjectDetectionComponent(FakeDetector())` | imagem | detecções |
| `visualize` | `DetectionVisualizationComponent` | imagem, detecções | imagem anotada |
| `count` | `ClassCountingComponent(["RBC", "WBC", "Platelets"])` | detecções | contagem |

`visualize` e `count` são etapas terminais independentes desde 01/12/2026 (ADR 015). Antes, havia uma etapa `finalize` simulada que dependia das duas.

## Testes (verificados em 01/12/2026)

| Arquivo | Testes | O que cobre |
|---|---:|---|
| `tests/unit/pipeline/test_step.py` | 19 | campos e padrões; tipos recusados pelo Pydantic (`loc` e `type`): `component`, artefatos (inclusive `dict` e tupla mista), nome, listas, dependência que não é texto; nome em branco; autodependência; dependência repetida; campo desconhecido; imutabilidade |
| `tests/unit/pipeline/test_pipeline.py` | 22 | aceitos: uma etapa, sequencial, várias etapas terminais, ramos independentes que nunca se juntam, ramos paralelos que se juntam, etapas desconectadas, declaração fora da ordem topológica; preservação das instâncias; recusados: identificador, `steps` vazio, lista, item que não é `Step`, `dict`, campo `finalization`, nomes duplicados, dependência inexistente, ciclos (dois e três passos, e ao lado de um ramo válido); imutabilidade |
| `tests/unit/pipeline/test_example_pipeline.py` | 2 | exemplo aceito na ordem de declaração; `visualize` e `count` são as etapas terminais e dependem só de `detect` |

`tests/unit/pipeline/conftest.py` fornece um `PlaceholderComponent`, que só preenche o campo `component`.
