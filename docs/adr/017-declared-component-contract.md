---
type: ADR
title: "ADR 017 — Contrato declarado dos componentes e validação com Pydantic"
description: Component ganha input_types, output_artifacts e validate_inputs; os cinco componentes e o DetectionReference trocam isinstance/TypeError por Pydantic; ObjectDetectionComponent.prepare() passa a devolver ImageContent.
tags:
- adr
- components
- pydantic
- architecture
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-10T10:04:35-03:00"
evidence_basis: [approved, verified]
---

# ADR 017 — Contrato declarado dos componentes e validação com Pydantic

- **Status:** Aceito. O plano e as mudanças de contrato foram aprovados pelo usuário em 10/12/2026 (item 6 do roteiro de melhorias). Implementado e testado no mesmo dia na branch `feature/definicao-execucao`, sem commit.
- **Afeta:**
  - [ADR 002](002-prepare-returns-artifact-contents.md): a convenção passa a valer também para o `ObjectDetectionComponent`;
  - [ADR 014](014-pydantic-pipeline-layer.md): o Pydantic chega aos componentes;
  - [ADR 016](016-step-execution-and-workflow-runner.md): o item 2 ("nenhum componente muda") deixa de valer para a interface, embora as assinaturas de `prepare` e `execute` continuem iguais.
- **Base para:** [ADR 018](018-data-flow-validated-on-construction.md) (fluxo de dados validado na montagem).

## Contexto

- **Verificação manual de tipos:** os cinco componentes conferiam tipos à mão (`isinstance` + `ValueError`/`TypeError`), e o `DetectionReference.materialize()` também. Isso viola a regra do `CLAUDE.md`: Pydantic no lugar de verificações manuais. A pendência estava registrada desde 01/12/2026 como proposta.
- **Entradas escondidas:** o que um componente espera receber ficava dentro do `prepare()`. Ninguém de fora (o `Step`, o `Pipeline`) conseguia conferir uma ligação antes de executar.
- **Saídas presas ao construtor:** o que um componente grava estava só no `output_reference` do construtor, duplicado em `Step.output_artifacts` (pergunta pendente 1).
- **Exceção ao ADR 002:** o `ObjectDetectionComponent.prepare()` era o único que devolvia o `.data` cru (`np.ndarray`), e não o conteúdo.

## Decisão

1. **A interface `Component` ganha três membros.** As assinaturas de `prepare` e `execute` não mudam: a materialização continua no `prepare()` e a desmaterialização no `execute()`.
   - `input_types` (propriedade abstrata): os tipos de referência esperados, na ordem;
   - `output_artifacts` (propriedade abstrata): as referências que o componente grava, na ordem;
   - `validate_inputs(input_artifacts)` (concreto): um `TypeAdapter(tuple[InstanceOf[t1], ...])` montado a partir de `input_types`. Confere quantidade, ordem e tipo e levanta `pydantic.ValidationError`. **É a fonte única dessa regra:** usada pelo `prepare()` de cada componente e pelo `Step` na criação.
2. **Pydantic nos cinco componentes:**
   - **construtores:** `@validate_call(config=ConfigDict(strict=True))` com `InstanceOf[...]` para as dependências injetadas e o `output_reference`;
   - **`prepare()`:** `self.validate_inputs(...)`;
   - **`execute()`:** um `TypeAdapter` do tipo preparado (por exemplo, `tuple[InstanceOf[ImageContent], InstanceOf[DetectionContent]]`, estrito);
   - **`ClassCountingComponent`:** `classes: list[str] | None` estrito, com a unicidade num `AfterValidator`;
   - **VQA:** o prompt não pode estar em branco (`StrictStr` com `pattern=r"\S"`), e a resposta do `answerer` precisa ser `StrictStr`.
3. **`ObjectDetectionComponent.prepare()` devolve `ImageContent`**, e o `execute()` passa `.data` ao detector. Justificativa aprovada: alinhar o componente ao ADR 002. O `CLAUDE.md` exige justificativa para mudar esse componente, que já funcionava.
4. **`DetectionReference.materialize()`** usa `TypeAdapter(list[Detection])` no lugar de `isinstance(data, list)`.
5. **Erros:**
   - os antigos `TypeError` viram `pydantic.ValidationError`;
   - como o `ValidationError` é subclasse de `ValueError`, quem capturava `ValueError` continua funcionando;
   - a mensagem passa a ser a do Pydantic.

## Alternativas consideradas

- **`Generic`/`TypeVar` no `Component`:** não confere a ligação entre etapas heterogêneas numa tupla e já tinha sido recusada (`risks-and-open-questions.md`, decisões tomadas).
- **Atributos de classe (`ClassVar`) no lugar de propriedades:** o ABC não obriga uma subclasse a defini-los, e os componentes simulados dos testes precisam de valores por instância.
- **Mudar a assinatura de `execute` para receber o destino (alternativa D de 04/12/2026):** continua descartada, porque mudaria o contrato.

## Consequências

- **Positivas:**
  - a regra do `CLAUDE.md` passa a valer nos componentes;
  - o `Step` e o `Pipeline` podem conferir a ligação antes de executar ([ADR 018](018-data-flow-validated-on-construction.md));
  - todos os componentes seguem o ADR 002.
- **Custos:**
  - todo componente, inclusive os simulados dos testes, precisa declarar `input_types` e `output_artifacts`;
  - os testes que esperavam `TypeError` ou mensagens próprias foram ajustados;
  - `examples/demo_detection.py` e o teste real do YOLO passaram a usar `ImageContent.data`.
- **Fora do escopo** (continuam com `isinstance`): o `YoloDetector`, o `TextDetectionParser` e o `VideoContent`, que não são componentes.

## Verificação (10/12/2026)

- **Suíte principal:**
  - antes da mudança: 476 passed + 2 skipped;
  - depois do item 6: 488 passed + 2 skipped (10 testes novos da interface e 2 do componente de detecção).
- **Experimentos:** 332 passed + 1 skipped.
- **Teste com o YOLO real** (`-m real_model`, com autorização): 2 passed, 535 deselected.
