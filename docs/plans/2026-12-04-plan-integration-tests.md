---
type: Plan
title: Testes de integração do fluxo pelo WorkflowRunner
description: Plano consolidado e aprovado em 04/12/2026 para ampliar os testes de integração depois da migração do ADR 016. Traz as decisões do usuário, os testes T1–T12 por prioridade, o critério de classificação entre unidade e integração, a análise individual da reclassificação (R1), as redundâncias registradas e os problemas arquiteturais encontrados, sem resolvê-los.
tags:
- tests
- integration
- workflow-runner
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-04T11:37:18-03:00"
evidence_basis: [approved, verified, proposal]
---

# Testes de integração do fluxo pelo `WorkflowRunner`

Plano aprovado em 04/12/2026, depois do diagnóstico da cobertura de integração feito na mesma data. Os resultados da execução ficam na [suíte de testes](../references/test-suite.md), no [status](../references/status.md) e no [log](../log.md).

## 1. Decisões do usuário (aprovadas em 04/12/2026)

1. Aprovados todos os testes das prioridades P1 e P2.
2. O T7 testa a **repetibilidade** (duas execuções com as mesmas entradas) **e** a **atualização** das saídas depois de uma mudança controlada nas entradas. Arquivos idênticos, isoladamente, não comprovam sobrescrita.
3. Aprovados T10, T11 e T12. Criar o marcador `real_model` e aplicá-lo ao teste existente do detector YOLO e ao novo teste do fluxo completo pelo `WorkflowRunner`. Testes com modelos reais continuam opcionais, em CPU e sem downloads automáticos.
4. R1 aprovado, executado **depois** dos novos testes, num commit separado. Cada comportamento é analisado individualmente; o uso de `tmp_path`, sozinho, não classifica um teste como integração. O critério fica documentado (seção 4).
5. R2 **não aprovado**. Os testes de integração direta entre componentes ficam: ajudam a separar falhas de componentes das falhas de orquestração. As redundâncias comprovadas só são registradas (seção 6).
6. Branch `test/integracao-workflow` criada a partir de `feature/workflow-runner` (`e17aa11`), mantendo os PRs empilhados (seção 8).
7. Nenhuma dependência nova: nada de `coverage`, `pytest-cov`, `onnx` ou outras.
8. Código de produção e contratos preservados integralmente. Problemas arquiteturais registrados à parte (seção 7), sem tentar resolvê-los.
9. A informação desatualizada do `handoff.md` ("sem commit" da migração) é corrigida na atualização natural da documentação.

## 2. Princípios

- Testes determinísticos, com os componentes reais e simuladores só para os modelos (`FakeDetector`, `FakeAnswerer`).
- Arquivos em `tmp_path`; nenhum acesso à rede, nenhum modelo pesado na suíte padrão.
- Os ajudantes comuns do fluxo de detecção ficam em `tests/integration/workflow_runner/conftest.py`, expostos como fixtures (os testes rodam com `--import-mode=importlib` e não têm `__init__.py`).

## 3. Testes aprovados

Todos em `tests/integration/workflow_runner/`, salvo indicação.

| Id | Prioridade | Arquivo | Comportamento |
|---|---|---|---|
| T1 | P1 | `test_text_flow.py` | VQA (simulado) → parser → (visualização, contagem) pelo runner. |
| T2 | P1 | `test_text_flow.py` | Resposta inválida: `StepExecutionError` no parser; `answer.txt` existe; nenhuma detecção, imagem anotada ou contagem. |
| T3 | P1 | `test_artifact_passing.py` | Etapas ligadas por referências equivalentes, mas instâncias diferentes, produzem os mesmos arquivos. |
| T4 | P1 | `test_artifact_passing.py` | Entradas na ordem errada no `Step`: `StepExecutionError` com causa `ValueError`; as saídas anteriores ficam no disco. |
| T5 | P1 | `test_artifact_passing.py` | Etapa consumidora aponta para um caminho que ninguém produz: `StepExecutionError` com causa `FileNotFoundError`. |
| T6 | P2 | `test_failures_and_reruns.py` | Falha no ramo `visualize`: `count` não é iniciada; `detections.json` continua no disco. |
| T7 | P2 | `test_failures_and_reruns.py` | (a) repetibilidade: mesmos bytes em duas execuções; (b) atualização: depois de trocar a imagem de entrada, as saídas mudam e correspondem à nova entrada. |
| T8 | P2 | `test_failures_and_reruns.py` | Reexecução que falha em `detect` deixa as saídas antigas no disco (sem *rollback*). |
| T9 | P2 | `test_detection_flow.py` | Zero detecções pelo runner: imagem anotada igual à original; contagens zeradas. |
| T9b | P2 | `test_detection_flow.py` | No teste de saída divergente em `count`, conferir também que `annotated.png` existe. |
| T10 | P3 | `test_real_detection_flow.py` | YOLO ONNX real pelo runner, marcador `real_model`, pulado sem `DETECTION_MODEL_PATH`/`DETECTION_IMAGE_PATH`. |
| T11 | P3 | `test_detection_flow.py` | Entrada JPEG: formato e quantidade de saídas, não pixels. |
| T12 | P3 | `tests/integration/examples/test_demo_class_counting.py` | `examples/demo_class_counting.py --detections` sobre um JSON gerado no teste. |

O marcador `real_model` é registrado em `pyproject.toml` (`[tool.pytest.ini_options] markers`) e aplicado também a `tests/integration/components/object_detection/test_object_detection_component.py`. Ele não altera a seleção padrão: os testes continuam pulados sem as variáveis de ambiente, e `-m "not real_model"` permite excluí-los explicitamente.

## 4. Critério de classificação (R1)

A classificação depende **do que a asserção verifica**, não do uso de `tmp_path`.

- **Integração:** a asserção depende da colaboração real com outro elemento:
  - o formato efetivamente gravado ou lido no disco, inclusive erros reais do sistema de arquivos ou do decodificador;
  - dois ou mais componentes ou camadas;
  - ou um runtime de modelo real.
- **Unidade:** a asserção verifica uma regra da própria classe (validação, valor de retorno, mensagem), com o recurso simulado ou usado só como preparação.
- Um componente isolado com artefatos em disco e modelo simulado continua **unitário**: o que se verifica é a regra do componente.

## 5. Análise individual do R1

| Arquivo atual (`tests/unit/artifacts/...`) | Vai para integração | Fica em unidade |
|---|---|---|
| `detection/test_detection_content.py` | gravação como lista JSON, `conf` ausente como `null`, lista vazia, criação de diretórios pais, sobrescrita | localização devolvida e validações |
| `detection/test_detection_reference.py` | todos (idas e voltas, arquivo ausente, dados inválidos no arquivo) | — |
| `text/test_text_reference.py` | todos (idas e voltas, ausente, diretório, codificação inválida) | — |
| `text/test_text_content.py` | criação do diretório pai | rejeição de não texto |
| `class_count/test_class_count_content.py` | gravação do JSON, domínio nulo | `data` precisa ser `ClassCount` |
| `class_count/test_class_count_reference.py` | idas e voltas, arquivo ausente, revalidação do arquivo | `name` e `location` obrigatórios |

**Ficam em unidade, com justificativa:**
- `image/test_image_content.py::test_dematerialize_reports_a_write_failure`: a falha é simulada com `monkeypatch`;
- os testes unitários dos componentes: modelo simulado, regra do componente;
- os testes de limitação em `tests/unit/pipeline/test_step_execute.py`: usam componentes de teste;
- `test_yolo_detector`: a `InferenceSession` é substituída.

**Relatório (decisão do usuário, 04/12/2026):** `report/test_execution_report_reference.py` também vai para integração. O compartilhamento de fixtures não determina a classificação. O `tests/unit/artifacts/report/conftest.py` foi para `tests/conftest.py`, o menor escopo comum entre unidade e integração, sem duplicação.

**Observação fora do escopo do R1:** `tests/unit/scripts/test_okf_lint.py::test_real_docs_bundle_is_valid` lê o bundle real de `docs/`; é integração pelo critério, mas pertence à ferramenta de documentação.

Fixtures compartilhadas entre unidade e integração vão para o menor escopo comum, sem duplicação: a fixture `detections` também foi para `tests/conftest.py`. Os ajudantes `_saved` e `make_class_count` foram junto com os únicos testes que os usam. Só o `_reference(path)`, uma função de duas linhas e não uma fixture, ficou duplicado nos dois `test_detection_content.py`. A execução está na [suíte de testes](../references/test-suite.md#resultados-verificados-em-04122026-reclassificação-r1).

## 6. Redundâncias registradas (sem remoção, decisão 5)

- `tests/integration/components/detection_visualization/test_detection_pipeline.py` e `test_class_counting_pipeline.py::test_object_detection_to_class_counting` cobrem o encadeamento que a equivalência de `test_detection_flow.py` também verifica, agora pelo runner. Continuam úteis para isolar falhas dos componentes.
- O `FakeDetector` está definido localmente em 5 arquivos de teste (conferido com `grep -rn "class FakeDetector" tests` depois da criação do `conftest.py` do runner).

## 7. Problemas arquiteturais (registrados, não resolvidos)

- **A1 (novo):** o `Pipeline` não confere a ordem nem o tipo das entradas de cada `Step` contra o componente; o erro só aparece na execução, depois de etapas anteriores terem gravado (T4 documenta).
- **A2 (novo):** a mesma instância de componente em duas etapas grava no mesmo `output_reference`; o erro só é detectado depois da escrita.
- **A3 (preexistente):** a passagem de artefatos entre etapas não é conferida (T5), os caminhos são fixos entre execuções (T7) e não há *rollback* (T6, T8).
- **A4 (preexistente):** `ObjectDetectionComponent.prepare` devolve `np.ndarray`; os componentes conferem os tipos de entrada com `isinstance`.
- **A5 (ferramenta):** não há medição de cobertura no ambiente (decisão 7).

## 8. Estratégia de branches

- `docs/visao-arquitetura` → PR #15 (base `rc`).
- `feature/workflow-runner` → PR #16 (base `docs/visao-arquitetura`).
- `test/integracao-workflow`, a partir de `e17aa11` → PR futuro com base `feature/workflow-runner`. Dois commits: (1) testes novos e documentação (`cd7ef1e`); (2) reclassificação R1 (aguardando revisão).

**Atualização de 07/12/2026:** o commit (2) foi feito (`fedec66`), e a branch tem upstream em `origin` (conferido com `git log` e `git branch -vv`).

## 9. Verificação prevista

```bash
UV_NO_CACHE=1 uv run python -m pytest -q -rs
UV_NO_CACHE=1 uv run python -m pytest -q -rs experiments/mirage/tests experiments/e2e/tests experiments/florence2/tests experiments/qwen3vl/tests
DETECTION_MODEL_PATH=... DETECTION_IMAGE_PATH=... UV_NO_CACHE=1 uv run --offline --no-sync python -m pytest -q -rs -m real_model
UV_NO_CACHE=1 uv run ruff check mlops_workflows tests scripts examples docs
UV_NO_CACHE=1 uv run ruff format --check mlops_workflows tests scripts examples docs
UV_NO_CACHE=1 uv run python scripts/okf_lint.py
git diff --check
```
