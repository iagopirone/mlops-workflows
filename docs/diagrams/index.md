# Diagramas

Documentos vivos com Mermaid embutido.

* [Visão geral da arquitetura](architecture-overview.md) - Camadas do projeto, estado de integração de cada peça (rc, PR aberto, experimental, não implementado), demonstração manual, roteiro de apresentação e o que falta para a orquestração.
* [Arquitetura atual do pipeline](pipeline-architecture.md) - Estrutura vigente de Pipeline, Step (com execute) e WorkflowRunner, sem etapa de finalização, com várias etapas terminais e a conclusão conferida pelo runner.
* [Modelo de classes (ADR 001)](class-model.md) - Classes propostas do orquestrador, artefatos e componentes, conforme o ADR 001.
* [Pipeline atual e fluxo-alvo](current-pipeline.md) - Fluxo implementado e verificado, fluxo-alvo do desafio MIRAGE e mapa dos diagramas do ADR 001.
* [Sequência de execução (ADR 001)](execution-sequence.md) - Sequência proposta entre coordenação, seleção de etapas e componentes, conforme o ADR 001.
* [Dois workers, duas filas e API](two-workers-architecture.md) - Componentes e sequência da arquitetura de 14/12/2026, revista em 16/12/2026: fila de eventos, Worker 1 (preparação), fila de execuções, Worker 2 (execução), Pipeline API, Execution API e MongoDB.
* [Fluxo do workflow (ADR 001)](workflow-flow.md) - Fluxo proposto do pedido de processamento até a finalização, conforme o ADR 001.
