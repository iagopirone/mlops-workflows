---
type: ADR
title: "ADR 018 — Fluxo de dados validado na montagem e saídas com fonte única"
description: O Step lê as saídas do componente e confere as entradas na criação; o Pipeline declara as entradas externas e recusa entradas sem origem, dependência de dados sem dependência de execução e duas etapas no mesmo destino; ArtifactReference fica imutável.
tags:
- adr
- pipeline
- architecture
- validation
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-10T10:04:35-03:00"
evidence_basis: [approved, verified]
---

# ADR 018 — Fluxo de dados validado na montagem e saídas com fonte única

- **Status:** Aceito. Aprovado pelo usuário em 10/12/2026 (item 8 do roteiro de melhorias), com a escolha da fonte única no componente. Implementado e testado no mesmo dia na branch `feature/definicao-execucao`, sem commit.
- **Depende de:** [ADR 017](017-declared-component-contract.md) (`input_types`, `output_artifacts`, `validate_inputs`).
- **Afeta:**
  - [ADR 012](012-pipeline-structure-validation.md): o `Pipeline` passa a validar também o fluxo de dados;
  - [ADR 016](016-step-execution-and-workflow-runner.md): a conferência das saídas compara com o próprio componente, e as limitações 2 e 5 deixam de existir.
- **Responde:** perguntas pendentes 1 e 2 de [riscos e perguntas](../references/risks-and-open-questions.md) e problemas A1 e A2 do [plano de testes de integração](../plans/2026-12-04-plan-integration-tests.md).

## Contexto

O `Pipeline` validava a ordem de execução (nomes, dependências, ciclos), mas não o fluxo de dados:

- **Ligação errada só aparecia na execução.** Entradas na ordem trocada, de tipo errado ou sem origem eram descobertas no `prepare()`, depois que as etapas anteriores já tinham gravado.
- **Leitura silenciosa de arquivo antigo.** Uma etapa podia ler um arquivo de uma execução anterior, num caminho que nenhuma etapa grava.
- **Duas etapas no mesmo destino.** Elas podiam gravar no mesmo caminho (A2), e o problema só era detectado depois da escrita.
- **Fonte dupla das saídas.** As saídas apareciam em dois lugares (`output_reference` do componente e `Step.output_artifacts`), e a conferência só acontecia depois da escrita.
- **Referências mutáveis.** Uma atribuição depois da montagem mudava os dois lados e passava pela conferência.

## Decisão

1. **Fonte única das saídas no componente (alternativa C de 04/12/2026, escolhida pelo usuário):**
   - `Step.output_artifacts` deixa de ser campo e passa a ser uma propriedade que lê `component.output_artifacts`;
   - passar `output_artifacts` ao `Step` é recusado (`extra_forbidden`);
   - `Step.execute()` continua conferindo o retorno do componente contra essa declaração. Uma divergência agora só vem de um componente que grava fora do que declara.
2. **Entradas conferidas na criação do `Step`:** `component.validate_inputs(input_artifacts)`. Quantidade, ordem ou tipo errados levantam `ValidationError` com o nome da etapa e os tipos esperados.
3. **`Pipeline.inputs`:** uma tupla de instâncias de `ArtifactReference` com as entradas externas declaradas. O padrão é `()`.
4. **Regras de fluxo no `model_validator` do `Pipeline`**, depois das estruturais. A correspondência é feita por `location`:
   1. as entradas do pipeline não podem divergir entre si num mesmo `location`;
   2. nenhuma etapa grava sobre uma entrada do pipeline;
   3. duas etapas não gravam no mesmo `location`, mesmo com tipos diferentes;
   4. toda entrada de uma etapa é uma entrada declarada do pipeline (igual a ela) **ou** a saída (igual a ela) de uma etapa da qual a etapa depende, direta ou indiretamente. Isso recusa a leitura de arquivo antigo, a dependência de dados sem dependência de execução e a etapa que lê a própria saída.
5. **`ArtifactReference` imutável** (`frozen=True` no lugar de `validate_assignment=True`). Sem isso, uma atribuição depois da montagem desfaria as regras acima. Para apontar para outro lugar, cria-se uma referência nova.

## Alternativas consideradas

- **B: manter os dois campos e conferir a igualdade na criação.** Exige menos mudança nos testes, mas a duplicação continua. Foi recusada pelo usuário.
- **Inferir as entradas externas** (tudo o que nenhuma etapa produz): não pega o arquivo antigo lido em silêncio, que é justamente o caso que se quer recusar.
- **Normalizar caminhos** (`Path.resolve()`): fica fora do escopo (veja Limitações).

## Consequências

- **Positivas:**
  - ligação errada, entrada sem origem e destino duplicado são recusados **antes** de qualquer etapa executar, sem arquivos gravados;
  - a duplicação das saídas acaba;
  - as limitações 2 (referência mutável) e 5 (passagem sem conferência) do [WorkflowRunner](../references/workflow-runner.md) deixam de existir.
- **Custos:**
  - cerca de 40 chamadas `Step(...)` dos testes perderam `output_artifacts`;
  - os pipelines com entradas externas passaram a declarar `inputs`;
  - os componentes simulados dos testes passaram a declarar entradas e saídas configuráveis;
  - os testes que documentavam as limitações antigas passaram a testar a recusa.
- **Limitações:**
  - os caminhos são comparados como texto: `a.json` e `./a.json` contam como artefatos diferentes;
  - a conferência do retorno do componente continua acontecendo depois da escrita, mas agora só pega um componente que contradiz a própria declaração;
  - o estado interno de um componente não é congelado.

## Verificação (10/12/2026)

- **Suíte principal:** 510 passed + 2 skipped depois do item 8, com os 14 testes novos de `tests/unit/pipeline/test_pipeline_data_flow.py` e os de `Step` e `test_artifact_passing.py` reescritos.
- **Experimentos:** 332 passed + 1 skipped.
