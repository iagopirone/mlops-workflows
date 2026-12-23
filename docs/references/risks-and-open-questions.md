---
type: Reference
title: Riscos e decisões em aberto
description: Riscos técnicos da integração e perguntas pendentes.
tags:
- risks
- decisions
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

# Riscos e mitigação

| Risco | Consequência | Ação |
|---|---|---|
| O MIRAGE não localiza objetos com precisão (não há capacidade documentada) | JSON de detecções enganoso | Prova de conceito com IoU contra anotações verdadeiras; marcar como experimental; `conf: null` |
| O MIRAGE ignora o pedido de JSON e responde no formato de colchetes do treino ou com texto em volta | O parser rejeita tudo (só JSON puro, por decisão) | Registrar respostas reais; só depois decidir se aceita outros formatos |
| Coordenadas relativas ao quadrado com padding, não à imagem | Caixas deslocadas | Formato de coordenadas declarado na configuração; conversão testada; confirmar na prova de conceito |
| Dependências do MIRAGE (Python ≤ 3.11, `pydantic<2`, `torch 2.1.2`) | Quebra do ambiente `uv` principal | Ambiente isolado; adaptador fora do processo |
| Sem GPU NVIDIA local | Não dá para rodar o MIRAGE | Desenvolvimento com simuladores; execução real em outro ambiente |
| ~~`run_poc.py` incompatível com Python 3.10~~ | — | Corrigido e validado no 3.10.21 (17/11/2026) |
| Imagem JPEG com rotação EXIF | Coordenadas do MIRAGE (PIL, sem rotação) e do projeto (OpenCV, com rotação) em grades diferentes | O `run_poc.py` recusa a imagem; salvar sem rotação |
| ~~Saída ambígua aceita pelo parser (chaves duplicadas, `cls` com espaços)~~ | — | P1–P2 corrigidos (17/11/2026) |
| Métricas infladas por respostas inválidas excluídas | Precisão espacial do MIRAGE superestimada | O avaliador mantém respostas inválidas e ausentes como FN (testado) |
| Associação errada entre resposta e imagem | IoU calculado contra a imagem errada | `image_id` explícito + `run.json` com uma imagem + checagem de dimensões; abortar em caso de divergência |
| Branch empilhada sobre o PR #3 aberto | Um PR para `rc` incluiria os commits do #3 | Esperar o #3 ser mesclado, ou abrir um PR com base em `feature/implementar-componentes` |
| Pesos com cerca de 18,4 GB / arquivos grandes no Git | Repositório inchado | Nunca versionar pesos, modelos ou imagens locais |
| Modelo ONNX com formato diferente | Pós-processamento YOLO errado | Validar as dimensões de entrada e saída (já implementado) |
| Código novo que formate `Detection.conf` sem checar `None` | `TypeError` | Visualizador já ajustado e testado; `examples/demo_detection.py` só recebe saídas do YOLO (sempre numéricas) |
| Escolher a convenção de coordenadas errada no parser | Caixas deslocadas, mas estruturalmente válidas | Convenção explícita no construtor; confirmar com inferência real |
| Contexto da conversa perdido | Retrabalho e decisões esquecidas | `handoff.md`, `log.md`, `status.md` e `CLAUDE.md` atualizados a cada etapa |
| Diagramas do ADR desatualizados | Divergência entre o desenho e o código | Atualizar ao estabilizar a integração |

## Decisões tomadas

- `Component` mantém `object` nas anotações, com validação em tempo de execução; não foi criado um `TypeVar`.
- `prepare()` devolve conteúdos em todos os componentes (o `ObjectDetectionComponent` foi alinhado em 10/12/2026, [ADR 017](../adr/017-declared-component-contract.md)).
- Componentes declaram `input_types` e `output_artifacts` e validam com Pydantic, sem `isinstance` ([ADR 017](../adr/017-declared-component-contract.md), 10/12/2026).
- `Detection` continua em `detection.py`, por enquanto.
- O VQA é experimental, e a resposta textual é salva como `TextReference`.
- Nada de inventar coordenadas, classes ou confiança.
- `Detection.conf: float | None`, obrigatório (aprovado e aplicado em 17/11/2026).
- Validação estrita: um item inválido rejeita a resposta inteira (aprovado e aplicado).
- O parser aceita só JSON puro (aprovado e aplicado).

## Perguntas pendentes

- Mecanismo do `MirageAnswerer`: subprocesso ou HTTP? Depende do ambiente da GPU.
- Multi-imagem (ponto forte do MIRAGE): é necessário para o caso de uso?
- Onde conseguir anotações verdadeiras para medir a localização?

### Orquestração (registradas em 02/12/2026; 1–3 respondidas em 10/12/2026)

Identificadas ao montar a [visão geral da arquitetura](../diagrams/architecture-overview.md#decisões-pendentes-para-o-time). As perguntas 1–3 foram respondidas em 10/12/2026 pelos ADRs 018 e 019; as 4 e 5 continuam para discussão com o time.

1. **Quem define o destino das saídas?** O componente recebe `output_reference` no construtor, e o `Step` também declara `output_artifacts`. Relacionada à VISRES-304 (quem guarda as saídas de cada execução).
   - **Atualização de 04/12/2026 ([ADR 016](../adr/016-step-execution-and-workflow-runner.md)):** `Step.execute()` passou a conferir se coincidem (tipo, `name`, `location`, ordem e quantidade). A fonte dupla continua, e a conferência tem limitações verificadas:
     - só acontece **depois** de o componente gravar;
     - só detecta divergências entre instâncias **diferentes**: uma referência compartilhada e alterada depois da montagem muda os dois lados e passa.
   - **Respondida em 10/12/2026 ([ADR 018](../adr/018-data-flow-validated-on-construction.md)):** o componente é a fonte única (alternativa C); `Step.output_artifacts` lê `component.output_artifacts`, e as referências ficaram imutáveis.
2. **Como os artefatos passam de uma etapa para a outra?** Hoje só porque as etapas compartilham as mesmas instâncias de referência (o mesmo caminho em disco). O `Pipeline` não confere se as entradas de uma etapa são saídas de outra.
   - **Respondida em 10/12/2026 ([ADR 018](../adr/018-data-flow-validated-on-construction.md)):** o `Pipeline` declara `inputs` e, na criação, exige que toda entrada de etapa seja uma entrada declarada ou a saída de uma etapa ancestral (comparação por `location`); recusa dois produtores no mesmo destino e gravação sobre uma entrada.
3. **Como o `Event.sensor_data` chega à primeira etapa?** O `Step` é imutável e compartilhado entre execuções, com caminhos fixos; cada evento traz uma entrada diferente. Relacionada às VISRES-303 e 309.
   - **Respondida em 10/12/2026 ([ADR 019](../adr/019-pipeline-definition-and-execution.md)):** o `PipelineBuilder` monta um `Pipeline` por execução, com o `sensor_data` como entrada, e cada `Execution` grava em `<raiz>/<shop>/<sensor>/<execution_id>`. Atualização de 14/12/2026: o `PipelineSelector` saiu (ADR 021); o `PipelineRepository` guarda o cadastro e é implementado no MongoDB, pela API ([ADR 022](../adr/022-two-workers-crud-api.md)). Atualização de 17/12/2026: o cadastro passou a ser a definição declarativa, e o `PipelineBuilder` deu lugar ao `build_pipeline` genérico ([ADR 025](../adr/025-declarative-pipeline-definitions.md)).
4. **Execução distribuída:** o `StepSelector` comparava as etapas por identidade (`is`) com as do pipeline ([ADR 013](../adr/013-step-selection.md)), o que impedia reconstruir o andamento em outro processo ou máquina sem a mesma instância do pipeline.
   - **Atualização de 04/12/2026 ([ADR 016](../adr/016-step-execution-and-workflow-runner.md)):** o `StepSelector` foi removido, e a identidade deixou de existir. O `WorkflowRunner` guarda o andamento por nome, em memória, dentro de uma única chamada, e executa em sequência.
   - **Atualização de 23/12/2026 ([ADR 026](../adr/026-parallel-step-execution.md)):** as etapas independentes de **uma** execução rodam ao mesmo tempo, em threads, dentro do `WorkflowRunner`.
   - **Continua aberta:** execução distribuída (entre processos ou máquinas), andamento persistido ou trocado por mensagens, e várias execuções simultâneas do mesmo pipeline. Nenhuma foi resolvida, mas desde 10/12/2026 execuções diferentes já não compartilham arquivos ([ADR 019](../adr/019-pipeline-definition-and-execution.md)).
5. **Falha parcial (registrada em 04/12/2026, ADR 016):** o runner para na primeira falha e não desfaz nada; as saídas das etapas concluídas ficam no disco. Não há *rollback*, nova tentativa nem continuação de ramos independentes. Desde 23/12/2026, com mais de 1 thread, uma etapa irmã que já rodava quando outra falhou termina e grava as suas saídas ([ADR 026](../adr/026-parallel-step-execution.md)).
