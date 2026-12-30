---
type: Reference
title: Contexto de continuidade entre sessões
description: Estado mínimo necessário para outro agente ou desenvolvedor retomar o trabalho sem o histórico da conversa.
tags:
- handoff
- continuity
- status
status: draft
generated:
  by: human:iago.pirone
  at: "2026-11-18T08:28:27-03:00"
evidence_basis: [verified, approved, proposal]
sources:
- id: local-checkout
  resource: Checkout local em feature/integracao-mirage (HEAD d0fb7f2 + alterações não commitadas), inspecionado e testado em 17 e 18/11/2026
  title: Código, testes e execuções locais
---

# Handoff — última atualização: 28/12/2026

> Leia este arquivo primeiro. Depois: [status](references/status.md), [log](log.md), as [invariantes](references/invariants.md) e a página técnica da tarefa em curso (índice em [index](index.md)). Regras da documentação: `docs/CLAUDE.md` e [diretrizes OKF](references/okf-guidelines.md). **Modo de trabalho: planejar → executar → validar → documentar, com aprovação do usuário antes de executar.** **O código é a fonte de verdade**; se divergir deste texto, confie no código e corrija este arquivo.

## 1. Objetivo geral

Workflow modular de inferência de ML em Python, com componentes intercambiáveis ligados por artefatos (`Reference`/`Content`).

**Objetivo do desafio atual:** imagem + prompt → MIRAGE → resposta textual → JSON de detecções → imagem com bounding boxes.

## 2. Contratos a preservar

- `ArtifactReference` (`name`, `location`, `materialize()`) e `ArtifactContent` (`data`, `dematerialize(reference) -> str`): Pydantic `strict`, `extra="forbid"`. Veja [contratos](references/contracts.md).
- `Component.prepare(list[ArtifactReference]) -> object` e `Component.execute(object) -> list[ArtifactReference]`. Desde 10/12/2026, todo componente declara `input_types` e `output_artifacts` ([ADR 017](adr/017-declared-component-contract.md)).
- **Convenção aprovada:** `prepare()` retorna os **conteúdos** dos artefatos (`ImageContent`, `DetectionContent`, `TextContent`); o `.data` só é acessado dentro de `execute()`. Aplicada em todos os componentes; o `ObjectDetectionComponent` foi alinhado em 10/12/2026 ([ADR 017](adr/017-declared-component-contract.md)).
- Modelos entram por injeção de dependência no construtor (`ObjectDetector`, `VisualQuestionAnswerer`).
- `Detection`: `cls: str`, `conf: float | None` (obrigatório, sem padrão; entre 0 e 1 quando numérico; `null` = fonte sem confiança, **nunca inventar**), `box: [x1, y1, x2, y2]` em pixels da imagem original. Continua em `artifacts/detection/detection.py`.
- `TextDetectionParser(coordinate_format)`:
  - aceita só JSON puro `[{"cls", "box"}]`;
  - a convenção de coordenadas é obrigatória e explícita;
  - rejeita chaves duplicadas, `cls` com espaço nas pontas e `bool`;
  - um item inválido rejeita a resposta inteira.
- `experiments/mirage/run_poc.py`:
  - precisa continuar compatível com Python 3.10 e usar só a biblioteca padrão;
  - o alvo do Ruff para essa pasta está em `experiments/mirage/ruff.toml`.
- `experiments/mirage/evaluate_detections.py`:
  - reutiliza o `TextDetectionParser`, sem duplicar validação nem conversão;
  - roda fora do ambiente conda do MIRAGE (precisa de Pydantic 2);
  - respostas inválidas ou ausentes contam como FN, nunca são excluídas;
  - não calcula AP/mAP.
- Imagens: `np.ndarray` BGR (OpenCV).
- **`Step`/`Pipeline` (VISRES-305; revisto em 01/12/2026):** ficam em `mlops_workflows/pipeline/`. São modelos Pydantic estritos e imutáveis na estrutura (`frozen`, tuplas; imutabilidade rasa) ([ADR 014](adr/014-pydantic-pipeline-layer.md)), e tipo e estrutura levantam `ValidationError`. `depends_on` guarda **identificadores**. **`Pipeline(pipeline_id, steps)`, sem finalização e sem `all_steps`** ([ADR 015](adr/015-terminal-steps-without-finalization.md)): todas as etapas são iguais, pode haver várias etapas terminais, e a ordem de declaração é livre. O workflow só termina com sucesso quando todas as etapas foram concluídas, estado acompanhado pelo `WorkflowRunner`. Veja [pipeline](references/pipeline.md) e [ADR 012](adr/012-pipeline-structure-validation.md).
- **`Step.execute()` e `WorkflowRunner` (04/12/2026, [ADR 016](adr/016-step-execution-and-workflow-runner.md), commit `e17aa11`, PR #16):**
  - `Step.execute()` chama `component.prepare(list(input_artifacts))` e depois `component.execute(...)`, e confere as referências devolvidas contra `output_artifacts`, que desde 10/12/2026 é lido do componente ([ADR 018](adr/018-data-flow-validated-on-construction.md)) (`ValueError` se divergirem). Os contratos dos componentes não mudaram;
  - `WorkflowRunner.run(pipeline)` fica em `mlops_workflows/workflow_runner/`: seleciona as etapas não iniciadas com dependências concluídas, na ordem de declaração; executa em sequência; para na primeira falha com `StepExecutionError(step_name)`; confere que todas as etapas concluíram;
  - o `StepSelector`, o `InvalidExecutionStateError` e o `ComponentExecutor` foram **removidos** (o [ADR 013](adr/013-step-selection.md) foi substituído).
  - Veja [WorkflowRunner e execução das etapas](references/workflow-runner.md).

## 3. Estado do Git (23/12/2026)

- **Branch atual: `feature/execucao-paralela`**, criada em 23/12/2026 a partir da `feature/pipelines-declarativos` (`2cd2dc7`), com autorização do usuário, que pediu implementação, commit, push e PR sem aprovações intermediárias. PR empilhado sobre o **#23**; confira o número com `gh pr list --head feature/execucao-paralela`.
- A alteração do usuário no `CLAUDE.md` continua local e fora do commit.

Estado em 17/12/2026:

- **Branch atual: `feature/pipelines-declarativos`**, criada em 17/12/2026 a partir da `feature/separa-apis` (`7c15e4d`), com autorização do usuário (plano aprovado).
- **Depois da revisão crítica, o usuário autorizou** o commit, o push e o PR empilhado sobre o **#22** (`feature/separa-apis`). Confira o hash com `git log -1` e o número com `gh pr list --head feature/pipelines-declarativos`. Nenhum merge, e os outros PRs não foram tocados.
- A alteração do usuário no `CLAUDE.md` continua local e fora de qualquer commit.
- **Depois do PR #23 (commit `80c8656`):** as correções da auditoria de testes foram commitadas e enviadas na mesma branch, atualizando o PR #23, com autorização. Do `CLAUDE.md`, só a regra de testes foi versionada; a alteração anterior do usuário continua local e fora do commit. Arquivos:
  - **código:** `api/executions/app.py`;
  - **testes:** `tests/conftest.py`, `test_execution_app.py`, `test_execution_handler.py` e `test_mongo_repositories.py`; `tests/unit/repositories/test_execution_record.py` é novo; `tests/unit/pipeline/test_example_pipeline.py` foi removido;
  - **instruções:** a regra de testes no `CLAUDE.md` e o `docs/playbooks/document-a-change.md`;
  - **documentação:** os arquivos listados no [log](log.md#2026-12-17).

Estado em 16/12/2026:

- **Branch atual: `feature/separa-apis`**, criada em 15/12/2026 (conferido no `git reflog`) a partir da `feature/dois-workers-api` (`d086d16`, PR #21), com autorização (plano aprovado).
- **16/12/2026:** o trabalho do [ADR 024](adr/024-separate-pipeline-and-execution-apis.md) foi commitado num commit só, enviado ao `origin` (`git push -u origin feature/separa-apis`) e aberto como PR empilhado com base `feature/dois-workers-api` (#21), com autorização do usuário. Confira o hash com `git log -1` e o número com `gh pr list --head feature/separa-apis`. Os outros PRs não foram tocados.
- A alteração do usuário no `CLAUDE.md` ficou **fora do commit** e continua local, sem ser tocada.

Estado em 15/12/2026:

- **Branch: `feature/dois-workers-api`**, criada em 14/12/2026 a partir da `feature/worker` (`323e75d`, PR #20), com autorização (plano aprovado).
- **15/12/2026:** o trabalho dos ADRs 022 e 023 foi commitado, enviado ao `origin` e aberto como PR empilhado sobre o #20, com autorização. Confira o hash com `git log -1` e o número com `gh pr list`.
- A alteração do usuário no `CLAUDE.md`, anterior à branch, ficou **fora do commit**, sem ser descartada (continua como alteração local).

Estado em 10/12/2026:

- **Branch atual: `feature/definicao-execucao`**, criada em 10/12/2026 a partir da `feature/evento-entrada` (`ae96e4d`), com autorização. Contém os itens 6, 8 e 7 do roteiro (ADRs 017–019), **sem commit e sem push**. `docs/handoff.md` e `docs/log.md` já tinham alterações de 09/12/2026 não commitadas antes desta tarefa.
- Os arquivos não versionados da raiz (`.bashrc`, `.mcp.json`, `.vscode` etc.) são marcadores do sandbox: não adicionar ao Git.

Estado em 07/12/2026:

- **Branch atual: `test/integracao-workflow`**, criada a partir de `feature/workflow-runner` (`e17aa11`), com upstream `origin/test/integracao-workflow` (conferido com `git branch -vv` em 07/12/2026). Commits:
  - `cd7ef1e`: testes de integração do fluxo pelo runner, o marcador `real_model` e a documentação ([plano](plans/2026-12-04-plan-integration-tests.md));
  - `fedec66`: reclassificação R1 (testes movidos de `tests/unit/artifacts/` para `tests/integration/artifacts/` e o `tests/conftest.py` novo);
  - dois commits de 07/12/2026: as instruções de verificação para ambientes com sandbox (`CLAUDE.md`, `docs/CLAUDE.md`) e esta correção da documentação. Não foram enviados ao `origin`.
- **Branch atual: `feature/evento-entrada` (VISRES-303)**, criada em 07/12/2026 a partir da `test/integracao-workflow` (`a1571fd`), com um commit (código, testes e documentação juntos, por causa do hook que valida o `docs/` real) e PR empilhado sobre o **#17**. Commit, push e PR autorizados pelo usuário.
- A `test/integracao-workflow` tem o **PR #17** (base `feature/workflow-runner`), que recebeu os dois commits de 07/12/2026 no push desse dia. Nessa branch, nenhum código de produção foi alterado.
- **PRs empilhados abertos:**
  - **#15:** `docs/visao-arquitetura` (`f75fdfb`, documentação de 02/12/2026) → `rc`;
  - **#16:** `feature/workflow-runner` (`e17aa11`, migração do ADR 016, VISRES-309 e VISRES-307) → `docs/visao-arquitetura`;
  - **#17:** `test/integracao-workflow` (testes de integração, R1 e documentação de 07/12/2026) → `feature/workflow-runner`;
  - PR da `feature/evento-entrada` (VISRES-303) → `test/integracao-workflow`.
- **A `rc` já tem os PRs #12 e #13 mesclados** (`origin/rc` em `fe32101`, conferido com `git fetch` em 04/12/2026).
- **Push:** use `git push -u origin <branch>`. O `git switch -c` pode criar um upstream errado (aconteceu com a `docs/visao-arquitetura`, que apontava para `origin/rc` e foi corrigida no push).
- **Backup antes da migração**, fora do Git: `outputs/backups/2026-12-04-pre-migracao/`, com `SHA256SUMS`. Ele inclui o subpacote experimental apagado na migração.
- `experiments/` agora tem 43 arquivos versionados, vindos da `rc`. Voltar para uma branch antiga sem eles os removeria do disco; eles podem ser recuperados pelo Git.

Estado em 02/12/2026:

- **02/12/2026:** ainda na `feature/selecao-etapas` (HEAD `529d428`). Há alterações **não commitadas**, só em `docs/`: o arquivo novo `docs/diagrams/architecture-overview.md` e os documentos vivos listados no [log](log.md#2026-12-02). O `experiments/` continua não versionado e intocado.

Estado em 01/12/2026:

- **Branch atual: `feature/selecao-etapas` (VISRES-308).** Em 01/12/2026, com autorização, avançou por fast-forward até a ponta do PR #12 e recebeu dois commits (código e documentação). PR novo com base `feature/estrutura-pipeline` (link no log de 01/12/2026, registrado depois da abertura).
- **PR #12 (`feature/estrutura-pipeline`, VISRES-305)** recebeu em 01/12/2026 três commits novos, sem reescrever histórico: processo (`CLAUDE.md` e playbooks), código (`Step`/`Pipeline`) e documentação (ADRs 014 e 015). Nenhum merge, rebase nem force-push.
- `experiments/` continua não versionado nesta linha de branches (só `__pycache__` e arquivos baixados); não mexer.

Estado em 27/11/2026:

- **PR #4 dividido e fechado sem merge** em 27/11/2026, a pedido do líder. Substituído pelos PRs empilhados **#5 a #11** (parte 4 = #8, VISRES-337; 5a–5c = #9–#11). Ordem de revisão: #5 → #6 → #7 → #8 e, em paralelo sobre o #7, #9 → #10 → #11. Nenhum foi mesclado. A branch `feature/integracao-mirage` foi preservada. Tabela e verificações no [log](log.md#2026-11-27). PR #3 já foi mesclado em `rc`.
- Restos locais da divisão, que podem ser removidos com autorização: worktree `split-wt` no scratchpad de outra sessão (branch `feature/experimentos-e2e`) e branch `tmp/split-check`.
- **VISRES-305 no PR [#12](https://github.com/iagopirone/mlops-workflows/pull/12)** (27/11/2026): branch `feature/estrutura-pipeline` (commit `9810163`), base `feature/contagem-classes` (#8). Nenhum PR foi mesclado. **Branch atual: `feature/estrutura-pipeline`.** A `feature/organizar-pipeline` ficou só local, com o commit original `0b457f1` sobre `dd2b50e`.
- **A verificação global do Ruff (`ruff check .`) está sendo afetada por arquivos externos não versionados:** 492 erros, todos no código do Florence-2 baixado em `experiments/florence2/models/`. Nesta branch eles aparecem porque os `.gitignore` de `experiments/` só existem nas branches dos experimentos. Por decisão do usuário (27/11/2026), esses arquivos não são modificados, e a verificação é feita nos arquivos Python versionados: `git ls-files -z '*.py' | xargs -0 uv run ruff check` e `git ls-files -z '*.py' '*.md' | xargs -0 uv run ruff format --check`.

Estado em 26/11/2026:


- **Branch atual: `feature/organizar-pipeline`**, criada em 26/11/2026 a partir de `dd2b50e` (`feature/integracao-mirage`), com autorização do usuário.
- **VISRES-305 implementada e NÃO commitada.** O usuário vai revisar o código e as decisões antes de autorizar commit, push e PR (a ideia aprovada é um PR empilhado sobre o #4).
- Arquivos novos: `mlops_workflows/pipeline/` e `tests/unit/pipeline/`, além de `docs/adr/012-pipeline-structure-validation.md` e `docs/references/pipeline.md`.
- Arquivos alterados: `mlops_workflows/domain.py` e os documentos vivos listados no [log](log.md#2026-11-26).

Estado em 23/11/2026:


- **VISRES-337 (contagem de classes) aprovada e versionada** em 23/11/2026, num commit próprio sobre `d3c737c` na branch `feature/integracao-mirage`, enviado ao PR #4 (sem force push, base inalterada). Confira o hash com `git log -1`. Arquivos novos: `mlops_workflows/artifacts/class_count/`, `mlops_workflows/components/class_counting/`, `examples/demo_class_counting.py`, `tests/unit/artifacts/class_count/`, `tests/unit/components/class_counting/`, `tests/integration/components/class_counting/`, `docs/references/component-class-counting.md`, `docs/references/artifact-class-count.md`, `docs/adr/011-class-counting-component.md`; documentos vivos atualizados (veja o [log](log.md#2026-11-23)).

Estado anterior (19/11/2026):


- Branch: `feature/integracao-mirage`, criada a partir de `d0fb7f2` (fim de `feature/implementar-componentes`). PR #3 (`feature/implementar-componentes` → `rc`): **aberto**, não mesclado.
- **Versionamento autorizado pelo usuário em 19/11/2026:** todo o trabalho da integração, dos experimentos e da documentação foi dividido em 12 commits por responsabilidade ([plano de commits](plans/2026-11-17-plan-commits.md), atualização de 19/11/2026), enviado para `origin` e aberto como **PR empilhado** com base em `feature/implementar-componentes`. Depois que o #3 for mesclado, a base do PR pode passar para `rc`. Confira o número do PR com `gh pr list`.
- Ficam fora do Git: `.venv/`, `outputs/`, `__pycache__/` e, por dois mecanismos:
  - os `.gitignore` de cada experimento;
  - desde 01/12/2026 (decisão do usuário: dado pesado sempre no `.gitignore`), também o `.gitignore` da raiz, com `experiments/*/{models,bin,data,inputs}/` e `*.onnx`, `*.gguf`, `*.safetensors`, `*.pt`, `*.pth`, `*.ckpt`, `*.tar.gz`, `*.zip` (PR #14).
- Existem 2 stashes antigos (`stash@{0}`, `stash@{1}`) de outras branches: não mexer.
- **Regra:** novos commits, push, reset, clean, rebase ou troca de branch só com autorização do usuário.

## 4. Concluído e verificado

| Item | Verificação |
|---|---|
| Artefatos de imagem, vídeo, texto e detecção | Testes unitários e de integração passando |
| `YoloDetector` (ONNX) + `ObjectDetectionComponent` | Teste com modelo real passando |
| `DetectionVisualizationComponent` com `prepare() -> tuple[ImageContent, DetectionContent]` | 6 testes unitários + 1 de integração; fluxo real YOLO → JSON → visualização com 17 detecções, imagem conferida |
| `VisualQuestionAnswerer` + `VisualQuestionAnsweringComponent` (experimental) | 9 unitários + 1 de integração, com `FakeAnswerer` |
| `TextDetectionParser` + `TextDetectionParsingComponent` (experimental) | 55 + 7 unitários + 2 de integração, com respostas simuladas |
| `Detection.conf` opcional + rótulo sem confiança no visualizador | +4 e +1 testes; YOLO revalidado (17 detecções idênticas) |
| Fluxo simulado completo: `FakeAnswerer` → VQA → parser → visualizador | Teste de integração passando |
| Suíte completa (18/11/2026) | **253 passed** com ONNX real; **252 passed, 1 skipped** sem ONNX; `ruff check` e `ruff format --check` OK (121 arquivos) |
| `experiments/mirage/` | 69 testes offline passando no Python 3.10.21 e no 3.12.14 (fora da suíte principal); dry run real no 3.10 OK; **nunca executado contra o MIRAGE real** |
| Correções P1–P3 do parser + correções da prova de conceito | Aplicadas e testadas em 17/11/2026 |
| Avaliador offline (IoU, TP/FP/FN, precisão e revocação) | 47 testes sintéticos; 69 passed no experimento (3.10.21 e 3.12.14); usado com dados reais na avaliação do BCCD (18/11/2026) |
| Revisão do parser e da prova de conceito | Concluída em 17/11/2026; achados registrados |
| Documentação reorganizada em `docs/` no padrão OKF (D1–D6) | 18/11/2026; `scripts/okf_lint.py` → `OK: no problems found.`; conferência de perda de conteúdo feita |
| `ClassCountingComponent` + artefato `ClassCount` (VISRES-337, 23/11/2026) | 48 testes novos; suíte 357 passed + 1 skipped; experimentos 332 + 1 skipped; exemplo executado com `--detections` sobre JSONs reais já salvos ([contagem](references/component-class-counting.md)) |
| `Step` + `Pipeline` validados na criação (VISRES-305, 26/11/2026; versionado no PR #12) | 37 testes novos; suíte 394 passed + 1 skipped (sem ONNX; não repetido com modelo real após o ajuste final); experimentos 332 + 1 skipped; ruff e okf_lint OK ([pipeline](references/pipeline.md)) |
| `StepSelector` (VISRES-308, 30/11/2026; versionado em 01/12/2026 na `feature/selecao-etapas`) | 30 testes novos; suíte 424 passed + 1 skipped, sem modelos reais; ruff (arquivos versionados e novos) e okf_lint OK ([seleção de etapas](references/step-selector.md)) |
| `Step.execute()` + `WorkflowRunner` (ADR 016, 04/12/2026; commit `e17aa11`, PR #16) | 35 testes (13 + 18 + 4 de integração com componentes reais e `FakeDetector`); suíte 435 passed + 1 skipped; com o YOLO ONNX real em CPU, 436 passed; experimentos 332 + 1 skipped; ruff e okf_lint OK ([WorkflowRunner](references/workflow-runner.md)) |
| Testes de integração do fluxo pelo runner (T1–T12, 04/12/2026; commit `cd7ef1e`) | 14 testes novos, de 436 para 450 (13 determinísticos e 1 `real_model`); suíte 448 passed + 2 skipped; com o YOLO real, 450 passed; experimentos 332 + 1 skipped; ruff e okf_lint OK ([suíte de testes](references/test-suite.md)) |
| `Event` organizado e validado (VISRES-303, 07/12/2026; `feature/evento-entrada`, PR empilhado sobre o #17) | 28 testes novos; suíte 476 passed + 2 skipped; experimentos 332 + 1 skipped; ruff e okf_lint OK ([evento de entrada](references/event.md)) |
| Validador `scripts/okf_lint.py` | 35 testes em `tests/unit/scripts/`, incluindo um que valida o `docs/` real; exige links relativos (ADR 008) |
| Pipelines declarativos ([ADR 025](adr/025-declarative-pipeline-definitions.md), 17/12/2026; `feature/pipelines-declarativos`, PR empilhado sobre o #22) | 734 passed + 9 skipped com o YOLO real; `real_mongo` + `real_broker` 9 passed; experimentos 332 + 1 skipped (`experiments/e2e` com modelos reais: 107); 7 pipelines cadastrados por JSON e executados com os serviços reais, 3 pelo Compose ([worker](references/worker.md#teste-manual-com-pipelines-declarativos-17122026)) |

## 5. Em andamento e pendente

- **VISRES-337 concluída** (23/11/2026): código revisado e aprovado, ADR 011 aceito, commit enviado ao PR #4. Limitações conhecidas mantidas: chave repetida no JSON aceita na leitura; `ClassCount` mutável. Critérios conferidos no Jira em 23/11/2026, sem divergência; comentário na tarefa com o link do PR #4 (status no Jira não alterado).
- **VISRES-305: revisão de 01/12/2026 (ADRs 014 e 015) versionada no PR #12**, que volta a aguardar revisão. O status no Jira não foi alterado.
- **Pydantic nos componentes (proposta, depende de aprovação):** os componentes ainda conferem tipos com `isinstance`/`TypeError`.
- **VISRES-308: versionada em 01/12/2026** na `feature/selecao-etapas`, em PR empilhado sobre o #12, aguardando revisão. O status no Jira não foi alterado.
- **VISRES-309 e VISRES-307 (04/12/2026):** implementadas pelo ADR 016, commit `e17aa11`, PR #16 aberto; comentário com o link do PR nas duas tarefas. O status no Jira não foi alterado.
- **Testes de integração (04/12/2026):** T1–T12 aprovados e commitados em `cd7ef1e`. A reclassificação R1, com o critério do [plano](plans/2026-12-04-plan-integration-tests.md#4-critério-de-classificação-r1) e incluindo o relatório (aprovado pelo usuário), está feita, verificada e commitada em `fedec66`. O R2 não foi aprovado.
- **VISRES-303 (07/12/2026):** implementada, validada e versionada na `feature/evento-entrada`, em PR empilhado sobre o #17, aguardando revisão. Na tarefa do Jira, um comentário explica por que não há testes de integração (o `Event` ainda não colabora com nenhuma camada). O status no Jira não foi alterado. A ligação do `Event.sensor_data` à primeira etapa não fazia parte da tarefa e continua sem dono.
- **Worker, API e Banco de Dados (10/12/2026):** a 306 e a 310 viraram "Banco de Dados" e "Worker", e foi criada a VISRES-376 "API". Planejamento aprovado, sem código: [plano](plans/2026-12-10-plan-worker-api-database.md).
- **Próximas tarefas do Jira sugeridas (antes de 10/12/2026):** 306 (`PipelineRepository`), 304 (`Step`: falta decidir quem guarda as saídas de cada execução) e 310 (`PipelineSelector`). A 307 e a 309 foram cobertas pelo ADR 016.
- **Aguardando o usuário:**
  0. Revisar o playbook [criar um experimento](playbooks/create-experiment.md) (01/12/2026, PR #14) e decidir:
     - as **propostas**: critério de sucesso prévio; promover, continuar ou descartar; variável de autorização em todo experimento;
     - a I11 × os adaptadores próprios do Florence-2 e do Qwen3-VL.
  1. Aprovar o resultado da reorganização.
  2. **Próxima prioridade indicada pelo usuário (não iniciada):** testes de ponta a ponta dos dois pipelines, com um relatório de execução persistido como artefato, contendo os resultados e as evidências de cada pipeline. Começa por um **plano** para aprovação.
  3. Revisar o PR empilhado da branch `feature/integracao-mirage` (commits feitos em 19/11/2026).
  4. A integração real com o MIRAGE exige aprovação explícita.
- **Depende de recursos externos:**
  - uma máquina com GPU NVIDIA;
  - um conjunto de imagens com anotação humana em pixels, sem rotação EXIF, no formato do [avaliador](references/mirage-evaluation.md).
- **Não iniciado:**
  - `MirageAnswerer`, fora do processo;
  - avaliação de OWLv2/Grounding DINO;
  - atualização dos diagramas do ADR;
  - separar a pesquisa do MIRAGE e a revisão do parser em relatórios (opcional, ver [plano da reorganização](plans/2026-11-18-plan-docs-restructure.md)).

## 6. Última tarefa executada

28/12/2026: **PR #14 — `rc` integrada de novo na `docs/playbook-experimentos`**, depois do merge dos PRs #15, #16 e #17. Os conflitos eram só de documentação (`handoff`, `log`, `status` e `provenance`), e as entradas dos dois lados foram mantidas, por data. Veja o [log](log.md#2026-12-28).

**23/12/2026 — execução paralela das etapas independentes** ([ADR 026](adr/026-parallel-step-execution.md), [log](log.md#2026-12-23)):

- `WorkflowRunner(max_workers=4)`: `ThreadPoolExecutor`; cada etapa começa assim que as suas dependências concluem; no máximo `max_workers` ao mesmo tempo; `max_workers=1` = comportamento sequencial anterior; na falha, nenhuma etapa nova e as que rodam terminam.
- Worker 2: `--max-parallel-steps` / `MAX_PARALLEL_STEPS`.
- Testes: 771 passed + 14 skipped; `real_model` 3 passed. Revisão adversarial: 5 achados, todos corrigidos ([ADR 026](adr/026-parallel-step-execution.md#revisão-adversarial-23122026)).
- Medição real: sem ganho no pipeline atual (a contagem leva 0,6 ms; Lei de Amdahl); 1,44× com duas detecções independentes.
- Limitação nova: com mais de 1 thread, uma etapa irmã em execução no momento de uma falha termina e grava as saídas.

**17/12/2026 (depois do PR #23) — auditoria de testes e correções, commitadas no PR #23** ([ADR 025, atualização](adr/025-declarative-pipeline-definitions.md#atualização-de-17122026-auditoria-de-testes)):

- **Defeito corrigido:** uma execução no formato antigo ficava presa em `running`. O `PATCH` da Execution API agora lê o registro antes de escrever (422 sem mudar nada), e a execução fica `queued`, com a mensagem no `DEAD_LETTER`.
- **Testes:**
  - regressão primeiro (4 testes, que falharam antes da correção);
  - 2 `real_mongo`: o cadastro antigo recuperado pelo `PUT` e a execução antiga, que nunca sai de `queued`;
  - um teste direto do `sensor_data` no `ExecutionRecord`;
  - o `test_example_pipeline.py`, redundante, foi removido.
- **Resultados:** 744 passed + 14 skipped; `real_mongo`: 7 passed. O contêiner `mongo` voltou a ficar parado, e o `mlops_workflows_e2e` foi mantido.
- **Regra nova no `CLAUDE.md`:** "Testes acompanham cada mudança de comportamento", também citada no playbook `document-a-change.md`.

**17/12/2026 (fim do dia) — revisão crítica, correções e versionamento** ([ADR 025, Revisão crítica](adr/025-declarative-pipeline-definitions.md#revisão-crítica-17122026)):

- **Revisão:** feita em duas partes, a do agente principal e a de um agente independente, que recebeu só o código. Não houve bug que impedisse o commit.
- **Correções aprovadas:**
  - limite de 1 a 20 etapas no `PipelineRecord` (`MAX_STEPS`), que resolve a recursão da busca de ciclos (uma cadeia de 1200 etapas dava 500 e agora dá 422) e mitiga, sem garantir, a memória do Worker 2;
  - o Worker 1 manda um 422 na leitura do pipeline para o `DEAD_LETTER`, e as falhas transitórias continuam em `RETRY`;
  - documentadas as limitações dos registros antigos (migração pelo `PUT`), do histórico, que depende do catálogo, e dos caminhos externos, que precisam de restrição antes de qualquer acesso não confiável;
  - um parâmetro sem uso removido e um teste renomeado.
- **Decisões do usuário:** sem `PATCH`; diretório vazio na falha de construção aceito (ADR 019); formatação do Ruff mantida.
- **Bancos temporários de 17/12** removidos depois de conferidos com os dumps (as evidências têm `SHA256SUMS`). Os bancos anteriores, o volume e as imagens foram mantidos.
- **Testes:** 741 passed + 12 skipped; Ruff com `api` e `worker` OK.
- **Versionamento:** commit, push e PR empilhado sobre o #22, com autorização.

**17/12/2026 — CONCLUÍDO, branch `feature/pipelines-declarativos`: pipelines declarativos** ([ADR 025](adr/025-declarative-pipeline-definitions.md), [plano](plans/2026-12-17-plan-declarative-pipelines.md), [log](log.md#2026-12-17)).

- **O `PipelineRecord` é a definição declarativa:** `steps` com `step_name`, `component` (união discriminada por `type`), `inputs` (`event.sensor_data` ou `<step>.<saída>`) e `depends_on` opcional. É validado inteiro antes de gravar: nomes, tipos das entradas, fontes, dependências, ciclos e tipo único do sensor.
- **Catálogo em duas metades:**
  - `mlops_workflows/pipelines/component_specs.py`: configuração e portas;
  - `worker/pipeline_factory.py`: `FACTORIES` e `build_pipeline`, com as saídas em `<dir>/<step>.<arquivo>` e independente da ordem de declaração.
- **Removidos:** `PipelineBuilder`, `BloodCellsPipelineBuilder`, `BloodCellsSettings`, `PIPELINE_SETTINGS` e `create_builder`.
- **Outras mudanças:**
  - `ExecutionRecord.pipeline` (cópia inteira), que recusa um `pipeline_id` ou um tipo de `sensor_data` divergentes;
  - `PUT` e `DELETE` da Pipeline API validam o registro completo, e não existe `PATCH`;
  - `YoloDetectorConfig` estrito, num módulo leve;
  - a Pipeline API não importa mais o OpenCV nem o ONNX;
  - regras de grafo em `pipeline/graph.py`.
- **Validação:**
  - 734 passed + 9 skipped com o YOLO real;
  - experimentos 332 + 1 skipped, e `experiments/e2e` com modelos reais 107 passed;
  - `real_mongo` + `real_broker` 9 passed;
  - Ruff OK (com `api`, `worker` e `experiments`);
  - teste manual com 7 pipelines e pelo Compose com 3, todos `succeeded`. As detecções do limiar padrão são idênticas às de 16/12; o limiar 0,5 dá 10.
- **Dados:** os bancos de teste `mlops_workflows_declarative_e2e` e `mlops_workflows_declarative_compose` foram usados e depois removidos (acima). O `mlops_workflows_e2e` (contêiner `mongo`, parado), o `mlops_workflows` (volume do Compose) e o volume foram mantidos. Os documentos antigos (com `config`) não validam mais e não foram descartados.

**16/12/2026 (tarde) — verificação real, Docker Compose e versionamento**, mesma branch ([ADR 024, Verificação](adr/024-separate-pipeline-and-execution-apis.md#verificação-16122026), [log](log.md#2026-12-16)):

- Teste manual com os processos locais (duas APIs, dois workers, RabbitMQ, Mongo, YOLO real): `succeeded`, 17 detecções. O Worker 2 só chamou a Execution API.
- Docker Compose 2.26.1 (pacote Debian, instalado pelo usuário): `config` válido, build, seis serviços de pé e o mesmo fluxo `succeeded`, com o `detections.json` idêntico. Nenhuma dependência de sistema faltou na imagem.
- Testes: 657 passed + 12 skipped; `real_model` + `real_mongo` + `real_broker` 12 passed; experimentos 332 + 1 skipped.
- Evidências fora do Git: `outputs/e2e/2026-12-16-split-apis-manual/` e `outputs/e2e/2026-12-16-split-apis-compose/`. O banco `mlops_workflows_e2e` (no contêiner `mongo`) e o volume `mlops-workflows_mongo-data` foram mantidos e podem ser removidos com autorização.
- Commit, push e PR empilhado sobre o #21.

**16/12/2026 — CONCLUÍDO, branch `feature/separa-apis`: Pipeline API e Execution API separadas** ([ADR 024](adr/024-separate-pipeline-and-execution-apis.md), [plano](plans/2026-12-16-plan-split-apis.md), [log](log.md#2026-12-16)).

- A API única virou dois serviços:
  - **Pipeline API:** `python -m api.pipelines`, porta 8001, coleção `pipelines`;
  - **Execution API:** `python -m api.executions`, porta 8002, coleção `executions`.

  Os dois têm o código comum em `api/common.py`. Endpoints, corpos e erros iguais aos de antes.
- **Workers:** o Worker 1 cria dois clientes (`--pipeline-api-url`, `--execution-api-url`), e o Worker 2 só o da Execution API. O `--api-url` saiu. As flags leem `PIPELINE_API_URL`, `EXECUTION_API_URL`, `RABBITMQ_URL` e `DATA_DIR`; nas APIs, `MONGODB_URL`, `MONGODB_DATABASE`, `API_HOST` e `API_PORT`. Os `Http*Repository`, os handlers, as filas e a construção dos pipelines não mudaram.
- **Docker:** `Dockerfile` único, `.dockerignore` e `docker-compose.yml` com 6 serviços ([implantação](references/deployment.md)).
- **Validação:**
  - suíte 657 passed + 12 skipped; experimentos 332 + 1 skipped;
  - Ruff com `api` e `worker` OK;
  - `real_mongo` + `real_broker`: 9 passed (autorizado).
  - Os itens que ficaram pendentes nessa etapa (`real_model`, teste manual e Compose) foram verificados à tarde (acima).

**15/12/2026:**

**15/12/2026 — verificação com serviços reais (sem commit), mesma branch:** `real_mongo` **5 passed** (`mongo:8`); teste manual de ponta a ponta com MongoDB, RabbitMQ, os dois workers e o YOLO real → `succeeded`, 17 detecções (15 RBC, 1 WBC, 1 Platelets). O exemplo de cadastro da [API](references/api.md#comandos) trocava os rótulos (`class_names` fora da ordem do modelo) e foi corrigido. Depois, a pedido do usuário: o `YoloDetector` recusa `class_names` diferente dos metadados ([ADR 023](adr/023-yolo-class-names-checked-against-metadata.md)); 643 passed + 12 skipped; 3 `real_model` passed. As evidências estão em `outputs/e2e/2026-12-15-two-workers-manual/` (fora do Git), e o banco `mlops_workflows_e2e` foi removido. A revisão da branch deixou 5 propostas no [log](log.md#2026-12-15). Antes do commit, por decisão do usuário:
- feitas as propostas 1 (teste dos mapas) e 2 (endpoints `def`);
- as propostas 3 a 5 ficaram como limitações;
- acrescentado o teste do Worker 2 com `class_names` errado.

Resultado: 645 passed + 12 skipped; `real_mongo` 5, `real_broker` 4 e `real_model` 3 passed; teste manual repetido OK. Commit, push e PR empilhado sobre o #20 foram autorizados se tudo passasse. A alteração do `CLAUDE.md` fica fora do commit.

15/12/2026: **PR #14 — `rc` integrada na `docs/playbook-experimentos`** para resolver o conflito apontado na revisão:
- merge com commit, sem rebase nem force push;
- nos conflitos de `handoff`, `log`, `status` e `provenance`, valeu a versão da `rc`, com as contribuições do PR reaplicadas;
- o aviso do playbook sobre o código ausente dos experimentos foi atualizado.

Veja o [log](log.md#2026-12-15). O trabalho mais recente (#15 a #21) está nas branches empilhadas, não nesta.

**14/12/2026 — CONCLUÍDO (não commitado), branch `feature/dois-workers-api`:** nova arquitetura do líder ([ADR 022](adr/022-two-workers-crud-api.md), [plano](plans/2026-12-14-plan-two-workers-api.md), [log](log.md#2026-12-14)).

- Worker 1 (preparação): evento da fila `events` → cadastro pela API → registro `queued` → `execution_id` na fila `executions`, com confirmação.
- Worker 2 (execução): o `ExecutionHandler` de antes, com o builder criado da cópia da configuração e sem fila de resultados.
- API FastAPI só de CRUD (`api/`); repositórios MongoDB; workers acessam os dados só pela API (`HttpExecutionRepository`).
- `domain.py`, `InMemoryPipelineRepository`, catálogo local, `ResultPublisher` e `worker/__main__.py` removidos; `PipelineRepository` agora guarda o cadastro (`PipelineRecord`).
- Validação: 634 passed + 11 skipped; experimentos 332 + 1 skipped; 4 `real_broker` passed (RabbitMQ 4.4.1); Ruff com `worker` e `api` OK; **`real_mongo` não executado** (sem MongoDB).

**10/12/2026 — CONCLUÍDO (não commitado), branch `feature/definicao-execucao` (criada da `feature/evento-entrada`, `ae96e4d`, com autorização):** itens 6, 8 e 7 do roteiro de melhorias aprovado pelo usuário ([log](log.md#2026-12-10)).

- **Decisões do usuário:**
  - saídas com fonte única no componente;
  - diretório `<raiz>/<shop>/<sensor>/<execution_id>`;
  - `Component` ganha `input_types`/`output_artifacts`;
  - `ObjectDetectionComponent.prepare()` devolve `ImageContent`;
  - `ArtifactReference` `frozen`;
  - `PipelineRepository.get_by_id() -> PipelineBuilder`;
  - `Pipeline.inputs`.
- **Item 6 ([ADR 017](adr/017-declared-component-contract.md)):** Pydantic nos 5 componentes e no `DetectionReference`; `Component.validate_inputs`.
- **Item 8 ([ADR 018](adr/018-data-flow-validated-on-construction.md)):** `Step.output_artifacts` lido do componente; entradas conferidas na criação; `Pipeline.inputs` e regras de fluxo; referências imutáveis.
- **Item 7 ([ADR 019](adr/019-pipeline-definition-and-execution.md)):** `mlops_workflows/execution/` (`Execution`, `PipelineBuilder`); [definição e execução](references/execution.md).
- **Validação:**
  - linha de base 476 + 2 skipped → **535 passed + 2 skipped**;
  - experimentos 332 + 1 skipped;
  - Ruff (inclusive `experiments`) e `okf_lint` OK.
  - teste com o YOLO real (`-m real_model`, autorizado): 2 passed, 535 deselected.

09/12/2026: **nova apresentação para o time**, fora do Git, em `/home/visioer/Projetos/apresentacao-mlops-workflows-2026-12/`. Não versionar nem publicar.
- O material tem slides HTML locais, o roteiro em `demo/roteiro-apresentacao.md` e a demo ao vivo `demo/executar_pipeline.py`. A demo roda o pipeline detect → visualize + count pelo `WorkflowRunner`, com o YOLO real, em 5 imagens (00236, 00031, 00065, 00068 e 00135).
- Os resultados reais do ensaio estão em `resultados/`, com `SHA256SUMS`.
- A demo precisa de uma branch com o PR #16.
- Nenhum código do pacote foi alterado. A apresentação de 02/12/2026 foi preservada.
- **Divergência pendente:** a tabela do [status](references/status.md) ainda lista PRs que a ref local `origin/rc` mostra como mesclados (#6 a #11).

Veja o [log](log.md#2026-12-09).

07/12/2026 (tarde): **VISRES-303 — `Event`.** O modelo saiu de `domain.py` para `mlops_workflows/event/event.py`, só como modelo de dados. Os identificadores passaram a `Field(pattern=r"\S")` (decisão do usuário), e `sensor_data` passou a `InstanceOf[ArtifactReference]`, porque um `dict` gerava `TypeError` cru (bug encontrado pelos testes novos). Os quatro campos e os tipos aceitos não mudaram. A padronização foi registrada como atualização do [ADR 014](adr/014-pydantic-pipeline-layer.md#atualização-de-07122026-visres-303-event), sem ADR novo. Foram 28 testes; suíte 476 passed + 2 skipped. Versionada na `feature/evento-entrada`, em PR empilhado sobre o #17. Não há testes de integração, porque o `Event` ainda não colabora com nada; eles entram com a VISRES-306/310. Veja o [log](log.md#2026-12-07) e o [evento de entrada](references/event.md).

07/12/2026: **auditoria das instruções dos agentes.** O `CLAUDE.md` (seção "Verificação") e o `docs/CLAUDE.md` (seção "Validação") passaram a mandar usar os comandos equivalentes do `CLAUDE.local.md` quando o ambiente os definir, com a mesma cobertura, inclusive o Ruff de `experiments/` (que passou: 31 arquivos). Esta página, o [status](references/status.md), a [suíte de testes](references/test-suite.md) e o [plano](plans/2026-12-04-plan-integration-tests.md) deixaram de dizer que o R1 está sem commit. Veja o [log](log.md#2026-12-07).

04/12/2026: **reclassificação R1.** Foram movidos 30 casos de `tests/unit/artifacts/` para `tests/integration/artifacts/`, com o corpo idêntico (conferido pela árvore sintática) e o total inalterado (450). As fixtures do relatório e a `detections` foram para `tests/conftest.py`, sem `autouse`. Suíte: 448 passed + 2 skipped; 450 passed com o YOLO real; experimentos: 332 + 1 skipped; ruff, okf_lint e `git diff --check` OK. **Sem commit; aguardando a revisão do usuário.** Detalhes na [suíte de testes](references/test-suite.md#resultados-verificados-em-04122026-reclassificação-r1).

04/12/2026 (manhã): **testes de integração do fluxo pelo `WorkflowRunner`** ([plano aprovado](plans/2026-12-04-plan-integration-tests.md)). Foram 14 testes novos (T1–T12), com o `conftest.py` compartilhado do runner e o marcador `real_model`, aplicado também ao teste existente do detector. Resultados: suíte 448 passed + 2 skipped; com o YOLO real (`--offline --no-sync`), `-m real_model` deu 2 passed, e a suíte inteira, 450 passed; experimentos 332 + 1 skipped; ruff, okf_lint e `git diff --check` OK. Os problemas arquiteturais A1–A5 foram registrados, sem resolver. Aprovado e commitado em `cd7ef1e`. Veja o [log](log.md#2026-12-04).

04/12/2026: **migração definitiva para `Step.execute()` + `WorkflowRunner`** ([ADR 016](adr/016-step-execution-and-workflow-runner.md)), depois do [experimento](reports/2026-12-04-step-execution-experiment.md) aprovado pelo usuário. Antes, com autorização, a documentação de 02/12/2026 foi separada no commit `f75fdfb` (`docs/visao-arquitetura`), com backup verificado por `SHA256SUMS`. Resultados: suíte 435 passed + 1 skipped; 436 passed com o YOLO ONNX real em CPU (só no teste do detector); fluxo completo com o YOLO real pelo `WorkflowRunner` num script fora do repositório, com os arquivos idênticos aos da demonstração de 02/12/2026; os diagramas Mermaid alterados não foram renderizados (sem ferramenta no ambiente); experimentos 332 + 1 skipped; ruff e okf_lint OK. Commitada em `e17aa11` e publicada no PR #16 (a documentação de 02/12/2026, no PR #15). Veja o [log](log.md#2026-12-04).

02/12/2026 (tarde): **diagramas renderizados com o Mermaid CLI e revisados**, e material da apresentação preparado fora do Git em `/home/visioer/Projetos/apresentacao-mlops-workflows/` (diagramas, resultados reais, script e roteiro). Veja o [log](log.md#2026-12-02).

02/12/2026: **visão geral da arquitetura para apresentação ao time** ([diagrama](diagrams/architecture-overview.md)). Só documentação, sem commit:
- dois diagramas principais e o da demonstração manual (YOLO real executado: 17 detecções), roteiro de apresentação, evolução por commits e PRs;
- quatro decisões pendentes registradas em [riscos](references/risks-and-open-questions.md#perguntas-pendentes);
- divergências apontadas na página.

Veja o [log](log.md#2026-12-02).

01/12/2026 (tarde): **playbook [criar um experimento](playbooks/create-experiment.md)** e **`.gitignore` para dado pesado** (PR #14; só documentação e `.gitignore`).

01/12/2026 (noite): **versionamento autorizado e executado.** PR #12 com três commits novos (processo, código e documentação da VISRES-305) e `feature/selecao-etapas` com dois commits da VISRES-308 e PR novo empilhado. Cada estado foi validado numa cópia isolada antes do commit. Veja o [log](log.md#2026-12-01).

01/12/2026 (noite): **revisão final das camadas Pipeline e StepSelector.** Itens 8–11 do ADR 015 confirmados (item 9 corrigido: contar não basta), [diagrama da arquitetura atual](diagrams/pipeline-architecture.md), `contracts.md` com `Step`/`Pipeline`, teste de ramos independentes, conferência do Git no `CLAUDE.md` e no playbook. 432 passed, 1 skipped. Veja o [log](log.md#2026-12-01).

01/12/2026 (tarde): **Pipeline sem etapa de finalização** ([ADR 015](adr/015-terminal-steps-without-finalization.md)). `finalization`, `all_steps` e as duas regras de finalização foram removidos, e o `StepSelector` passou a usar `pipeline.steps`. A regra de conclusão (todas as etapas concluídas, acompanhada pelo `WorkflowRunner`) ficou na docstring. No pipeline de exemplo, `visualize` e `count` são etapas terminais. 431 passed, 1 skipped. Veja o [log](log.md#2026-12-01).

01/12/2026: **Pydantic na camada de pipeline** ([ADR 014](adr/014-pydantic-pipeline-layer.md)). `Step` e `Pipeline` passaram a `BaseModel` estrito e imutável, com `InstanceOf` nos campos de modelos. O `StepSelector` passou a usar `@validate_call`. `InvalidPipelineError` foi removido. 429 passed, 1 skipped. Veja o [log](log.md#2026-12-01).

30/11/2026: **VISRES-308 — `StepSelector`** em `mlops_workflows/step_selector/` ([seleção de etapas](references/step-selector.md), [ADR 013](adr/013-step-selection.md)). Seleção sem estado, por `step_name`, na ordem de `all_steps`; etapas recebidas comparadas por identidade; `started_steps` cumulativo; `InvalidExecutionStateError` para andamento inconsistente e `TypeError` para tipos errados (inclusive listas). 30 testes; 424 passed + 1 skipped. Não commitado. Veja o [log](log.md#2026-11-30).

27/11/2026: **VISRES-305 versionada** e aberta como PR #12, empilhado sobre o #8; 394 passed, 1 skipped na nova base. Veja o [log](log.md#2026-11-27).

27/11/2026: **divisão do PR #4 publicada.** Push das sete branches, PRs empilhados #5–#11 abertos (nenhum mesclado), bases, commits e árvore conferidos, e só então o PR #4 foi fechado sem merge, com comentário e a branch preservada. Comentário na VISRES-337 com o link do #8. Detalhes no [log](log.md#2026-11-27).

26/11/2026: **VISRES-305 — `Step` e `Pipeline`** em `mlops_workflows/pipeline/` ([pipeline](references/pipeline.md), [ADR 012](adr/012-pipeline-structure-validation.md)). Estruturas imutáveis, dependências por identificador, finalização num campo próprio e validação na criação. O pipeline de exemplo (detecção → visualização + contagem → finalização) só é construído e validado, num teste. Nenhum componente foi alterado. O código novo não executa modelos; a verificação com ONNX (391 passed) rodou o teste de integração do YOLO já existente, que faz uma inferência real em CPU. Decisões 8–11 e a imutabilidade só da estrutura aprovadas em 26/11/2026; ADR 012 aceito.

23/11/2026: **VISRES-337 — `ClassCountingComponent`** e artefato `ClassCount` ([contagem](references/component-class-counting.md), [artefato](references/artifact-class-count.md), [ADR 011](adr/011-class-counting-component.md)). Modos genérico (`None`) e restrito (lista; `[]` conta nada), zeros, exclusões à parte, sem filtro de confiança e sem normalizar nomes. 48 testes novos; nenhum modelo executado. Revisada e aprovada pelo usuário (ADR 011 aceito) e versionada no PR #4 no mesmo dia.

19/11/2026 (tarde): **testes de `DetectionContent`** (+17) e **fixtures compartilhadas do relatório** em `tests/unit/artifacts/report/conftest.py`; 309 passed, 1 skipped; commit enviado ao PR #4.

19/11/2026 (depois do PR #4): **testes de artefatos separados em content e reference**, espelhando o código (convenção na [suíte de testes](references/test-suite.md)); 292 passed, 1 skipped; commit enviado ao PR #4.

19/11/2026: **relatório técnico resumido** para a liderança ([resumo](reports/2026-11-19-local-multimodal-detection-summary.md)). Só documentação; nenhum código alterado, nenhum modelo executado. Depois, no mesmo dia e com autorização, o trabalho foi commitado em 12 commits, enviado e aberto como PR; o link do relatório foi comentado na VISRES-331 do Jira.

Tarefa anterior: avaliação do Qwen3-VL no BCCD, 20 imagens (18/11/2026, noite; seção 9). Antes, 18/11/2026: **reorganização da documentação** no padrão OKF do `new-visio-research-models` ([plano](plans/2026-11-18-plan-docs-restructure.md), [ADR 007](adr/007-okf-documentation-structure.md), [log](log.md)).
- Bundle movido para `docs/`; 30 documentos convertidos por script (frontmatter e links), mais o `architecture/adr.md` incorporado à mão no ADR 001, o `mirage-poc.md` incorporado e removido, o `index.md` reescrito e os 4 arquivos versionados (ADR e 3 diagramas) migrados sem alterar o texto.
- Novos: `docs/CLAUDE.md`, índices por pasta, diretrizes, invariantes, mecanismos transitórios, ADRs 002–007, 4 playbooks, plano da reorganização.
- `mirage-poc.md` incorporado em [MIRAGE](references/mirage.md) e removido.
- Fora de `docs/`: `CLAUDE.md` da raiz, `experiments/mirage/README.md`, `scripts/okf_lint.py`, `tests/unit/scripts/test_okf_lint.py`.
- Nenhum código funcional alterado; nada commitado.

Tarefa anterior (17/11/2026): avaliador offline `experiments/mirage/evaluate_detections.py` ([avaliador](references/mirage-evaluation.md)).

## 7. Decisões técnicas recentes

Veja o [log](log.md) para o histórico completo.

- **Pipelines declarativos (17/12/2026, [ADR 025](adr/025-declarative-pipeline-definitions.md), aprovado pelo usuário):**
  - o `PipelineRecord` é a definição: etapas, componente tipado e conexões por nome, com `depends_on` opcional;
  - catálogo em duas metades: specs leves e `FACTORIES` no Worker 2;
  - `build_pipeline` genérico, com saídas em `<dir>/<step>.<arquivo>`;
  - `YoloDetectorConfig` estrito;
  - regras de grafo em `graph.py`.

  Ressalvas do usuário: não descartar dados do Mongo; generalidade sem código Python; ordem de declaração livre; validação do registro completo; `pipeline_id` do evento igual ao da cópia; YOLO sem regressões. Fora do escopo: cache de modelos, versionamento, execução paralela, `PATCH` e `GET /components`.
- Prova de conceito do MIRAGE em `experiments/mirage/`, isolada do pacote e com ambiente próprio.
- O VQA é **etapa experimental**; o objetivo continua sendo detecções estruturadas.
- **Nunca inventar** coordenadas, classes ou confiança para preencher `DetectionContent`.
- Separar explicitamente duas coisas: (a) respostas textuais multimodais; (b) detecção orientada por texto, com coordenadas.
- Documentação contínua obrigatória (regra do líder, 17/11/2026): veja `CLAUDE.md`.
- **Estrutura da documentação (18/11/2026, D1–D6):** `docs/` no padrão OKF do `new-visio-research-models`; `handoff.md` na raiz; autoria `human:iago.pirone`; `evidence_basis` local; validador só com biblioteca padrão. Veja [ADR 007](adr/007-okf-documentation-structure.md).
- **Modo de trabalho (18/11/2026):** planejar → executar → validar → atualizar a documentação; analisar o contexto e apresentar o plano antes de executar.
- **Execução pelo `Step` e coordenação pelo `WorkflowRunner` (04/12/2026, [ADR 016](adr/016-step-execution-and-workflow-runner.md)):**
  - o `Step` executa o próprio componente e confere as saídas, que precisam ter o mesmo tipo, `name` e `location`, na mesma ordem e quantidade;
  - o runner é sequencial, para na primeira falha, guarda o andamento local por nome e confere a conclusão;
  - `run(pipeline)` não recebe o `Event`;
  - o `StepSelector` e o `ComponentExecutor` foram removidos. O ADR 016 substitui o ADR 013 e atualiza os ADRs 001, 012, 014 e 015.
- **Etapas terminais (01/12/2026, [ADR 015](adr/015-terminal-steps-without-finalization.md)):** nenhuma etapa especial; uma ou várias etapas terminais; ordem de declaração livre; o retorno vazio do seletor não indica conclusão, e quem acompanha a conclusão é o `WorkflowRunner`.
- **Pydantic na camada de pipeline (01/12/2026, [ADR 014](adr/014-pydantic-pipeline-layer.md)):** os tipos são validados pelo Pydantic; erros de tipo e de estrutura levantam `ValidationError`; `InvalidPipelineError` foi removido; o `StepSelector` usa `validate_call`; `InstanceOf` impede que um `dict` vire modelo. Isso substitui os itens 9 e 11 do ADR 012 e o item 10 do ADR 013.
- **Seleção de etapas (30/11/2026, [ADR 013](adr/013-step-selection.md)):** identidade (`is`) com as instâncias do pipeline, com a limitação para execução distribuída documentada; fixtures locais nos testes; `TypeError` também para as listas de andamento.
- **Parser (aprovado):**
  - `conf: null` quando não há confiança;
  - rejeição total da resposta se algum item for inválido, sem arquivo parcial;
  - só JSON puro, sem extrair de texto livre ou Markdown;
  - um `conf`/`confidence` escrito pelo modelo é rejeitado;
  - a convenção de coordenadas é obrigatória no construtor.

## 8. Problemas e limitações conhecidos

- **MIRAGE:**
  - **Nunca foi executado.** Gerar bounding boxes confiáveis com ele é **hipótese experimental**.
  - A saída é só texto, e o modelo não dá confiança de detecção.
  - Precisa de CUDA, Python ≤ 3.11, `pydantic<2` e `torch 2.1.2`, que são incompatíveis com o ambiente principal.
  - Os pesos ocupam cerca de 18,4 GB.
  - Veja [MIRAGE](references/mirage.md).
- **Hardware local:**
  - Não há GPU NVIDIA (só Intel Iris Xe).
  - 15 GB de RAM, 12 núcleos.
- **Avaliador:**
  - correspondência ótima um-para-um desde 18/11/2026 ([ADR 010](adr/010-optimal-bipartite-matching.md));
  - classe comparada por igualdade exata;
  - avaliação sem classe (localização) e matriz de confusão disponíveis desde 18/11/2026;
  - sem AP/mAP;
  - usado com dados reais pela primeira vez na avaliação do BCCD (18/11/2026).
- **`run_poc.py`:**
  - sem `timeout` nem saída progressiva;
  - recusa JPEG com rotação EXIF e WebP;
  - a instalação oficial do MIRAGE nunca foi testada.
- **Parser:**
  - P4–P7 só documentados (BOM, caixas microscópicas, duplicatas, `except` redundante);
  - a convenção de coordenadas do MIRAGE é **hipótese** (`normalized_padded_square` provável, não comprovada);
  - o formato de colchetes do treino não é aceito;
  - validade estrutural ≠ precisão espacial.
- **Validador da documentação:** não é parser YAML completo (lê só os campos que verifica); a conformidade com o `okf-lint.py` oficial **não foi verificada** (ferramenta ausente nesta máquina).
- **Formatação:** o `ruff format --check` (via `ruff_files`, veja `CLAUDE.md`) também verifica blocos de código Python dentro dos `.md`. Escreva exemplos já formatados.
- `examples/demo_detection.py` desenha as caixas por conta própria, repetindo o que o visualizador faz. Não foi alterado.
- `domain.py` foi removido em 14/12/2026. O `PipelineRepository` (cadastro) está em `mlops_workflows/repositories/`, e o `Event` em `mlops_workflows/event/`.
- **ADR 025 (17/12/2026):**
  - nomes das saídas novos (`detect.detections.json` etc.);
  - uma falha na construção deixa o diretório da execução vazio;
  - specs sem versão;
  - a cópia não cobre o arquivo do modelo;
  - sem entradas fixas;
  - os documentos antigos no Mongo não validam mais: um só quebra o `GET /pipelines`, e a migração é pelo `PUT`;
  - o histórico de execuções depende do catálogo atual;
  - os caminhos externos (`model_path` e a imagem do evento) não são restringidos;
  - limite de 20 etapas, sem garantia de memória no Worker 2.
- **ADR 024 (16/12/2026):**
  - o mesmo MongoDB e o mesmo banco servem às duas APIs;
  - a Execution API ainda importa o OpenCV;
  - no Compose, os caminhos do cadastro e do evento são os de dentro do contêiner;
  - a imagem roda como root, então as saídas no volume do host ficam com dono root;
  - no contêiner, as datas ficam em UTC.
- **ADR 023 (15/12/2026):** a API aceita um cadastro com `class_names` errado (201); o erro só aparece na execução, que termina `failed`.
- **Limitações do ADR 022 (14/12/2026):**
  - um registro pode ficar `queued` sem publicação se o Worker 1 cair entre as duas operações;
  - a perda da resposta do `try_start` deixa a execução `running`;
  - o modelo ONNX é carregado a cada execução;
  - a API não tem autenticação.
- **Limitações do ADR 016** (situação em 10/12/2026):
  - a conferência das saídas acontece depois da escrita; agora só pega um componente que grava fora do que declara;
  - não há *rollback* depois de uma falha, e o diretório de uma `Execution` que falhou não é limpo;
  - execução distribuída e concorrente estão **fora do escopo**;
  - **resolvidas em 10/12/2026:** referências mutáveis, passagem não conferida e caminhos fixos ([ADR 018](adr/018-data-flow-validated-on-construction.md), [ADR 019](adr/019-pipeline-definition-and-execution.md)).
  - **Nova limitação:** os caminhos são comparados como texto (`a.json` ≠ `./a.json`).

  Veja [WorkflowRunner](references/workflow-runner.md).
- **Problemas arquiteturais registrados pelos testes de integração (04/12/2026).** A1, A2, a passagem não conferida, os caminhos fixos, o `prepare` com `np.ndarray` e o `isinstance` foram resolvidos em 10/12/2026 (ADRs 017–019); continuam a falta de *rollback* e de ferramenta de cobertura. Registro original:
  - A1: o `Pipeline` não confere a ordem nem o tipo das entradas contra o componente; o erro só aparece na execução, depois de etapas anteriores gravarem;
  - A2: a mesma instância de componente em duas etapas grava no mesmo `output_reference`, e o erro só é detectado depois da escrita;
  - A3 a A5: passagem não conferida, caminhos fixos e falta de *rollback* (já existiam), `prepare` do detector com `np.ndarray` e `isinstance` nos componentes, e nenhuma ferramenta de cobertura.

  Veja o [plano](plans/2026-12-04-plan-integration-tests.md#7-problemas-arquiteturais-registrados-não-resolvidos).

## 9. Próxima ação concreta

**Agora (17/12/2026):** a `feature/pipelines-declarativos` está no PR #23, empilhado sobre o #22. As correções da auditoria de testes já estão nele. Só com autorização:
1. revisão dos PRs na ordem #21 → #22 → PR da `feature/pipelines-declarativos`, sem merge;
2. descartar ou recadastrar (com `PUT`) os documentos no formato antigo: banco `mlops_workflows_e2e` e banco `mlops_workflows` no volume `mlops-workflows_mongo-data`;
3. **antes de qualquer acesso não confiável:** restringir o `model_path` e o caminho da imagem do evento a pastas configuradas, e acrescentar autenticação;
4. pendências registradas no ADR 025: specs sem versão (o histórico depende do catálogo), modelo aberto a cada execução (limite de 20 etapas sem garantia de memória), sem entradas fixas e diretório vazio quando a construção falha;
5. lacunas baixas da auditoria de testes, que não foram implementadas por decisão do usuário: `worker/submit.py`, `examples/demo_detection.py`, consumidor do RabbitMQ (só no `real_broker`) e Compose (só manual).

**Antes (16/12/2026):**

**Agora (16/12/2026):** a separação das APIs foi verificada com os serviços reais e pelo Docker Compose, e está no PR empilhado sobre o #21. Próximos passos, só com autorização:
1. revisão dos PRs na ordem #20 → #21 → PR da `feature/separa-apis`. Nenhum merge sem autorização;
2. pendências registradas: imagem rodando como root (saídas com dono root no volume) e datas em UTC no contêiner;
3. **a generalização da construção dos pipelines está em discussão arquitetural com o usuário.** Não implementar antes de um plano aprovado.

**Antes (15/12/2026):**

**Agora (14/12/2026):** os dois workers, a API CRUD e o MongoDB estão implementados na `feature/dois-workers-api` (criada a partir da `feature/worker`, `323e75d`), **sem commit** ([ADR 022](adr/022-two-workers-crud-api.md), [worker](references/worker.md), [API](references/api.md)). Testes: 634 passed + 11 skipped; 4 `real_broker` passed; **15/12/2026:** 5 `real_mongo` passed e teste manual de ponta a ponta com o YOLO real OK. Próximos passos, com autorização:
1. ~~MongoDB real, teste manual, conferência de `class_names` e propostas 1 e 2~~ feitos em 15/12/2026. Viraram limitações registradas: o 409 para qualquer `ValueError`, o `PreparationHandler` dependendo de classe concreta e a importação do `onnxruntime` pela API;
2. commit, push e PR empilhado sobre o #20 (autorizados em 15/12/2026); depois, revisão do PR. Nenhum merge sem autorização;
3. a VISRES-376 (API) e a VISRES-306 (Banco) ficam cobertas por esta branch; status no Jira não alterado.

A alteração do usuário no `CLAUDE.md` (pré-existente, não commitada) veio junto para a branch nova, sem ser tocada.

**Antes (11/12/2026):** Worker implementado na `feature/worker` (criada a partir da `feature/definicao-execucao` em `6a389c0`), com commit, push e PR empilhado sobre o #19 autorizados em 11/12/2026, e comentário com o link do PR na VISRES-310 (status no Jira não alterado); ADRs 020 e 021 e [worker](references/worker.md). Testes: 596 passed, 3 skipped. Próximos passos, com autorização:
1. revisão do PR da `feature/worker` (nenhum merge sem autorização);
2. ~~rodar o teste `real_broker`~~ feito em 11/12/2026: RabbitMQ 4.4.1 em Docker (contêiner `rabbitmq`, reinicia sozinho), 3 testes `real_broker` aprovados e `x-delivery-limit: 3` medido em 4 entregas. Para rodar de novo, é preciso sair do sandbox, com autorização. Migrar do `BlockingConnection` (obsoleto) para `pika.Connection` fica como tarefa futura;
3. depois, a tarefa do Banco de Dados (VISRES-306), implementando as mesmas interfaces com MongoDB.

Os comandos canônicos do `CLAUDE.local.md` não incluem a pasta `worker/` no Ruff; nesta tarefa o Ruff rodou com `worker` acrescentado.

**Antes (10/12/2026, noite):** Worker (VISRES-310), Banco de Dados (VISRES-306) e API (VISRES-376) planejados no Jira; detalhes no [plano](plans/2026-12-10-plan-worker-api-database.md). Decisão do usuário, seguindo o líder: **começar pelo Worker**, com repositórios locais. O plano de implementação do Worker está em elaboração e precisa de aprovação antes do código; dependências novas (FastAPI, Mongo, RabbitMQ) exigem aprovação.

**Agora (10/12/2026):** o usuário revisa os itens 6, 8 e 7, sem commit, na `feature/definicao-execucao`. Pendências, só com autorização:
1. revisão do PR da `feature/definicao-execucao` (empilhado sobre o da `feature/evento-entrada`);
2. ajustar a demo da apresentação de 09/12 (fora do repositório) ao novo contrato;
3. próximos itens do roteiro, na ordem 4, 3, 5, 1, 2, cada um começando por um plano.

**Agora (07/12/2026, tarde):** os PRs #15, #16, #17 e o da VISRES-303 aguardam revisão, nessa ordem de empilhamento. Nenhum merge sem autorização. Próximas tarefas sugeridas: 306 (`PipelineRepository`), 304 e 310 (`PipelineSelector`), cada uma começando por um plano.

**Antes (07/12/2026):** enviar ao `origin` os dois commits de 07/12/2026 e conferir o PR da `test/integracao-workflow` (feito: PR #17). O R2 continua sem aprovação e, se for retomado, começa por um plano. Os PRs #15 e #16 aguardam revisão.

**Situação anterior (04/12/2026):** o usuário revisa a reclassificação R1, que está **sem commit** na `test/integracao-workflow`. Os testes T1–T12 já estão no commit `cd7ef1e`. Depois, só com autorização:
1. commit 2: a reclassificação R1 e a documentação dela;
2. push e PR empilhado sobre a `feature/workflow-runner` (PR #16).

A migração do ADR 016 (`e17aa11`, PR #16) e a documentação de 02/12/2026 (`f75fdfb`, PR #15) já estão publicadas.

Cuidados nos commits:
- os hooks do pre-commit rodam a suíte no working tree, e o `test_real_docs_bundle_is_valid` valida o `docs/` real;
- **não desativar hooks**;
- opcional, sob autorização: registrar em `.claude/permissions-notes.md` que aprovar o plano por texto não tira a sessão do modo Plan.

**Agora (02/12/2026):** o usuário revisa a [visão geral da arquitetura](diagrams/architecture-overview.md) antes de qualquer publicação ou versionamento. Pendências:
- **Não publicar** a página privada sem pedido.
- **Não commitar** sem autorização. A branch é a `feature/selecao-etapas`; um commit aqui entraria no PR #13. Onde versionar essa documentação é decisão do usuário.
- **Conferir a renderização do Mermaid no GitHub.** Localmente, ela foi conferida com o Mermaid CLI 11.12.0.
- **Material da apresentação (local, fora do Git):** `/home/visioer/Projetos/apresentacao-mlops-workflows/`. O roteiro está em `demo/roteiro-apresentacao.md`. Não versionar nem publicar.
- **Levar as quatro decisões pendentes ao time.**

Os PRs #12 e #13 continuam aguardando revisão, como abaixo.

**Agora (01/12/2026):** o PR #12 (VISRES-305) e o PR da VISRES-308 aguardam revisão, na ordem #8 → #12 → PR da 308. Nenhum merge sem autorização. Só com autorização: registrar o número do PR da 308 num commit de documentação e comentar nas tarefas do Jira.

Situação anterior (01/12/2026, noite): divisão em processo, A1, A2, B1 e B2 aprovada e executada; detalhes no [log](log.md#2026-12-01).

Situação anterior (01/12/2026, manhã): revisar a migração da camada de pipeline para Pydantic (ADR 014) junto com a VISRES-308. Decidir se ela entra no PR da VISRES-308 ou num commit próprio, porque remove um arquivo do PR #12. Só com autorização: commit e push.

Situação anterior (30/11/2026): revisar a VISRES-308 na branch `feature/selecao-etapas` (não commitada). Depois, só com autorização: commit, push e PR empilhado sobre o #12, e comentário na VISRES-308 do Jira.

Situação anterior (27/11/2026): PRs #5–#12 aguardam revisão, na ordem #5 → #6 → #7 → #8 → #12 e, em paralelo, #9 → #10 → #11. Nada a fazer até o retorno da revisão; nenhum merge sem autorização. O conector Atlassian continua no endpoint V1, obsoleto.

Situação anterior (26/11/2026): a arquitetura e o ADR 012 foram aprovados; o ajuste final (tipos de `component` e dos artefatos no `Step`) foi feito e aguarda a confirmação do usuário. Depois disso, só com autorização: commit, push e PR da VISRES-305. Só com autorização: commit na `feature/organizar-pipeline`, push e PR empilhado sobre o #4. O ADR 012 passa a Aceito depois da aprovação.

Situação anterior (23/11/2026):

**Agora (23/11/2026):** VISRES-337 encerrada e no PR #4. Próximo passo: aguardar o usuário. A VISRES-305 só começa com o pedido dele, por um plano. Os critérios da VISRES-337 já foram conferidos no Jira. O conector Atlassian usa o endpoint V1, obsoleto, que será removido em 01/03/2027; é preciso reconectá-lo pelo endpoint V2.

Histórico da frente anterior:

**Onde paramos (18/11/2026, noite):**

- **Prioridade atual, do líder:** modelos multimodais **locais** alternativos ao MIRAGE, que rodem nesta máquina (i5-1235U, 15 GiB, Iris Xe). Começamos pelo Florence-2-base-ft; o próximo é o Qwen3-VL-2B-Instruct quantizado.
- **Florence-2-base-ft: executado de verdade em CPU float32** ([relatório](reports/2026-11-18-florence2-cpu-poc.md), [referência](references/florence2.md)):
  - ambiente isolado em `experiments/florence2/.venv`; modelo local, revisão `f6c1a258…`, código remoto revisado;
  - contornos de compatibilidade com o `transformers` 4.55.4: `eager` e `use_cache=False`;
  - 1,7 GiB de pico e 8 a 12 s por tarefa;
  - localiza o glóbulo branco, mas dá a mesma caixa para "red" e "white blood cells"; o `<OD>` rotula a imagem inteira como "jellyfish".
  - Saídas em `experiments/florence2/outputs/2026-11-18-cpu-fp32/` (fora do Git, com `SHA256SUMS`).
- **Qwen3-VL-2B-Instruct Q4_K_M: executado de verdade em CPU com llama.cpp `b12119`** ([relatório](reports/2026-11-18-qwen3vl-cpu-poc.md), [referência](references/qwen3vl.md)):
  - teto de memória de 3,5 GiB, sem swap; pico de 2,95 GiB;
  - coordenadas relativas 0–1000 verificadas;
  - o glóbulo branco é localizado, mas os rótulos são trocados e as respostas longas degeneram.
  - Saídas em `experiments/qwen3vl/outputs/2026-11-18-cpu-q4km/`.
  - **1024 tokens testado** (18/11/2026, noite): o aviso some e o pico do cgroup vai a 3,21 GiB, sem melhora observável na localização de células individuais; veja a atualização no relatório.
  - **`official_sampling` testado** ("red blood cell" e combinado): JSON válido e completo, sem repetição, sem custo extra de memória; plaquetas ainda ausentes; uma semente só.
  - **Os 4 prompts com `official_sampling` concluídos:** "white" correto; "platelet" → *"There are none."* (inválido e falso). Comparação consolidada no relatório.
  - **Avaliação no BCCD: Fase 1 concluída** (Q1–Q5 aprovadas): pareamento ótimo ([ADR 010](adr/010-optimal-bipartite-matching.md)), relatório estendido, driver do Qwen, BCCD baixado (`experiments/e2e/data/`), seleção de 20 imagens congelada e manifesto validado em `outputs/e2e/2026-11-18-qwen3vl-bccd/`.
  - **Piloto (2 imagens) concluído sem falhas:** relatório verificado em `outputs/e2e/2026-11-18-qwen3vl-bccd/pilot/report/report.json`; resultados em [relatório do piloto](reports/2026-11-18-qwen3vl-bccd-pilot.md).
  - **Proveniência do YOLO v0:** commit inicial `b37eca2`; o autor declara treino só no seed (91 imagens, 70/15/15); as 20 imagens avaliadas estão no `stream`. **Risco de vazamento baixo, ausência não comprovada.**
  - **Avaliação das 20 imagens concluída** ([relatório](reports/2026-11-18-qwen3vl-bccd-evaluation.md)):
    - Qwen A: P 0,31 / R 0,29 (WBC R 0,95; plaquetas 0);
    - YOLO: P 0,76 / R 0,73;
    - E8: inconclusivo; ~35 s por imagem (só A) e ≤ 2,9 GiB.
  - **Relatório resumido para o líder (19/11/2026):** [resumo](reports/2026-11-19-local-multimodal-detection-summary.md), sem novas execuções nem métricas recalculadas.
  - **Próxima ação:** aguardar a revisão do resumo pelo usuário. Nenhuma execução pendente. Sem `combined` nem outras sementes. A execução interrompida (`INTERRUPTED-not-authorized`) segue fora da comparação.
- **Aguardando o usuário:**
  - avaliar o resultado;
  - decidir se testa o Florence-2 com outro `transformers` (cache KV) ou com o `-large`;
- **Frente MIRAGE/E2E: pausada**, com tudo pronto até o plano exato de execução e as decisões **R1–R6** pendentes (seção 12 do [plano](plans/2026-11-18-plan-real-models-e2e.md)). Documentação incompleta dessa rodada: ADR 009 (atualização do esquema), [avaliador](references/mirage-evaluation.md) (limitação do *greedy*), README do MIRAGE (VRAM e `hf_hub_offline`). Registrado no log.
- **Regras:** resultados só de modelos reais; o VQA **não** está integrado ao MIRAGE; ambientes isolados para cada modelo experimental; commits só com autorização.

## 10. Arquivos para retomar

- Pipelines declarativos (17/12/2026): `mlops_workflows/repositories/{pipeline_record,execution_record}.py`, `mlops_workflows/pipelines/component_specs.py`, `mlops_workflows/pipeline/graph.py`, `mlops_workflows/components/object_detection/detectors/yolo_detector_config.py`, `mlops_workflows/artifacts/reference_types.py`, `worker/pipeline_factory.py`, `worker/{preparation,execution}_handler.py`, `api/pipelines/app.py`, `tests/conftest.py` (`pipeline_record`, `execution_record`), `tests/integration/workflow_runner/test_execution_flow.py`, ADR 025.
- Duas APIs (16/12/2026): `api/common.py`, `api/pipelines/`, `api/executions/`, `worker/{connection,preparation,execution,submit}.py`, `Dockerfile`, `docker-compose.yml`, `tests/conftest.py` (`local_apis`), `tests/unit/api/`, `tests/unit/worker/test_entry_points.py`, ADR 024 e [implantação](references/deployment.md).
- Itens 6, 8 e 7 (10/12/2026): `mlops_workflows/components/interface.py`, `mlops_workflows/pipeline/{step,pipeline}.py`, `mlops_workflows/execution/{execution,pipeline_builder}.py`, `mlops_workflows/domain.py`, `tests/unit/pipeline/test_pipeline_data_flow.py`, `tests/unit/execution/`, `tests/integration/workflow_runner/test_execution_flow.py`, ADRs 017–019.
- Evento (VISRES-303, 07/12/2026): `mlops_workflows/event/event.py`, `mlops_workflows/domain.py`, `tests/unit/event/test_event.py`, [evento de entrada](references/event.md).
- Visão geral para o time (02/12/2026): `docs/diagrams/architecture-overview.md`.
- Execução e coordenação (ADR 016, 04/12/2026): `mlops_workflows/pipeline/step.py` (`execute`), `mlops_workflows/workflow_runner/{workflow_runner,step_execution_error}.py`, `tests/unit/pipeline/test_step_execute.py`, `tests/unit/workflow_runner/` (`conftest.py`, `test_workflow_runner.py`), `tests/integration/workflow_runner/test_detection_flow.py`. O `StepSelector` (VISRES-308) foi removido; o código antigo está no Git (`fe32101`).
- Testes de integração do fluxo pelo runner (04/12/2026): [plano](plans/2026-12-04-plan-integration-tests.md), `tests/integration/workflow_runner/` (`conftest.py`, `test_detection_flow.py`, `test_text_flow.py`, `test_artifact_passing.py`, `test_failures_and_reruns.py`, `test_real_detection_flow.py`), `tests/integration/examples/test_demo_class_counting.py`, marcador `real_model` em `pyproject.toml`.
- Experimento e backup (04/12/2026): [plano](plans/2026-12-04-plan-step-execution-experiment.md), [relatório](reports/2026-12-04-step-execution-experiment.md), `outputs/backups/2026-12-04-pre-migracao/` (fora do Git).
- Pipeline (VISRES-305): `mlops_workflows/pipeline/{step,pipeline}.py` (Pydantic e sem finalização desde 01/12/2026; `invalid_pipeline_error.py` removido), `mlops_workflows/domain.py`, `tests/unit/pipeline/` (`conftest.py`, `test_step.py`, `test_pipeline.py`, `test_example_pipeline.py`).
- Contagem de classes (VISRES-337): `mlops_workflows/artifacts/class_count/`, `mlops_workflows/components/class_counting/`, `examples/demo_class_counting.py`, testes em `tests/{unit,integration}/components/class_counting/` e `tests/unit/artifacts/class_count/`.
- Código: `mlops_workflows/components/interface.py`, `mlops_workflows/artifacts/{interface,content}.py`, `mlops_workflows/artifacts/detection/`, `mlops_workflows/components/{object_detection,detection_visualization,visual_question_answering,text_detection_parsing}/`, `examples/demo_detection.py`.
- Testes: `tests/unit/components/`, `tests/integration/components/`, `tests/unit/scripts/`.
- Docs: [status](references/status.md), [log](log.md), [invariantes](references/invariants.md), [pipeline atual](diagrams/current-pipeline.md), [relatório da demo](reports/2026-11-16-yolo-visualization-demo.md), [MIRAGE](references/mirage.md), [parser](references/component-text-detection-parsing.md), [VQA](references/component-visual-question-answering.md), [suíte de testes](references/test-suite.md), [diretrizes OKF](references/okf-guidelines.md).
- Prova de conceito: `experiments/mirage/README.md`, `run_poc.py`, `evaluate_detections.py`, `prompts/`, `tests/`, `ruff.toml`.
- Validador: `scripts/okf_lint.py`.
- Pipelines E2E: `experiments/e2e/{pipelines,yolo_evaluation,bccd_annotations,training_format,build_report}.py` e `tests/`; artefato `mlops_workflows/artifacts/report/`.
- Qwen3-VL: `experiments/qwen3vl/` (`run_qwen.py` com teto de memória; `render.py`, `qwen_detections.py` e `tests/` no ambiente do projeto; `README.md`).
- Florence-2: `experiments/florence2/` (`run_florence.py` no venv isolado; `render.py`, `florence_detections.py` e `tests/` no ambiente do projeto; `README.md`).
- Variáveis do teste com ONNX real nesta máquina: `DETECTION_MODEL_PATH=/home/visioer/Downloads/best.onnx`, `DETECTION_IMAGE_PATH=/home/visioer/Downloads/BloodImage_00236.jpg` (caminhos locais, não versionar).
- Fontes do MIRAGE clonadas antes (temporárias, podem ter sumido): scratchpad da sessão, `mirage_src/mirage` (commit `617751c`). Podem ser clonadas de novo do GitHub oficial.
- Cópia persistente da documentação anterior: `/home/visioer/Projetos/backups/mlops-workflows-docs-before-okf-2026-11-18.tar.gz`.
