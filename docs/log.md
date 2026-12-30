# Histórico da documentação e do desenvolvimento

Entradas da mais recente para a mais antiga. Datas absolutas. Formato e regras em [diretrizes OKF](references/okf-guidelines.md#log).

## 2026-12-28

**PR #14: `rc` integrada de novo na `docs/playbook-experimentos`** (pedido do usuário; merge com commit, sem rebase nem force push)

- **Motivo:** o merge dos PRs #15, #16 e #17 na `rc` trouxe conflitos em `handoff.md`, `log.md`, `references/status.md` e `references/provenance.md`.
- **Resolução:** os dois lados só acrescentavam texto, então as entradas de ambos foram mantidas, por data. Nenhum código mudou no PR.

## 2026-12-23

**Execução paralela das etapas independentes ([ADR 026](adr/026-parallel-step-execution.md))**

- **Pedido do usuário:** uma solução genérica, para qualquer número de componentes, que execute em paralelo as etapas independentes (no caso atual, a visualização e a contagem, que dependem só da detecção). Autorizou implementar, commitar, fazer push e abrir o PR sem aprovações intermediárias.
- **Branch:** `feature/execucao-paralela`, criada a partir da `feature/pipelines-declarativos` (`2cd2dc7`), com autorização.
- **Código:**
  - `mlops_workflows/workflow_runner/workflow_runner.py`: `max_workers` (padrão 4), `ThreadPoolExecutor`, envio só até o número de threads livres, `wait(FIRST_COMPLETED)`, andamento só na thread coordenadora, falha que deixa terminar as etapas em execução;
  - `worker/execution.py`: `--max-parallel-steps` (`MAX_PARALLEL_STEPS`); `docker-compose.yml` repassa a variável.
- **Problema encontrado e resolvido:** a primeira versão enviava todas as etapas prontas ao pool. O teste existente `test_failure_stops_independent_siblings_not_yet_started` falhou: com 1 thread, a etapa irmã que estava na fila do pool começava antes de o runner conseguir cancelá-la. O runner passou a enviar só o que cabe nas threads livres, e o caso virou um teste de regressão com 2 threads.
- **Testes:**
  - novo: `tests/unit/workflow_runner/test_parallel_execution.py` (17), com `Barrier` e `Event` em vez de `sleep`;
  - alterados: a fixture `runner` dos testes unitários e `test_failure_in_one_branch_stops_the_sibling` passaram a usar `max_workers=1`, a semântica sequencial que eles verificam; `test_entry_points.py` ganhou 7 testes da flag.
- **Revisão adversarial** (subagente independente, só com o diff e os requisitos): 5 achados reproduzidos, todos corrigidos com a autorização prévia do usuário ([tabela no ADR 026](adr/026-parallel-step-execution.md#revisão-adversarial-23122026)):
  - **alta:** com `max_workers=1`, a ordem divergia do runner sequencial (`[a, d(a), b]` rodava `a, d, b`). Primeiro, 3 testes de regressão, que falharam; depois, a rodada passou a ser guardada em `pending`. O script do revisor confirma as mesmas saídas do runner antigo;
  - **média:** corrida em dois testes de falha, corrigida com a fixture `failure_recorded`;
  - **baixa:** ordem fixa num teste de integração com o runner padrão; `SystemExit` embrulhada; `MAX_PARALLEL_STEPS=0` só falhava depois das conexões.
- **Resultados finais:**
  - suíte canônica: **771 passed, 14 skipped**;
  - `real_model` (YOLO real, `best.onnx`): **3 passed**;
  - testes do runner repetidos 30 vezes depois das correções: 30 sem falha;
  - medição com o YOLO real: sem ganho no pipeline atual; 1,44× com duas detecções independentes ([ADR 026](adr/026-parallel-step-execution.md#verificação-23122026)).
- **Documentação:** ADR 026 e índice, `workflow-runner.md`, `worker.md`, `deployment.md`, `risks-and-open-questions.md`, `provenance.md`, status e handoff.

## 2026-12-17

**Auditoria da cobertura de testes e correções aprovadas, commitadas no PR #23**

- **Pedido do usuário:** uma auditoria da cobertura de testes de todo o projeto, só de análise. Depois, aprovou seis ações: corrigir o defeito encontrado, com o teste de regressão primeiro; testes com o Mongo real para os registros antigos; um teste direto do `sensor_data` no `ExecutionRecord`; avaliar o `test_example_pipeline.py`; a regra de testes no `CLAUDE.md` e no playbook; e a documentação. Sem commit, push nem PR.
- **Auditoria:** sem `pytest-cov` instalado, foi feita lendo os módulos e os testes. A cobertura estava boa. Achados:
  - **um defeito real:** uma execução no formato antigo ficava presa em `running`. Isso foi confirmado com um script descartável, fora do repositório, com o handler, o cliente HTTP e a Execution API reais;
  - **migração pelo `PUT` não testada** com o Mongo;
  - **o `test_example_pipeline.py`**, sem nada que outro teste não verifique;
  - **lacunas baixas**, que não foram implementadas: `submit.py`, `demo_detection.py`, o consumidor do RabbitMQ só no `real_broker` e o Compose sem teste automatizado.
- **Correção:** `api/executions/app.py`. O `PATCH` lê o registro antes de qualquer escrita: 404 ou 422 sem mudar nada. A execução antiga fica `queued`, com a mensagem no `DEAD_LETTER`. O `try_start` atômico, o `RETRY` das falhas de infraestrutura e as execuções de outros workers não mudaram. A alternativa descartada (responder 204 e gravar `failed` num documento que continua ilegível) está no [ADR 025](adr/025-declarative-pipeline-definitions.md#atualização-de-17122026-auditoria-de-testes).
- **Testes:**
  - **criados:** o simulador `UnreadableExecutionRepository` e a fixture `unreadable_execution_api` em `tests/conftest.py`; os testes de regressão, que falharam antes da correção (4 falhas, 741 passed) e passaram depois; 2 testes `real_mongo`; e `tests/unit/repositories/test_execution_record.py`;
  - **removido:** `tests/unit/pipeline/test_example_pipeline.py`.
- **Resultados:**
  - suíte canônica: **744 passed, 14 skipped**;
  - `real_mongo`: **7 passed**, com o contêiner `mongo` ligado só para isso e desligado depois. Os bancos dos testes foram apagados, e o `mlops_workflows_e2e` foi mantido;
  - Ruff com `api` e `worker`, e `okf_lint`: OK.
- **Instruções:** a regra "Testes acompanham cada mudança de comportamento" entrou no `CLAUDE.md`, e o [playbook](playbooks/document-a-change.md) passou a citá-la.
- **Documentação:** ADR 025 (a afirmação errada foi marcada, e entrou a seção de atualização), `api.md`, `worker.md`, `pipeline.md`, os diagramas `pipeline-architecture` e `architecture-overview`, `test-suite.md`, status e handoff.
- **Versionamento (autorizado):** commit e push na `feature/pipelines-declarativos`, atualizando o PR #23. Do `CLAUDE.md`, entrou só a regra de testes: a versão do commit foi montada a partir do `HEAD` mais a regra e posta no índice, sem tocar na árvore de trabalho. A alteração anterior do usuário continua local.

**Revisão crítica dos pipelines declarativos, correções e versionamento (ADR 025)**

- **Pedido do usuário:**
  - aprovou: sem `PATCH`; diretório vazio na falha de construção (ADR 019); manter a formatação do Ruff; remover só os dois bancos temporários desta tarefa, depois de conferir as evidências;
  - pediu uma revisão crítica e independente, sem alterar código;
  - depois, aprovou as correções e autorizou commit, push e PR empilhado sobre o #22, se tudo passasse.
- **Bancos:** `mlops_workflows_declarative_e2e` (contêiner `mongo`) e `mlops_workflows_declarative_compose` (volume do Compose, com só o serviço `mongo` levantado e `down` sem `-v`). Foram removidos depois de conferidos com os dumps (mesmos documentos e ids) e de gravado um `SHA256SUMS` em cada diretório de evidências. Mantidos: `mlops_workflows_e2e`, `mlops_workflows`, o volume, as imagens e os contêineres.
- **Revisão:** feita pelo agente principal e por um agente separado, que recebeu só o código. Nenhum bug impedia o commit. O achado principal foi verificado com um teste rápido: uma cadeia de 1200 etapas declarada de trás para frente estourava a recursão de `graph.find_cycle`, e o `POST /pipelines` respondia 500, porque o Pydantic não converte `RecursionError`.
- **Correções (aprovadas):**
  - `MAX_STEPS = 20` e `Field(min_length=1, max_length=MAX_STEPS)` no `PipelineRecord`: 422 em vez de 500, e um limite parcial ao consumo de memória do Worker 2, sem garantia;
  - `PreparationHandler`: um `ValueError` na leitura do pipeline (422 da API ou registro inválido) vai para o `DEAD_LETTER`; erros de conexão e 5xx continuam em `RETRY`;
  - removido o parâmetro sem uso da fixture `execution` em `test_pipeline_factory.py`, e renomeado o teste `test_the_execution_api_needs_no_pipeline_settings`, com a mesma conferência.
- **Testes:** +10 (limites, 422 da API e saídas do Worker 1). Suíte canônica: **741 passed, 12 skipped**. Ruff com `api` e `worker`: OK. Os testes com modelos e serviços reais não foram repetidos, porque as mudanças não os afetam.
- **Documentação:**
  - ADR 025 com a seção "Revisão crítica" e as limitações: registros antigos (um só quebra o `GET /pipelines`, e a migração é pelo `PUT`), histórico dependente do catálogo, caminhos externos sem restrição (restringir antes de qualquer acesso não confiável) e memória;
  - correção de "uma etapa com dois detectores" para "um pipeline com dois detectores";
  - atualizadas a `execution.md`, a `api.md`, a `worker.md` (Worker 1 com 422 → `DEAD_LETTER`), o status, a suíte de testes, o plano e o handoff.
- **Versionamento:** commit, push e PR empilhado sobre o #22 (`feature/separa-apis`). A alteração local do `CLAUDE.md` ficou fora.

**Pipelines declarativos cadastrados pela Pipeline API (ADR 025)**

- **Pedido do usuário:**
  - planejar uma arquitetura genérica de pipelines, sem builders específicos;
  - aprovou a alternativa C com seis ressalvas: não descartar dados do Mongo; demonstrar pipelines diferentes sem código Python; ordem de declaração indiferente; "PATCH" valida a definição completa; `pipeline_id` do evento igual ao da cópia; YOLO estrito sem regressões;
  - autorizou a branch `feature/pipelines-declarativos`, sem commit nem push antes da revisão.
- **Código criado:**
  - `mlops_workflows/pipelines/component_specs.py`: specs (`YoloObjectDetectionSpec`, `DetectionVisualizationSpec`, `ClassCountingSpec`), `OutputSlot` e a união `ComponentSpec`;
  - `mlops_workflows/pipeline/graph.py`: `find_duplicates`, `find_unknown_dependencies` e `find_cycle`;
  - `mlops_workflows/components/object_detection/detectors/yolo_detector_config.py`: `YoloDetectorConfig` estrito, reexportado por `yolo_detector.py`;
  - `mlops_workflows/artifacts/reference_types.py`: a `ReferenceType`.
- **Código alterado:**
  - `repositories/pipeline_record.py`: `StepDefinition` e `PipelineRecord(pipeline_id, steps, active)` com a validação do grafo;
  - `repositories/execution_record.py`: `pipeline: PipelineRecord`, que recusa um `pipeline_id` ou um tipo de `sensor_data` divergentes;
  - `pipeline/pipeline.py`: usa o `graph.py`, com as mesmas mensagens (os testes antigos passaram sem alteração);
  - `worker/pipeline_factory.py`: `FACTORIES` por tipo de componente e `build_pipeline`;
  - `worker/execution_handler.py`: o parâmetro virou `pipeline_factory`;
  - `worker/preparation_handler.py`: copia o registro inteiro e manda uma cópia recusada para o `DEAD_LETTER`;
  - `api/pipelines/app.py`: `create_pipeline_app(pipelines)`; o `DELETE` revalida.
- **Removidos:** `mlops_workflows/execution/pipeline_builder.py`, `mlops_workflows/pipelines/{blood_cells,registry}.py` e os testes deles. Um teste de equivalência com o builder antigo passou antes da remoção.
- **Testes:**
  - novos: `test_pipeline_record.py`, `test_component_specs.py`, `test_yolo_detector_config.py`, `test_graph.py` e o teste de importação leve da Pipeline API;
  - reescritos: `test_pipeline_factory.py`, `test_pipeline_app.py` e `test_execution_flow.py`, este com 5 pipelines cadastrados por JSON;
  - adaptados: os outros testes de workers, APIs e repositórios;
  - `tests/conftest.py` ganhou `pipeline_record` e `execution_record`.
- **Divergências e problemas:**
  - **não existe `PATCH` na Pipeline API.** A ressalva 4 foi atendida com o `PUT` e o `DELETE` validando o registro inteiro, sem rota nova;
  - uma falha na construção agora deixa o diretório da execução vazio, porque o modelo é aberto depois do `Execution.start`;
  - o Ruff apontou formatação nos testes novos, corrigida com `ruff format` e `ruff check --fix --select I` só nos arquivos editados nesta tarefa, e uma linha em `api/pipelines/app.py`, corrigida à mão;
  - as saídas do Compose ficaram com dono root, e a posse foi devolvida com `chown` pela própria imagem, como em 16/12.
- **Validação (verificado):**
  - suíte com o YOLO real: **734 passed, 9 skipped** (linha de base: 657 + 12);
  - experimentos: 332 + 1 skipped; `experiments/e2e/tests` com `E2E_ALLOW_REAL_MODELS=1`: 107 passed;
  - `real_mongo` + `real_broker`: 9 passed;
  - Ruff com `api`, `worker` e `experiments`: OK;
  - **teste manual com processos locais** (banco novo `mlops_workflows_declarative_e2e`): 7 pipelines, 7 `succeeded`, e um cadastro com conexão errada recusado (422). As detecções do limiar padrão são idênticas às de 16/12 (17: 15 RBC, 1 WBC, 1 Platelets); o limiar 0,5 dá 10, exatamente as de confiança > 0,5. O Worker 2 só chamou a `:8002`;
  - **Docker Compose** (banco novo `mlops_workflows_declarative_compose`): 3 pipelines `succeeded`, com as detecções idênticas;
  - nada foi descartado: o banco `mlops_workflows_e2e` e o volume `mlops-workflows_mongo-data` continuam lá;
  - evidências fora do Git: `outputs/e2e/2026-12-17-declarative-pipelines-{manual,compose}/`.
- **Documentação:** [ADR 025](adr/025-declarative-pipeline-definitions.md), [plano](plans/2026-12-17-plan-declarative-pipelines.md), atualizações nos ADRs 019, 022 e 024, páginas vivas (execução, API, worker, contratos, pipeline, status, suíte e outras), diagramas, [handoff](handoff.md).

## 2026-12-16

**Verificação real da separação das APIs, Docker Compose e versionamento (ADR 024)**

- **Pedido do usuário:**
  - teste manual com as duas APIs, os dois workers, o RabbitMQ, o MongoDB e o YOLO real;
  - instalar o Docker Compose, validar com `config`, fazer o build e subir os seis serviços;
  - verificar as dependências de sistema do OpenCV e do ONNX Runtime e repetir o fluxo pelo Compose;
  - rodar os testes, documentar, fazer commit e push e abrir o PR empilhado sobre a `feature/dois-workers-api`.
- **Teste manual com os processos locais (verificado):** `succeeded`, 17 detecções (15 RBC, 1 WBC, 1 Platelets), imagem conferida. O Worker 1 chamou a `:8001` e a `:8002`, e o Worker 2 só a `:8002`. Cada coleção do banco `mlops_workflows_e2e` recebeu um documento.
  - **Problema:** o `kill -INT` não parou os processos iniciados em segundo plano, porque `&` sem controle de *jobs* ignora o `SIGINT`. **Solução:** `SIGTERM`.
- **Docker Compose:**
  - instalado pelo usuário com `sudo apt install docker-compose` (pacote Debian 2.26.1, o mesmo repositório do `docker.io` 26.1.5);
  - `docker compose config` válido;
  - `up -d --build --wait` com os seis serviços.
- **Dependências de sistema (verificado):** nenhuma falta na `python:3.12-slim`. O OpenCV 5.0.0 e o ONNX Runtime 1.31.1 importam, a sessão ONNX abre com o `best.onnx`, e o `ldd` não acusa nada faltando. O `Dockerfile` ficou sem pacotes `apt`; o risco registrado antes não se confirmou.
- **Fluxo pelo Compose (verificado):** `succeeded`, 17 detecções, `detections.json` idêntico byte a byte ao local. O `worker-execution` só chamou `execution-api:8002`.
  - `HOST_DATA_DIR` e `HOST_MODEL_DIR` apontaram para `outputs/e2e/2026-12-16-split-apis-compose/`, para não criar `data/` e `models/` com dono root no repositório.
  - As saídas foram gravadas como root (a imagem roda como root), e a posse foi devolvida com `chown` pela própria imagem.
  - `docker compose down` sem `-v`: o volume `mlops-workflows_mongo-data` ficou. Os contêineres avulsos `mongo` e `rabbitmq` não foram tocados.
- **Testes:**
  - suíte 657 passed + 12 skipped; experimentos 332 + 1 skipped;
  - `-m "real_model or real_mongo or real_broker"` com o modelo e os serviços reais: **12 passed**.
- **Código:** nenhuma mudança além da versão já descrita abaixo.
- **Documentação:** ADR 024 (nova seção "Verificação", limitações observadas), [implantação](references/deployment.md) reescrita com os resultados, [worker](references/worker.md), [API](references/api.md), [suíte](references/test-suite.md), [status](references/status.md) e [handoff](handoff.md).

**Pipeline API e Execution API separadas (ADR 024)**

- **Pedido:** decisão do líder, trazida pelo usuário em 15/12/2026. A API única deveria virar dois serviços FastAPI independentes: a Pipeline API, para o cadastro, e a Execution API, para os registros, estados, saídas e falhas. O Worker 1 fala com as duas; o Worker 2, só com a Execution API. O MongoDB é o mesmo, com uma coleção por API. A construção dos pipelines **não** foi alterada.
- **Plano aprovado** ([plano](plans/2026-12-16-plan-split-apis.md)). Decisões do usuário: Compose completo com Dockerfile; flags com padrão no ambiente; subpacotes em `api/`; branch nova `feature/separa-apis`, criada de `d086d16` em 15/12/2026, sem commit.
- **Código:**
  - `api/common.py` (novo): auxiliares comuns, movidos sem mudar o comportamento;
  - `api/pipelines/` e `api/executions/` (novos): `app.py`, `mongo.py` e `__main__.py` de cada serviço, nas portas 8001 e 8002;
  - **removidos:** `api/app.py`, `api/mongo.py` e `api/__main__.py`;
  - `worker/connection.py`, `preparation.py`, `execution.py` e `submit.py`: `--pipeline-api-url` (só o Worker 1) e `--execution-api-url`, com as variáveis `PIPELINE_API_URL`, `EXECUTION_API_URL`, `RABBITMQ_URL` e `DATA_DIR`. O Worker 1 cria dois clientes HTTP;
  - `worker/api_client.py`: só a docstring mudou. O endereço é o `base_url` do cliente injetado, então as classes não precisaram mudar;
  - `Dockerfile`, `.dockerignore` e `docker-compose.yml` (novos).
- **Por quê:** cada serviço passa a ter uma responsabilidade (SRP) e pode ser iniciado e implantado sozinho. A ligação aos endereços fica nas entradas, o que preserva o DIP. Alternativas e trade-offs estão no [ADR 024](adr/024-separate-pipeline-and-execution-apis.md).
- **Verificado:**
  - a Execution API não carrega o `onnxruntime` nem o `registry`, mas ainda carrega o OpenCV, pela serialização das referências (`python -c` num processo à parte);
  - `--help` das três entradas novas ou alteradas.
- **Testes (reais):**
  - suíte **657 passed, 12 skipped** (antes 645 + 12); experimentos 332 + 1 skipped;
  - Ruff `check --no-fix` e `format --check` com `api` e `worker`: OK, depois de corrigir a formatação de 3 arquivos;
  - `-m "real_mongo or real_broker"`, autorizado e fora do sandbox, com os contêineres de 15/12/2026: **9 passed**. O `real_model` não foi executado.
- **Problemas e soluções:**
  - o teste das variáveis das APIs importava o FastAPI antes do `importorskip` e foi para `tests/unit/api/test_service_arguments.py`;
  - um fixture `autouse` foi trocado por um fixture explícito (`env`), seguindo a convenção da suíte.
- **Não verificado:** o `docker compose` não está instalado, então o Compose foi só conferido por script (PyYAML). O build da imagem e a subida dos serviços continuam **hipótese**. O MongoDB e o RabbitMQ do Compose não publicam portas no host, porque os contêineres avulsos `mongo` e `rabbitmq` já usam 27017, 5672 e 15672.
- **Git:** os arquivos removidos foram apagados com `git rm`, então a remoção está no *staging*. O resto está fora dele. A alteração do usuário no `CLAUDE.md` não foi tocada.
- Documentação: ADR 024 e plano (novos), [implantação](references/deployment.md) (nova), [API](references/api.md) reescrita, [worker](references/worker.md), [diagrama](diagrams/two-workers-architecture.md), ADR 022 (atualização), [estrutura](references/repository-structure.md), [contratos](references/contracts.md), [suíte](references/test-suite.md), [status](references/status.md), índices e [handoff](handoff.md).

## 2026-12-15

**MongoDB real e teste manual de ponta a ponta (ADR 022)**

- **Ambiente:** o usuário subiu o `mongo:8` em Docker (contêiner `mongo`, porta 27017). O RabbitMQ 4.4.1 já estava rodando.
- **`real_mongo`:** `MONGODB_URL=mongodb://localhost:27017 UV_NO_CACHE=1 uv run --offline --no-sync python -m pytest -q -rs -p no:cacheprovider -m real_mongo tests/integration/api` → **5 passed**, fora do sandbox.
- **Teste manual (verificado):** API, Worker 1 e Worker 2 em segundo plano, banco `mlops_workflows_e2e`, YOLO ONNX real. Cadastro (201) → evento → `queued` → `succeeded` com 3 saídas. Detalhes no [worker](references/worker.md#teste-manual-de-ponta-a-ponta-15122026).
- **Problema encontrado:** o exemplo de cadastro da [API](references/api.md#comandos) informava `class_names` numa ordem diferente da do modelo, e a primeira execução saiu com os rótulos trocados (hemácias como "Platelets"), sem nenhum erro. **Solução:** o exemplo passou a omitir `class_names` (nomes lidos dos metadados do ONNX), com um aviso. Repetido: 17 detecções (15 RBC, 1 WBC, 1 Platelets), imagem conferida.
- Nessa primeira etapa, só a documentação mudou; a suíte principal deu 634 passed + 11 skipped.

**`class_names` conferido com os metadados do ONNX (ADR 023), evidências e revisão da branch**

- **Pedido do usuário:** conferir `class_names` no detector, ao carregar o ONNX, com erro explícito quando houver divergência; sem `class_names`, manter o comportamento; a API não carrega o modelo. Também preservar as evidências, remover só o banco `mlops_workflows_e2e` e revisar a branch inteira.
- **Código:**
  - `YoloDetector`: a leitura dos metadados saiu para `_read_metadata_class_names()` e passou a rodar em todo carregamento. Um `class_names` diferente dos metadados, em nome ou em ordem, levanta `ValueError` com as duas listas.
  - **Mudança de comportamento:** com `class_names`, metadados ilegíveis agora são erro.
  - `execution_repository.py`: docstring com linha emendada, reescrita.
- **Por quê:** o índice da classe vira posição em `class_names`, então uma ordem errada troca os rótulos sem dar erro (visto no teste manual). A regra precisa do modelo carregado e por isso fica no construtor, não no Pydantic ([ADR 023](adr/023-yolo-class-names-checked-against-metadata.md)).
- **Testes (reais):** 9 unitários e 1 `real_model` novos; três dublês de sessão ganharam metadados vazios. Suíte **643 passed, 12 skipped**. `-m real_model` com o `best.onnx` (autorizado): **3 passed**. Experimentos 332 + 1 skipped. Ruff com `worker` e `api` OK.
- **Evidências:** guardadas em `outputs/e2e/2026-12-15-two-workers-manual/`, fora do Git, com `SHA256SUMS` conferido: saídas, logs e cópia do banco. Depois, só o `mlops_workflows_e2e` foi removido; sobraram `admin`, `config` e `local`.
- **Incidente:** um `SHA256SUMS` foi gerado por engano na raiz do repositório. O arquivo, criado nesta tarefa e não versionado, foi apagado.
- **Revisão da branch (desde `323e75d`):**
  - **Lido:** o código de `api/`, de `worker/` e de `mlops_workflows/repositories/` (inclusive os arquivos novos) e o `test_execution_handler.py`.
  - **Não lido:** os demais testes novos, só executados.
  - Nenhuma regressão encontrada além da docstring.
  - **Desvio anterior à branch:** o `BloodCellsSettings` usa só `extra="forbid"`, sem `strict=True` como pede o `CLAUDE.md`. Ele já era assim no `worker/pipeline_catalog.py` de `323e75d` e só mudou de arquivo.

  Propostas, sem implementação:
  - `PIPELINE_SETTINGS` e `FACTORIES` são dois mapas com as mesmas chaves, e nenhum teste confere que coincidem;
  - os endpoints `async` da API chamam o `pymongo` síncrono e bloqueiam o laço de eventos;
  - o 409 para qualquer `ValueError` pode esconder erros internos;
  - o `PreparationHandler` depende da classe concreta `HttpPipelineRepository`;
  - a API importa o `onnxruntime` (sem carregar o modelo) pela cadeia `registry` → `blood_cells` → `yolo_detector`.

**Ajustes finais antes do commit**

- **Decisões do usuário:**
  - implementar as propostas 1 (teste dos mapas) e 2 (endpoints síncronos);
  - manter as propostas 3, 4 e 5 como limitações registradas;
  - não alterar o `BloodCellsSettings`;
  - deixar a alteração anterior do `CLAUDE.md` fora do commit, sem descartá-la;
  - acrescentar um teste do Worker 2 com `class_names` errado.

  Veja a [atualização do ADR 022](adr/022-two-workers-crud-api.md#atualização-de-15122026).
- **Código:** em `api/app.py`, os quatro endpoints com corpo passaram a `def`, com o corpo lido pela dependência assíncrona `raw_body`.
- **Testes novos:**
  - `test_the_api_accepts_only_pipelines_the_worker_can_build`;
  - `test_class_names_out_of_metadata_order_fail_the_execution`, com a fábrica e o detector reais e a sessão ONNX simulada.
- **Testes (reais):**
  - suíte **645 passed, 12 skipped**;
  - `real_mongo` 5, `real_broker` 4 e `real_model` 3 passed;
  - experimentos 332 + 1 skipped;
  - Ruff com `worker` e `api` OK.
- **Teste manual repetido** com a API real sobre o MongoDB:
  - `class_names` errado → `failed`, com a mensagem;
  - sem `class_names` → `succeeded`, 17 detecções;
  - `PATCH` inválido → 422.

  As evidências estão em `outputs/e2e/2026-12-15-two-workers-rerun/`; depois, o banco `mlops_workflows_e2e` foi removido de novo.

**PR #14: `rc` integrada na `docs/playbook-experimentos`** (apontado pelo Leonardo na revisão; plano aprovado pelo usuário; sem rebase nem force push)

- **Conflito:** o PR nasceu de `6b50b34`, antes de os PRs #6 a #13 entrarem na `rc`. Os dois lados reescreveram `handoff.md`, `log.md`, `references/status.md` e `references/provenance.md`.
- **Resolução:**
  - nos quatro arquivos, valeu a versão da `rc`, com as contribuições do PR reaplicadas: entradas de 01/12/2026 no log, duas linhas no status, a menção na proveniência e, no handoff, o `.gitignore` e a pendência de revisar o playbook;
  - o aviso do playbook de que só `experiments/mirage/` tinha código foi atualizado, porque a `rc` versiona os quatro experimentos;
  - o resto do playbook não mudou.
- O merge foi feito numa worktree separada, para não mexer na cópia de trabalho principal.

## 2026-12-14

**Dois workers, duas filas, API CRUD e MongoDB (ADR 022)**

- **Contexto:** o líder mudou os requisitos:
  - Worker 1 de preparação e Worker 2 de execução;
  - duas filas;
  - uma API REST só de CRUD;
  - o MongoDB.

  Diretriz do usuário: o menor aumento de complexidade.
- **Decisões do usuário:**
  - dependências `fastapi`, `uvicorn`, `pymongo` (extra `api`) e `httpx` (extra `worker` e `dev`), instaladas com `uv sync --extra worker --extra api`;
  - o Worker 2 monta o builder a partir da cópia da configuração no registro;
  - branch nova `feature/dois-workers-api`, a partir da `feature/worker`;
  - testes reais com RabbitMQ e MongoDB.

  Veja o [plano](plans/2026-12-14-plan-two-workers-api.md).
- **Código:**
  - API em `api/` (`create_app`, repositórios Mongo, `python -m api`);
  - Worker 1 (`PreparationHandler`, `python -m worker.preparation`);
  - Worker 2 (`ExecutionHandler` sem publicador de resultados e com o builder da cópia; `python -m worker.execution`);
  - `HttpExecutionRepository`/`HttpPipelineRepository`;
  - consumidor genérico com publisher confirms;
  - `PipelineRecord` e o novo `PipelineRepository`;
  - `mark_failed` também a partir de `queued`;
  - `BloodCellsSettings` e `PIPELINE_SETTINGS` na biblioteca.
- **Removidos:** `mlops_workflows/domain.py`, `InMemoryPipelineRepository`, `worker/pipeline_catalog.py`, `worker/result_publisher.py`, `worker/__main__.py`, a fila `execution-results` e os testes correspondentes. O `worker/submit.py` passou a publicar eventos.
- **Problema encontrado:** o FastAPI valida o corpo no modo Python, e os modelos estritos recusaram datas e enums em JSON (422). **Solução:** a API lê o corpo bruto com `model_validate_json`.
- **Testes (reais):**
  - suíte principal **634 passed, 11 skipped** (antes 596 + 3). Os pulados são 5 `real_mongo`, 4 `real_broker` (sem as variáveis de ambiente) e 2 `real_model`;
  - experimentos 332 passed + 1 skipped;
  - **`real_broker` com o RabbitMQ 4.4.1: 4 passed**. Inclui o fluxo pelas duas filas reais e a publicação confirmada dentro do callback da conexão, que era hipótese;
  - Ruff `check --no-fix` e `format --check` OK em `mlops_workflows tests scripts examples docs worker api`.
- **Não verificado:** os 5 testes `real_mongo`. O MongoDB não está rodando, e o usuário não está no grupo `docker`, então o agente não consegue subir o contêiner.
- **Documentação:**
  - novos: [ADR 022](adr/022-two-workers-crud-api.md), [API](references/api.md) e [diagrama dos dois workers](diagrams/two-workers-architecture.md);
  - [worker](references/worker.md) reescrito;
  - atualizações nos ADRs 001, 019 e 021;
  - corrigidas as páginas vivas que ainda diziam que o `PipelineSelector` "continua esqueleto". Era uma divergência anterior a esta tarefa: ele saiu em 11/12/2026.

## 2026-12-11

**Worker verificado com RabbitMQ real**

- **Ambiente:** o usuário instalou o Docker (`docker.io` 26.1 do Debian 13) e subiu o `rabbitmq:4-management`, versão **4.4.1**.
- **Testes `real_broker`:** 3 passed. O primeiro já existia: a mensagem roda o pipeline e o resultado chega na fila de saída. Dois são novos: `RETRY` entrega 4 vezes e manda para a DLQ; `DEAD_LETTER` manda na primeira entrega.
- **Medido:** `x-delivery-limit: 3` com `basic_reject(requeue=True)` = 4 entregas no total (1 + 3 novas tentativas). Com `basic_nack(requeue=True)`, a mensagem foi entregue 12 vezes, até o teto da sondagem, sem ir para a DLQ: a escolha do `basic_reject` está confirmada.
- **Corrigido:** o temporizador de segurança do teste disparava depois de a conexão fechar; agora é cancelado.
- **Registrado:** o pika 1.5.1 já marca o `BlockingConnection` como obsoleto; migrar para `pika.Connection` é tarefa futura.

**Worker com RabbitMQ (VISRES-310; ADRs 020 e 021)**

- **Decisões do usuário:** código no pacote `worker/` deste repositório; cliente `pika` como dependência opcional `worker` (instalado: pika 1.5.1); cópia da configuração só gravada no registro; commit do planejamento no PR #19 (`6a389c0`) e nova branch `feature/worker`.
- **Biblioteca:** `SerializedReference` e `SerializedEvent` (ADR 020); `ExecutionMessage`; `ExecutionRecord`, `ExecutionRepository`, `JsonFileExecutionRepository` e `InMemoryPipelineRepository` em `mlops_workflows/repositories/`; `BloodCellsPipelineBuilder` em `mlops_workflows/pipelines/`; `PipelineNotFoundError` em `domain.py`; esqueleto `PipelineSelector` removido.
- **Worker:** `ExecutionHandler` (fronteira de novas tentativas no `try_start`), `Outcome`, catálogo local, adaptador pika (filas quorum, `x-delivery-limit: 3`, DLQ, thread por mensagem com `add_callback_threadsafe`), `python -m worker` e `python -m worker.submit`.
- **Verificação conferida na documentação (agente de pesquisa):** desde o RabbitMQ 4.3 o `basic_nack` não conta para o limite de entregas, por isso o worker usa `basic_reject`; o padrão do pika para trabalho longo é a thread com `add_callback_threadsafe`.
- **Testes (reais):** suíte principal 596 passed, 3 skipped (antes 535 + 2); o novo pulado é o `real_broker`, sem `RABBITMQ_URL`. Ruff (`check --no-fix` e `format --check`) OK em `mlops_workflows tests scripts examples docs worker`; `okf_lint` OK.
- **Não verificado:** RabbitMQ real (Docker e RabbitMQ não estão instalados; o sandbox não tem rede). O limite exato de entregas e o dead-letter pelo exchange padrão continuam hipótese.
- **Problema encontrado:** um script em `scripts/` não importa a biblioteca (o projeto não é instalado no `.venv`); a submissão virou o módulo `worker.submit`.

## 2026-12-10

**Planejamento de Worker, API e Banco de Dados (sem código)**

- **Contexto:** a biblioteca será usada por um worker com RabbitMQ; a API será feita com FastAPI e o banco com MongoDB, com CRUD. O banco começa com os pipelines de detecção de células e de pessoas (modelo a pesquisar).
- **Jira:** a VISRES-306 virou "Banco de Dados", a VISRES-310 virou "Worker" e foi criada a VISRES-376 "API", no formato de painéis das tarefas antigas e com descrições resumidas a pedido do usuário. Status não alterados.
- **Decisões aprovadas** (avaliação de requisitos sugeridos pelo ChatGPT, com ajustes): desativação por `active`; cópia da configuração em cada execução no lugar de versionamento; cadastro só com `PipelineBuilder` correspondente; mensagem com só o `execution_id`; idempotência por troca condicional de status; novas tentativas só antes do início do pipeline, e DLQ para o resto.
- **Ordem:** seguindo o líder, o usuário decidiu começar pelo **Worker**, com repositórios locais; depois vêm o Banco de Dados e a API. O plano de implementação do Worker está em elaboração.
- **Documento:** [plano](plans/2026-12-10-plan-worker-api-database.md), que guarda os detalhes que saíram das descrições resumidas do Jira.

**Itens 6, 8 e 7 do roteiro de melhorias (ADRs 017, 018 e 019)**

- **Contexto:**
  - o usuário pediu uma avaliação da análise arquitetural feita pelo ChatGPT (PDF local, fora do Git) e um roteiro de 8 melhorias;
  - depois de ouvir o líder, reordenou o roteiro por prioridade (7, 8, 6, 4, 3, 5, 1, 2) e pediu para aplicar, testar e validar **só os itens 7, 8 e 6**;
  - a implementação seguiu a ordem 6 → 8 → 7, porque cada item usa o anterior;
  - foi feita na branch nova `feature/definicao-execucao`, criada a partir da `feature/evento-entrada` (`ae96e4d`), com as alterações locais preservadas. Nada foi commitado.
- **Decisões do usuário:** fonte única das saídas no componente (alternativa C); diretório `<raiz>/<shop>/<sensor>/<execution_id>`; aprovação das 5 mudanças de contrato:
  1. `prepare()` do YOLO devolve `ImageContent`;
  2. `Step` sem o campo `output_artifacts`;
  3. `Pipeline.inputs`;
  4. `ArtifactReference` `frozen`;
  5. `PipelineRepository` devolve `PipelineBuilder`.
- **Item 6 ([ADR 017](adr/017-declared-component-contract.md)):**
  - `Component` ganha `input_types`, `output_artifacts` e `validate_inputs`;
  - os cinco componentes e o `DetectionReference` trocam `isinstance`/`TypeError` por Pydantic;
  - `ObjectDetectionComponent.prepare()` devolve `ImageContent`;
  - `examples/demo_detection.py` e o teste real foram ajustados.
- **Item 8 ([ADR 018](adr/018-data-flow-validated-on-construction.md)):**
  - `Step.output_artifacts` lê o componente;
  - as entradas da etapa são conferidas na criação;
  - `Pipeline.inputs` e as regras de fluxo de dados: entrada declarada ou saída de ancestral, sem dois produtores no mesmo `location`, sem gravar sobre entrada;
  - `ArtifactReference` imutável.
- **Item 7 ([ADR 019](adr/019-pipeline-definition-and-execution.md)):**
  - pacote `mlops_workflows/execution/`, com `Execution.start` (diretório exclusivo, recusa diretório existente e ids que não são nome de diretório) e `PipelineBuilder` (`sensor_data` do `Event` como entrada);
  - `PipelineRepository.get_by_id() -> PipelineBuilder`.
  - Página nova: [definição e execução](references/execution.md).
- **Validação (comandos canônicos):**
  - suíte 535 passed + 2 skipped (antes, 476 + 2);
  - experimentos 332 + 1 skipped;
  - Ruff `check --no-fix` e `format --check` OK, também em `experiments`;
  - `okf_lint` OK.
  - teste com o YOLO real (`-m real_model`, autorizado pelo usuário): 2 passed, 535 deselected.
- **Documentos vivos atualizados:**
  - contratos, componentes e as páginas de cada componente;
  - pipeline, WorkflowRunner, evento e ciclo de vida;
  - mecanismos transitórios (saiu o `prepare()` divergente) e invariantes (I19 e I20);
  - riscos (perguntas 1–3 respondidas) e testes;
  - playbooks de componente e artefato;
  - diagramas da arquitetura do pipeline e da visão geral.
- **Limitações:**
  - caminhos comparados como texto;
  - diretório da execução não é limpo em caso de falha;
  - `PipelineRepository` e `PipelineSelector` continuam sem implementação.

## 2026-12-09

**Nova apresentação para o time, com demo ao vivo pelo `WorkflowRunner`** (plano aprovado pelo usuário; material fora do Git, em `/home/visioer/Projetos/apresentacao-mlops-workflows-2026-12/`; não versionar nem publicar)

- **Decisões do usuário:** slides HTML locais; demo com várias imagens do BCCD; pasta nova, preservando a apresentação de 02/12/2026 (`../apresentacao-mlops-workflows/`, só lida, sem alteração).
- **Material:**
  - `slides/index.html`: 14 slides autocontidos, sem rede, com as imagens em `slides/img/`;
  - `demo/executar_pipeline.py`: um `Pipeline` detect → visualize + count por imagem, executado por `WorkflowRunner().run()`, com o `YoloDetector` carregado uma vez e injetado. Um invólucro local (`TimedComponent`) só imprime o progresso e repassa as mesmas referências;
  - `demo/roteiro-apresentacao.md`: roteiro com o plano B;
  - `resultados/`: saídas reais do ensaio, protegidas no script, com `SHA256SUMS` (24 arquivos).
- **Ensaio real (YOLO ONNX em CPU, 09/12/2026):**

  | Imagem | RBC / WBC / Plaq. |
  |---|---|
  | BloodImage_00236 | 15 / 1 / 1 |
  | BloodImage_00031 | 16 / 2 / 1 |
  | BloodImage_00065 | 6 / 2 / 0 |
  | BloodImage_00068 | 10 / 1 / 3 |
  | BloodImage_00135 | 15 / 1 / 2 |

  - Cerca de 0,1 s por pipeline;
  - o `detections.json` da 00236 é idêntico (`cmp`) ao da demo manual de 02/12/2026;
  - uma segunda execução a partir da pasta final reproduziu as mesmas contagens.
- **Observação (hipótese):** na BloodImage_00135, a anotação do BCCD não tem WBC, mas a imagem mostra um leucócito, que o YOLO detectou com 0,91. Pode ser uma lacuna da anotação; não foi verificado.
- **Divergência apontada, não corrigida:** a ref local `origin/rc` (`fe32101`) tem os PRs #5 a #13 mesclados. A tabela "Integração por branch" do [status](references/status.md) ainda lista os #6, #7, #8, #9, #10 e #11 como abertos. A ref não foi atualizada com `git fetch` (sem rede no sandbox).
- **Validação:**
  - suíte 476 passed + 2 skipped (comando canônico);
  - `ruff check --no-fix` e `ruff format --check` do script: OK;
  - `sha256sum -c` na pasta final: OK;
  - slides 4, 6, 11 e 12 renderizados no Firefox headless e conferidos.
  - Nenhum código do pacote foi alterado.
- **Ajustes pedidos pelo usuário no mesmo dia:**
  - mostrar só o estado atual: saíram as comparações com 02/12/2026;
  - não mencionar PRs: a legenda passou a ter implementado, experimental e não implementado;
  - novo slide com o diagrama da arquitetura com setas (`WorkflowRunner` → `Pipeline` → `Step` → `Component` → artefatos → arquivos; detector injetado; `Event`, `PipelineSelector` e `PipelineRepository` planejados).
  - O objetivo declarado da apresentação: mostrar a arquitetura atual, como as camadas se conectam, e o pipeline de detecção de células rodando de ponta a ponta, automaticamente.
- **Suíte com o YOLO real** (autorizada pelo usuário): 478 passed, nenhum pulado.
- **Revisão completa da apresentação** (plano aprovado pelo usuário): 16 slides.
  - **Estrutura:** arquitetura atual; demo; próximos passos.
  - **Classificação, conferida no código:**
    - VQA e parser de texto: "implementados, não integrados", porque o pacote não tem `VisualQuestionAnswerer` real;
    - `Event`: validado, sem consumidor;
    - vídeo: sem componente que o use;
    - relatório de execução: usado só em `experiments/e2e`;
    - `PipelineRepository` (interface) e `PipelineSelector` (esqueleto): pendentes.
  - **Diagramas novos:**
    - relações entre as classes;
    - sequência de execução de uma etapa;
    - pipeline com as duas entradas do `visualize`;
    - grafo × ordem de declaração;
    - arquitetura futura (API, worker, banco, armazenamento);
    - cenário em 8 passos;
    - sequência de implementação com dependências.
  - **Arquitetura futura apresentada como proposta.** Banco, API, worker e armazenamento por loja, sensor e execução não estão em nenhuma decisão aprovada; o [ADR 001](adr/001-workflow-architecture.md) está "Proposto" e deixa em aberto API ou fila e a tecnologia de armazenamento.
  - **Script da demo:** a impressão passou a mostrar etapa, componente, entradas e saída. As 5 saídas do YOLO real são idênticas (`cmp`) às preparadas.
  - **Renderização:** os 16 slides foram renderizados no Firefox headless e revisados. Foram corrigidos textos cortados e sobrepostos e uma seta cruzada. Resta um cruzamento de linhas no slide 13, que não esconde nenhum rótulo.
- **Apresentação reduzida a 11 slides** (pedido do usuário, por falta de tempo): saíram Camadas, Original × anotada, Testes, Cenário e Limitações. A galeria passou a mostrar as 5 imagens; o número de testes e o cenário ficaram no roteiro, como fala.

## 2026-12-07

**VISRES-303 — `Event` organizado e validado** (plano aprovado pelo usuário, inclusive a padronização dos identificadores; commit, push e PR autorizados pelo usuário)

- **Git:** os dois commits de 07/12/2026 da `test/integracao-workflow` foram enviados ao PR #17 (já aberto, base `feature/workflow-runner`). A VISRES-303 foi para a branch nova `feature/evento-entrada`, num commit só (código, testes e documentação: os hooks do pre-commit validam o `docs/` real no working tree, então separar a documentação quebraria o teste do bundle) e PR empilhado sobre o #17. Comentário na tarefa do Jira explica por que não há testes de integração.

- **Código:** o `Event` saiu de `mlops_workflows/domain.py` para `mlops_workflows/event/event.py` (com `__init__.py` vazio). O `domain.py` passa a importá-lo para a assinatura do esqueleto `PipelineSelector`. `PipelineRepository` e `PipelineSelector` não mudaram.
- **Validação:**
  - `pipeline_id`, `shop_id` e `sensor_id` trocaram `Field(min_length=1)` por `Field(pattern=r"\S")`, como o `Pipeline` (decisão do usuário);
  - `sensor_data` passou a `InstanceOf[ArtifactReference]`: os testes mostraram que um `dict` gerava `TypeError` cru ao instanciar a classe abstrata, o caso do item 7 do ADR 014.

  Os quatro campos e os tipos aceitos não mudaram, e o `Event` continua só modelo de dados.
- **Testes:** `tests/unit/event/test_event.py`, com 28 casos: válido, ausentes, vazios ou só espaços, tipos errados, `sensor_data` que não é referência, campo extra.
- **Documentação:** nova [referência do evento](references/event.md); padronização registrada como atualização do [ADR 014](adr/014-pydantic-pipeline-layer.md#atualização-de-07122026-visres-303-event), sem ADR novo, a pedido do usuário. Também atualizados: [status](references/status.md), [suíte de testes](references/test-suite.md), [estrutura](references/repository-structure.md), [pipeline](references/pipeline.md), [WorkflowRunner](references/workflow-runner.md), diagramas [da arquitetura atual](diagrams/pipeline-architecture.md) e [visão geral](diagrams/architecture-overview.md). A visão geral atribuía à VISRES-303 a ligação do `sensor_data` à primeira etapa; isso não está na tarefa do Jira e continua em aberto.
- **Validação:** suíte 476 passed + 2 skipped (antes 448 + 2); experimentos 332 + 1 skipped; `ruff check` (OK), `ruff format --check` (196 arquivos já formatados) e `okf_lint` (OK). O YOLO real não foi executado (nenhum componente ou modelo mudou).

**Correção do estado do R1 na documentação** (pedido do usuário; commit próprio)

- O `handoff.md`, o [status](references/status.md) e a [suíte de testes](references/test-suite.md) diziam que a reclassificação R1 estava sem commit. O `git log` mostra o commit `fedec66`, e `git branch -vv` mostra a branch com upstream em `origin`. Os documentos vivos foram corrigidos, e o [plano](plans/2026-12-04-plan-integration-tests.md#8-estratégia-de-branches) ganhou uma atualização datada.
- O [handoff](handoff.md) foi atualizado: estado do Git, última tarefa e próxima ação (push e PR só com autorização; R2 sem aprovação).
- **Validação:** suíte 448 passed + 2 skipped; `ruff check` e `ruff format --check` (192 arquivos), `okf_lint` e `git diff --check`: OK.

**Instruções de verificação para ambientes com sandbox** (pedido do usuário depois de uma auditoria das instruções dos agentes; **sem commit**)

- `CLAUDE.md` (seção "Verificação") e `docs/CLAUDE.md` (seção "Validação"): se o `CLAUDE.local.md` do ambiente definir comandos equivalentes, os agentes usam os de lá, com a mesma cobertura, inclusive o Ruff dos arquivos versionados em `experiments/`. Motivo: as formas `uv run …` e `ruff_files | xargs …` pedem autorização ou falham no sandbox, e os comandos locais não cobriam `experiments/`.
- **Validação:** `ruff check --no-fix experiments` (todos os arquivos passaram) e `ruff format --check experiments` (31 arquivos já formatados).

## 2026-12-04

**Reclassificação R1 dos testes de artefatos** ([plano](plans/2026-12-04-plan-integration-tests.md#5-análise-individual-do-r1), aprovada pelo usuário, incluindo o relatório; **sem commit**, aguardando revisão)

- Foram movidos 30 casos coletados, em 7 arquivos, de `tests/unit/artifacts/` para `tests/integration/artifacts/` (detecção, texto, contagem e relatório). Os arquivos inteiros foram movidos com `mv`; os arquivos mistos foram divididos sem alterar nenhum teste.
- **Fixtures:** `tests/unit/artifacts/report/conftest.py` foi para `tests/conftest.py`, o menor escopo comum entre unidade e integração. Antes, conferimos que o destino não existia, que não havia `autouse` nem hooks e que nenhum outro teste pedia fixtures com os mesmos nomes. A fixture `detections` foi para o mesmo arquivo. O ajudante `_reference`, de duas linhas, ficou duplicado e está registrado.
- **Conferência:**
  - a coleta tem os mesmos 450 IDs antes e depois, desconsiderando a pasta;
  - a árvore sintática de cada função e fixture movida é idêntica à do `HEAD`.
- **Validação:**
  - suíte: 448 passed + 2 skipped;
  - com o YOLO real: 450 passed, e só `-m real_model`, 2 passed;
  - experimentos: 332 + 1 skipped;
  - `ruff check` e `ruff format --check` (192 arquivos), `okf_lint` e `git diff --check`: OK.
- **Documentação:** [suíte de testes](references/test-suite.md), [plano](plans/2026-12-04-plan-integration-tests.md), [estrutura](references/repository-structure.md), [status](references/status.md) e [handoff](handoff.md).

**Testes de integração do fluxo pelo `WorkflowRunner`** ([plano](plans/2026-12-04-plan-integration-tests.md), aprovado pelo usuário com as decisões 1–9; branch `test/integracao-workflow`, criada a partir de `e17aa11`; commit `cd7ef1e`)

- **Testes:** 14 novos, de 436 para 450 (13 determinísticos e 1 `real_model`), todos com os componentes reais e simuladores só para os modelos:
  - `tests/integration/workflow_runner/conftest.py`: `FakeDetector` configurável, imagem de exemplo e construtor do pipeline, expostos como fixtures; `test_detection_flow.py` passou a usá-los;
  - T1–T2 (texto), T3–T5 (passagem de artefatos), T6–T8 (falhas e reexecuções; o T7 tem as variantes de repetibilidade e de atualização depois de uma mudança na entrada), T9, T9b e T11 (zero detecções, saída divergente, JPEG);
  - T10: YOLO real pelo runner, comparado byte a byte com o encadeamento manual;
  - T12: `examples/demo_class_counting.py --detections` como comando.
- **Configuração:** marcador `real_model` em `pyproject.toml`, aplicado também ao teste existente do detector. Nenhuma dependência nova; nenhum código de produção alterado.
- **Verificação:**
  - suíte: 448 passed + 2 skipped;
  - com o YOLO real (`uv run --offline --no-sync`): `-m real_model` deu 2 passed e 448 deselected, e a suíte inteira deu 450 passed;
  - experimentos: 332 passed + 1 skipped (o `E2E_ALLOW_REAL_MODELS` não foi autorizado);
  - `ruff check` e `ruff format --check` (incluindo `examples` e `docs`), `okf_lint` e `git diff --check`: OK. Duas assinaturas foram ajustadas à mão para o formato.
- **Registrado sem resolver:**
  - problemas arquiteturais A1–A5;
  - redundâncias entre os testes de integração dos componentes e os do runner (R2 não aprovado);
  - o `FakeDetector` definido em 5 arquivos.
- **Documentação:** [plano](plans/2026-12-04-plan-integration-tests.md) e índice, [suíte de testes](references/test-suite.md) (critério de classificação e marcador), [testar localmente](playbooks/test-locally.md), [estrutura](references/repository-structure.md), [status](references/status.md), [handoff](handoff.md) e [proveniência](references/provenance.md). A informação desatualizada sobre a migração "sem commit" foi corrigida: ela está em `e17aa11` (PR #16), e a documentação de 02/12/2026, no PR #15.
- A reclassificação R1 foi feita depois, em mudança separada (entrada acima).

**Migração definitiva: `Step.execute()` + `WorkflowRunner`; `StepSelector` e `ComponentExecutor` removidos** ([ADR 016](adr/016-step-execution-and-workflow-runner.md); VISRES-309 e VISRES-307; plano de migração aprovado pelo usuário; commit `e17aa11` na `feature/workflow-runner`, PR #16)

- **Experimento antes da decisão** ([plano](plans/2026-12-04-plan-step-execution-experiment.md), [relatório](reports/2026-12-04-step-execution-experiment.md)):
  - foi feito num subpacote experimental isolado, só com arquivos novos;
  - os ajustes aprovados foram a conferência explícita de conclusão e os testes de consistência das saídas;
  - resultado: 459 passed + 1 skipped. O usuário aprovou e adotou a arquitetura.
- **Organização do Git** (autorizada por etapas):
  - `git fetch`: a `rc` já tem os PRs #12 e #13 (`fe32101`);
  - os arquivos versionados da `rc` em `experiments/` não conflitam com os locais;
  - backup em `outputs/backups/2026-12-04-pre-migracao/`, com o `SHA256SUMS` conferido;
  - a documentação de 02/12/2026 foi separada no commit `f75fdfb`, na branch `docs/visao-arquitetura`, sobre a `rc`. Para o hook do pre-commit passar sem desativá-lo, os arquivos do experimento foram afastados temporariamente e restaurados, com a restauração conferida por `diff -rq` e `cmp`;
  - a branch `feature/workflow-runner` foi criada sobre ela.
- **Código:**
  - `Step.execute()` em `mlops_workflows/pipeline/step.py`;
  - pacote novo `mlops_workflows/workflow_runner/`, com `WorkflowRunner` e `StepExecutionError`;
  - `ComponentExecutor` e `WorkflowRunner` retirados de `domain.py`;
  - `mlops_workflows/step_selector/` removido;
  - o subpacote experimental foi apagado (tem cópia no backup).
  - Componentes, artefatos e `Pipeline` não mudaram.
- **Testes:**
  - novos: `tests/unit/pipeline/test_step_execute.py` (13), `tests/unit/workflow_runner/` (18) e `tests/integration/workflow_runner/` (4);
  - `tests/unit/pipeline/conftest.py` ganhou simuladores;
  - `tests/unit/step_selector/` (32) foi removido. Os casos de seleção foram reaproveitados no runner, e os do andamento recebido de fora foram descartados.
- **Documentação:**
  - novos: [ADR 016](adr/016-step-execution-and-workflow-runner.md) e [WorkflowRunner e execução das etapas](references/workflow-runner.md);
  - [ADR 013](adr/013-step-selection.md) marcado como substituído; atualizações nos ADRs [001](adr/001-workflow-architecture.md), [012](adr/012-pipeline-structure-validation.md), [014](adr/014-pydantic-pipeline-layer.md) e [015](adr/015-terminal-steps-without-finalization.md);
  - [seleção de etapas](references/step-selector.md) descontinuada;
  - páginas atualizadas: [contratos](references/contracts.md), [pipeline](references/pipeline.md), [arquitetura atual do pipeline](diagrams/pipeline-architecture.md) (diagrama de classes e sequência novos), [visão geral](diagrams/architecture-overview.md) (diagramas 1 e 2 e respostas), notas de divergência em [classes](diagrams/class-model.md), [sequência](diagrams/execution-sequence.md), [fluxo](diagrams/workflow-flow.md) e [pipeline atual](diagrams/current-pipeline.md), [riscos](references/risks-and-open-questions.md) (perguntas 1 e 4, e a 5 nova), [mecanismos transitórios](references/transitional-mechanisms.md), [suíte de testes](references/test-suite.md), [estrutura](references/repository-structure.md), [status](references/status.md), [handoff](handoff.md) e [proveniência](references/provenance.md);
  - o plano e o relatório do experimento entraram nos índices, com a nota "adotado".
- **Verificação:**
  - suíte: 435 passed + 1 skipped;
  - com o YOLO ONNX real em CPU (`best.onnx`, `BloodImage_00236.jpg`): 436 passed;
  - experimentos: 332 passed + 1 skipped. O teste real do `experiments/e2e` não foi autorizado;
  - `ruff check`, `ruff format --check` (incluindo `docs`) e `okf_lint`: OK;
  - não restou referência às classes removidas no código, exceto a docstring que cita a origem dos testes.
- **Limitações registradas e não resolvidas:**
  - conferência depois da escrita;
  - referências compartilhadas mutáveis;
  - sem *rollback*;
  - caminhos fixos;
  - passagem de artefatos sem conferência;
  - execução distribuída e concorrente fora do escopo.
- **Fluxo completo com o modelo real** (pedido e autorizado pelo usuário depois da revisão do script):
  - o teste de 436 passed só rodava o YOLO real no teste do detector que já existia;
  - um script no scratchpad, executado com `uv run --offline --no-sync`, levou o pipeline `detect → (visualize, count)` ao `WorkflowRunner` com o `YoloDetector` real em `CPUExecutionProvider`;
  - resultado: ordem `detect → visualize → count`, 17 detecções (RBC 15, WBC 1, Platelets 1) e os três arquivos com o mesmo SHA-256 da demonstração manual de 02/12/2026.
- **Mermaid não validado:**
  - os blocos alterados não foram renderizados;
  - o Mermaid CLI usado em 02/12/2026 ficava no scratchpad daquela sessão e não existe mais;
  - não há Mermaid nem navegador headless disponível no ambiente, e instalar exigiria rede e autorização;
  - foi feita só uma revisão manual: não há nós órfãos (`SS`, `CE`) e as classes de estilo continuam coerentes.

## 2026-12-02

**Diagramas renderizados e revisados; material local da apresentação** (pedido e autorizações do usuário: Mermaid CLI isolado e execução do ONNX local; nada commitado)

- **Renderizador:** `@mermaid-js/mermaid-cli` 11.12.0, com versão fixada, instalado fora do projeto (scratchpad da sessão, com o Chromium do Puppeteer na mesma pasta).
  - A versão 12.2.0 foi descartada porque exige Node ≥ 22; a máquina tem Node 20.19.2.
  - Nada global; `pyproject.toml` e `uv.lock` intocados.
- **Revisão de [visão geral da arquitetura](diagrams/architecture-overview.md)**, a partir das imagens renderizadas e inspecionadas, sem mudar o significado técnico:
  - **Diagrama 1:** as ligações passaram a ser entre camadas, e não entre nós. Ligações de nós para fora de um subgrafo faziam o Mermaid ignorar a direção e deixavam o diagrama alto e desalinhado. As camadas ganharam numeração ① a ④ e a legenda entrou na imagem.
  - **Diagrama 1, mudanças de conteúdo:**
    - o nó `Component` virou o título da camada de componentes;
    - a seta tracejada `ComponentExecutor → Component` virou texto no próprio nó ("chamará prepare → execute dos componentes"), sem mudar o significado.
  - **Subgrafos sem ligações internas:** usam `direction TB`. Com `LR`, os nós ficavam empilhados.
  - **Diagrama de classes:**
    - passou a `direction LR`, mais legível;
    - ganhou cores por estado com `style` por classe (`cssClass` não teve efeito visual no 11.12.0);
    - perdeu a multiplicidade `"1"` em `Event → ArtifactReference`, que se sobrepunha a `"0..*"`.
  - **Demonstração:** rótulos `prepare: materialize` e `execute: dematerialize` e os resultados verificados (17 detecções; RBC 15, WBC 1, Platelets 1).
- **Pasta local fora do Git:** `/home/visioer/Projetos/apresentacao-mlops-workflows/`. O diretório pai não é repositório (`git rev-parse` falha). Conteúdo:
  - diagramas SVG e PNG;
  - imagem original e anotada;
  - JSONs, `SHA256SUMS` e roteiro;
  - o script `demo/executar_demo.py`, que encadeia à mão `ObjectDetectionComponent` + `YoloDetector`, `DetectionVisualizationComponent` e `ClassCountingComponent`, sem alterar o repositório.
- **Verificação:**
  - os resultados da execução das 14:09 foram copiados sem sobrescrever os originais;
  - o ensaio do roteiro, rodado com o ONNX real, produziu `detections.json`, `class_counts.json` e `annotated.png` idênticos byte a byte (`cmp`), também no plano B, que roda sem inferência;
  - os SVG foram abertos no Chromium headless, com todos os rótulos presentes.
- **Limitação:** a renderização no GitHub não foi conferida, inclusive o `style` do diagrama de classes.

**Visão geral da arquitetura para apresentação ao time** (só documentação; plano aprovado pelo usuário com ajustes; nada commitado)

- **Novo:** [visão geral da arquitetura](diagrams/architecture-overview.md), com legenda de quatro estados (`rc`, PR aberto, experimental, não implementado). A página tem:
  - diagrama de camadas;
  - diagrama da demonstração manual;
  - roteiro de apresentação;
  - diagrama de classes;
  - respostas às 8 perguntas sobre como as camadas se ligam;
  - evolução baseada em commits e PRs;
  - o que falta para a execução ponta a ponta;
  - quatro decisões pendentes e as divergências encontradas.
- **Investigação:** código de `mlops_workflows/`, `origin/rc`, `gh pr list` e `git grep` nas branches remotas. Nenhuma branch implementa `ComponentExecutor`, `WorkflowRunner`, `PipelineSelector` ou `PipelineRepository`. Na `rc` ainda estão o `Step` e o `Pipeline` antigos (dataclasses).
- **Demonstração executada** com o YOLO real (`best.onnx`, `BloodImage_00236.jpg`), com saída fora do repositório:
  - `examples/demo_class_counting.py --model` gerou 17 detecções (15 RBC, 1 WBC, 1 plaqueta);
  - o `DetectionVisualizationComponent` rodou sobre o `detections.json` salvo, e a imagem anotada foi conferida visualmente;
  - o trecho Python da página foi executado como documentado.
- **Achado:** o trecho de visualização rodado por caminho (`uv run python arquivo.py`) fora do repositório falha com `ModuleNotFoundError`. A página documenta a forma que funciona: `uv run python - < arquivo.py`, a partir da raiz do repositório.
- **Decisões pendentes registradas** em [riscos](references/risks-and-open-questions.md#perguntas-pendentes), sem ADR:
  - dono do destino das saídas;
  - passagem de artefatos entre etapas;
  - ligação do `Event.sensor_data` à primeira etapa;
  - identidade no `StepSelector` e execução distribuída.
- **Divergências apontadas, sem reescrever ADRs:**
  - assinatura do `ComponentExecutor` no ADR 001;
  - `"2..*" Step` no modelo de classes;
  - status do ADR 012 ("não foi commitado");
  - modelo antigo na `rc`;
  - `prepare()` do `ObjectDetectionComponent`;
  - `isinstance` nos componentes;
  - responsabilidade dupla na docstring do `PipelineSelector`.
- **Atualizados:**
  - índices de `docs/` e de `diagrams/`;
  - uma linha de link em `pipeline-architecture.md` e em `current-pipeline.md`, sem alterar o Mermaid;
  - `status.md` (integração por branch e caminho `--model` executado);
  - `risks-and-open-questions.md`, `provenance.md` e `handoff.md`.
- **Não alterados:** código, contratos, componentes, experimentos, ADRs e diagramas do ADR 001.
- **Mermaid não renderizado localmente** (não há renderizador instalado); conferir no GitHub.

## 2026-12-01

**VISRES-308 — `StepSelector` versionado em PR empilhado sobre o #12** (autorizado pelo usuário; nenhum merge)

- **Branch `feature/selecao-etapas`:** avançada por fast-forward até a ponta do #12. Recebeu um commit de código e um de documentação, e o PR novo tem base `feature/estrutura-pipeline`.
- **Código:** `mlops_workflows/step_selector/`, `tests/unit/step_selector/` e a remoção do esqueleto `StepSelector` em `domain.py`.
- **Adaptações de 01/12/2026:**
  - `@validate_call` estrito com `InstanceOf` no lugar de `_check_types` (ADR 014, seção de atualização);
  - `pipeline.steps` no lugar de `all_steps`, sem tratamento especial das etapas terminais e sem lógica de conclusão (ADR 015, seção de atualização);
  - 32 testes, inclusive várias etapas terminais, ramo concluído com outro pendente e declaração fora da ordem topológica.
- **Documentação:** [ADR 013](adr/013-step-selection.md); [seleção de etapas](references/step-selector.md); seção do `StepSelector` em `contracts.md`; diagrama [arquitetura atual do pipeline](diagrams/pipeline-architecture.md) (o Mermaid não foi renderizado localmente); nota de 30/11/2026 no ADR 001 e no modelo de classes; `transitional-mechanisms.md`.
- **Verificação:** suíte principal **432 passed, 1 skipped**; Ruff (`ruff_files`) e `okf_lint` OK. O estado final das duas branches foi conferido contra o estado local aprovado.

**VISRES-305 — revisão do `Pipeline` versionada no PR #12** (autorizada pelo usuário; nenhum merge, rebase ou force-push)

- **Commits novos no PR #12**, sem reescrever o histórico: um commit de processo (`CLAUDE.md` e playbooks), um de código (`Step`, `Pipeline` e testes) e um de documentação.
- **Processo (commit separado, decisão do usuário):**
  - `CLAUDE.md` ganhou a regra de usar o Pydantic em vez de `isinstance`/`TypeError` e a conferência do Git antes da entrega;
  - o Ruff passou a rodar com a função `ruff_files`: arquivos versionados, inclusive `experiments/`, mais os novos fora de `experiments/`, sem os arquivos de terceiros não versionados (decisão de 27/11/2026);
  - atualizados `docs/CLAUDE.md`, `playbooks/test-locally.md` (seção "Conferir o Git antes da entrega"), `playbooks/document-a-change.md` e `references/tooling.md`.
- **Pydantic em `Step` e `Pipeline`** ([ADR 014](adr/014-pydantic-pipeline-layer.md)):
  - `BaseModel` com `strict`, `extra="forbid"` e `frozen`;
  - `InstanceOf` nos campos de modelos, para recusar `dict` e guardar as instâncias sem cópia;
  - tipo e estrutura levantam `ValidationError`;
  - `invalid_pipeline_error.py` removido.
- **Etapas terminais sem finalização** ([ADR 015](adr/015-terminal-steps-without-finalization.md)):
  - `Pipeline(pipeline_id, steps)`, sem `finalization` nem `all_steps`;
  - regras de finalização removidas;
  - ordem de declaração livre;
  - ramos independentes válidos;
  - itens 8–11 confirmados pelo usuário, com o item 9 corrigido por ele: contar etapas não basta, e o sucesso exige todas as etapas efetivamente concluídas, com andamento consistente;
  - a regra fica só na docstring de `WorkflowRunner.run`, sem implementação.
- **Testes:** `tests/unit/pipeline/` com 43 passed. Suíte principal no estado do PR #12: **400 passed, 1 skipped**. Sem modelos reais.
- **Documentação:** ADRs 014 e 015; seções de atualização no ADR 012 e nota no ADR 001, sem apagar o texto anterior; notas de divergência nos diagramas do ADR 001, sem alterar o Mermaid; `pipeline.md`, `contracts.md` (`Step`/`Pipeline`), invariantes (I6), `test-suite.md`, `status.md`, `provenance.md`, `repository-structure.md`, índices e handoff.
- **Fora deste PR:** o `StepSelector` (VISRES-308) vem num PR empilhado sobre o #12.

**`.gitignore` para qualquer dado pesado** (decisão do usuário; PR #14)

- O `.gitignore` da raiz passou a ignorar `experiments/*/{models,bin,data,inputs}/` e `*.onnx`, `*.gguf`, `*.safetensors`, `*.pt`, `*.pth`, `*.ckpt`, `*.tar.gz` e `*.zip`, para qualquer experimento atual ou futuro.
- Verificado na época: nenhum arquivo versionado em `main`, `feature/experimentos-e2e` ou `feature/experimentos-florence-qwen` casava com os padrões novos (`git check-ignore --no-index`). Em 15/12/2026, a mesma conferência foi repetida sobre a `rc` (veja abaixo, em 2026-12-15).
- Atualizados: [criar um experimento](playbooks/create-experiment.md) (seção do Git e checklist), [status](references/status.md) e `handoff.md`.

**Playbook "Criar um experimento"** (pedido do usuário; só documentação, nenhum código alterado, nenhum modelo executado; PR #14)

- Novo [criar um experimento](playbooks/create-experiment.md). O ciclo vai da hipótese e do critério de sucesso até a decisão:
  - plano e aprovação;
  - pasta e ambiente isolado;
  - pesos e dados;
  - execução com teto de memória;
  - adaptador e saídas;
  - testes e avaliação;
  - relatório e documentação.

  O playbook termina com um checklist.
- Cada item é marcado como **regra** (`CLAUDE.md`, invariante ou ADR), **convenção** (observada nos experimentos MIRAGE, Florence-2, Qwen3-VL e e2e) ou **proposta**. Duas partes são **propostas**, ainda não aprovadas: a seção de decisão (promover, continuar ou descartar) e a definição do critério de sucesso antes de rodar.
- **Divergências encontradas na branch de origem (`feature/experimento-mirage`), verificadas e não corrigidas:**
  - o código de `experiments/{florence2,qwen3vl,e2e}/` faltava naquela branch;
  - o `.gitignore` da raiz não cobria `models/`, `bin/` nem `data/`;
  - o comando de verificação citava testes de experimentos ausentes.

  As três foram **resolvidas pela integração da `rc`** em 15/12/2026, que versiona esse código e os `.gitignore` de cada experimento.
- **Divergência ainda em aberto:** a [I11](references/invariants.md) exige o `TextDetectionParser`, mas o Florence-2 e o Qwen3-VL usam adaptadores próprios, sem ADR. Fica para decisão do usuário.

## 2026-11-30

**VISRES-308 — `StepSelector` em pasta própria** (plano aprovado pelo usuário com três ajustes; não commitado, aguardando revisão)

- **Branch:** `feature/selecao-etapas`, criada com autorização a partir de `feature/estrutura-pipeline` (`54a8bb4`, PR #12). O `experiments/` não versionado foi preservado.
- **Código novo:** `mlops_workflows/step_selector/{__init__,step_selector,invalid_execution_state_error}.py`. `StepSelector.execute(pipeline, started_steps, completed_steps)` devolve as etapas não iniciadas com todas as dependências concluídas, na ordem de `all_steps`. Não guarda estado e não executa nada.
- **Alterado:** `mlops_workflows/domain.py` perdeu o esqueleto `StepSelector` e o import de `Step`, que ficou sem uso. Nenhum componente existente mudou.
- **Decisões** ([ADR 013](adr/013-step-selection.md), aceito): seleção por `step_name`; etapas recebidas comparadas por **identidade** com as do pipeline (ajuste 1 do usuário, com a limitação para execução distribuída documentada); `started_steps` cumulativo; validação estrita com `InvalidExecutionStateError(ValueError)`; `TypeError` também para `started_steps`/`completed_steps` que não sejam `list` (ajuste 3); finalização sem tratamento especial.
- **Testes:** `tests/unit/step_selector/` com `PlaceholderComponent` local no `conftest.py` (ajuste 2: o de `tests/unit/pipeline/` não foi movido). 29 passed. Suíte principal **423 passed, 1 skipped** (o skip é o YOLO real). Sem modelos reais. Os testes dos experimentos não existem nesta branch (ficam nos PRs #9–#11): o comando não coletou nenhum teste.
- **Ajustes da revisão do código** (pedidos pelo usuário): a mensagem de etapa estranha ao pipeline lista cada nome uma vez só, na ordem da primeira ocorrência (antes, `detect, detect` quando a etapa estava nas duas listas), com um teste novo; `test_leaves_inputs_unchanged` passou a conferir com `is` que os itens das listas continuam os mesmos objetos. Agora **30 passed** no seletor e **424 passed, 1 skipped** na suíte principal.
- **Ruff:** `ruff format` ajustou uma linha do `step_selector.py`; depois, `ruff check` e `ruff format --check` OK nos arquivos versionados e novos. `okf_lint` OK.
- **Documentação:** nova [seleção de etapas](references/step-selector.md); nota de 30/11/2026 no [ADR 001](adr/001-workflow-architecture.md), sem alterar o texto original; nova seção do `StepSelector` em `contracts.md`; nota de divergência em `diagrams/class-model.md`, sem alterar o Mermaid; atualizados `pipeline.md` (inclusive a frase desatualizada que dizia que a VISRES-305 não estava commitada), `status.md`, `test-suite.md`, `repository-structure.md`, `transitional-mechanisms.md`, `provenance.md`, índices e este handoff.
- **Jira:** VISRES-308 lida em 30/11/2026; status não alterado.

## 2026-11-27

**VISRES-305 versionada e PR #12 aberto** (autorizado pelo usuário; nenhum merge)

- Conferido antes do commit: `Step` recusa com `TypeError` um `component` que não seja `Component` e itens de `input_artifacts`/`output_artifacts` que não sejam `ArtifactReference`. Os testes cobrem os três campos, e os 37 testes de `tests/unit/pipeline/` passam.
- Commit `0b457f1` na `feature/organizar-pipeline` (local, sem push). Levado com `cherry-pick -x`, sem conflitos, para a branch nova `feature/estrutura-pipeline`, criada a partir de `feature/contagem-classes` (#8). Na nova branch o commit é `9810163`.
- **Sem experimentos no PR:** o commit transportado tem 21 arquivos, nenhum em `experiments/`. O patch é idêntico ao original, e o diff de `experiments/` em relação ao #8 está vazio.
- **Verificação na nova base, sem modelos reais:** suíte principal **394 passed, 1 skipped** (o skip é o YOLO real); `okf_lint` OK; `ruff check` e `ruff format --check` OK nos arquivos versionados.
- **Problema observado:** `ruff check .` acusa 492 erros, todos em arquivos não versionados de `experiments/florence2/models/` (código do Florence-2 baixado localmente). Nesta base eles aparecem porque os `.gitignore` de `experiments/` só existem nas branches dos experimentos. Os arquivos não foram apagados nem versionados.
- **PR [#12](https://github.com/iagopirone/mlops-workflows/pull/12):** base `feature/contagem-classes`, 1 commit, 21 arquivos, `MERGEABLE`. Ordem de revisão: #5 → #6 → #7 → #8 → #12.
- **Depois da abertura:** o usuário aprovou o PR #12 e autorizou um commit só de documentação (`docs/log.md`, `docs/handoff.md`, `docs/references/status.md`) com o registro da abertura. Decisão do usuário: os arquivos do Florence-2 não são modificados, e o Ruff passa a rodar nos arquivos Python versionados, porque a verificação global está sendo afetada por esses arquivos externos não versionados.

**Divisão do PR #4 publicada: PRs #5 a #11 abertos e PR #4 fechado** (autorizado pelo usuário: push, PRs, fechamento do #4 e comentário no Jira)

- **Push** das sete branches, sem force push. O hook `protected-branches` passou, e as alterações locais da VISRES-305 foram preservadas (15 entradas no `git status`, como antes).
- **PRs empilhados abertos** (nenhum mesclado). A numeração segue a do plano (1–4, 5a–5c). O quarto PR da divisão é o #8, não o PR #4 original:

| Parte | PR | Branch | Base |
|---|---|---|---|
| 1 | [#5](https://github.com/iagopirone/mlops-workflows/pull/5) | `docs/padrao-okf` | `rc` |
| 2 | [#6](https://github.com/iagopirone/mlops-workflows/pull/6) | `feature/artefatos-texto-relatorio` | `docs/padrao-okf` |
| 3 | [#7](https://github.com/iagopirone/mlops-workflows/pull/7) | `feature/componentes-multimodais` | `feature/artefatos-texto-relatorio` |
| 4 | [#8](https://github.com/iagopirone/mlops-workflows/pull/8) | `feature/contagem-classes` (VISRES-337) | `feature/componentes-multimodais` |
| 5a | [#9](https://github.com/iagopirone/mlops-workflows/pull/9) | `feature/experimento-mirage` | `feature/componentes-multimodais` |
| 5b | [#10](https://github.com/iagopirone/mlops-workflows/pull/10) | `feature/experimentos-florence-qwen` | `feature/experimento-mirage` |
| 5c | [#11](https://github.com/iagopirone/mlops-workflows/pull/11) | `feature/experimentos-e2e` | `feature/experimentos-florence-qwen` |

- **Ordem de revisão indicada em todos os PRs:** #5 → #6 → #7 → #8 e, em paralelo sobre o #7, #9 → #10 → #11. A descrição do #9 diz explicitamente que o MIRAGE **não** foi executado.
- **Verificado antes de fechar o #4:**
  - as sete bases estão corretas;
  - cada PR contém exatamente os commits de origem previstos (lidos das linhas `cherry picked from`). Somados, são 16, o total do PR #4;
  - o número de arquivos é o mesmo no GitHub e no `git diff` local (73, 35, 16, 27, 12, 17, 14);
  - todos os PRs aparecem como `MERGEABLE`;
  - `git merge-tree` de #8 com #11 dá a árvore `8e264f0`, idêntica à de `dd2b50e`.
- **PR #4 fechado sem merge**, com um comentário listando os novos PRs. A branch `feature/integracao-mirage` continua no remoto, em `dd2b50e`.
- **Jira:** comentário na VISRES-337 com o link do #8. O status da tarefa não foi alterado.
- **Problema e solução:** `gh pr edit` falhou com um erro do GitHub (Projects classic descontinuado). As descrições foram atualizadas pela API REST (`gh api -X PATCH`).
- **Títulos e numeração corrigidos** (aprovado pelo usuário): os PRs tinham sido abertos com títulos diferentes dos propostos no plano (sufixo "[divisão do #4, parte N/7]" e textos encurtados), sem aprovação. Os títulos voltaram a ser os do plano e as descrições passaram à numeração 1–4/5a–5c, pela API REST. Foi acrescentado no PR #4 um comentário com a numeração corrigida. Código e branches não mudaram.
- **Correção de registro:** a entrada abaixo dizia que o PR #4 tinha 14 commits. O GitHub mostra 16, e todos estão cobertos pela tabela.

**Divisão do PR #4 em PRs menores** (pedido do líder; plano aprovado pelo usuário; branches só locais, sem push)

- **Motivo:** o PR #4 tinha 14 commits, 172 arquivos e cerca de 18 mil linhas. O líder pediu PRs menores. O PR da VISRES-305 só será aberto depois que os novos forem reenviados.
- **Como:** os commits do #4 foram copiados com `cherry-pick -x`, sem alterar código, para branches novas a partir de `origin/rc` (mesma árvore de `d0fb7f2`). O trabalho foi feito num `git worktree` separado, sem trocar a branch nem mexer nas alterações locais da VISRES-305.

| # | Branch | Base | Commits de origem |
|---|---|---|---|
| 1 | `docs/padrao-okf` | `rc` | `de40726` |
| 2 | `feature/artefatos-texto-relatorio` | 1 | `165981d`, `c63a90d`, `f289fbc`, `c75e546`, `557897c`, `d3c737c` |
| 3 | `feature/componentes-multimodais` | 2 | `fb150f3`, `f780760`, `5bed40b` |
| 4 | `feature/contagem-classes` (VISRES-337) | 3 | `d003e39`, `dd2b50e` |
| 5a | `feature/experimento-mirage` | 3 | `da67bb6` |
| 5b | `feature/experimentos-florence-qwen` | 5a | `653c2d9`, `1404571` |
| 5c | `feature/experimentos-e2e` | 5b | `85d6bf3` |

- **Decisões (recomendação aceita pelo usuário):** experimentos em três PRs; documentação OKF num PR só, avisando que ela descreve código dos PRs seguintes; 4 e 5a–5c em paralelo sobre o 3.
- **Verificado:**
  - aplicando 4 sobre 5c, a árvore é **idêntica** à de `dd2b50e` (`git diff` vazio);
  - em cada branch, `ruff check`, `ruff format --check` e `okf_lint` OK;
  - suíte principal: 112 (1), 180 (2), 309 (3, 5a, 5b, 5c) e 357 (4) passed, sempre com 1 skipped (YOLO real);
  - experimentos: 168 (5a), 226 (5b) e 332 passed + 1 skipped (5c);
  - nenhum modelo real executado.
- **Pendente de autorização:** push das branches, abertura dos PRs e fechamento do #4 com um comentário apontando os novos. `feature/integracao-mirage` não será apagada.

## 2026-11-26

**VISRES-305 — ajuste final: tipos de `component` e dos artefatos** (pedido do usuário; não commitado)

- O usuário aprovou a arquitetura e o ADR 012 e pediu um ajuste: `Step.__post_init__()` passa a recusar com `TypeError` um `component` que não seja `Component` e itens de `input_artifacts`/`output_artifacts` que não sejam `ArtifactReference`.
- +4 testes em `test_step.py` (16 no arquivo; 37 em `tests/unit/pipeline/`).
- **Resultados:** suíte principal **394 passed, 1 skipped** (o skip é o teste do YOLO real); experimentos 332 passed, 1 skipped (rodados sem `E2E_ALLOW_REAL_MODELS`); `ruff check`, `ruff format --check` e `okf_lint` OK. **Nenhum modelo real executado**, a pedido do usuário; a rodada com ONNX não foi repetida.
- Documentação: [pipeline](references/pipeline.md), ADR 012 (atualização datada), suíte de testes, status e handoff.

**VISRES-305 — decisões 8–11 aprovadas e revisão final** (pedido do usuário; não commitado)

- O usuário aprovou os itens 8–11 do [ADR 012](adr/012-pipeline-structure-validation.md) e a imutabilidade limitada à estrutura, desde que documentada. O ADR passou a Aceito.
- **Revisão final, sem mudança de comportamento:**
  - docstring de `Step` corrigida (só a estrutura é imutável);
  - limitações documentadas em [pipeline](references/pipeline.md#limitações): tipo de `component` e dos artefatos não verificado, `hash` falha com artefatos, nomes não normalizados.
- **Correção de registro:** a entrada abaixo dizia "nenhum modelo foi executado". O código novo e os testes dele não executam modelos. Mas a verificação com `DETECTION_MODEL_PATH`/`DETECTION_IMAGE_PATH`, que deu 391 passed, rodou o teste de integração já existente `tests/integration/components/object_detection/test_object_detection_component.py`. Esse teste carrega o `best.onnx` local e faz **uma inferência real do YOLO em CPU** numa imagem. O comando está na verificação padrão do `CLAUDE.md`, mas não foi pedida autorização específica, como em tarefas anteriores. O teste do e2e com modelo real foi pulado (sem `E2E_ALLOW_REAL_MODELS`).

**VISRES-305 — `Step` e `Pipeline` em pasta própria, com validação da estrutura** (plano aprovado pelo usuário; não commitado, aguardando revisão)

- **Tarefa:** lida no Jira em 26/11/2026. Pasta própria para o `Pipeline`; validação de IDs duplicados, dependências externas e circulares; finalização como etapa com pré-requisitos; pipeline de exemplo e testes.
- **Branch:** `feature/organizar-pipeline`, criada a partir de `dd2b50e` com autorização do usuário.
- **Decisões aprovadas** ([ADR 012](adr/012-pipeline-structure-validation.md), itens 1–7):
  - `depends_on` por identificador (`tuple[str, ...]`), porque com objetos imutáveis seria impossível montar um ciclo e testar a regra;
  - estruturas `frozen` com tuplas;
  - finalização num campo próprio (`Pipeline.finalization`);
  - validação na criação, com `InvalidPipelineError(ValueError)`;
  - validações extras: IDs vazios, autodependência, dependência repetida, nenhuma etapa de processamento;
  - exemplo só estrutural, num teste.
- **Escolhas propostas, aguardando aprovação** (ADR 012, itens 8–11):
  - regras locais da etapa no `Step`;
  - `TypeError` para tipos errados (listas, IDs que não são texto, itens que não são `Step`);
  - só o primeiro problema é informado;
  - dataclass em vez de Pydantic.
- **Imutabilidade rasa (verificado):** referências de artefatos e componentes dentro das etapas continuam mutáveis.
- **Código:**
  - novos: `mlops_workflows/pipeline/{step,pipeline,invalid_pipeline_error}.py`;
  - `domain.py` só troca as definições de `Step` e `Pipeline` pela importação; `Event`, `PipelineRepository` e os esqueletos não mudaram;
  - nenhum componente existente foi alterado; o código novo não executa modelos (a verificação com ONNX rodou o teste de integração do YOLO; veja a correção acima).
- **Testes:**
  - 33 novos em `tests/unit/pipeline/` (12 de `Step`, 19 de `Pipeline`, 2 do exemplo);
  - suíte principal **390 passed, 1 skipped** sem ONNX e **391 passed** com o ONNX real;
  - experimentos 332 passed, 1 skipped (inalterado);
  - `ruff check`, `ruff format --check` e `okf_lint` OK.
- **Documentação:**
  - novos: [pipeline e etapas](references/pipeline.md) e ADR 012;
  - nota datada no [ADR 001](adr/001-workflow-architecture.md#nota-de-26112026-step-e-pipeline-implementados-visres-305), sem alterar o texto original;
  - divergência anotada no [modelo de classes](diagrams/class-model.md);
  - atualizados: estrutura do repositório, suíte de testes, proveniência, status e handoff.
- **Em aberto:** multiplicidade de entradas e saídas; ligação saída → entrada; componente concreto de finalização; orquestrador.

## 2026-11-23

**VISRES-337 — critérios conferidos no Jira** (pedido do usuário)

- Com o conector Atlassian reconectado, a VISRES-337 foi lida no Jira. A descrição e o critério de conclusão coincidem com os critérios colados pelo usuário e estão atendidos pelo commit `d003e39`; nenhuma divergência.
- Comentário na VISRES-337 só com o link do PR #4, a pedido do usuário. O status da tarefa não foi alterado.

**VISRES-337 — revisão do código, aprovação e versionamento** (autorizados pelo usuário)

- Revisão final sem mudança de código: contratos, validação estrita (testada com JSONs: negativos, `true`, `2.0`, `"2"`, campo ausente ou extra recusados), `None` × `[]`, revalidação na leitura, detecções não alteradas, tipos de `prepare()`/`execute()`.
- Duas limitações encontradas e **mantidas por decisão do usuário**, registradas no [ADR 011](adr/011-class-counting-component.md#atualização-de-23112026-revisão-do-usuário) e no [artefato](references/artifact-class-count.md#limitações): chave repetida no JSON aceita na leitura (o último valor vence); `ClassCount` mutável sem revalidação na atribuição.
- Decisões 5–10 do ADR 011 aprovadas (novo artefato, `detection_count`, ordem das classes, método privado de contagem); ADR 011 passou a Aceito.
- Commit autorizado: `feat(counting): implementa contagem de classes por domínio (VISRES-337)`, enviado ao PR #4 sem reescrever histórico.

**VISRES-337 — `ClassCountingComponent` implementado** (pedido do usuário; não commitado, aguardando revisão)

- O Jira não foi lido: o conector Atlassian falhou e pede login. Os critérios usados são os colados pelo usuário.
- **Código novo:**
  - `mlops_workflows/artifacts/class_count/`: `ClassCount` (Pydantic estrito com regras de consistência), `ClassCountContent` (grava JSON) e `ClassCountReference` (lê e revalida);
  - `mlops_workflows/components/class_counting/class_counting_component.py`: `prepare()` exige um `DetectionReference` e devolve `DetectionContent`; `execute()` conta por `cls` e grava a contagem;
  - `examples/demo_class_counting.py`: `--detections` (qualquer fonte) ou `--model`/`--image` (YOLO); `--classes` omitido → `None`, sem nomes → `[]`.
- **Regras (aprovadas na tarefa):** `None` conta tudo; `[]` não conta nada; classes configuradas sem detecção aparecem com zero; o que está fora do domínio vai para `excluded` e não entra no total; sem filtro de confiança; sem normalizar nomes; sem lista embutida; o detector não é executado nem alterado.
- **Escolhas de implementação (proposta):** novo par de artefato (o `execute()` precisa devolver uma referência persistida e nenhum tipo existente representa contagens); campo `detection_count` para verificar `total + soma(excluded)`; ordem configurada no modo restrito e de primeira ocorrência no genérico; construtor copia a lista e rejeita duplicatas. [ADR 011](adr/011-class-counting-component.md).
- **Testes:** +48 (24 do artefato, 22 do componente, 2 de integração com `FakeDetector` e com o parser de texto). Suíte principal **357 passed, 1 skipped** (era 309 + 1); experimentos **332 passed, 1 skipped** (inalterado). `ruff check`, `ruff format --check` e `okf_lint` OK. Nenhum modelo executado.
- **Exemplo verificado** com `--detections` sobre JSONs já salvos e fora do Git: YOLO (17 detecções: RBC 15, WBC 1, Platelets 1) e Qwen3-VL (23 detecções com `conf: null`); entradas com o mesmo SHA-256 depois da execução.
- **Documentação:** [contagem](references/component-class-counting.md), [artefato](references/artifact-class-count.md), ADR 011, componentes, artefatos, estrutura do repositório, suíte de testes, pipeline atual, testar localmente, proveniência, status e handoff.

## 2026-11-19

**Testes de `DetectionContent` e fixtures compartilhadas do relatório** (pedido do usuário)

- Novo `tests/unit/artifacts/detection/test_detection_content.py` (17 testes): `data` obrigatório; lista vazia aceita; rejeita o que não é lista (incluindo tupla, pelo modo estrito), itens que não são `Detection`, campos extras e atribuição inválida; `dematerialize()` devolve o local, grava todos os campos em ordem, mantém `conf` nulo como `null`, grava lista vazia, cria as pastas e sobrescreve o arquivo. O arquivo é lido com `json`, sem `DetectionReference.materialize()`.
- Não testado, por não ser promessa da implementação: formato textual do JSON (indentação) e escape de caracteres fora do ASCII.
- Construtores e constantes do relatório, antes duplicados em `test_execution_report.py` e `test_execution_report_reference.py`, passaram sem alteração para `tests/unit/artifacts/report/conftest.py`, expostos como fixtures (`make_run`, `make_evaluation`, `make_report`, `yolo_model`, `qwen_model`, `passed_checks`, `sha256`). Nos testes mudaram só as chamadas e as assinaturas; as asserções são as mesmas.
- Resultados: detection 27 passed; report 40 passed (inalterado); suíte principal **309 passed, 1 skipped** (292 + 17); experimentos 332 passed, 1 skipped; cada arquivo de report e o novo arquivo de detection também passam isolados.

**Testes de artefatos separados em content e reference** (aprovado pelo usuário)

- Cada arquivo de teste de artefato foi dividido para espelhar o código: `test_<tipo>_content.py` e `test_<tipo>_reference.py`, nos unitários e na integração (agora em `tests/integration/artifacts/<tipo>/`). `Detection` e o modelo `ExecutionReport` têm arquivo próprio.
- Ida e volta fica no arquivo de reference (decisão do usuário).
- Os 69 testes foram movidos sem mudar o corpo (conferido comparando a árvore sintática de cada função com a versão commitada); total inalterado: **292 passed, 1 skipped**.
- `detection/` não tem `test_detection_content.py`: nenhum teste exercita o `DetectionContent` isoladamente.
- Os construtores do relatório (`report()`, `run()`, `evaluation()`, `record()` e constantes) ficaram duplicados em `test_execution_report.py` e `test_execution_report_reference.py`: sem `__init__.py` nos testes, compartilhar exigiria transformá-los em fixtures e alterar os testes.
- Convenção registrada na [suíte de testes](references/test-suite.md) e no playbook [criar artefato](playbooks/create-artifact.md).

**Commits, PR e Jira** (autorizados pelo usuário)

- Trabalho da branch dividido em 12 commits por responsabilidade; ordem e motivo no [plano de commits](plans/2026-11-17-plan-commits.md#atualização-de-19112026-execução-autorizada).
- PR empilhado com base em `feature/implementar-componentes` (o #3 segue aberto).
- Comentário na VISRES-331 com o link do relatório publicado e o caminho do [resumo](reports/2026-11-19-local-multimodal-detection-summary.md) no repositório.
- O relatório também foi publicado como página privada no claude.ai; quem não tiver acesso precisa que o autor compartilhe pelo menu Share.

**Relatório técnico resumido para a liderança** (sem execução de modelos nem alteração de código)

- [Relatório resumido](reports/2026-11-19-local-multimodal-detection-summary.md): objetivo, modelos, ambiente, metodologia, resultados Qwen A × YOLO (copiados sem alteração do [relatório de 18/11](reports/2026-11-18-qwen3vl-bccd-evaluation.md)), dificuldades, limitações, leitura E8 **inconclusiva** e por que ela não justifica adotar o Qwen como detector.
- Hash do `report.json` reconferido (`bbad3aec…`) e 474 linhas em `SHA256SUMS`.
- Por decisão do usuário (19/11/2026), o relatório cobre só os modelos testados; a proposta de um próximo modelo, escrita no mesmo dia, foi descartada e removida.
- Divergência corrigida no handoff: o avaliador usa pareamento ótimo desde 18/11/2026 ([ADR 010](adr/010-optimal-bipartite-matching.md)), não guloso.
- Divergências corrigidas no handoff: o avaliador já tem avaliação sem classe e já foi usado com dados reais.
- Escopo das respostas válidas explicitado no resumo, conferido no `report.json`: Qwen A 20/20; todos os prompts do Qwen 79/80 (o "99/100" do relatório de 18/11 inclui as 20 execuções do YOLO).

## 2026-11-18

**Avaliação do Qwen3-VL no BCCD: 20 imagens concluídas** (noite; autorizado; mesmos parâmetros)

- **Execução das 18 restantes:**
  - Qwen 72/72 prompts com `returncode 0`, 8/8 verificações em todas, 0 OOM, 0 swap no processo, cgroup ≤ 2,90 GiB;
  - código congelado inalterado; piloto preservado;
  - 1/80 saídas inválidas (WBC em 00068, JSON cortado).
- **Relatório consolidado** (`outputs/e2e/2026-11-18-qwen3vl-bccd/report.json`, SHA-256 `bbad3aec…`): 100 execuções, 12 avaliações, verificado; 474 arquivos com SHA-256.
- **Resultados (308 objetos):**
  - YOLO: P 0,763, R 0,731, IoU 0,816;
  - Qwen A com classe: P 0,307, R 0,286, IoU 0,693 (RBC 0,31/0,26; WBC 0,33/0,95; plaquetas 0); sem classe: TP 102 (+14; RBC→WBC 11, plaquetas→WBC 3), R 0,33;
  - Qwen B: WBC R 0,90; RBC R 0,25; plaquetas R 0,07 (a caixa do glóbulo branco rotulada "platelet");
  - custo: 110,6 s por imagem com 4 prompts, 35,3 s só com A;
  - E8: inconclusivo.
- **Documentação:** [relatório da avaliação](reports/2026-11-18-qwen3vl-bccd-evaluation.md), plano (seção 12), status e handoff. Nenhum teste novo (nenhuma mudança de código nesta etapa).

**Proveniência do YOLO `v0`** (noite; investigação só de leitura; registro aprovado pelo usuário)

- **Fatos:**
  - `models/v0/best.pt` e `best.onnx` vêm do commit inicial `b37eca2` (16/06/2026, Fernando Akio Pucci), sem alterações posteriores;
  - o ONNX avaliado é esse arquivo (hash Git igual);
  - o upstream `aqilputi/mlops-pipeline-challenge` tem um commit só;
  - `prep_data.py` lê só `data/raw` (70/15/15, semente 42 → 63/14/14);
  - as 20 imagens selecionadas estão no `stream`, nenhuma no seed.
- **Declaração do autor:** o v0 foi "treinado só no seed".
- **Indícios:** metadados do `best.pt` (`dataset/data.yaml`, `runs/v0_train`) e do ONNX (16 s depois, `opset 12`, `simplify`).
- **Indisponível:** o `dataset/` real do autor, os argumentos e os logs.
- **Conclusão:** risco de vazamento baixo, ausência **não comprovada**. Sem comparação numérica PT × ONNX (decisão do usuário).
- Registrado no [piloto](reports/2026-11-18-qwen3vl-bccd-pilot.md) e no [plano](plans/2026-11-18-plan-qwen3vl-bccd-evaluation.md).

**Avaliação no BCCD: 18 imagens restantes iniciadas** (autorizado)

- Piloto e seleção conferidos antes (60/60 hashes; BCCD OK); código congelado em `code-frozen.SHA256SUMS`.

**Avaliação no BCCD: piloto em 2 imagens (BloodImage_00007 e 00011)** (noite; autorizado pelo usuário; modelos reais)

- **Verificações prévias:**
  - hashes da seleção, das imagens, dos XML e dos 743 arquivos do BCCD OK;
  - convenção de pixels sustentada por bordas simétricas (237 em x = 1 e 237 em x = 640) e pelo formato VOC (inferência, sem especificação formal);
  - anotações desenhadas sobre as imagens (`draw_ground_truth.py`, +1 teste);
  - mapeamento exato de rótulos confirmado;
  - 5,4 GiB disponíveis; nenhum processo de inferência concorrente.
- **Código:** subconjunto `completed_inferences` (exclui só as falhas de infraestrutura) no relatório e na ferramenta (+2 testes).
- **Execução:**
  - Qwen: 8 prompts, todos `returncode 0`, JSON válido, 8/8 verificações; cgroup 2,90 e 2,63 GiB; sem OOM nem swap no processo; ~66 s por imagem;
  - YOLO real: 4/4 verificações;
  - `ExecutionReport` gravado, relido e com todos os hashes conferidos.
- **Sensibilidade:** origem em 0 contra origem em 1 não muda TP/FP/FN; IoU médio ±0,002.
- **Métricas (37 objetos):**
  - YOLO: TP 16, FP 10, FN 21, P 0,62, R 0,43, IoU 0,84;
  - Qwen A com classe: TP 2, FP 12, FN 35, P 0,14, R 0,05; sem classe: TP 3;
  - Qwen B: WBC 2/2 (IoU 0,73); RBC 0/34 (caixa da imagem inteira); plaquetas 0 (caixa do glóbulo branco rotulada "platelet").
- **Relatório:** [piloto](reports/2026-11-18-qwen3vl-bccd-pilot.md), com as ressalvas (2 imagens, arquiteturas diferentes, procedência do YOLO).
- **18 imagens restantes aguardam autorização.**

**Avaliação quantitativa do Qwen3-VL no BCCD: Fase 1 (preparação)** (noite; aprovada pelo usuário; **nenhuma inferência**)

- **Q1, pareamento ótimo** ([ADR 010](adr/010-optimal-bipartite-matching.md)):
  - algoritmo húngaro só com a biblioteca padrão: mais TP primeiro, depois maior soma de IoU;
  - modo independente de classe com matriz de confusão;
  - testes: contraexemplo do *greedy* (1 TP × 2 TP), 80 casos aleatórios contra força bruta. **168 passed** no 3.12 e no 3.10.
  - *Problema encontrado:* a primeira força bruta do teste ignorava predições extras; corrigida.
- **Q2, extensão mínima do relatório** ([ADR 009](adr/009-execution-report-artifact.md)): `llamacpp_gguf`/`qwen3vl`; `class_aware`, `subset` e `confusion` na avaliação, com padrões compatíveis. 39 testes.
- **Driver e avaliação do Qwen:**
  - `run_qwen_pipeline` com 8 verificações de inferência real; resposta inválida = "inferência concluída, zero detecções utilizáveis";
  - experimentos A (`joint_detection`) e B (`class_conditioned:<classe>`, classe do prompt);
  - sensível e independente de classe, mais a visão só com respostas válidas;
  - mapeamento exato dos 3 rótulos dos prompts, com os rótulos originais preservados;
  - duplicatas exatas e quase duplicatas.
  - 16 testes novos; `run_qwen.py` passou a gravar `started_at`.
- **Q5, BCCD:**
  - `Shenggan/BCCD_Dataset` @ `d272fb14…` (MIT), em `experiments/e2e/data/` (fora do Git), com SHA-256 dos 743 arquivos;
  - pixels de 1 a 640/480 → `--pixel-origin one`;
  - 2 caixas degeneradas no conjunto, fora da seleção.
- **Q4, vazamento:** as 91 imagens do `raw` do kit são idênticas às do BCCD; 20 das 72 de teste estão nele e foram excluídas. Ausência de vazamento nas demais **não comprovada**.
- **Seleção congelada:** 20 imagens (19:09:51Z), 308 objetos (RBC 260, WBC 21, Platelets 27), 7 exclusões e 3 substituições, todas pelo `raw`. Manifesto da Fase 2 validado.
- **Verificação:** `ruff` OK; suíte principal **291 passed, 1 skipped**; testes de `experiments/` **330 passed, 1 skipped**; `okf_lint` OK.
- **Fase 2 (20 imagens × 4 prompts do Qwen + YOLO) aguarda autorização.** Comandos e custo no [plano](plans/2026-11-18-plan-qwen3vl-bccd-evaluation.md#9-atualização-de-18112026-decisões-aprovadas-e-fase-1-concluída).

**Qwen3-VL: `official_sampling` completo e plano de avaliação quantitativa** (noite; autorizado pelo usuário)

- **"white blood cell":** JSON válido, `[319, 456, 678, 902]` → `[204, 219, 434, 433]` px, 10,4 s.
- **"platelet":** *"There are none."*, sem JSON → `invalid_output`. A afirmação é falsa: há plaquetas visíveis.
- Pico do cgroup 2,68 GiB; sem OOM nem swap no processo.
- **Comparação consolidada** (3 configurações × 4 prompts) no relatório e em `outputs/comparison-2026-11-18.json`. `official_sampling` foi a melhor configuração observada (JSON válido em 3 de 4, sem degeneração); plaquetas nunca localizadas; rótulos trocados em parte das caixas.
- **Plano de avaliação no BCCD** (20 imagens, experimentos A e B, passada sem classe, matriz de confusão, riscos de vazamento, ~35 min de CPU): [plano](plans/2026-11-18-plan-qwen3vl-bccd-evaluation.md), decisões Q1–Q5.
- **Nada baixado; `combined` e outras sementes não executadas.**

**Qwen3-VL: parâmetros oficiais de geração (`official_sampling`)** (noite; autorizada pelo usuário; resolução original; mesmo teto)

- Muda **só** os amostradores (`temp 0.7`, `top-p 0.8`, `top-k 20`, `min-p 0`, `repeat-penalty 1.0`, `presence-penalty 1.5`); `seed 42`, `-n 1024` e `-c 4096` iguais.
- **"red blood cell":** JSON válido e completo, 16 caixas, 0 duplicadas exatas, 0 quase duplicadas, 31,3 s. Na original: inválido, 28 caixas e 14 duplicadas.
- **As três juntas:** JSON válido e completo, 23 caixas (21 red, 2 white, nenhuma platelet), 0 duplicadas exatas, 1 quase duplicada, 54,7 s. Na original: inválido, 13 duplicadas exatas.
- **Memória:** pico do cgroup 2,16 a 2,18 GiB; `VmHWM` ~3 260 MiB; swap do processo 0; sem OOM.
- **Observação visual:** glóbulo branco com o rótulo correto no prompt combinado; uma caixa "white" numa região de hemácias; caixas sobrepostas; plaquetas não indicadas. Sem anotação humana, então não há medição de precisão; uma semente só.
- **Código:** `compare.py` ganhou `near_duplicate_pairs_iou50`, reutilizando o `box_iou` do avaliador (+1 teste; 39 passed). A comparação consolidada está em `outputs/comparison-2026-11-18.json`.
- **`combined` não executada**, conforme pedido. A execução interrompida anterior segue fora da comparação.

**Qwen3-VL: configuração com 1024 tokens de imagem** (noite; autorizada pelo usuário; mesmo teto, sem swap no processo)

- **Executor:** `run_qwen.py` ganhou configurações nomeadas (`original`, `tokens1024`, `official_sampling`, `combined`) e `--prompts`. Cada configuração muda uma única variável (6 testes novos). `compare.py` faz a comparação só lendo as saídas (3 testes). `experiments/qwen3vl/tests`: 38 passed.
- **Opções do binário `b12119` confirmadas:** `--image-min-tokens`, `--presence-penalty`, `--top-k`, `--top-p`, `--min-p`, `--repeat-penalty`.
- **1024 tokens:**
  - aviso do llama.cpp sumiu;
  - codificação da imagem de ~5 a 6 s para ~24 a 32 s;
  - pico do cgroup 3,21 GiB; `VmHWM` do processo ~3,56 GiB (inclui os arquivos mapeados); sem OOM nem swap no processo.
  - **Prompts:** "white blood cell" igual e correto (greedy reprodutível); "red blood cell" com JSON válido, mas uma região de ~78% da imagem; "platelet" ainda a caixa do glóbulo branco; o prompt combinado continua cortado (10 duplicatas em vez de 13; 24 rótulos "red" e 5 "white").
  - **Sem melhora observável** na localização de células individuais.
- **Incidente:** `official_sampling` foi iniciada por engano no mesmo minuto em que o usuário pediu para esperar. O agente interrompeu; só o prompt "red blood cell" terminou. A pasta está preservada e marcada `INTERRUPTED-not-authorized`, fora da análise.
- **Pendente:** autorização para `official_sampling`.

**Prova de conceito real do Qwen3-VL-2B-Instruct GGUF Q4_K_M em CPU com llama.cpp** (noite; autorizada pelo usuário: ambiente isolado e só os arquivos oficiais necessários)

- **Preparação:**
  - MemAvailable 4,6 GiB, swap com cerca de 5,5 GiB usados, 150 GB livres; sem `cmake`.
  - Runtime: binário oficial do llama.cpp `b12119` (04/11/2026, só CPU, digest conferido), escolhido por prudência no lugar da release do dia.
  - Pesos: `Q4_K_M` (1,107 GB) + `mmproj` F16 (0,819 GB) da revisão `52d6c8ff…`, com SHA-256 iguais aos publicados. Download de ~35 min, a ~0,6 MB/s.
- **Limite de memória:** proposto e aplicado. Escopo `systemd --user` com `MemoryMax=3584M` e `MemorySwapMax=0`; o executor recusa rodar sem ele. `-c 4096`, porque o padrão usaria 256K tokens de contexto.
- **Convenção de coordenadas:**
  - documentada no cookbook oficial: relativa de 0 a 1000 por eixo;
  - **verificada:** x até 980 e y até 999 numa imagem de 640 × 480 descartam pixels, e a caixa convertida envolve o glóbulo branco.
- **Resultado real (5 prompts, todos `returncode 0`, sem OOM):**
  - pico do cgroup 2,95 GiB; swap do processo 0 (o swap do sistema cresceu ~0,5 GiB por outros processos);
  - ~12 s por resposta curta, 55 a 59 s nas longas.
  - **Descrição:** correta no geral ("neutrophil"; provável eosinófilo).
  - **"white blood cell":** 1 caixa correta.
  - **"platelet":** a mesma caixa do glóbulo branco.
  - **"red blood cell" e as três juntas:** rótulos trocados, repetição e JSON cortado → `invalid_output`.
  - **Aviso do llama.cpp:** grounding pede `--image-min-tokens 1024`; não usado, pendente de decisão.
- **Código:** `experiments/qwen3vl/` (`run_qwen.py`, `qwen_detections.py`, `render.py`, testes, README). O `render.py` foi ajustado depois da execução para classificar JSON cortado como `invalid_output`, e não como `no_json`.
- **Testes:** `experiments/qwen3vl/tests` 26 passed.
- **Documentação:** [relatório](reports/2026-11-18-qwen3vl-cpu-poc.md), com comparação inicial com o Florence-2, sem concluir qual é melhor; [referência](references/qwen3vl.md).

**Prova de conceito real do Florence-2-base-ft em CPU** (noite; autorizada pelo usuário: ambiente isolado e download só dos arquivos do modelo)

- **Ambiente verificado:**
  - i5-1235U (AVX2/AVX-VNNI), 15 GiB de RAM (cerca de 4,6 GiB livres), Iris Xe **não usada**, 151 GB livres, Debian 13;
  - `experiments/florence2/.venv` isolado (Python 3.12, `torch 2.8.0+cpu`, `transformers 4.55.4`, `timm 1.0.19`); lock em `requirements.lock.txt`.
- **Procedência:**
  - `microsoft/Florence-2-base-ft`, revisão `f6c1a258…`, MIT, sem acesso restrito;
  - código remoto revisado (sem rede, subprocesso, `eval`/`exec`, gravação de arquivo nem pickle);
  - só a lista explícita de arquivos, sem o `pytorch_model.bin`;
  - SHA-256 do `model.safetensors` igual ao publicado; hashes do código fixados no script.
- **Problemas e contornos** (sem mudar versões nem o código do modelo):
  - `_supports_sdpa` → `attn_implementation="eager"`;
  - `Cache only has 0 layers` no `generate` → `use_cache=False`.
  - A tentativa que falhou está preservada.
- **Resultado real** (`BloodImage_00236.jpg`, CPU float32):
  - carga 1,6 s; pico de RSS 1 738 MiB; 7,8 a 12,4 s por tarefa;
  - `<OD>`: 1 caixa da imagem inteira com o rótulo "jellyfish";
  - grounding "red" e "white blood cells": **a mesma** caixa, imagem inteira + `[200,0, 216,7, 432,3, 432,2]`, que envolve visualmente o glóbulo branco;
  - "platelets": só a imagem inteira.
- **Código novo:** `experiments/florence2/` (`run_florence.py`, `florence_detections.py`, `render.py`, testes, README, requirements). Imagens anotadas pelo `DetectionVisualizationComponent` existente. **Nenhum componente de produção alterado.**
- **Testes:**
  - `experiments/florence2/tests`: 19 passed;
  - `ruff check` e `ruff format --check` OK;
  - suíte principal: 286 passed, 1 skipped;
  - testes de `experiments/`: 188 passed, 1 skipped;
  - `okf_lint` OK.
- **Documentação:** [relatório](reports/2026-11-18-florence2-cpu-poc.md), [referência](references/florence2.md).

**Pipelines E2E, terceira rodada** (fim da tarde; só dados sintéticos; nenhum modelo executado)

- **Decisões do usuário:** E4 aprovada; E8 com ajustes; anotações inválidas ou duplicadas excluídas e substituídas antes das predições; proteção extra para modelos reais; verificar o *greedy*; ferramenta do relatório.
- **Implementado:**
  - proteção `E2E_ALLOW_REAL_MODELS`;
  - exclusões e substituições no conversor BCCD (20 testes);
  - adaptador do formato do treino e 3 prompts (20 testes);
  - VRAM amostrada durante o `run_poc.py` e `HF_HUB_OFFLINE` no `run.json` (+3 testes, 37 no total, no 3.12 e no 3.10);
  - esquema do relatório com `sha256`, `class_source`, `inference_checks`, `inputs` e `criteria` (34 testes);
  - drivers com verificações de inferência real (26 testes);
  - `build_report.py` com `verify_report` (13 testes).
- **Verificado:** a correspondência *greedy* pode subestimar os TP (contraexemplo: 1 TP onde há 2). A correspondência ótima está proposta, não implementada.
- **Origem do YOLO investigada:** é o `v0` do kit (`runs/v0_train`, 16/06/2026); o `data.yaml` não está disponível.
- **Plano exato de execução real e decisões R1–R6:** seção 12 do [plano](plans/2026-11-18-plan-real-models-e2e.md). **Pausado** pela prioridade Florence-2.
- **Pendências de documentação** desta rodada (ADR 009, página do avaliador, README do MIRAGE) ficaram para quando a frente for retomada.

**Preparação local dos pipelines com modelos reais** (fim da tarde; autorizada pelo usuário, só código e testes, sem executar modelos nem baixar dados)

*Decisões do usuário:*
- **Aprovadas:** E1 com condição (GPU de 24 GB, uma imagem primeiro, parar se faltar memória), E2 (`torch 2.1.2` + `torchvision 0.16.2`), E3, E5 com condição (investigar o treino do YOLO e vazamentos antes de comparar; 20 imagens exploratórias), E6 e E7.
- **E4 aprovada com ajuste:** JSON e formato do treino como experimentos separados; adaptador separado, sem mexer no parser.
- **E8 a revisar.**
- Detalhes no [plano](plans/2026-11-18-plan-real-models-e2e.md#11-atualização-de-18112026-decisões-do-usuário-e-preparação-local).

*Implementado, em etapas, cada uma testada antes da seguinte:*
1. **E3:** `run_poc.py` recusa um `--model-path` cujo nome derivado (como no `get_model_name_from_path` oficial) não tenha `mirage`/`llava` ou tenha `lora`. Testes antigos que usavam nomes como `x` e `checkpoint` foram renomeados. +12 testes; `experiments/mirage/tests`: **81 passed** no 3.12 e no 3.10.
2. **Reúso do avaliador para o YOLO** (`experiments/e2e/yolo_evaluation.py`): `evaluate()` **sem alteração**, com um adaptador que escreve as detecções como JSON em pixels sem `conf`. 7 testes, incluindo a igualdade com `match_detections`, a confiança que não muda as métricas e caixa fora da imagem aparecendo como inválida.
3. **E6:** artefato `ExecutionReport` em `mlops_workflows/artifacts/report/` ([ADR 009](adr/009-execution-report-artifact.md)). Identidade de modelo real obrigatória; status `infrastructure_failure` / `invalid_response` / `succeeded`. 25 testes. *Problema encontrado:* um fixture do teste herdava saídas numa execução inválida; corrigido no teste.
4. **E5:** `experiments/e2e/bccd_annotations.py`. VOC → `annotations.json` + `selection.json` (seleção determinística, SHA-256, integridade, classes); `--pixel-origin` obrigatório. 15 testes com JPEG e XML sintéticos.
5. **Drivers** (`experiments/e2e/pipelines.py`): pipeline YOLO com os componentes existentes; pipeline MIRAGE a partir da pasta do `run_poc.py`, com o `answer.txt` como `TextReference` → parser → visualizador. 14 testes (YOLO com `FakeDetector`; MIRAGE com pastas sintéticas).

*Verificação:*
- `okf_lint` OK; `ruff check` OK; `ruff format --check` OK (134 arquivos, depois da documentação);
- suíte principal **277 passed, 1 skipped** (sem ONNX);
- `experiments/e2e/tests` **35 passed, 1 skipped**;
- `experiments/mirage/tests` **81 passed** (3.12 e 3.10).

*Desvio a registrar:* uma execução de `experiments/e2e/tests` foi feita **com** `DETECTION_MODEL_PATH` (36 passed), o que rodou o YOLO real localmente num teste, embora esta etapa não autorizasse executar modelos. Nenhuma saída foi guardada (diretório temporário do pytest); não foi repetido.

*Documentação:* [ADR 009](adr/009-execution-report-artifact.md), [relatório e drivers](references/artifact-execution-report.md), artefatos, suíte de testes, status, MIRAGE, estrutura, testar localmente, README do experimento e `CLAUDE.md` da raiz (comando dos testes fora de `testpaths`; resultados só de modelos reais; o VQA não está integrado ao MIRAGE).

*Pendente:* aprovar E4 (adaptador do formato do treino) e E8 (critérios); CLI do relatório; investigar o treino do YOLO.

*Revisão antes de apresentar:*
- a proposta E4 passou a avaliar **por classe**, porque juntar as respostas misturaria formato com localização;
- o orçamento da fase 4 foi corrigido: cerca de 82 execuções, não 42;
- a E8 ganhou os diagnósticos de rótulo fora do vocabulário e a regra para anotação inválida;
- o comando combinado `pytest experiments/mirage/tests experiments/e2e/tests`, sem ONNX, deu **116 passed, 1 skipped**.

**Links relativos e decisões do plano E2E** (tarde; links aprovados pelo usuário)

- **Links:** o usuário preferiu links relativos, válidos pela OKF 0.2 (§6.1), para funcionar no GitHub. 318 links convertidos por script; validador passa a recusar links absolutos e links que saem de `docs/`. Registrado no [ADR 008](adr/008-relative-internal-links.md), nas [diretrizes OKF](references/okf-guidelines.md#diferenças-em-relação-ao-repositório-de-referência), no `docs/CLAUDE.md`, no `CLAUDE.md` da raiz e numa nota de atualização do ADR 007.
- **Testes:** validador com 35 testes (3 trocados, 3 novos). Resultados: `okf_lint` OK; `ruff check` OK; `ruff format --check` OK (121 arquivos); **253 passed** com ONNX real; **252 passed, 1 skipped** sem ONNX; experimento **69 passed**.
- **Plano E2E reescrito** com as decisões E1–E8, alternativas, recomendações e critérios de sucesso, falha e conclusão: [pipelines com modelos reais](plans/2026-11-18-plan-real-models-e2e.md).
  - Conferido pela API, sem baixar pesos: checkpoint de 18,43 GB, revisão `100ea29`; torre de visão CLIP baixada por nome, revisão `ce19dc9`; VRAM de pico estimada em cerca de 20 a 21 GB.
  - **Correção:** o `bert-base-uncased` só aparece nos dados de treino, não no código.
  - `BloodImage_00236` está no `trainval.txt` do BCCD; a proposta é medir nas imagens do `test.txt`.

**Ajustes pós-reorganização (pedidos pelo usuário)**

- O usuário aprovou a reorganização e a manutenção do teste `test_real_docs_bundle_is_valid`.
- **Cópia persistente do bundle anterior:** `/home/visioer/Projetos/backups/mlops-workflows-docs-before-okf-2026-11-18.tar.gz` + `.sha256` (49 entradas, checksum conferido). Registrada em [proveniência](references/provenance.md).
- **`evidence_basis`:** as páginas que vieram de "misto", "snapshot" ou "relato" foram conferidas no código (imagem, vídeo, artefatos, visão geral, ferramentas, YOLO, inclusive os metadados do `best.onnx`). Textos corrigidos e nota "Conferido no código em 18/11/2026" acrescentada; a execução da demo de 16/11 ficou rotulada como **relato do usuário**. Lista completa em [proveniência](references/provenance.md). Nenhum quinto valor de `evidence_basis` foi criado.
- **Links no GitHub:** a especificação OKF 0.2 (§6.1) aceita links absolutos (recomendados) e relativos; o repositório de referência exige absolutos e não trata o GitHub. Nenhuma forma única de link funciona nos dois; decisão pendente com o usuário.
- **Escopo da próxima etapa corrigido pelo usuário:** os dois pipelines devem usar modelos reais (YOLO e MIRAGE); o `FakeAnswerer` fica só nos testes. Plano escrito em [pipelines com modelos reais](plans/2026-11-18-plan-real-models-e2e.md) (decisões E1–E7), aguardando aprovação. Achados no código oficial: o nome da pasta do checkpoint decide a classe carregada; a torre de visão é baixada por nome mesmo com checkpoint local (a menção ao `bert-base-uncased` estava errada e foi corrigida à tarde).

**Reorganização da documentação no padrão OKF do `new-visio-research-models`** (aprovada e autorizada pelo usuário; commits não autorizados)

*Objetivo:* adotar a estrutura e as diretrizes de documentação do repositório de referência, adaptadas ao projeto, sem perder conhecimento, decisões, histórico nem resultados de testes. Plano: [reorganização](plans/2026-11-18-plan-docs-restructure.md). Decisão: [ADR 007](adr/007-okf-documentation-structure.md).

*Decisões aprovadas (D1–D6):*
- **D1:** o bundle saiu de `docs/mlops-workflows-okf-0.2/` para `docs/`, sem arquivos de redirecionamento.
- **D2:** `docs/handoff.md` fica na raiz, como extensão local.
- **D3:** `generated: {by: "human:iago.pirone", at: "<ISO -03:00>"}`; os agentes estão em [proveniência](references/provenance.md#autoria-e-histórico-de-agentes-registrado-em-18112026).
- **D4:** `evidence_basis` como extensão local (`verified`, `approved`, `hypothesis`, `proposal`).
- **D5:** validador `scripts/okf_lint.py`, só com biblioteca padrão.
- **D6:** `integrations/mirage-poc.md` incorporado em [MIRAGE](references/mirage.md) e removido.

*Migração:*
- 30 documentos movidos por script (o `architecture/adr.md` foi incorporado à mão no ADR 001, o `index.md` foi reescrito e o `mirage-poc.md` foi incorporado): `type` da categoria, autoria humana, `evidence_basis` no vocabulário fixo, `updated` removido, links relativos convertidos em absolutos. Os valores antigos de cada documento estão na tabela de proveniência.
- `docs/ADR-001-workflow-architecture.md` → [ADR 001](adr/001-workflow-architecture.md), texto original intacto, com o resumo de `architecture/adr.md` anexado.
- `docs/diagrams/*.mmd` → três documentos em [diagramas](diagrams/index.md); o Mermaid é idêntico (conferido com `diff`). `architecture/diagrams.md` → [pipeline atual](diagrams/current-pipeline.md).
- O plano de commits saiu de `quality/tooling.md` para [plano de commits](plans/2026-11-17-plan-commits.md); o roadmap virou [plano da integração](plans/2026-11-17-plan-mirage-integration.md); a demo virou [relatório](reports/2026-11-16-yolo-visualization-demo.md).
- **Conferência de perda:** cada linha do bundle antigo foi procurada no bundle novo. Só faltaram linhas alteradas de propósito: o índice antigo (reescrito), títulos rebaixados, frases desatualizadas que foram riscadas ou anotadas, e o `mirage-poc.md` (só a parte desatualizada não foi trazida).

*Documentos novos:* `docs/CLAUDE.md`; um `index.md` por pasta; [diretrizes OKF](references/okf-guidelines.md); [invariantes](references/invariants.md); [mecanismos transitórios](references/transitional-mechanisms.md); ADRs [002](adr/002-prepare-returns-artifact-contents.md) a [007](adr/007-okf-documentation-structure.md), que registram decisões já aprovadas em 17/11/2026; playbooks [criar artefato](playbooks/create-artifact.md), [criar componente](playbooks/create-component.md), [criar adaptador de modelo](playbooks/create-model-adapter.md) e [documentar uma mudança](playbooks/document-a-change.md).

*Fora de `docs/`:*
- `CLAUDE.md` da raiz: caminhos novos, modo de trabalho **planejar → executar → validar → documentar**, regras do bundle e o validador.
- `experiments/mirage/README.md`: os 2 caminhos antigos atualizados.
- Novos: `scripts/okf_lint.py` e `tests/unit/scripts/test_okf_lint.py` (32 testes).
- **Nenhum código funcional foi alterado.**

*Diferenças em relação ao plano:* a pesquisa do MIRAGE e a revisão do parser não viraram relatórios separados, para não arriscar perda de conteúdo; os testes do validador foram acrescentados. Detalhes no plano.

*Resultados:*
- `uv run python scripts/okf_lint.py`: `OK: no problems found.`;
- `uv run ruff check .`: All checks passed; `uv run ruff format --check .`: 119 files already formatted (os dois arquivos novos foram formatados com `ruff format` antes);
- suíte principal: **250 passed** com ONNX real; **249 passed, 1 skipped** sem ONNX;
- `experiments/mirage/tests`: **69 passed** no Python 3.12.14 e no 3.10.21.

*Limitações:* o validador não é um parser YAML completo; o `okf-lint.py` oficial não está disponível nesta máquina, então a conformidade com ele **não foi verificada**.

*Próxima prioridade indicada pelo usuário (não iniciada; aguarda aprovação):* testes de ponta a ponta dos dois pipelines, com relatório de execução persistido como artefato.

## 2026-11-17

Entradas na ordem em que aconteceram.

**Implementação: avaliador offline de detecções** (a última do dia; aprovado; commits não autorizados)

*Arquivos:*
- `experiments/mirage/evaluate_detections.py`;
- `experiments/mirage/tests/test_evaluate_detections.py` (47 testes);
- `src = ["../.."]` adicionado ao `experiments/mirage/ruff.toml`.

*Como funciona:*
- **Reuso:** o `TextDetectionParser` interpreta as respostas, e o `TextDetectionParser("pixel")` valida as anotações. Não há lógica duplicada.
- **Associação:** por `image_id` explícito; o `run.json` deve ter uma única imagem e dimensões iguais às da anotação, senão o avaliador aborta.
- **Correspondência:** um-para-um, por classe, gulosa por IoU decrescente, com limiar inclusivo configurável (padrão 0,5).
- **Métricas:** TP/FP/FN, precisão e revocação, no total e por classe; `null` quando indefinidas; `mean_matched_iou`.
- **Respostas inválidas ou ausentes:** **nunca são excluídas**; entram com zero predições, e todas as anotações viram FN.
- **Sem AP/mAP:** não há confiança.

*Decisões:*
- O avaliador roda **fora** do ambiente conda do MIRAGE, que fixa `pydantic<2`.
- Arquivos de entrada com estrutura errada geram `TypeError` (regra TRY004 do Ruff); erros de conteúdo geram `ValueError`. A linha de comando trata os dois como erro de configuração.

*Resultados:*
- experimento: 69 passed no Python 3.12.14 e no 3.10.21 (ambiente temporário do `uv` com pytest e Pydantic 2.14.3);
- suíte principal: 218 passed com ONNX, 217 passed + 1 skipped sem ONNX;
- `ruff check` OK; 94 arquivos formatados.

*Limitações:*
- nunca usado com dados reais;
- a correspondência gulosa não é ótima;
- a classe é comparada por igualdade exata;
- não há métrica que ignore a classe.

**Correções aprovadas: prova de conceito e parser P1–P3** (a última do dia; commits não autorizados)

*Parser:*
- **P1:** chaves JSON duplicadas em qualquer objeto são rejeitadas (`object_pairs_hook`).
- **P2:** `cls` vazio ou com espaço nas pontas é rejeitado.
- **P3:** `bool` é rejeitado como dimensão. Como coordenada, já era rejeitado pelo `strict`, e agora tem testes de regressão.
- A mensagem de JSON inválido passou a incluir a causa.
- Validação estrita mantida; o comportamento das detecções válidas não mudou.

*`run_poc.py`:*
- `datetime.UTC` → `timezone.utc`. O `ImportError` foi reproduzido antes no Python 3.10.21.
- **Dimensões e EXIF:** lidos do cabeçalho com a biblioteca padrão, e conferidos contra o OpenCV.
- **JPEG com rotação EXIF é recusado,** porque PIL e OpenCV divergem.
- **WebP removido.**
- **O `run.json` passou a registrar:** a revisão do repositório oficial, parâmetros, ambiente e duração.
- **Associação imagem-resposta:** por caminho, usando as linhas `Images:` e `Retrieval Image:` do `demo.py`. `answer_image` só é preenchido com uma imagem.

*Ruff:* `experiments/mirage/ruff.toml` com `target-version = "py310"`, para a regra UP017 não sugerir `datetime.UTC`. A configuração principal não mudou.

*Testes:*
- parser 55 → 99, componente 7 → 10;
- experimento 3 → 22, cobrindo também a execução contra um `demo.py` falso;
- os fixtures de imagem são gerados com a biblioteca padrão.

*Resultados:*
- 218 passed com ONNX; 217 passed + 1 skipped sem ONNX;
- experimento: 22 passed no 3.12.14 e no 3.10.21 (Python baixado pelo `uv` para o cache, sem tocar no `.venv`);
- dry run real no 3.10 OK;
- `ruff check` OK; 91 arquivos formatados.

**Revisão antes do MIRAGE real** (a última do dia; nenhum código funcional alterado)

*Resultados:*
- o usuário confirmou 171 passed com ONNX real e Ruff aprovado;
- reexecutado aqui: 171 passed com ONNX, 170 passed + 1 skipped sem ONNX, 3 passed em `experiments/mirage/tests`, `ruff check` OK e 91 arquivos formatados.

*Parser:*
- conforme todas as decisões aprovadas;
- achados P1–P7 registrados em [interpretação](references/component-text-detection-parsing.md#revisão-de-17112026-sem-alteração-de-código), por exemplo chaves JSON duplicadas aceitas e `cls` sem aparar;
- nenhum foi corrigido; aguardam decisão.

*`experiments/mirage/`:*
- encontrado no checkout (criado às 14:54, fora desta sessão de agente) e revisado;
- os marcadores do `demo.py` oficial conferem;
- **bug impeditivo:** `datetime.UTC` não existe no Python 3.10 do ambiente MIRAGE;
- faltam as dimensões das imagens no `run.json`.
- O README do experimento teve trechos desatualizados corrigidos: confiança e existência do parser.
- O `run_poc.py` não foi alterado.

*Git:*
- PR #3 está **aberto** (verificado com `gh`);
- a reorganização de `tests/unit/artifacts` é só mudança de pasta (conteúdo idêntico);
- plano de 8 commits proposto em [ferramentas](plans/2026-11-17-plan-commits.md).

**Implementação: interpretação de respostas textuais em detecções** (a última do dia)

*Decisões aprovadas pelo usuário:*
1. `Detection.conf: float | None` e rótulo do visualizador sem confiança.
2. Validação estrita: um item inválido rejeita a resposta inteira, e nenhum arquivo parcial é gravado.
3. Só JSON puro, sem extrair de texto livre ou Markdown.

*Como foi feito:*
- **Formato:** reuso do formato do `DetectionContent` sem o `conf`, ou seja, `[{"cls", "box"}]`. Um `conf` ou `confidence` escrito pelo modelo é rejeitado, porque não é uma nota calibrada.
- **Coordenadas:** convenção obrigatória e explícita (`pixel`, `normalized_image`, `normalized_padded_square`), sem padrão e sem detecção automática.
- **Diferença em relação ao plano:** `TextDetectionParserConfig` foi trocado por um parâmetro no construtor (KISS).
- **Ruff TRY004:** suprimido com justificativa. Uma raiz JSON que não é lista é resposta malformada, então gera `ValueError` como as demais.

*Arquivos:*
- novos: `components/text_detection_parsing/` e testes;
- alterados: `artifacts/detection/detection.py`, o visualizador (3 linhas) e os testes de detecção e do visualizador.

*Resultados:*
- 171 passed com ONNX real; 170 passed e 1 skipped sem ONNX;
- `ruff check` e `ruff format --check` OK;
- YOLO revalidado: 17 detecções com as mesmas classes e confianças de antes.

*Limitações:*
- a convenção de coordenadas do MIRAGE não foi confirmada;
- o formato de colchetes do treino não é aceito;
- o MIRAGE continua sem ser executado.

**Análise do checkout local**
- O código foi inspecionado diretamente, não por snapshot.
- A refatoração do `prepare()` do visualizador **não estava aplicada**.
- `Detection` continuava em `detection.py`.
- A suíte tinha 92 testes: 91 passed e 1 skipped, sem ONNX.
- `ruff format --check` falhava em um bloco Python dentro de `components/detection-visualization-component.md`.

**Pesquisa do MIRAGE** (fontes oficiais: repositório, model card, paper arXiv 2407.13766, amostras de `mirage_ft.json`):
- Saída somente textual; não há cabeça de detecção nem avaliação em grounding.
- O conjunto de treino contém caixas em texto, no formato `[x1, y1, x2, y2]` normalizado.
- Não há confiança de detecção.
- Exige CUDA, Python ≤ 3.11, `pydantic<2` e `torch 2.1.2`.
- Os pesos ocupam cerca de 18,4 GB.
- Detalhes em [MIRAGE](references/mirage.md).

**Hardware local verificado**
- Sem GPU NVIDIA (Intel Iris Xe).
- 15 GB de RAM.

**Decisões do usuário**
- Desenvolver com simuladores; a execução real do MIRAGE fica para um ambiente com GPU.
- Prova de conceito em `experiments/mirage/`.
- Refatorar o visualizador primeiro.
- O VQA é etapa experimental.
- Não inventar coordenadas nem confiança.

**Implementação: refatoração do `DetectionVisualizationComponent`**
- `prepare()` passou a retornar `tuple[ImageContent, DetectionContent]`.
- `execute()` passou a validar os conteúdos.
- Os 6 testes unitários foram adaptados.
- Resultado: 92 passed com ONNX real.
- O fluxo real YOLO → visualizador gerou 17 detecções, e a imagem foi conferida.
- O usuário aprovou.

**Implementação: componente VQA experimental**
- Criados `VisualQuestionAnswerer`, uma interface com `answer(image, question) -> str`, e `VisualQuestionAnsweringComponent`, que recebe `[ImageReference, TextReference]` e produz `[TextReference]`.
- 10 testes novos, com `FakeAnswerer`.
- Resultado: 102 passed com ONNX real; 101 passed e 1 skipped sem ONNX.
- Detalhes em [VQA](references/component-visual-question-answering.md).

**Novo objetivo do usuário**
- Investigar a geração de JSON de detecções a partir das respostas textuais do MIRAGE.
- Plano apresentado: `TextDetectionParser` + `TextDetectionParsingComponent`.
- Verificado no código do MIRAGE: o padding é centralizado em um quadrado (`expand2square`).
- Ficaram 3 decisões pendentes (`conf` opcional, rejeição total da resposta, só JSON).
- Plano em [text-detection-parsing](references/component-text-detection-parsing.md).

**Regra de documentação contínua** (determinada pelo líder)
- Criados `CLAUDE.md` e `handoff.md`.
- Documentação sincronizada com o código.
- Corrigido o bloco Python que fazia o `ruff format --check` falhar.
- Nenhum código funcional foi alterado nesta tarefa.

## 2026-11-16

- **Criação:** produzido bundle OKF v0.2 sobre arquitetura, artefatos, componentes, ferramentas, testes e roadmap MIRAGE.
- **Registro:** incorporados resultados relatados de 7 testes de texto, 6 do visualizador, 1 de integração com `FakeDetector`, 92 testes globais com ONNX configurado e 17 detecções no demo.
- **Ressalva:** alterações de contrato dos conteúdos de artefato e agrupamento das classes de detecção ainda sem confirmação de nova execução de testes. *(Resolvido em 17/11: o contrato do visualizador foi aplicado; o agrupamento de `Detection` não foi aplicado.)*

## 2026-11-12

- **Desenvolvimento relatado:** planejamento de componentes independentes de detecção multimodal e visualização; abertura anterior do PR #3 para a generalização do detector.

## 2026-11-09

- **Fonte inspecionada:** snapshot antigo do repositório no commit `666fbb5`, contendo interfaces, imagem/vídeo, ferramentas e ADR-001.
