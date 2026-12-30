---
type: ADR
title: "ADR 025 — Pipelines declarativos cadastrados pela Pipeline API"
description: O PipelineRecord passa a ser a definição declarativa do pipeline (etapas, componente tipado, conexões por nome e depends_on opcional), validada inteira antes do cadastro. O catálogo de componentes fica em duas metades, specs leves em mlops_workflows/pipelines/component_specs.py e fábricas no Worker 2, e uma função genérica build_pipeline substitui o PipelineBuilder e os builders específicos. O ExecutionRecord guarda a cópia inteira da definição.
tags:
- adr
- pipeline
- api
- worker
- architecture
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-17T13:42:18-03:00"
evidence_basis: [approved, verified]
---

# ADR 025 — Pipelines declarativos cadastrados pela Pipeline API

- **Status:** Aceito. O usuário aprovou em 17/12/2026 a alternativa C e as recomendações do [plano](../plans/2026-12-17-plan-declarative-pipelines.md), com seis ressalvas. Implementado na branch `feature/pipelines-declarativos` e, depois da revisão crítica, versionado em PR empilhado sobre o #22, com autorização.
- **Altera:**
  - o [ADR 019](019-pipeline-definition-and-execution.md), porque o `PipelineBuilder` deixou de existir;
  - o [ADR 022](022-two-workers-crud-api.md), porque o cadastro deixou de ser `config` e a cópia deixou de ser `pipeline_config`;
  - o [ADR 024](024-separate-pipeline-and-execution-apis.md), porque a Pipeline API não recebe mais `pipeline_settings`.

  Os três ganharam uma seção de atualização.
- **Não altera:** `Step`, `WorkflowRunner`, `Execution`, os componentes, as filas, a tabela de `Outcome`, os repositórios Mongo e HTTP, o Dockerfile e o Compose.

## Contexto

Verificado no código antes da mudança (HEAD `7c15e4d`):

- **Cada pipeline novo exigia código Python em quatro lugares:**
  - uma subclasse de `PipelineBuilder`;
  - um modelo de parâmetros (`BloodCellsSettings`);
  - uma entrada em `PIPELINE_SETTINGS` (Pipeline API);
  - uma entrada em `FACTORIES` (Worker 2).
- **O `pipeline_id` era também a chave do builder.** Não dava para cadastrar dois pipelines de células com ids diferentes.
- **A Pipeline API importava o `onnxruntime` e o OpenCV** pela cadeia `registry` → `blood_cells` → `yolo_detector`, para usar o `YoloDetectorConfig`. Isso estava registrado como limitação.
- **O `YoloDetectorConfig` aceitava campos desconhecidos:** um `confidence_treshold` escrito errado era ignorado em silêncio, e o padrão continuava valendo.

O líder pediu que pipelines novos, feitos de componentes que já existem, sejam montados pela API, sem código por pipeline.

## Decisão

1. **O `PipelineRecord` é a definição declarativa.** Não há uma `PipelineDefinition` à parte, e o `Pipeline` continua sendo a forma executável. Fundir os dois não funciona: um `Step` exige o componente vivo, o que obrigaria a API a abrir o modelo, e o fluxo de dados do `Pipeline` é conferido por caminhos que só existem dentro de uma execução.

   ```json
   {
     "pipeline_id": "blood-cells",
     "steps": [
       {"step_name": "detect",
        "component": {"type": "yolo_object_detection", "model_path": "/models/best.onnx"},
        "inputs": ["event.sensor_data"]},
       {"step_name": "visualize",
        "component": {"type": "detection_visualization"},
        "inputs": ["event.sensor_data", "detect.detections"]},
       {"step_name": "count",
        "component": {"type": "class_counting", "classes": ["RBC", "WBC", "Platelets"]},
        "inputs": ["detect.detections"]}
     ]
   }
   ```

   - **`StepDefinition`:**
     - `step_name`: nome de arquivo simples, sem ponto;
     - `component`: união discriminada por `type`;
     - `inputs`: lista **ordenada**, porque o componente recebe as entradas por posição;
     - `depends_on`: opcional, só para impor ordem sem passar dados.
   - **Fontes, por nome e nunca por arquivo:** `event.sensor_data` ou `<step>.<saída>`.
   - **Dependências:** as efetivas são os produtores das entradas mais o `depends_on` explícito.
   - **A ordem das etapas na lista não importa.**
   - **De 1 a 20 etapas** (`MAX_STEPS`), por decisão da revisão crítica (abaixo).
2. **Validação completa antes de gravar**, no `model_validator` do `PipelineRecord`:
   - nomes únicos;
   - número e tipos das entradas;
   - fontes que existem;
   - dependências conhecidas;
   - ausência de ciclos;
   - um único tipo para `event.sensor_data`.

   A configuração de cada componente é validada pelo Pydantic (`strict`, `extra="forbid"`). As regras de grafo foram extraídas do `Pipeline` para `mlops_workflows/pipeline/graph.py`, com as mesmas mensagens, e são usadas pelos dois.
3. **Catálogo em duas metades:**
   - **specs leves**, em `mlops_workflows/pipelines/component_specs.py`: configuração e portas (`inputs`, `outputs` como `ClassVar`), só Pydantic;
   - **fábricas** (`FACTORIES`), em `worker/pipeline_factory.py`, onde ficam o YOLO e o OpenCV; só o Worker 2 as importa.

   Um teste confere que as chaves coincidem. Outro confere que as portas de cada spec são as do componente real.
4. **Uma função genérica**, `build_pipeline(definition, execution, factories=FACTORIES)`, substitui o `PipelineBuilder`, o `BloodCellsPipelineBuilder`, o `BloodCellsSettings`, o `PIPELINE_SETTINGS` e o `create_builder`. Ela:
   - confere o `pipeline_id`;
   - cria **todas** as referências de saída antes de resolver as entradas, e é isso que torna a ordem de declaração indiferente;
   - grava cada saída em `<execution_dir>/<step_name>.<arquivo>`.
5. **O `ExecutionRecord` guarda a cópia inteira** (`pipeline: PipelineRecord`, obrigatório) e recusa:
   - um `pipeline_id` do evento diferente do da cópia;
   - um `sensor_data` de tipo diferente do esperado pela definição.

   Vale para a Execution API e para os dois workers. O Worker 1 manda esses casos para o `DEAD_LETTER`.
6. **Toda escrita da Pipeline API valida o registro completo resultante.** A API não tem `PATCH`. O `PUT` valida o corpo inteiro, e o `DELETE` revalida o registro desativado (antes usava `model_copy`, que não revalida).
7. **`YoloDetectorConfig` estrito** (`strict=True`, `extra="forbid"`), num módulo próprio sem OpenCV nem ONNX, reexportado por `yolo_detector.py`. As tags das referências (`ReferenceType`) foram para `mlops_workflows/artifacts/reference_types.py`, pelo mesmo motivo.

## Ressalvas do usuário (17/12/2026) e como foram atendidas

| Ressalva | Atendimento | Evidência |
|---|---|---|
| Não descartar dados do MongoDB nem volumes | Bancos novos nos testes manuais (`mlops_workflows_declarative_e2e`, `mlops_workflows_declarative_compose`); `docker compose down` sem `-v` | O banco `mlops_workflows_e2e` e o volume `mlops-workflows_mongo-data` continuam lá |
| Pipelines diferentes sem código Python | Cadastrados só por JSON: só detecção, detecção + contagem, detecção + visualização + contagem, duas contagens sobre a mesma detecção, dois detectores com limiares diferentes | `tests/integration/workflow_runner/test_execution_flow.py`, com detector simulado; testes manuais com o YOLO real |
| Conexões independentes da ordem | `build_pipeline` cria as saídas antes das entradas | Teste com as etapas invertidas; pipeline `blood-cells-reversed` no teste manual |
| "PATCH" valida a definição completa | Não existe `PATCH`: `PUT` e `DELETE` validam o registro inteiro | `tests/unit/api/test_pipeline_app.py` |
| `pipeline_id` do evento = o da cópia | Validador do `ExecutionRecord` + conferência no `build_pipeline` | Testes do registro, da Execution API, do Worker 1 e da fábrica |
| YOLO estrito sem regressões | Todos os usos conferidos; suítes completas e `real_model` rodados | Seção "Verificação" |

## Alternativas consideradas

| Alternativa | Por que não |
|---|---|
| A. Uma classe `Pipeline` para definição e execução | A API precisaria criar os componentes, e portanto abrir o modelo. Os caminhos só existem numa execução. Exigiria campos opcionais e validação condicional. |
| B. `template` no `PipelineRecord`, mantendo os builders | Resolve "mesmo pipeline, outra configuração", mas não "topologia nova sem Python". Fica como linha de base do KISS. |
| D. Orquestrador externo (Airflow, Prefect, Kubeflow) | Desproporcional e com dependências novas. |

## Consequências e limitações

- **Componente novo** = uma spec + uma fábrica, mais um item na união discriminada. **Pipeline novo** = um `POST`.
- **Os nomes das saídas mudaram:** `detect.detections.json`, `visualize.annotated.png`, `count.counts.json`. Os nomes das referências são `detect.detections`, `visualize.annotated_image` e `count.class_counts`.
- **O 409 "No pipeline builder" deixou de existir.** Uma definição inválida recebe 422.
- **Uma falha na construção deixa o diretório da execução criado e vazio**, porque o `Execution.start` roda antes do `build_pipeline`. Antes, o builder abria o modelo primeiro. O ADR 023 continua valendo: um `class_names` errado termina `failed` com a mensagem.
- **Os documentos antigos no MongoDB deixam de validar** (`config` e `pipeline_config` são recusados por `extra="forbid"`). Não foram migrados nem descartados; o descarte depende de autorização do usuário. Efeitos verificados no código:
  - **cadastro antigo:**
    - um único documento antigo faz o `GET /pipelines` inteiro responder 422;
    - o `GET` e o `DELETE` desse pipeline respondem 422;
    - o `PUT` funciona, porque substitui o documento sem ler o anterior, e **é o caminho de migração**: recadastrar cada pipeline com a definição nova;
  - **Worker 1:** um 422 na leitura do pipeline vai para o `DEAD_LETTER`, sem novas tentativas (seção "Revisão crítica");
  - **execução antiga ainda na fila:** passa a `running`, falha na leitura (422) e termina `failed` com a mensagem, sem travar nada. Depois disso, o `GET` dela responde 422. **Esta afirmação estava errada:** a execução ficava presa em `running`. Corrigido na seção "Atualização de 17/12/2026 (auditoria de testes)";
  - as mensagens nas filas não são afetadas: o evento não mudou, e a mensagem de execução leva só o `execution_id`;
  - um cliente HTTP que ainda envie `config` recebe 422.
- **O histórico de execuções depende do catálogo atual.** O `ExecutionRecord` revalida a cópia contra as specs de hoje a cada leitura. Remover um tipo de componente, renomear um campo ou acrescentar um campo obrigatório deixa ilegíveis (422) **todas** as execuções passadas que o usam, não só as da fila. O versionamento de componentes continua fora do escopo. Até lá, specs só mudam de forma compatível: campos novos opcionais, sem remover tipos nem campos.
- **Caminhos recebidos de fora não são restringidos.** O `model_path` de um cadastro e o caminho da imagem do evento podem apontar para qualquer arquivo que o Worker 2 consiga ler. Um caminho relativo vale a partir do diretório do worker, e `../../etc/passwd` é aceito no cadastro. Não é regressão: já era assim com o `config.detector.model_path`. Como as APIs não têm autenticação, quem pode cadastrar ou publicar eventos pode fazer o worker abrir esses arquivos. **Antes de permitir acesso não confiável às APIs ou à fila, esses caminhos precisam ser restringidos** (por exemplo, a uma pasta de modelos e a uma pasta de dados configuradas no worker). Os caminhos de **saída** são seguros: nomes de etapa sem ponto nem barra, nomes de arquivo vindos só das specs e diretório da execução validado.
- **A cópia não cobre o arquivo do modelo:** o `model_path` pode apontar para um arquivo trocado depois.
- **O modelo continua sendo aberto a cada execução**, e um pipeline com dois detectores abre o mesmo arquivo duas vezes. O `build_pipeline` cria todos os componentes antes de executar, então um pipeline com N detectores mantém N modelos na memória ao mesmo tempo.
- **Sem entradas fixas** (o prompt do VQA). O prefixo `event.` deixa espaço para um `fixed.<nome>` no futuro.
- **A Execution API ainda importa o OpenCV**, pela cadeia `execution_update` → `reference_serialization` (fora do escopo, como no ADR 024).

Fora do escopo, por decisão do usuário: cache de modelos, versionamento de componentes, execução paralela, rota `PATCH` e `GET /components`.

## Revisão crítica (17/12/2026)

Antes do commit, o usuário pediu uma revisão crítica e independente. Ela foi feita em duas partes: a do agente principal e a de um agente separado, que recebeu só o código. Não houve bug que impedisse o commit. Decisões do usuário:

1. **Limite de 1 a 20 etapas** (`MAX_STEPS = 20`, `Field(min_length=1, max_length=MAX_STEPS)` no `PipelineRecord`).
   - **Problema verificado:** uma cadeia de 1200 etapas declarada de trás para frente estourava a recursão da busca de ciclos (`graph.find_cycle`, já recursiva antes no `Pipeline`). O `RecursionError` não é convertido pelo Pydantic, então o `POST /pipelines` respondia 500. Com o limite, a resposta é 422 antes das regras de grafo.
   - **Recursos:** o limite também mitiga parcialmente o consumo de recursos, porque limita os componentes e modelos que uma execução cria de uma vez. **Não garante** que o Worker 2 tenha memória para qualquer combinação de até 20 componentes: 20 detectores abririam 20 modelos ao mesmo tempo.
   - Cache de modelos e gerenciamento de recursos continuam fora do escopo.
2. **Worker 1:** um 422 da Pipeline API na leitura do pipeline, que é o que um cadastro guardado que não valida mais produz, ou uma resposta com registro inválido, vai para o `DEAD_LETTER`. Antes, levava a novas tentativas até o limite de entregas. Falhas transitórias continuam em `RETRY`: API inalcançável ou erro 5xx.
3. **Sem rota `PATCH`:** o `PUT` (definição completa) e o `DELETE` (desativação revalidada) bastam.
4. **Diretório vazio quando a construção falha:** aceito, conforme a limitação de limpeza do [ADR 019](019-pipeline-definition-and-execution.md).
5. **Formatação do Ruff** nos testes editados (`ruff format`, `ruff check --fix --select I`): mantida.
6. **Documentar** as limitações dos registros antigos, do histórico e dos caminhos (acima).
7. **Testes:** removido um parâmetro de fixture sem uso. O teste que citava as `pipeline settings` foi renomeado para `test_the_execution_api_depends_only_on_the_execution_repository`, com a mesma cobertura.
8. **Bancos temporários dos testes manuais** (`mlops_workflows_declarative_e2e` e `mlops_workflows_declarative_compose`): removidos, com autorização, depois de conferidos com os dumps das evidências (mesmos documentos e ids) e de gravado um `SHA256SUMS` em cada diretório. Os bancos `mlops_workflows_e2e` e `mlops_workflows`, o volume, as imagens e os contêineres foram mantidos.

Mantidos sem mudança, por serem justificáveis ou especulativos demais para mudar agora: a busca de ciclos recursiva (o limite basta); as conferências repetidas do `pipeline_id` no `build_pipeline` e das dependências no `StepDefinition`; o ramo inalcançável de `_sensor_data_types`; o `FACTORIES` com chave em texto; o parâmetro `factories` do `build_pipeline`.

## Verificação (17/12/2026)

- **Suíte principal** com o YOLO real (`DETECTION_MODEL_PATH`, `DETECTION_IMAGE_PATH`): **734 passed, 9 skipped**. Os 9 pulados são `real_mongo` e `real_broker`, rodados à parte.
- **Experimentos:** 332 passed, 1 skipped. `experiments/e2e/tests` com `E2E_ALLOW_REAL_MODELS=1`: **107 passed**.
- **`real_mongo` e `real_broker`** com o `mongo:8` e o RabbitMQ 4.4.1: **9 passed**.
- **Ruff** (`check --no-fix` e `format --check`) em `mlops_workflows tests scripts examples docs api worker` e em `experiments`: sem erros.
- **Teste manual com processos locais**, com as duas APIs, os dois workers, o RabbitMQ, o MongoDB (banco novo `mlops_workflows_declarative_e2e`) e o `best.onnx`:
  - 7 pipelines cadastrados por JSON (201), e um cadastro com conexão errada recusado (422, "Step 'count' reads 'visualize.detections', which no step writes.");
  - 7 execuções `succeeded`;
  - em todos os pipelines com o limiar padrão, `detect.detections.json` tem conteúdo **idêntico** ao `detections.json` de 16/12/2026: 17 detecções (15 RBC, 1 WBC, 1 Platelets);
  - com `confidence_threshold: 0.5`: 10 detecções (8 RBC, 1 WBC, 1 Platelets), exatamente as de confiança maior que 0,5 entre as 17;
  - `two-counts`: `count_rbc` conta 15 RBC e exclui 1 WBC e 1 Platelets;
  - o Worker 2 só chamou a `:8002`;
  - imagem anotada conferida.
- **Docker Compose** (banco novo `mlops_workflows_declarative_compose`): 3 pipelines, 3 execuções `succeeded`, as detecções do limiar padrão idênticas às de 16/12. O `worker-execution` só chamou `execution-api:8002`.
- **Evidências** (fora do Git, com `SHA256SUMS` e os scripts usados): `outputs/e2e/2026-12-17-declarative-pipelines-manual/` e `outputs/e2e/2026-12-17-declarative-pipelines-compose/`. Os dois bancos de teste foram removidos depois (seção "Revisão crítica").
- **Depois da revisão crítica:**
  - suíte canônica, sem modelos nem serviços reais: **741 passed, 12 skipped**, com 10 testes novos (limites, 422 da API e saídas do Worker 1);
  - Ruff com `api` e `worker`: sem erros.

  As mudanças da revisão não tocam no detector, no Mongo nem no RabbitMQ, então os testes `real_model`, `real_mongo` e `real_broker` e os testes manuais não foram repetidos.

## Atualização de 17/12/2026 (auditoria de testes)

Uma auditoria da cobertura de testes, pedida pelo usuário depois do PR #23, achou um defeito que nenhum teste cobria. As correções abaixo foram aprovadas pelo usuário.

- **Defeito (verificado):** a seção "Consequências" dizia que uma execução no formato antigo "termina `failed`", mas ela ficava **presa em `running`**. Aconteciam três coisas em sequência:
  1. o `PATCH /executions/{id}` aplicava a transição no repositório, e o `MongoExecutionRepository.try_start` troca o status com um `update_one`, sem ler o registro;
  2. a API só lia o registro depois, para responder, e a leitura falhava (422);
  3. o Worker 2 via o 422 como "id inválido" e mandava a mensagem para o `DEAD_LETTER` sem gravar a falha, e nem conseguiria gravá-la.
- **Correção:** o `PATCH` lê (e valida) o registro **antes** de qualquer escrita. Um registro inexistente dá 404, e um que não valida mais dá 422, sem mudar nada. A execução antiga fica `queued`, com a mensagem no `DEAD_LETTER`, e não `running`. É a mesma regra da Pipeline API ("toda escrita parte de um registro válido"):
  - a proteção contra processamento duplicado não mudou: o `try_start` atômico continua sendo a única troca `queued` → `running`;
  - falhas de infraestrutura continuam em `RETRY`;
  - nada é escrito em execuções que outro worker iniciou.
- **Alternativa descartada:** responder ao `PATCH` sem reler o registro (204), para que o Worker 2 gravasse `failed`. Isso mudaria o contrato da API e gravaria um status num documento que continua ilegível (o `GET` responderia 422 de qualquer forma).
- **Testes novos:**
  - de regressão, que falharam antes da correção: as três transições sobre um registro ilegível, na API, e o Worker 2 de ponta a ponta;
  - com o MongoDB real: o cadastro antigo recusado até o `PUT` recuperá-lo, e a execução antiga que nunca sai de `queued`;
  - um teste direto da conferência do `sensor_data` no `ExecutionRecord`.
- **Removido:** o `test_example_pipeline.py`, que montava à mão o mesmo grafo que o `test_execution_flow.py` já cadastra e executa pelo caminho real.
- **Verificação:** suíte canônica com **744 passed, 14 skipped**; `real_mongo` com o `mongo:8`: **7 passed**.
