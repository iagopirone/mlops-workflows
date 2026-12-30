# Referências — como o projeto é hoje

Documentos vivos: contratos, componentes, artefatos, estado e regras. O código é a fonte de verdade.

* [APIs REST (Pipeline API e Execution API)](api.md) - Os dois serviços FastAPI — Pipeline API (cadastro de pipelines) e Execution API (registros de execução) — com endpoints, corpos, códigos de erro, repositórios MongoDB, configuração e comandos.
* [Artefato de contagem de classes](artifact-class-count.md) - ClassCount, ClassCountContent e ClassCountReference — esquema, validações de consistência e persistência em JSON da saída do ClassCountingComponent.
* [Artefatos de detecção](artifact-detection.md) - Esquema de detecções, validação, persistência e contratos de coordenadas.
* [Relatório de execução e drivers de ponta a ponta](artifact-execution-report.md) - ExecutionReport (artefato tipado), drivers dos pipelines YOLO e MIRAGE, conversor de anotações BCCD e reúso do avaliador para o YOLO.
* [Definição do pipeline e execuções](execution.md) - Definição declarativa (PipelineRecord), catálogo de componentes (specs e fábricas), build_pipeline e Execution — diretório exclusivo por execução, montagem do Pipeline a partir da definição e do Event, validações, limitações e testes.
* [Implantação com Docker Compose](deployment.md) - Dockerfile único e docker-compose.yml com MongoDB, RabbitMQ, Pipeline API, Execution API e os dois workers; instalação do Compose, variáveis, volumes, caminhos dentro dos contêineres e o fluxo verificado com o YOLO real.
* [Evento de entrada (Event)](event.md) - Event em mlops_workflows/event/ — campos, validações Pydantic, tipos de erro, fronteira de responsabilidade e testes.
* [Florence-2-base-ft — experimento local](florence2.md) - Execução isolada em CPU, formato das saídas, adaptador para DetectionContent, ajustes de compatibilidade e limites observados.
* [Qwen3-VL-2B (GGUF) com llama.cpp — experimento local](qwen3vl.md) - Execução isolada em CPU com teto de memória, convenção de coordenadas 0–1000 verificada, adaptador para DetectionContent e limites observados.
* [Artefatos de imagem](artifact-image.md) - Persistência de pixels BGR com validação e OpenCV.
* [Ciclo de vida dos artefatos e componentes](artifact-lifecycle.md) - Materialização, preparação, execução e persistência das saídas.
* [Modelo de artefatos](artifacts.md) - Abstrações, formatos e matriz de tipos de artefato.
* [Artefatos de texto](artifact-text.md) - Representação de prompts e respostas textuais como artefatos UTF-8.
* [Artefatos de vídeo](artifact-video.md) - Carregamento e salvamento de frames de vídeo sem trilha de áudio.
* [ClassCountingComponent](component-class-counting.md) - Contagem de detecções por classe, independente do detector, nos modos genérico (todas as classes) e restrito a um domínio configurado.
* [DetectionVisualizationComponent](component-detection-visualization.md) - Anotação independente do detector a partir de imagem e detecções.
* [ObjectDetectionComponent](component-object-detection.md) - Adaptação entre artefato de imagem, algoritmo de inferência e artefato JSON.
* [Padrão de componentes](components.md) - Contratos, fronteiras de responsabilidade e componentes atuais.
* [Interpretação de respostas textuais em detecções](component-text-detection-parsing.md) - TextDetectionParser e TextDetectionParsingComponent — formato aceito, convenções de coordenadas, confiança ausente, validação estrita e testes.
* [VisualQuestionAnsweringComponent (experimental)](component-visual-question-answering.md) - Componente genérico imagem + prompt → resposta textual, com modelo injetado por VisualQuestionAnswerer.
* [YoloDetector ONNX](component-yolo-detector.md) - Inferência e pós-processamento genérico de modelos YOLO em imagem.
* [Contratos centrais](contracts.md) - Interfaces ArtifactReference, ArtifactContent, Component e as interfaces de modelo injetadas.
* [SOLID e injeção de dependências](dependency-injection.md) - Como os componentes ficam desacoplados das implementações de modelos.
* [Invariantes do projeto](invariants.md) - Regras rígidas que nenhuma mudança pode violar sem uma decisão nova registrada em ADR.
* [Avaliador offline de detecções do MIRAGE](mirage-evaluation.md) - Como o evaluate_detections.py compara detecções extraídas de respostas textuais com anotações humanas; métricas, formatos, políticas e limitações.
* [MIRAGE — capacidades verificadas e viabilidade](mirage.md) - O que as fontes oficiais confirmam sobre o MIRAGE, requisitos, limites e prova de conceito planejada.
* [Diretrizes de documentação OKF](okf-guidelines.md) - Estrutura, frontmatter, nomes, links, índices, log e validação do bundle docs/, adaptados do new-visio-research-models.
* [Pipeline e etapas](pipeline.md) - Step e Pipeline em mlops_workflows/pipeline/ — campos, imutabilidade, etapas terminais, regras de validação da estrutura, pipeline de exemplo e testes.
* [Visão geral do mlops-workflows](overview.md) - Propósito, objetivos, escopo e casos de uso do repositório.
* [Fontes, limites e confiança desta documentação](provenance.md) - Identificação das evidências, lacunas de acesso e estado de revisão humana.
* [Estrutura do repositório](repository-structure.md) - Mapa real dos diretórios e módulos no checkout local.
* [Referências de código e documentação](resources.md) - Relação de fontes úteis para manutenção dos conceitos e guias.
* [Riscos e decisões em aberto](risks-and-open-questions.md) - Riscos técnicos da integração e perguntas pendentes.
* [Seleção de etapas (descontinuada)](step-selector.md) - StepSelector, removido em 04/12/2026 pelo ADR 016; a seleção está no WorkflowRunner. Conteúdo mantido como registro.
* [Inventário de implementação e pendências](status.md) - Distingue o que foi verificado no código, o que foi aprovado, o que é hipótese e o que está planejado.
* [Testes automatizados](test-suite.md) - Suítes, organização, comandos e resultados reais.
* [Ferramentas de desenvolvimento](tooling.md) - Python, uv, Ruff, pytest, pre-commit e práticas de versionamento.
* [Mecanismos transitórios](transitional-mechanisms.md) - Registro do que é provisório no código ou na documentação, com o critério para remover ou consolidar cada item.
* [Workers (RabbitMQ)](worker.md) - Os dois workers — preparação (evento → registro queued → execution_id) e execução (pipeline → registro final) —, as duas filas, os resultados possíveis, o acesso pelas APIs (Worker 1: Pipeline e Execution API; Worker 2: só Execution API), comandos e limitações.
* [WorkflowRunner e execução das etapas](workflow-runner.md) - Step.execute() e WorkflowRunner em mlops_workflows/workflow_runner/ — contratos, conferência das saídas, seleção das etapas prontas, falhas, conclusão, limitações e testes.
