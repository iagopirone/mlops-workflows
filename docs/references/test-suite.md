---
type: Reference
title: Testes automatizados
description: Suítes, organização, comandos e resultados reais.
tags:
- tests
- pytest
- quality
status: draft
generated:
  by: human:iago.pirone
  at: "2026-11-18T08:28:27-03:00"
evidence_basis: [verified]
sources:
- id: local-checkout
  resource: Checkout local em feature/integracao-mirage (HEAD d0fb7f2 + alterações não commitadas), inspecionado e testado em 17/11/2026
  title: Código, testes e execuções locais
- id: conversation
  resource: Relatos de desenvolvimento e decisões do usuário, 10–17/11/2026
  title: Evidências da conversa de desenvolvimento
---

# Organização

- **`tests/unit/`:** classes e métodos isolados (Pydantic, arquivos, caixas, erros), com simuladores (`Fake*`) no lugar dos modelos.
- **`tests/integration/`:** artefatos com arquivos reais (`tmp_path`) e componentes encadeados.
- **Teste com ONNX real:** pulado se `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` não estiverem definidas.
- **Artefatos (19/11/2026, decisão do usuário):** os testes espelham a separação do código. Para cada `<tipo>`, há `test_<tipo>_content.py` (validação de `data` e `dematerialize()`) e `test_<tipo>_reference.py` (validação da referência e `materialize()`), em `tests/unit/artifacts/<tipo>/` e, quando há arquivo real, em `tests/integration/artifacts/<tipo>/`. Testes de ida e volta (`dematerialize` → `materialize`) ficam no arquivo de **reference**. Modelos com arquivo próprio também têm teste próprio: `detection/test_detection.py` (`Detection`) e `report/test_execution_report.py` (`ExecutionReport`).
- **Dados de exemplo compartilhados:** quando dois arquivos da mesma pasta precisam dos mesmos objetos de exemplo, eles ficam num `conftest.py` dessa pasta e são expostos como fixtures (sem `__init__.py`, os testes não importam módulos irmãos). Exemplo: `tests/unit/artifacts/report/conftest.py` fornece `make_run`, `make_evaluation` e `make_report` (fábricas que devolvem objetos válidos e aceitam só os campos que o teste muda) e `yolo_model`, `qwen_model`, `passed_checks` e `sha256`.
- **Configuração:** `pyproject.toml` define `testpaths = ["tests"]` e `--import-mode=importlib`; não há `__init__.py` nos testes.
- **`tests/unit/scripts/`** (18/11/2026): testes do validador `scripts/okf_lint.py`. Um deles (`test_real_docs_bundle_is_valid`) valida o `docs/` real, então **uma documentação quebrada (link, índice ou frontmatter) faz a suíte falhar**.
- **Regra:** nunca carregar o MIRAGE em testes automatizados. Um teste real futuro deverá ser pulado quando não estiver configurado, como o do ONNX.

## Resultados verificados em 04/12/2026 (`Step.execute()` e `WorkflowRunner`, ADR 016)

Branch `feature/workflow-runner`, sem commit. Comandos com `UV_NO_CACHE=1` (sandbox).

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q -rs` (sem ONNX) | **435 passed, 1 skipped** (o skip é o teste do YOLO real) |
| Com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` (`best.onnx` e `BloodImage_00236.jpg`, locais e não versionados; `CPUExecutionProvider`) | **436 passed**. O modelo real só roda no teste de integração do detector, que já existia; o teste do fluxo pelo runner usa o `FakeDetector` |
| Fluxo completo com o YOLO real pelo `WorkflowRunner`, num script fora do repositório (`uv run --offline --no-sync`, saída no scratchpad da sessão, autorizado pelo usuário) | Provedor `CPUExecutionProvider`; ordem `detect → visualize → count`; 17 detecções (RBC 15, WBC 1, Platelets 1; nada excluído); imagem anotada 480×640×3. `detections.json`, `class_counts.json` e `annotated.png` têm o **mesmo SHA-256** dos arquivos da demonstração manual de 02/12/2026 |
| `uv run python -m pytest -q -rs experiments/mirage/tests experiments/e2e/tests experiments/florence2/tests experiments/qwen3vl/tests` | **332 passed, 1 skipped** (o skip é o teste do YOLO real do `experiments/e2e`, que exige também `E2E_ALLOW_REAL_MODELS=1`, não autorizado nesta tarefa) |
| `uv run ruff check mlops_workflows tests scripts`; `ruff check` em `experiments/e2e`, nos testes dos experimentos e em `docs` | OK |
| `uv run ruff format --check mlops_workflows tests scripts docs` | OK (178 arquivos), depois de juntar duas linhas em `test_workflow_runner.py` |
| `uv run python scripts/okf_lint.py` | OK |

- **Novos:** `tests/unit/pipeline/test_step_execute.py` (13), `tests/unit/workflow_runner/test_workflow_runner.py` (18) e `tests/integration/workflow_runner/test_detection_flow.py` (4), migrados do experimento.
- **Removidos:** `tests/unit/step_selector/` (32). Os casos de seleção foram reaproveitados na suíte do runner; os do andamento recebido de fora foram descartados ([ADR 016](../adr/016-step-execution-and-workflow-runner.md), item 7).
- `tests/unit/pipeline/conftest.py` ganhou `RecordingComponent` e `WritingComponent`; `tests/unit/workflow_runner/conftest.py` tem o próprio `RecordingComponent`, sem saídas.

## Resultados verificados em 01/12/2026 (VISRES-305: Pydantic e etapas terminais)

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q -rs tests/unit/pipeline` | **43 passed** (`test_step.py` 19, `test_pipeline.py` 22, `test_example_pipeline.py` 2) |
| `uv run python -m pytest -q -rs` (sem ONNX), no estado do PR #12 | **400 passed, 1 skipped** (o skip é o teste do YOLO real) |
| Com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` | **Não executado** (sem modelos reais) |
| Ruff (`ruff_files`), `scripts/okf_lint.py` | OK |

- Erros de tipo e de estrutura conferidos por `loc` e `type` do `ValidationError` (ADR 014).
- `test_pipeline.py` sem finalização (ADR 015): uma etapa, sequencial, várias etapas terminais, ramos independentes, ramos paralelos, etapas desconectadas, declaração fora da ordem topológica, preservação das instâncias, `finalization` recusado, nomes duplicados, dependência inexistente e ciclos.

## Resultados verificados em 01/12/2026 (revisão final das camadas Pipeline e StepSelector)

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q -rs tests/unit/pipeline tests/unit/step_selector` | **75 passed** (`test_pipeline.py` 22, +1: ramos independentes) |
| `uv run python -m pytest -q -rs` (sem ONNX) | **432 passed, 1 skipped** (o skip é o teste do YOLO real) |
| Estado intermediário só com a VISRES-305 (HEAD `54a8bb4` + código e testes da 305, montado com `git archive` no scratchpad, sem mexer no Git) | **400 passed, 1 skipped**; `okf_lint`, `ruff check` e `ruff format --check` OK |

## Resultados verificados em 01/12/2026 (etapas terminais, ADR 015)

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q -rs tests/unit/pipeline tests/unit/step_selector` | **74 passed**: `test_step.py` 19, `test_pipeline.py` 21, `test_example_pipeline.py` 2, `test_step_selector.py` 32 |
| `uv run python -m pytest -q -rs` (sem ONNX) | **431 passed, 1 skipped** (o skip é o teste do YOLO real) |
| Com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` | **Não executado** (sem modelos reais) |
| `uv run python -m pytest -q -rs experiments/...` (quatro pastas) | **Nenhum teste coletado** (as pastas locais só têm `__pycache__`) |
| `ruff check` e `ruff format --check` em `mlops_workflows tests scripts`; `ruff format --check docs`; `scripts/okf_lint.py`; `git diff --check` | OK |

- `test_pipeline.py` foi reescrito sem a finalização. Cobre uma etapa, sequencial, várias etapas terminais, ramos paralelos, etapas desconectadas, declaração fora da ordem topológica, preservação das instâncias, o campo `finalization` recusado, nomes duplicados, dependência inexistente e ciclos.
- `test_step_selector.py`: +2 testes (pipeline de uma etapa e declaração fora da ordem topológica). Os testes da finalização foram trocados por "retorno vazio com etapa terminal em andamento" e "ramo concluído enquanto outro segue pendente".

## Resultados verificados em 01/12/2026 (Pydantic na camada de pipeline, ADR 014)

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q -rs tests/unit/pipeline` | **42 passed** (19 de `Step`, 21 de `Pipeline`, 2 do pipeline de exemplo) |
| `uv run python -m pytest -q -rs tests/unit/step_selector` | **30 passed** |
| `uv run python -m pytest -q -rs` (sem ONNX) | **429 passed, 1 skipped** (o skip é o teste do YOLO real) |
| Com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` | **Não executado** (sem modelos reais nesta tarefa) |
| `uv run python -m pytest -q -rs experiments/...` (quatro pastas) | **Nenhum teste coletado**: as pastas `experiments/*/tests` locais só têm `__pycache__` |
| `ruff check` e `ruff format --check` em `mlops_workflows tests scripts`; `ruff format --check docs`; `scripts/okf_lint.py` | OK. `ruff check .` continua com 492 erros, todos em arquivos de terceiros não versionados de `experiments/` (situação já registrada em 27/11/2026) |

- Os testes de tipo deixaram de conferir o texto da mensagem. Eles conferem o `loc` e o `type` do erro informado pelo Pydantic.
- Testes novos: `dict` no lugar de artefato (2) e campo desconhecido no `Step`; `dict` no lugar de `Step` e preservação das instâncias no `Pipeline`.

## Resultados verificados em 30/11/2026 (seleção de etapas, VISRES-308)

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q -rs tests/unit/step_selector` | **30 passed** |
| `uv run python -m pytest -q -rs` (sem ONNX) | **424 passed, 1 skipped** (394 + 30; o skip é o teste do YOLO real) |
| Com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` | **Não executado** (sem modelos reais nesta tarefa) |
| `uv run python -m pytest -q -rs experiments/...` (quatro pastas) | **Nenhum teste coletado**: nesta branch os testes dos experimentos não são versionados (ficam nas branches dos PRs #9–#11); o `experiments/` local, não versionado, só tem `__pycache__` |
| `ruff check` e `ruff format --check` nos arquivos versionados e novos (comandos do handoff §3); `scripts/okf_lint.py` | OK |

- `tests/unit/step_selector/conftest.py` tem um `PlaceholderComponent` próprio, de propósito (decisão do usuário, ADR 013): o de `tests/unit/pipeline/conftest.py` não foi movido, para não mudar o escopo das outras suítes.

## Resultados verificados em 26/11/2026 (Pipeline, VISRES-305)

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q -rs tests/unit/pipeline` | **37 passed** (16 de `Step`, 19 de `Pipeline`, 2 do pipeline de exemplo) |
| `uv run python -m pytest -q -rs` (sem ONNX) | **394 passed, 1 skipped** (357 + 37; o skip é o teste do YOLO real) |
| Com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` | **391 passed** antes do ajuste final (roda uma inferência real do YOLO no teste de integração já existente); **não repetido** depois do ajuste, por decisão do usuário (sem modelos reais) |
| `uv run python -m pytest -q -rs experiments/mirage/tests experiments/e2e/tests experiments/florence2/tests experiments/qwen3vl/tests` | **332 passed, 1 skipped** (inalterado) |
| `ruff check .`, `ruff format --check .`, `scripts/okf_lint.py` | OK |

## Resultados verificados em 23/11/2026 (contagem de classes, VISRES-337)

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q -rs` (sem ONNX) | **357 passed, 1 skipped** (309 + 48 novos; o skip é o teste do YOLO real) |
| `uv run python -m pytest -q -rs experiments/mirage/tests experiments/e2e/tests experiments/florence2/tests experiments/qwen3vl/tests` | **332 passed, 1 skipped** (inalterado) |
| Testes novos isolados (`tests/unit/artifacts/class_count`, `tests/unit/components/class_counting`, `tests/integration/components/class_counting`) | **48 passed** (24 do artefato, 22 do componente, 2 de integração) |
| Com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` | **Não executado** (a tarefa não autorizou executar modelos) |
| `ruff check .`, `ruff format --check .`, `scripts/okf_lint.py` | OK |

## Resultados verificados (18/11/2026)

| Execução | Resultado |
|---|---|
| `uv run python -m pytest -q experiments/mirage/tests` (fora da suíte principal) | **81 passed** (34 do `run_poc` + 47 do avaliador; Python 3.12.14). Eram 69 antes da validação do nome do checkpoint (E3) |
| `uv run --no-project --python 3.10 --with pytest --with "pydantic>=2,<3" python -m pytest experiments/mirage/tests` | **81 passed** (Python 3.10 + Pydantic 2, ambiente temporário do `uv`) |
| `uv run python -m pytest -q experiments/mirage/tests experiments/e2e/tests experiments/florence2/tests` (fora da suíte principal) | **188 passed, 1 skipped** (18/11/2026, noite: 84 + 85 + 19; o skip é o teste do YOLO real, que exige `E2E_ALLOW_REAL_MODELS=1`). Antes, só `experiments/e2e`: **35 passed, 1 skipped** (o skip é o teste com o ONNX real). Uma execução com o ONNX configurado deu 36 passed, mas rodou o YOLO numa etapa em que os modelos não deviam ser executados (registrado no log) |
| `uv run python -m pytest -q -rs` (sem ONNX) | **286 passed, 1 skipped** (18/11/2026, noite). Antes: 277 + 1 skipped. Motivo do skip: `Detection model and image paths are not configured.` |
| Com `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` | 253 passed antes do artefato de relatório; **não executado** depois, porque esta etapa não autorizou executar modelos |
| `uv run python scripts/okf_lint.py` | `OK: no problems found.` |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 134 files already formatted (inclui `experiments/`, `scripts/` e os blocos Python dos `.md`) |

A contagem por arquivo está em [status](status.md#resultados-de-testes-por-arquivo-17112026-validador-acrescentado-em-18112026).

## Evolução da contagem

| Data | Total | Mudança |
|---|---:|---|
| 16/11/2026 (relato) | 92 | Suíte com texto, visualizador e integração com `FakeDetector` |
| 17/11/2026 | 92 | Refatoração do visualizador: 6 testes adaptados ao novo contrato, sem testes novos |
| 17/11/2026 | 102 | +10 do VQA (1 da interface, 8 do componente, 1 de integração) |
| 17/11/2026 | 171 | +69 do parser de texto: 55 do parser, 7 do componente, 2 de integração, +4 de `Detection` e +1 do visualizador |
| 17/11/2026 | 218 | +47 de regressão P1–P3: +44 do parser e +3 do componente |
| 18/11/2026 | 250 | +32 do validador da documentação (`tests/unit/scripts/test_okf_lint.py`), incluindo um teste que valida o `docs/` real |
| 19/11/2026 (tarde) | 309 | +17 de `DetectionContent` (`tests/unit/artifacts/detection/test_detection_content.py`); os construtores duplicados do relatório passaram para `tests/unit/artifacts/report/conftest.py` |
| 19/11/2026 | 292 | Testes de artefatos separados em content e reference: os 69 testes foram só movidos, sem mudar o corpo (conferido pela árvore sintática); total inalterado |
| 18/11/2026 (tarde) | 253 | Validador com links relativos (ADR 008): 3 testes trocados e 3 novos, 35 no total |
| 18/11/2026 (tarde) | 278 | +25 do artefato de relatório (`tests/unit/artifacts/report/`). Fora da suíte: +12 do `run_poc` (81) e +36 de `experiments/e2e/` |
| 18/11/2026 (noite) | 287 | +9 do artefato de relatório (34 no total). Fora da suíte: `run_poc` 37, `experiments/e2e` 86, `experiments/florence2` 19 |
| 18/11/2026 (noite, Qwen3-VL) | 287 | Suíte principal inalterada. Fora da suíte: +26 de `experiments/qwen3vl` |
| 18/11/2026 (Fase 1 BCCD) | 292 | +5 do relatório (Qwen, avaliação). Fora da suíte: `experiments/mirage` 168 (+84, pareamento ótimo), `experiments/e2e` 105 (+19), `experiments/qwen3vl` 39 |
| 23/11/2026 | 357 | +48 da contagem de classes: 24 do artefato `class_count`, 22 do `ClassCountingComponent`, 2 de integração. Fora da suíte: 332 (inalterado) |
| 04/12/2026 | 436 | ADR 016: −32 do `StepSelector`, +13 de `Step.execute()`, +18 do `WorkflowRunner`, +4 de integração do runner (435 passed + 1 skipped sem ONNX). Fora da suíte: 332 + 1 skipped (inalterado) |
| 01/12/2026 (noite) | 432 | +1 de `Pipeline` (ramos independentes) |
| 01/12/2026 (tarde) | 431 | Etapas terminais (ADR 015): `test_pipeline.py` reescrito (21, mesmo total), +2 no `StepSelector` (32) |
| 01/12/2026 | 429 | +5 do pipeline com Pydantic (3 de `Step`, 2 de `Pipeline`), depois dos 30 do `StepSelector` (30/11/2026, 424) |
| 26/11/2026 | 394 | +37 do pipeline (`tests/unit/pipeline/`): 16 de `Step`, 19 de `Pipeline`, 2 do pipeline de exemplo. Fora da suíte: 332 (inalterado) |
| 18/11/2026 (piloto BCCD) | 293 | +1 do relatório (`completed_inferences`). Fora da suíte: `experiments/e2e` 107 (+1 `draw_ground_truth`, +1 `completed_inferences`) |

## Casos cobertos nos componentes recentes

- **Visualizador:**
  - `prepare()` retorna `ImageContent` e `DetectionContent`;
  - desenho e pixel verde;
  - imagem original preservada;
  - zero detecções;
  - `prepare()` e `execute()` rejeitam entradas inválidas (incluindo dados crus no lugar de conteúdos).
- **VQA:**
  - interface abstrata;
  - `prepare()` retorna conteúdos e rejeita entradas inválidas;
  - pixels e pergunta são repassados;
  - resposta UTF-8 salva;
  - imagem protegida contra um answerer que a altera;
  - prompt vazio, resposta que não é texto e falha de inferência não geram saída;
  - integração com arquivos reais.

- **Pipeline:** cada inconsistência da VISRES-305 (IDs duplicados ou vazios, dependência externa, ciclo, autodependência, dependência repetida, nenhuma etapa), coleções mutáveis recusadas, imutabilidade e pipeline de exemplo aceito. Desde 01/12/2026, os erros são `ValidationError`, conferidos por `loc` e `type`, e há testes de `dict` no lugar de instâncias. Também desde 01/12/2026 não há finalização (ADR 015), e os testes cobrem várias etapas terminais e declaração fora da ordem topológica. Detalhes em [pipeline](pipeline.md#testes-verificados-em-01122026).

- **Execução das etapas (04/12/2026, ADR 016):** `Step.execute()` (ordem das entradas, conferência das saídas por tipo, nome, localização, quantidade e ordem, e as limitações dessa conferência) e `WorkflowRunner` (seleção por dependências e ordem de declaração, parada na primeira falha, conclusão conferida, reuso). A integração compara o runner com o encadeamento manual dos mesmos componentes. Detalhes em [WorkflowRunner](workflow-runner.md).

- **Contagem de classes:** modos genérico, restrito e `[]`; zeros; exclusões; zero detecções; confiança não filtrada; nomes não normalizados; detecções preservadas; entradas inválidas sem saída; ida e volta e revalidação do JSON. Detalhes em [contagem](component-class-counting.md#testes-verificados-em-23112026) e [artefato](artifact-class-count.md#testes-verificados-em-23112026).

## Comandos

```bash
ruff_files | xargs uv run ruff check            # função ruff_files no CLAUDE.md
ruff_files | xargs uv run ruff format --check
uv run python -m pytest -q -rs
DETECTION_MODEL_PATH="/caminho/best.onnx" \
DETECTION_IMAGE_PATH="/caminho/exemplo.jpg" \
uv run python -m pytest -q -rs
```

- **Parser de texto e componente:** só JSON; `[]` versus resposta malformada; três convenções de coordenadas; números não finitos; ordem e limites; rejeição total; `conf=None`; nenhum arquivo parcial. Detalhes em [interpretação](component-text-detection-parsing.md#testes-verificados-em-17112026).
- **Integração completa simulada:** `FakeAnswerer` → VQA → parser → visualizador (`tests/integration/components/text_detection_parsing/`).
