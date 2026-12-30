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

Este módulo **define e valida** a estrutura de um pipeline, e desde 04/12/2026 o `Step` também **executa** o próprio componente com `Step.execute()` ([ADR 016](../adr/016-step-execution-and-workflow-runner.md)). A ordem de execução, as falhas e a conclusão ficam no `WorkflowRunner` ([WorkflowRunner e execução das etapas](workflow-runner.md)). O `StepSelector` da VISRES-308 foi removido. O `PipelineSelector` foi removido em 11/12/2026, e o seu papel ficou com os workers ([worker](worker.md)). O `Event` está em `mlops_workflows/event/` ([evento de entrada](event.md)).

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `mlops_workflows/pipeline/step.py` | `Step`: uso de um componente no pipeline e sua execução (`execute()`) |
| `mlops_workflows/pipeline/pipeline.py` | `Pipeline`: identificador, entradas externas e etapas, validados na criação (estrutura e fluxo de dados) |
| `mlops_workflows/repositories/pipeline_repository.py` | Cadastro dos pipelines (`PipelineRepository`, `PipelineNotFoundError`), desde 14/12/2026 ([ADR 022](../adr/022-two-workers-crud-api.md)); substitui o `domain.py` |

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

    @property
    def output_artifacts(self) -> tuple[ArtifactReference, ...]:
        return tuple(self.component.output_artifacts)
```

- `step_name` identifica a etapa dentro do pipeline.
- `depends_on` lista os `step_name` das etapas que precisam terminar antes desta começar.
- **Saídas com fonte única** (desde 10/12/2026, [ADR 018](../adr/018-data-flow-validated-on-construction.md)): `output_artifacts` não é campo; é lido do componente. Passar `output_artifacts` ao `Step` é recusado (`extra_forbidden`).
- **Entradas conferidas na criação:** `component.validate_inputs(input_artifacts)` confere quantidade, ordem e tipo ([ADR 017](../adr/017-declared-component-contract.md)). Uma divergência vira `ValidationError` com a mensagem `Step '<nome>' inputs do not match its component, which expects [...]`.
- A etapa é imutável na estrutura, e as referências de artefatos também são imutáveis desde 10/12/2026. O estado interno do componente continua mutável.
- **Recusa, sempre com `pydantic.ValidationError`** ([ADR 014](../adr/014-pydantic-pipeline-layer.md)). Entre parênteses, o `type` do erro:
  - `component` que não é instância de `Component` (`is_instance_of`);
  - item de `input_artifacts` que não é instância de `ArtifactReference`, inclusive `dict` (`is_instance_of`);
  - nome que não é texto (`string_type`);
  - nome vazio ou em branco (`string_pattern_mismatch`);
  - lista no lugar de tupla (`tuple_type`);
  - dependência que não é texto (`string_type`);
  - campo desconhecido (`extra_forbidden`);
  - alteração depois da criação (`frozen_instance`);
  - autodependência, dependência repetida e entradas que não batem com o componente (`value_error`, no `model_validator`).

### `Step.execute()`

```python
def execute(self) -> list[ArtifactReference]: ...
```

- Chama `component.prepare(list(self.input_artifacts))` e entrega o resultado a `component.execute(...)`. As entradas vão como lista, na ordem de declaração.
- Confere as referências devolvidas contra `output_artifacts` (a declaração do próprio componente): mesmo tipo, `name` e `location` (igualdade do Pydantic), na mesma ordem e quantidade. Uma divergência levanta `ValueError` com o nome da etapa, as esperadas e as recebidas. Ela só acontece se o componente gravar fora do que declara.
- Não altera o `Step`. As exceções do componente passam sem embrulhar.
- Limitações (conferência depois da escrita) em [WorkflowRunner e execução das etapas](workflow-runner.md), seção "Limitações".

## `Pipeline`

```python
class Pipeline(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    pipeline_id: str = Field(pattern=r"\S")
    inputs: tuple[InstanceOf[ArtifactReference], ...] = ()
    steps: tuple[InstanceOf[Step], ...] = Field(min_length=1)
```

- `inputs` declara as entradas externas do pipeline, como a imagem do sensor ou um prompt fixo. Desde 10/12/2026 ([ADR 018](../adr/018-data-flow-validated-on-construction.md)); o `build_pipeline` preenche com o `sensor_data` do evento ([definição e execução](execution.md); antes de 17/12/2026, o `PipelineBuilder`).
- Desde 17/12/2026, as regras de nomes únicos, dependências conhecidas e ciclos ficam em `mlops_workflows/pipeline/graph.py` (`find_duplicates`, `find_unknown_dependencies`, `find_cycle`), com as mesmas mensagens. O `Pipeline` e a definição declarativa (`PipelineRecord`) usam as mesmas funções ([ADR 025](../adr/025-declarative-pipeline-definitions.md)).

- **Todas as etapas têm a mesma estrutura** ([ADR 015](../adr/015-terminal-steps-without-finalization.md)). Não há campo `finalization` nem propriedade `all_steps`.
- **Etapa terminal:** aquela da qual nenhuma outra depende. Pode haver uma ou várias, sem marcação e sem número obrigatório. Uma etapa de finalização, se existir, é uma `Step` comum.
- **Ordem de declaração livre:** uma etapa pode vir antes das suas dependências. A ordem de `steps` é preservada e usada pelo `WorkflowRunner` para escolher entre as etapas prontas.
- `InstanceOf` aceita só instâncias de `Step`, nunca `dict`, e as guarda sem cópia (`pipeline.steps[0] is step`).
- **Regras verificadas na criação, nesta ordem.** Todas levantam `pydantic.ValidationError`. As regras 1–3 são conferidas pelo Pydantic nos campos. As 4–10 ficam num `model_validator(mode="after")`, que só roda se os campos forem válidos, e a primeira que falhar gera o erro, com os nomes envolvidos.

| # | Regra | `type` ou mensagem de exemplo |
|---|---|---|
| 1 | `steps` é tupla de instâncias de `Step`; campos desconhecidos (inclusive o antigo `finalization`) são recusados | `tuple_type` / `is_instance_of` / `extra_forbidden` |
| 2 | `pipeline_id` é texto e não está em branco | `string_type` / `string_pattern_mismatch` |
| 3 | Pelo menos uma etapa | `too_short` |
| 4 | Nomes únicos | `Duplicated step names: a.` |
| 5 | Toda dependência existe no pipeline | `Dependencies outside the pipeline: b -> missing.` |
| 6 | Sem ciclos | `Circular dependency: a -> c -> b -> a.` |
| 7 | Entradas do pipeline não divergem num mesmo `location` | `Pipeline inputs disagree about 'x.png'.` |
| 8 | Nenhuma etapa grava sobre uma entrada do pipeline | `Step 'x' writes over the pipeline input ...` |
| 9 | Duas etapas não gravam no mesmo `location` | `Steps 'a' and 'b' write to the same location ...` |
| 10 | Toda entrada de etapa é entrada do pipeline (igual) ou saída (igual) de uma etapa ancestral, direta ou indireta | `... is neither a pipeline input nor written by any step` / `... without depending on it` |

- As regras 7–10 comparam artefatos por `location`, como texto: `a.json` e `./a.json` contam como diferentes. Elas recusam a leitura de um arquivo antigo que nenhuma etapa grava, a dependência de dados sem dependência de execução e a etapa que lê a própria saída.

- **Removidas em 01/12/2026** (ADR 015): "nenhuma etapa depende da finalização" e "toda etapa tem caminho até a finalização". Uma etapa sem dependências e sem dependentes agora é válida e é terminal.

**O que não é verificado:** equivalência de caminhos escritos de formas diferentes (sem normalização) e a existência dos arquivos de entrada, que só é conferida na execução.

## Conclusão do workflow

- **Fora do `Pipeline`:** ele não tem lógica de conclusão. Quem acompanha a conclusão é o `WorkflowRunner` ([ADR 015](../adr/015-terminal-steps-without-finalization.md), itens 7–9; [ADR 016](../adr/016-step-execution-and-workflow-runner.md)).
- **Sucesso:** **todas** as etapas do pipeline foram efetivamente concluídas com sucesso. Todas as etapas são obrigatórias, porque não existe etapa opcional.
- **Como o runner confere:** compara o conjunto de nomes concluídos com o de todos os nomes de `pipeline.steps`. Se faltar alguma, levanta `RuntimeError` com as que faltam. Uma falha de etapa interrompe antes, com `StepExecutionError`. Detalhes em [WorkflowRunner e execução das etapas](workflow-runner.md).
- Visão geral no diagrama [arquitetura atual do pipeline](../diagrams/pipeline-architecture.md).

## Limitações

Aprovadas ou registradas pelo usuário em 26/11/2026 (ADR 012):

- **Componentes mutáveis.** Estrutura e referências são imutáveis (referências desde 10/12/2026, [ADR 018](../adr/018-data-flow-validated-on-construction.md)), mas os atributos dos componentes podem ser alterados, como `ClassCountingComponent.classes`.
- **Sem `hash` de `Step`:** um `Step` não é usado como chave de `dict` ou `set`. O `WorkflowRunner` acompanha as etapas pelo `step_name`.
- **Nomes não normalizados:** `"a"` e `" a"` são etapas diferentes.
- **Busca de ciclos recursiva:** em cadeias muito longas, da ordem de mil etapas, deve falhar. Isso é **hipótese**, não testada.

## Pipeline de exemplo

É o pipeline de células sanguíneas. Desde 17/12/2026, ele é cadastrado como definição declarativa (`DEFINITIONS["blood-cells"]`), construído pelo `build_pipeline` e executado com o `FakeDetector` em `tests/integration/workflow_runner/test_execution_flow.py`, que confere também as dependências abaixo. O `test_example_pipeline.py`, que montava esse grafo à mão só para validá-lo, foi removido na auditoria de testes de 17/12/2026, porque não verificava nada exclusivo.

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

A execução desse mesmo fluxo com componentes reais e o `FakeDetector`, gravando arquivos em diretório temporário, está em `tests/integration/workflow_runner/test_detection_flow.py` ([WorkflowRunner e execução das etapas](workflow-runner.md)).

## Testes (verificados em 10/12/2026)

`test_step_execute.py` foi acrescentado em 04/12/2026, e `test_pipeline_data_flow.py` em 10/12/2026.

| Arquivo | Testes | O que cobre |
|---|---:|---|
| `tests/unit/pipeline/test_step.py` | 21 | campos e padrões; entradas que não batem com o componente (faltando, tipo errado, a mais, ordem trocada); `output_artifacts` recusado como campo; tipos recusados pelo Pydantic (`loc` e `type`): `component`, artefatos (inclusive `dict` e tupla mista), nome, listas, dependência que não é texto; nome em branco; autodependência; dependência repetida; campo desconhecido; imutabilidade |
| `tests/unit/pipeline/test_pipeline.py` | 22 | aceitos: uma etapa, sequencial, várias etapas terminais, ramos independentes que nunca se juntam, ramos paralelos que se juntam, etapas desconectadas, declaração fora da ordem topológica; preservação das instâncias; recusados: identificador, `steps` vazio, lista, item que não é `Step`, `dict`, campo `finalization`, nomes duplicados, dependência inexistente, ciclos (dois e três passos, e ao lado de um ramo válido); imutabilidade |
| `tests/unit/pipeline/test_step_execute.py` | 15 | `Step.execute()`: entradas como lista e na ordem; várias entradas e saídas; saídas lidas do componente; conferência do retorno (instância equivalente aceita; nome, localização, tipo, quantidade e ordem divergentes recusados); declaração quebrada só detectada depois da escrita; referência compartilhada imutável; falha no `prepare()`; `Step` inalterado |
| `tests/unit/pipeline/test_pipeline_data_flow.py` | 14 | entradas e saídas de ancestrais aceitas (inclusive indiretos e fora de ordem); recusados: entrada sem origem, leitura sem dependência, etapa que lê a própria saída, dois produtores no mesmo `location`, gravação sobre entrada, referência divergente do produtor e da entrada, entradas divergentes entre si, `inputs` de tipo errado |

`tests/unit/pipeline/conftest.py` fornece um `PlaceholderComponent` com entradas e saídas declaráveis (fixture `placeholder`), e, para `test_step_execute.py`, um `RecordingComponent` (registra as chamadas, devolve referências configuradas e falha sob demanda) e um `WritingComponent` (grava um texto na própria referência).
