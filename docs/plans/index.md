# Planos

Documentos temporais: o que se pretende fazer, antes de fazer.

* [Plano de commits da integração MIRAGE](2026-11-17-plan-commits.md) - Ordem dos commits da branch feature/integracao-mirage: proposta de 8 em 17/11/2026, executada com 12 em 19/11/2026.
* [Roadmap da integração MIRAGE](2026-11-17-plan-mirage-integration.md) - Tarefas concluídas, pendentes e critérios de aceite.
* [Reorganização da documentação no padrão OKF](2026-11-18-plan-docs-restructure.md) - Plano aprovado em 18/11/2026 para mover o bundle para docs/ no padrão do new-visio-research-models, com decisões D1–D6, execução e validação.
* [Pipelines de ponta a ponta com modelos reais](2026-11-18-plan-real-models-e2e.md) - Execução do MIRAGE oficial em GPU e do YOLO real até a imagem anotada, avaliação contra anotações humanas (BCCD) e relatório como artefato. Decisões E1–E8 aguardam aprovação.
* [Avaliação quantitativa do Qwen3-VL no BCCD](2026-11-18-plan-qwen3vl-bccd-evaluation.md) - 20 imagens de teste, official_sampling, localização × classificação × formato, custo (~35 min), riscos de vazamento e decisões Q1–Q5. Proposta; aguarda aprovação.
* [Experimento Step.execute() e WorkflowRunner](2026-12-04-plan-step-execution-experiment.md) - Proposta experimental e reversível (04/12/2026) de o Step executar o próprio componente e o WorkflowRunner absorver a seleção, com alternativas para a redundância das saídas. Adotada pelo ADR 016.
* [Testes de integração do fluxo pelo WorkflowRunner](2026-12-04-plan-integration-tests.md) - Plano aprovado em 04/12/2026: testes T1–T12 por prioridade, marcador real_model, critério de classificação e reclassificação (R1), redundâncias e problemas arquiteturais registrados.
* [Worker, API e Banco de Dados](2026-12-10-plan-worker-api-database.md) - Planejamento aprovado em 10/12/2026 das tarefas VISRES-310, VISRES-306 e VISRES-376: interfaces de repositório, cópia da configuração por execução, execution_id único, idempotência, novas tentativas e DLQ. Nada implementado; o Worker vem primeiro.
* [Dois workers, duas filas, API CRUD e MongoDB](2026-12-14-plan-two-workers-api.md) - Plano aprovado e implementado em 14/12/2026: Worker 1 de preparação, Worker 2 de execução, API FastAPI só de CRUD sobre MongoDB, sem fila de resultados; decisões do usuário e limitações aceitas.
* [Separar a API em Pipeline API e Execution API](2026-12-16-plan-split-apis.md) - Plano aprovado em 15/12/2026 para dividir a API do ADR 022 em dois serviços FastAPI independentes, ligar o Worker 1 às duas APIs e o Worker 2 só à Execution API, configurar os endereços por flags ou variáveis de ambiente e criar o Docker Compose.
* [Pipelines declarativos cadastrados pela Pipeline API](2026-12-17-plan-declarative-pipelines.md) - Plano aprovado em 17/12/2026 (alternativa C, seis ressalvas): definição declarativa no PipelineRecord, catálogo de componentes em duas metades e build_pipeline genérico no Worker 2. Implementado, revisado e em PR empilhado sobre o #22.
