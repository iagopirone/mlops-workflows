# Relatórios

Documentos temporais: o que foi observado numa execução, pesquisa ou revisão.

* [Demo YOLO → visualizador (16/11/2026, revalidada em 17/11/2026)](2026-11-16-yolo-visualization-demo.md) - Execução relatada do demo YOLO e do visualizador desacoplado.
* [Florence-2-base-ft em CPU (18/11/2026)](2026-11-18-florence2-cpu-poc.md) - Primeira inferência real de um modelo alternativo ao MIRAGE na máquina local: tempos, memória, saídas brutas, caixas e viabilidade.
* [Qwen3-VL-2B Q4_K_M em CPU com llama.cpp (18/11/2026)](2026-11-18-qwen3vl-cpu-poc.md) - Segunda inferência real local: memória com teto, tempos, respostas originais, convenção de coordenadas verificada (0–1000), falhas e comparação inicial com o Florence-2.
* [Piloto Qwen3-VL × YOLO em 2 imagens do BCCD (18/11/2026)](2026-11-18-qwen3vl-bccd-pilot.md) - Primeiras métricas reais com anotações humanas, pareamento ótimo, com e sem classe; integridade do pipeline e análise de erros. Preliminar.
* [Avaliação do Qwen3-VL-2B no BCCD, 20 imagens (18/11/2026)](2026-11-18-qwen3vl-bccd-evaluation.md) - Métricas reais com anotações humanas (com e sem classe, experimentos A e B), YOLO de referência, custo em CPU, viabilidade como alternativa ao MIRAGE e limitações. Exploratório.
* [Alternativas locais ao MIRAGE: relatório resumido (19/11/2026)](2026-11-19-local-multimodal-detection-summary.md) - Síntese para a liderança: Florence-2 e Qwen3-VL em CPU, avaliação no BCCD contra o YOLO, limitações, leitura formal inconclusiva, conclusão. Sem novas execuções.
* [Experimento Step.execute() e WorkflowRunner (04/12/2026)](2026-12-04-step-execution-experiment.md) - Resultados da implementação experimental com modelos simulados: dependências, entradas e saídas múltiplas, falhas, consistência das saídas, equivalência e limitações. Adotado pelo ADR 016.
