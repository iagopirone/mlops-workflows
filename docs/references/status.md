---
type: Reference
title: Inventário de implementação e pendências
description: Distingue o que foi verificado no código, o que foi aprovado, o que é hipótese e o que está planejado.
tags:
- status
- tests
- development
status: draft
generated:
  by: human:iago.pirone
  at: "2026-11-18T08:28:27-03:00"
evidence_basis: [verified, approved, hypothesis]
sources:
- id: local-checkout
  resource: Checkout local em feature/integracao-mirage (HEAD d0fb7f2 + alterações não commitadas), inspecionado e testado em 17/11/2026
  title: Código, testes e execuções locais
- id: conversation
  resource: Relatos de desenvolvimento e decisões do usuário, 10–17/11/2026
  title: Evidências da conversa de desenvolvimento
---

# Integração por branch (conferida em 02/12/2026)

Conferida com `git ls-tree origin/rc` e `gh pr list` em 02/12/2026. **Código num PR aberto não está integrado.** As marcas "não commitado" nas linhas antigas da matriz abaixo refletem 17–19/11/2026; o estado de versionamento atual é este. Diagrama: [visão geral da arquitetura](../diagrams/architecture-overview.md).

| Onde está | Conteúdo |
|---|---|
| `rc` (PRs #1, #2, #3 e #5 mesclados) | `ArtifactReference`/`ArtifactContent`; artefatos de imagem, vídeo e detecção; `Component`; `ObjectDetector`, `YoloDetector`, `ObjectDetectionComponent`; `domain.py` com `Event`, `PipelineRepository` (só interface), `Step`/`Pipeline` **antigos** (dataclasses, `depends_on: list[Step]`) e esqueletos de `StepSelector`, `ComponentExecutor`, `WorkflowRunner` e `PipelineSelector`; documentação OKF. **Superado em 04/12/2026:** com os PRs #12 e #13 mesclados, a `rc` tem `Step`/`Pipeline` em Pydantic e o `StepSelector` (veja a atualização abaixo) |
| PR #6 (aberto) | Artefatos de texto e `ExecutionReport` |
| PR #7 (aberto) | `DetectionVisualizationComponent`; VQA e parser de texto (experimentais) |
| PR #8 (aberto) | `ClassCountingComponent` e artefato `ClassCount` |
| PR #12 (aberto em 02/12; **mesclado**, conferido em 04/12/2026) | `Step` e `Pipeline` em Pydantic, sem finalização (ADRs 012, 014 e 015) |
| PR #13 (aberto em 02/12; **mesclado**, conferido em 04/12/2026) | `StepSelector` (ADR 013), removido depois pelo ADR 016 na `feature/workflow-runner` |
| PRs #9, #10, #11 e #14 (abertos) | Experimentos MIRAGE, Florence-2, Qwen3-VL, pipelines de ponta a ponta e playbook de experimentos |
| Nenhuma branch | Implementações de `ComponentExecutor`, `WorkflowRunner`, `PipelineSelector` e `PipelineRepository` (conferido com `git grep` em todas as branches remotas) |

**Atualização de 04/12/2026** (conferida com `git fetch` e `git log origin/rc`): os PRs #12 e #13 foram mesclados na `rc` (`d4e529e`, `fe32101`). A documentação de 02/12/2026 está na branch `docs/visao-arquitetura` (`f75fdfb`), publicada no PR #15 (base `rc`, aberto). A migração do [ADR 016](../adr/016-step-execution-and-workflow-runner.md) está no commit `e17aa11` da `feature/workflow-runner`, empilhada sobre ela e publicada no PR #16 (base `docs/visao-arquitetura`, aberto): `Step.execute()` e `WorkflowRunner` implementados; `StepSelector` e `ComponentExecutor` removidos. Os testes de integração do fluxo pelo runner ([plano](../plans/2026-12-04-plan-integration-tests.md)) estão no commit `cd7ef1e` da `test/integracao-workflow`, criada a partir de `e17aa11`. A reclassificação R1 está na mesma branch, no commit `fedec66` (conferido com `git log` em 07/12/2026); a branch tem upstream em `origin`. O `PipelineSelector` e o `PipelineRepository` continuam sem implementação.

# Matriz de estado (atualizada em 10/12/2026)

Legenda: **Verificado** = inspecionado no código e/ou executado em 17/11/2026 · **Aprovado** = decisão do usuário ainda sem código · **Hipótese** = não comprovada · **Planejado** = proposta.

| Item | Estado | Evidência |
|---|---|---|
| `ArtifactReference` / `ArtifactContent` | Verificado | `artifacts/interface.py`, `artifacts/content.py` |
| Artefatos de imagem e vídeo | Verificado | Testes em `tests/unit/artifacts/{image,video}/` e `tests/integration/artifacts/` |
| Artefatos de texto (`TextReference`/`TextContent`) | Verificado (não commitado) | 7 testes passando |
| Artefatos de detecção (`Detection`, `DetectionContent`, `DetectionReference`) | Verificado (commit `b1b3c4f`; `conf` alterado e não commitado) | `Detection` **continua** em `detection.py`; mudá-la para `detection_content.py` foi discutido e **não aplicado** |
| `ObjectDetector`, `YoloDetector`, `ObjectDetectionComponent` | Verificado (commit `c629973`) | `prepare()` retorna `ImageContent` desde 10/12/2026 ([ADR 017](../adr/017-declared-component-contract.md)); antes, `np.ndarray` |
| `DetectionVisualizationComponent` com `prepare() -> tuple[ImageContent, DetectionContent]` | Verificado (não commitado) | Refatoração aplicada e aprovada em 17/11/2026; 6 unitários + 1 de integração |
| Fluxo real YOLO → JSON → visualização | Verificado em 17/11/2026 | 17 detecções; imagem anotada conferida visualmente |
| `VisualQuestionAnswerer` + `VisualQuestionAnsweringComponent` | Verificado (não commitado), **experimental** | 9 unitários + 1 de integração com `FakeAnswerer` |
| Suíte completa | Verificado em 18/11/2026, após a reorganização da documentação | **253 passed** (ONNX real); 252 passed + 1 skipped (sem ONNX), depois dos links relativos (ADR 008). Antes disso, em 18/11: 250 / 249 + 1 skipped. Os testes do validador são 35. Em 17/11/2026, depois de P1–P3: 218; antes: 171, confirmado também pelo usuário |
| `ruff check .` | Verificado | All checks passed |
| `ruff format --check .` | Verificado | Passa após a correção do exemplo na página do visualizador, hoje [/references/component-detection-visualization.md](component-detection-visualization.md) (17/11/2026) |
| Documentação contínua + `CLAUDE.md` + `handoff.md` | Verificado | Criados em 17/11/2026 |
| Documentação reorganizada em `docs/` no padrão OKF do `new-visio-research-models` | Verificado em 18/11/2026 (não commitado) | Decisões D1–D6 aprovadas; [ADR 007](../adr/007-okf-documentation-structure.md), [plano](../plans/2026-11-18-plan-docs-restructure.md) |
| Validador `scripts/okf_lint.py` (só biblioteca padrão) | Verificado em 18/11/2026 (não commitado) | `OK: no problems found.` no bundle real; 35 testes em `tests/unit/scripts/test_okf_lint.py`. Não é parser YAML completo; veja [diretrizes](okf-guidelines.md#validador-local) |
| `TextDetectionParser` + `TextDetectionParsingComponent` | Verificado com respostas simuladas (não commitado), **experimental** | 55 + 7 unitários + 2 de integração; veja [interpretação](component-text-detection-parsing.md) |
| `Detection.conf: float \| None` (obrigatório, `null` no JSON) | Verificado, aprovado em 17/11/2026 | +4 testes; YOLO revalidado com 17 detecções idênticas |
| Rótulo do visualizador sem confiança | Verificado, aprovado em 17/11/2026 | +1 teste |
| Prova de conceito do MIRAGE em `experiments/mirage/` | Arquivos presentes (não versionados; criados fora desta sessão), revisados e **corrigidos** em 17/11/2026 | 22 passed no Python 3.10.21 e no 3.12.14; dry run real no 3.10 OK. **Nunca executada contra o MIRAGE real.** Veja [MIRAGE](mirage.md) |
| Avaliador offline (`experiments/mirage/evaluate_detections.py`) | Verificado com dados sintéticos (não commitado), **experimental** | 47 passed no 3.10.21 e no 3.12.14; nunca usado com respostas reais. Veja [avaliador](mirage-evaluation.md) |
| Revisão do parser | Concluída em 17/11/2026 | Conforme as decisões. **P1–P3 corrigidos** (chaves duplicadas, `cls` com espaços, `bool`); P4–P7 só documentados. Veja [interpretação](component-text-detection-parsing.md#correções-p1p3-17112026-aprovadas-pelo-usuário) |
| PR #3 (`feature/implementar-componentes` → `rc`) | **Mesclado** (verificado com `gh` em 27/11/2026) | `origin/rc` em `f50f2f8`, mesma árvore de `d0fb7f2` |
| Divisão do PR #4 em 7 PRs menores | **Publicada em 27/11/2026**: PRs empilhados #5–#11 abertos (nenhum mesclado); PR #4 fechado sem merge, branch preservada; VISRES-337 comentada com o link do #8 | Pedido do líder; bases, commits e árvore conferidos antes do fechamento ([log](../log.md#2026-11-27)) |
| Adaptador real `MirageAnswerer` | Não iniciado | Mecanismo fora do processo, a definir. **O VQA não está integrado ao MIRAGE**; o pipeline 2 lê a resposta salva pelo `run_poc.py` como `TextReference` |
| MIRAGE real executado | **Não** | Nunca rodou neste projeto |
| Pipelines E2E, terceira rodada (E4, relatório, correções) | **Implementado e testado com dados sintéticos** (18/11/2026); nenhum modelo executado | Adaptador do formato do treino, ferramenta do relatório com verificações de inferência real, VRAM amostrada pelo `run_poc.py`, exclusões e substituições do BCCD, proteção `E2E_ALLOW_REAL_MODELS`. Plano de execução real e decisões R1–R6 na seção 12 do [plano](../plans/2026-11-18-plan-real-models-e2e.md); **pausado** pela prioridade Florence-2 |
| Origem do YOLO `best.onnx` | Investigada em 18/11/2026 (duas rodadas, só leitura) | É o `models/v0` do **commit inicial `b37eca2`** do kit (upstream `aqilputi/mlops-pipeline-challenge`, um commit só). O autor declara treino só no seed (91 imagens, 70/15/15). Nenhuma das 20 imagens avaliadas está no seed. **Risco de vazamento considerado baixo; ausência não comprovada.** Detalhes no [piloto](../reports/2026-11-18-qwen3vl-bccd-pilot.md) |
| Avaliação quantitativa do Qwen3-VL no BCCD | **Concluída em 20 imagens** (18/11/2026; exploratória). Qwen A: P 0,31 / R 0,29 (WBC R 0,95; plaquetas 0); YOLO: P 0,76 / R 0,73. Leitura E8: inconclusivo. 0 falhas de infraestrutura, 1/80 saída inválida; ~111 s/imagem (4 prompts), ≤ 2,90 GiB | [Plano](../plans/2026-11-18-plan-qwen3vl-bccd-evaluation.md), [ADR 010](../adr/010-optimal-bipartite-matching.md), [piloto](../reports/2026-11-18-qwen3vl-bccd-pilot.md), [avaliação das 20 imagens](../reports/2026-11-18-qwen3vl-bccd-evaluation.md) |
| Relatório resumido para a liderança | Concluído em 19/11/2026 (só documentação; nenhuma execução) | [Resumo](../reports/2026-11-19-local-multimodal-detection-summary.md) |
| Versionamento da branch `feature/integracao-mirage` | Concluído em 19/11/2026 (autorizado): 12 commits, push e PR empilhado sobre `feature/implementar-componentes` | [Plano de commits](../plans/2026-11-17-plan-commits.md) |
| Qwen3-VL-2B-Instruct Q4_K_M em CPU (llama.cpp) | **Executado de verdade** em 18/11/2026 (experimento isolado, com teto de memória) | 2,95 GiB de pico (cgroup), sem swap no processo; ~12 s por resposta curta. Coordenadas relativas 0–1000 verificadas; localiza o glóbulo branco, mas troca rótulos; respostas longas degeneram (JSON cortado). **Com 1024 tokens (testado em 18/11/2026):** aviso some, pico do cgroup 3,21 GiB, sem localização melhor observável numa imagem. **Com `official_sampling` (18/11/2026):** os prompts "red blood cell" e combinado passaram a dar JSON válido, completo e sem duplicatas exatas, sem custo extra de memória; plaquetas ainda não localizadas; uma semente só. `combined` não executada. **Os 4 prompts com `official_sampling`:** "white" correto; "platelet" respondeu *"There are none."* (inválido e falso). [Plano de avaliação no BCCD](../plans/2026-11-18-plan-qwen3vl-bccd-evaluation.md) aguarda aprovação. [Relatório](../reports/2026-11-18-qwen3vl-cpu-poc.md), [referência](qwen3vl.md) |
| Florence-2-base-ft em CPU | **Executado de verdade** em 18/11/2026 (experimento isolado) | 1,7 GiB de pico, 8 a 12 s por tarefa (`use_cache=False`); localiza o glóbulo branco, mas não discrimina as classes. [Relatório](../reports/2026-11-18-florence2-cpu-poc.md), [referência](florence2.md) |
| Cópia persistente da documentação anterior | Verificado em 18/11/2026 | `/home/visioer/Projetos/backups/mlops-workflows-docs-before-okf-2026-11-18.tar.gz` + SHA-256; veja [proveniência](provenance.md) |
| Revisão do `evidence_basis` e navegação dos links no GitHub | Concluído em 18/11/2026 | `evidence_basis` conferido e corrigido ([proveniência](provenance.md)); links relativos aprovados e aplicados ([ADR 008](../adr/008-relative-internal-links.md)) |
| Pipelines de ponta a ponta com modelos reais (YOLO e MIRAGE) + relatório como artefato | **Preparação local implementada e testada com dados sintéticos** (18/11/2026); nenhum modelo executado para resultados; E4 e E8 em proposta | E1–E7 aprovadas; [plano](../plans/2026-11-18-plan-real-models-e2e.md), [ADR 009](../adr/009-execution-report-artifact.md), [relatório e drivers](artifact-execution-report.md). Validação do nome do checkpoint no `run_poc.py` (E3) implementada |
| MIRAGE produzir bounding boxes confiáveis | **Hipótese experimental** | Sem capacidade documentada; veja [MIRAGE](mirage.md) |
| `ClassCountingComponent` + artefato `ClassCount` (VISRES-337) | **Verificado e aprovado** em 23/11/2026; commit autorizado (VISRES-337) | Regras da tarefa e decisões do [ADR 011](../adr/011-class-counting-component.md) aprovadas pelo usuário depois da revisão do código. Limitações conhecidas registradas, sem correção: chave repetida no JSON aceita na leitura; `ClassCount` mutável. 48 testes novos (24 + 22 + 2); suíte principal 357 passed + 1 skipped; experimentos 332 + 1 skipped. Exemplo `examples/demo_class_counting.py` executado em 23/11/2026 só com `--detections` sobre JSONs já salvos (YOLO e Qwen3-VL); o caminho `--model` foi executado em 02/12/2026, com o YOLO real (17 detecções: 15 RBC, 1 WBC, 1 plaqueta), junto com o `DetectionVisualizationComponent` sobre o JSON salvo ([visão geral](../diagrams/architecture-overview.md#demonstração-prática--o-que-já-roda-hoje)). Veja [contagem](component-class-counting.md) |
| `Step` e `Pipeline` em `mlops_workflows/pipeline/` (VISRES-305) | **Verificado** em 26/11/2026; aprovado e versionado em 27/11/2026 no PR [#12](https://github.com/iagopirone/mlops-workflows/pull/12) (base #8; 394 passed + 1 skipped na nova base) | Imutáveis na estrutura (rasa), tipos de `component` e dos artefatos verificados, `depends_on` por identificador, finalização em campo próprio, validação na criação (IDs duplicados ou vazios, dependência externa, ciclo, autodependência, dependência repetida, nenhuma etapa de processamento, dependência da finalização, etapa sem caminho até a finalização). Decisões 1–11 aprovadas em 26/11/2026 ([ADR 012](../adr/012-pipeline-structure-validation.md), aceito); arquitetura aprovada pelo usuário em 27/11/2026. 37 testes novos; suíte 394 passed + 1 skipped (ONNX não repetido após o ajuste final); experimentos 332 + 1 skipped. Pipeline de exemplo só estrutural, num teste. Veja [pipeline](pipeline.md) |
| `StepSelector` em `mlops_workflows/step_selector/` (VISRES-308) | **Removido em 04/12/2026** ([ADR 016](../adr/016-step-execution-and-workflow-runner.md); a seleção foi para o `WorkflowRunner`). Antes: **verificado** em 30/11/2026; plano e ajustes aprovados pelo usuário; versionado em 01/12/2026 na `feature/selecao-etapas` (PR empilhado sobre o #12) | Sem estado; seleção por `step_name` na ordem de `pipeline.steps` (desde 01/12/2026, ADR 015; antes `all_steps`); etapas recebidas comparadas por identidade com as do pipeline; `started_steps` cumulativo; andamento inconsistente recusado com `InvalidExecutionStateError` (etapa de fora, repetida, concluída sem início); tipos verificados pelo Pydantic com `@validate_call` (desde 01/12/2026, ADR 014), inclusive `list` nas duas listas. 32 testes. [ADR 013](../adr/013-step-selection.md) aceito; veja [seleção de etapas](step-selector.md) |
| Pydantic na camada de pipeline (`Step`, `Pipeline`, `StepSelector`; ADR 014) | **Verificado** em 01/12/2026; decisões aprovadas pelo usuário; versionado em 01/12/2026: `Step`/`Pipeline` no PR #12 (VISRES-305); `StepSelector` no PR da VISRES-308 | `BaseModel` estrito e imutável; `@validate_call` no seletor; tipo e estrutura levantam `ValidationError`; `InvalidPipelineError` removido. **Pendente (proposta):** os componentes ainda conferem tipos com `isinstance`/`TypeError` |
| Pipeline sem etapa de finalização: etapas terminais (ADR 015) | **Verificado** em 01/12/2026; decisão do usuário; versionado em 01/12/2026: `Pipeline` no PR #12; `StepSelector` no PR da VISRES-308 | `Pipeline(pipeline_id, steps)`, sem `finalization` nem `all_steps`; regras de finalização removidas; ordem de declaração livre; ramos independentes válidos; `StepSelector` usa `pipeline.steps`; conclusão = todas as etapas efetivamente concluídas, com andamento consistente, acompanhada pelo `WorkflowRunner` (só docstring; contar etapas não basta). Itens 8–11 do ADR 015 confirmados pelo usuário em 01/12/2026. Diagrama: [arquitetura atual](../diagrams/pipeline-architecture.md) |
| `Step.execute()` e `WorkflowRunner` em `mlops_workflows/workflow_runner/` (VISRES-309 e VISRES-307, ADR 016) | **Verificado** em 04/12/2026; experimento e adoção aprovados pelo usuário; commit `e17aa11` na `feature/workflow-runner` (PR #16, aberto) | `Step.execute()` chama `prepare()` e `execute()` e confere as saídas contra `output_artifacts`; o runner seleciona as etapas prontas na ordem de declaração, executa em sequência, para na primeira falha (`StepExecutionError`) e confere a conclusão. 35 testes (13 + 18 + 4 de integração com componentes reais e `FakeDetector`). Suíte 435 passed + 1 skipped; com o YOLO ONNX real em CPU, 436 passed; experimentos 332 + 1 skipped. Limitações registradas e não resolvidas: conferência depois da escrita, referências compartilhadas mutáveis, sem *rollback*, caminhos fixos, distribuído e concorrente fora do escopo. Veja [WorkflowRunner](workflow-runner.md) |
| Testes de integração do fluxo pelo runner (T1–T12) | **Verificado** em 04/12/2026; plano aprovado pelo usuário; commit `cd7ef1e` na `test/integracao-workflow` | 14 testes novos (a suíte passou de 436 para 450): 13 determinísticos, com componentes reais e simuladores (texto, passagem de artefatos, falhas, reexecuções, zero detecções, JPEG, demo de contagem), e 1 com o YOLO real pelo runner, marcado `real_model`. Suíte 448 passed + 2 skipped; com o YOLO real, 450 passed; experimentos 332 + 1 skipped. Problemas arquiteturais registrados, não resolvidos (A1–A5 do [plano](../plans/2026-12-04-plan-integration-tests.md)). Veja [suíte de testes](test-suite.md) |
| Reclassificação R1 dos testes de artefatos | **Verificado** em 04/12/2026; aprovado pelo usuário, incluindo o relatório; versionado no commit `fedec66` | 30 casos movidos de `tests/unit/artifacts/` para `tests/integration/artifacts/`, com o corpo idêntico (árvore sintática) e o total inalterado (450). Fixtures do relatório e `detections` em `tests/conftest.py`, sem `autouse`. Mesmos resultados de validação. Veja [suíte de testes](test-suite.md#resultados-verificados-em-04122026-reclassificação-r1) |
| `ComponentExecutor` | **Removido em 04/12/2026** (ADR 016) | O papel passou para `Step.execute()` |
| `Event` em `mlops_workflows/event/` (VISRES-303) | **Verificado** em 07/12/2026; plano e padronização aprovados pelo usuário; versionado na `feature/evento-entrada`, em PR empilhado sobre o #17 | Só modelo de dados com validação Pydantic; os quatro campos preservados. Identificadores com `Field(pattern=r"\S")` (antes `min_length=1`, que aceitava `"  "`); `sensor_data` com `InstanceOf[ArtifactReference]`, porque um `dict` gerava `TypeError` cru (bug encontrado pelos testes). Registro no [ADR 014](../adr/014-pydantic-pipeline-layer.md#atualização-de-07122026-visres-303-event). 28 testes; suíte 476 passed + 2 skipped. Veja [evento de entrada](event.md) |
| Contrato declarado dos componentes e Pydantic nos componentes (item 6, [ADR 017](../adr/017-declared-component-contract.md)) | **Verificado** em 10/12/2026; aprovado pelo usuário; branch `feature/definicao-execucao`, **sem commit** | `input_types`, `output_artifacts` e `validate_inputs` no `Component`; sem `isinstance` nos cinco componentes; `ObjectDetectionComponent.prepare()` devolve `ImageContent`. teste com o YOLO real repetido em 10/12/2026: 2 passed, 535 deselected |
| Fluxo de dados validado na montagem (item 8, [ADR 018](../adr/018-data-flow-validated-on-construction.md)) | **Verificado** em 10/12/2026; aprovado pelo usuário (fonte única no componente); sem commit | `Step.output_artifacts` lido do componente; entradas conferidas na criação; `Pipeline.inputs` e as regras de fluxo; `ArtifactReference` `frozen` |
| Definição × execução (item 7, [ADR 019](../adr/019-pipeline-definition-and-execution.md)) | **Verificado** em 10/12/2026; aprovado pelo usuário (`<raiz>/<shop>/<sensor>/<execution_id>`); sem commit | `Execution.start` e `PipelineBuilder` em `mlops_workflows/execution/`; o `Event` chega à primeira etapa; [definição e execução](execution.md) |
| Suíte em 10/12/2026 | **Verificado** | 535 passed + 2 skipped; experimentos 332 + 1 skipped; Ruff e `okf_lint` OK |
| Orquestrador restante (`PipelineSelector`, `PipelineRepository`) | **Atualizado em 11/12/2026:** `PipelineSelector` removido (ADR 021); `PipelineRepository` com implementação local `InMemoryPipelineRepository`. **Em 14/12/2026:** o `PipelineRepository` passou a guardar o cadastro, implementado no MongoDB ([ADR 022](../adr/022-two-workers-crud-api.md)) | Antes de 11/12/2026: `domain.py`: `PipelineRepository.get_by_id() -> PipelineBuilder` (desde 10/12/2026) sem implementação; `PipelineSelector` com `NotImplementedError`. O `Event` é consumido por `Execution` e `PipelineBuilder`, não pelo `WorkflowRunner` |
| Worker (VISRES-310, [ADR 021](../adr/021-worker-rabbitmq.md), [worker](worker.md)) | **Verificado** em 11/12/2026 (596 passed, 3 skipped sem broker; 3 `real_broker` passed com RabbitMQ 4.4.1 em Docker); branch `feature/worker`, em PR empilhado sobre o #19 | `ExecutionHandler`, repositórios locais em JSON, `BloodCellsPipelineBuilder`, adaptador pika, `python -m worker` e `python -m worker.submit`; serialização das referências ([ADR 020](../adr/020-reference-serialization.md)); `PipelineSelector` removido. `x-delivery-limit: 3` medido: 4 entregas no total com `basic_reject` |
| Pipeline API e Execution API separadas ([ADR 024](../adr/024-separate-pipeline-and-execution-apis.md), [API](api.md), [implantação](deployment.md)) | **Verificado** em 16/12/2026: suíte 657 passed + 12 skipped; experimentos 332 + 1 skipped; Ruff com `api` e `worker` OK; `real_model`, `real_mongo` e `real_broker`: 12 passed. **Teste manual verificado** com os processos locais e pelo Docker Compose (seis serviços, `docker compose config` válido, build sem dependências de sistema extras): `succeeded` nos dois, 17 detecções, `detections.json` idêntico. Aprovado pelo usuário ([plano](../plans/2026-12-16-plan-split-apis.md)); branch `feature/separa-apis`, commitada e em PR empilhado sobre o da `feature/dois-workers-api` | `api/pipelines/` (8001, coleção `pipelines`), `api/executions/` (8002, coleção `executions`), `api/common.py`; Worker 1 com duas URLs, Worker 2 só com a da Execution API; flags com padrão no ambiente; `Dockerfile` e `docker-compose.yml`. Removidos: `api/app.py`, `api/mongo.py`, `api/__main__.py` |
| API (FastAPI) e Banco de Dados (MongoDB) | **Atualizado em 14/12/2026: implementados**, veja a linha abaixo. Antes: aprovado em 10/12/2026 como planejamento | VISRES-310, VISRES-376 e VISRES-306 no Jira; [plano de 10/12](../plans/2026-12-10-plan-worker-api-database.md) |
| Dois workers, duas filas, API CRUD e MongoDB ([ADR 022](../adr/022-two-workers-crud-api.md), [worker](worker.md), [API](api.md)) | **Verificado** em 14/12/2026: suíte 634 passed + 11 skipped; 4 `real_broker` passed com o RabbitMQ 4.4.1. **Atualizado em 15/12/2026:** 5 `real_mongo` passed com o `mongo:8`, e o teste manual de ponta a ponta com o MongoDB, o RabbitMQ e o YOLO reais deu `succeeded` com 17 detecções ([worker](worker.md#teste-manual-de-ponta-a-ponta-15122026)). Também em 15/12/2026, o `YoloDetector` passou a recusar um `class_names` diferente dos metadados ([ADR 023](../adr/023-yolo-class-names-checked-against-metadata.md)), **verificado**: 643 passed + 12 skipped e 3 `real_model` passed. Antes do commit (15/12/2026): os endpoints da API passaram a `def`, e dois testes foram acrescentados. Resultado: 645 passed + 12 skipped; `real_mongo` 5, `real_broker` 4 e `real_model` 3 passed; teste manual repetido OK. Aprovado pelo usuário ([plano](../plans/2026-12-14-plan-two-workers-api.md)); branch `feature/dois-workers-api`, **sem commit** | Worker 1 (`PreparationHandler`), Worker 2 (`ExecutionHandler`, builder da cópia), `HttpExecutionRepository`, API FastAPI, repositórios MongoDB, `PipelineRecord`/`PipelineRepository`; removidos `domain.py`, `InMemoryPipelineRepository`, catálogo local, `ResultPublisher` e a fila `execution-results` |

## Resultados de testes por arquivo (17/11/2026; validador acrescentado em 18/11/2026)

| Arquivo | Testes |
|---|---:|
| `tests/unit/artifacts/image/test_image_content.py` / `test_image_reference.py` | 9 / 7 |
| `tests/unit/artifacts/video/test_video_content.py` / `test_video_reference.py` | 2 / 1 |
| `tests/unit/artifacts/text/test_text_content.py` / `test_text_reference.py` | 2 / 5 |
| `tests/unit/artifacts/detection/test_detection.py` / `test_detection_content.py` / `test_detection_reference.py` | 3 / 17 / 7 |
| `tests/unit/artifacts/report/test_execution_report.py` / `_content.py` / `_reference.py` | 34 / 1 / 5 |
| `tests/unit/components/object_detection/detectors/test_yolo_detector.py` | 32 |
| `tests/unit/components/object_detection/test_object_detection_component.py` | 6 |
| `tests/unit/components/object_detection/test_object_detector.py` | 1 |
| `tests/unit/components/detection_visualization/test_detection_visualization_component.py` | 7 |
| `tests/unit/components/visual_question_answering/test_visual_question_answerer.py` | 1 |
| `tests/unit/components/visual_question_answering/test_visual_question_answering_component.py` | 8 |
| `tests/unit/components/text_detection_parsing/test_text_detection_parser.py` | 99 |
| `tests/unit/artifacts/class_count/test_class_count.py` / `_content.py` / `_reference.py` (23/11/2026) | 15 / 3 / 6 |
| `tests/unit/components/class_counting/test_class_counting_component.py` (23/11/2026) | 22 |
| `tests/integration/components/class_counting/test_class_counting_pipeline.py` (23/11/2026) | 2 |
| `tests/unit/components/text_detection_parsing/test_text_detection_parsing_component.py` | 10 |
| `tests/integration/artifacts/image/test_image_content.py` / `test_image_reference.py` | 3 / 6 |
| `tests/integration/artifacts/video/test_video_content.py` / `test_video_reference.py` | 1 / 3 |
| `tests/integration/components/object_detection/test_object_detection_component.py` | 1 (pulado sem ONNX) |
| `tests/integration/components/detection_visualization/test_detection_pipeline.py` | 1 |
| `tests/integration/components/visual_question_answering/test_visual_question_answering_pipeline.py` | 1 |
| `tests/integration/components/text_detection_parsing/test_text_detection_pipeline.py` | 2 |
| `tests/unit/scripts/test_okf_lint.py` (18/11/2026) | 35 |
| **Total da suíte principal** | **278** |
| `experiments/mirage/tests/test_run_poc.py` (fora da suíte principal) | 34 |
| `experiments/mirage/tests/test_evaluate_detections.py` (fora da suíte principal) | 47 |
| `tests/unit/artifacts/report/test_execution_report.py` (18/11/2026) | 25 |
| `experiments/e2e/tests/` (fora da suíte principal; 7 + 15 + 14) | 36 |

## Histórico

- O registro anterior (16/11/2026) apontava "92 passed" e marcava como "não confirmadas" a refatoração do visualizador e a mudança de lugar de `Detection`.
- Em 17/11/2026:
  - a refatoração do visualizador foi aplicada e verificada;
  - a mudança de lugar de `Detection` continua não aplicada;
  - a suíte cresceu para 102 testes com o componente VQA, depois para 171 com o parser de texto, e para 218 com as correções P1–P3.
- Em 18/11/2026, a documentação foi reorganizada e o validador trouxe +32 testes: 250.

Detalhes no [log](../log.md).
