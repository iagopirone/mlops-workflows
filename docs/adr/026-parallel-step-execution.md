---
type: ADR
title: "ADR 026 — Execução paralela das etapas independentes no WorkflowRunner"
description: O WorkflowRunner passa a executar as etapas prontas num ThreadPoolExecutor, com até max_workers etapas ao mesmo tempo (padrão 4; 1 reproduz o comportamento sequencial, rodada por rodada). Cada etapa é enviada assim que as suas dependências concluem e há thread livre, sem esperar etapas não relacionadas, e o runner nunca envia mais etapas do que tem threads. A primeira falha impede novas etapas e deixa terminar as que já rodam. O Worker 2 ganha --max-parallel-steps (MAX_PARALLEL_STEPS).
tags:
- adr
- pipeline
- orchestration
- workflow-runner
- concurrency
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-23T11:30:00-03:00"
evidence_basis: [approved, verified]
---

# ADR 026 — Execução paralela das etapas independentes no `WorkflowRunner`

- **Status:** Aceito. Pedido e aprovado pelo usuário em 23/12/2026, com autorização para implementar, versionar e abrir o PR sem aprovações intermediárias. Implementado na branch `feature/execucao-paralela`, empilhada sobre a `feature/pipelines-declarativos` (PR #23).
- **Altera:** o [ADR 016](016-step-execution-and-workflow-runner.md), item 4 (execução sequencial) e a alternativa "continuar depois de uma falha", que continua não adotada; o comportamento de falha muda só para as etapas que já estavam rodando.
- **Responde em parte:** a pergunta pendente 4 de [riscos e perguntas](../references/risks-and-open-questions.md#orquestração-registradas-em-02122026-13-respondidas-em-10122026) (execução concorrente dentro de uma execução). Execução distribuída entre processos ou máquinas continua aberta.

## Contexto

- No pipeline do projeto, a visualização e a contagem dependem só da detecção e não dependem uma da outra. O `WorkflowRunner` do ADR 016 executava as etapas prontas **uma por vez**.
- Desde o [ADR 025](025-declarative-pipeline-definitions.md), qualquer pipeline é declarado por JSON, com até 20 etapas. A solução precisa servir a qualquer grafo, não só a `detect → (visualize, count)`.
- O trabalho pesado dos componentes (inferência ONNX, OpenCV, leitura e escrita de arquivos) é feito em C e **libera o GIL**. Por isso threads conseguem paralelismo real nessas partes.
- Cada etapa tem o próprio componente (o `build_pipeline` cria um por etapa), e o `Pipeline` recusa dois produtores no mesmo arquivo ([ADR 018](018-data-flow-validated-on-construction.md)). As etapas compartilham só arquivos que leem.

## Decisão

1. **`WorkflowRunner(max_workers: int = 4)`**, validado pelo Pydantic (`@validate_call`, `strict`, `ge=1`). `DEFAULT_MAX_WORKERS = 4` fica em `workflow_runner.py`.
2. **`run(pipeline)` com `ThreadPoolExecutor`**, criado a cada execução dentro de um `with` (o pool sempre fecha, inclusive depois de uma falha):
   - as etapas prontas (`_ready_steps`, inalterado: não iniciadas, dependências concluídas, ordem de declaração) formam uma **rodada**, guardada em `pending`, e são enviadas com `pool.submit(step.execute)` **só até o número de threads livres**;
   - `wait(..., return_when=FIRST_COMPLETED)` acorda o runner quando **qualquer** etapa termina; o runner registra o resultado e envia o resto da rodada. **Só quando a rodada inteira já foi enviada** ele procura a próxima, e isso acontece a cada conclusão. Assim, uma etapa começa assim que as **suas** dependências concluem e há thread livre, sem esperar etapas não relacionadas;
   - o andamento (`started`, `completed`, os `Future` em execução) só é lido e alterado pela **thread que chamou `run`**. As threads do pool só executam `step.execute`. Não há estado compartilhado entre threads e, por isso, não há `Lock`.
3. **Falha:** a primeira exceção de uma etapa impede o envio de novas etapas; as que **já estão rodando terminam** (uma thread não pode ser interrompida de fora); depois, `StepExecutionError(step_name)` nomeia a primeira que falhou, com a exceção original em `__cause__`. Como o runner nunca envia mais etapas do que tem threads, nenhuma etapa fica na fila interna do pool e nenhuma começa "atrasada" depois da falha. Como no runner sequencial, só `Exception` é embrulhada: `KeyboardInterrupt` e `SystemExit` se propagam sem mudança, depois que o pool fecha.
4. **`max_workers=1` reproduz o comportamento sequencial do ADR 016**, que executava cada rodada até o fim antes de procurar a próxima: mesma ordem, mesmas etapas executadas antes de uma falha e a regra "nenhuma etapa nova depois da falha". É a forma de desligar o paralelismo.
5. **Conferência de conclusão** do ADR 016: mantida.
6. **Worker 2:** `--max-parallel-steps`, com a variável `MAX_PARALLEL_STEPS` e o padrão `DEFAULT_MAX_WORKERS`. O `execution.py` passa `WorkflowRunner(max_workers=...)` ao `ExecutionHandler`, que já aceitava o runner por injeção. O valor é validado na leitura dos argumentos (`PositiveInt` do Pydantic num `type` do argparse): um valor menor que 1 ou que não seja inteiro, na flag ou na variável, encerra o worker antes de qualquer conexão. O `docker-compose.yml` repassa `MAX_PARALLEL_STEPS` (padrão 4).

## Por quê

- **Threads, e não processos:** os componentes liberam o GIL no trabalho pesado; processos exigiriam serializar (pickle) componentes que guardam uma sessão ONNX, carregar o modelo em cada processo e pagar a criação dos processos, para etapas que duram dezenas de milissegundos.
- **`concurrent.futures`, e não `threading.Thread` direto:** o `Future` devolve o resultado e relança a exceção da thread na thread que chama, e o `with` fecha o pool. Menos código e nenhum controle manual de `join`.
- **Rodadas enviadas por conclusão, e não por níveis:** por níveis ("rode todas as prontas e espere todas"), um ramo rápido esperaria um ramo lento não relacionado. Com `FIRST_COMPLETED`, a próxima rodada é procurada a cada conclusão, assim que a anterior foi toda enviada. Guardar a rodada em `pending` mantém, com 1 thread, exatamente a ordem do runner sequencial.
- **Não enviar mais etapas do que threads:** a primeira versão enviava todas as prontas, e o teste existente pegou uma corrida: com 1 thread, a etapa irmã que estava na fila do pool começava antes de o runner conseguir cancelá-la. Limitar o envio elimina a fila e o cancelamento.
- **Estado só na thread coordenadora:** evita *race conditions* por construção, sem `Lock`.
- **Padrão 4:** o maior grupo de etapas independentes nos pipelines de hoje é pequeno, e o `YoloDetector` já usa 2 threads internas do onnxruntime (`intra_op_num_threads = 2`). Um padrão pequeno limita a disputa por núcleos (*oversubscription*): com 4 detecções paralelas, seriam até 8 threads de inferência. Ajustável por `MAX_PARALLEL_STEPS`.

## Alternativas consideradas

- **Por níveis (ondas):** mais simples de explicar, mas um ramo espera o outro sem necessidade. Não adotada.
- **`ProcessPoolExecutor`:** custo de pickle, de memória (um modelo por processo) e de partida, sem ganho porque o GIL já é liberado. Não adotada.
- **`asyncio`:** os componentes são síncronos; seria preciso `to_thread` em cada etapa, ou seja, threads com mais uma camada. Não adotada.
- **Continuar os ramos independentes depois de uma falha:** continua fora do escopo (ADR 016).
- **Paralelismo ligado por padrão com `os.cpu_count()` threads:** aumentaria a disputa com as threads do onnxruntime. Não adotada.

## Verificação (23/12/2026)

- **Testes:**
  - `tests/unit/workflow_runner/test_parallel_execution.py` (novo, 17 casos) usa `threading.Barrier` e `threading.Event` em vez de `sleep`: um runner sequencial ou que esperasse etapas não relacionadas quebraria a barreira ou estouraria o tempo do evento. Nos testes de falha, a etapa irmã espera até o `Future` da etapa que falhou guardar a exceção (fixture `failure_recorded`), para que nenhuma intercalação das threads mude o resultado. Cobre: ramos simultâneos, cinco etapas juntas, ordem das dependências com várias threads, etapa liberada sem esperar ramo não relacionado, threads livres preenchidas na hora quando duas etapas terminam juntas, falha com irmã em execução, etapa pronta sem thread livre que não começa depois da falha (regressão da corrida), `SystemExit` sem embrulho (1 e 2 threads), 1 thread sem sobreposição, nenhuma thread sobrando, padrão e valores inválidos de `max_workers`;
  - `test_workflow_runner.py`: os testes de ordem usam `max_workers=1`, a semântica sequencial que verificam, e ganharam 3 testes de regressão da ordem por rodadas (`[a, d(a), b]`, com sucesso e com falha de `d` ou de `b`), que falharam antes da correção;
  - `test_failures_and_reruns.py` usa `max_workers=1`; `test_detection_flow.py` verifica só a ordem das dependências, porque usa o runner padrão;
  - `test_entry_points.py`: 7 testes da flag do Worker 2 (padrão, variável, flag e valores inválidos na flag e na variável);
  - os testes do runner rodaram 30 vezes seguidas sem falha.
- **Suíte canônica:** 771 passed + 14 skipped. Com o YOLO real (`-m real_model`): 3 passed.
- **Medição com o YOLO real** (`best.onnx`, CPU, 12 núcleos, `BloodImage_00236.jpg`; mediana de 50 e 30 execuções, script fora do repositório):

  | Pipeline | `max_workers=1` | `max_workers=4` |
  |---|---|---|
  | `detect → (visualize, count)` (detect 71 ms, visualize 42 ms, count 0,6 ms) | 114,5 ms | 114,1 ms |
  | duas detecções independentes na mesma imagem | 128,0 ms | 89,0 ms |

  - **No pipeline atual, não há ganho mensurável.** Pela Lei de Amdahl, paralelizar `visualize` e `count` economiza no máximo o tempo da menor das duas (0,6 ms), e a detecção, que domina, continua sozinha antes delas. Uma primeira medição com 20 repetições mostrou 110 → 90 ms, e ela era ruído: repetida com os tempos separados por configuração, a diferença desapareceu.
  - **Com dois ramos pesados**, o ganho é de cerca de 1,44×. Não chega a 2× porque cada sessão ONNX já usa 2 threads e há partes que não liberam o GIL.

## Revisão adversarial (23/12/2026)

Feita por um agente independente, que recebeu o diff e os requisitos, sem as conclusões da implementação. Cada achado veio com reprodução, e todos foram corrigidos com autorização prévia do usuário:

| Gravidade | Achado | Correção |
|---|---|---|
| Alta | Com `max_workers=1`, a ordem divergia do runner sequencial: em `[a, d(a), b]`, o novo rodava `a, d, b` e o antigo `a, b, d`, o que mudava as etapas executadas antes de uma falha | Rodada guardada em `pending`; regressões em `test_workflow_runner.py`, que falharam antes da correção; o script do revisor confirma as mesmas saídas do runner antigo |
| Média | Dois testes de falha tinham uma corrida: a irmã podia terminar antes de a falha chegar ao `Future` (forçado com uma pausa, os dois falhavam) | Fixture `failure_recorded`, que espera o `Future.set_exception` |
| Baixa a média | `test_detection_flow.py` fixava a ordem entre `visualize` e `count` com o runner padrão (1 em 5000 execuções divergiu) | Verifica só a ordem das dependências |
| Baixa | `SystemExit` passou a ser embrulhada em `StepExecutionError` | Só `Exception` é embrulhada; teste novo |
| Baixa | `MAX_PARALLEL_STEPS=0` só falhava depois de abrir as conexões | `PositiveInt` na leitura dos argumentos; testes novos |

**Segunda passada**, sobre as correções e com o código vivo:
- nenhum defeito de código restante;
- 3000 grafos aleatórios (1 a 9 etapas, 40% com falha) deram, com 1 thread, a mesma ordem e o mesmo resultado do runner antigo;
- três versões mutantes do `run` foram pegas pelos testes novos.

Antes dela, o próprio autor achou e corrigiu mais um caso: quando duas etapas terminavam no mesmo `wait` e a rodada pendente era menor que as threads livres, uma etapa recém-pronta esperava a próxima conclusão. A rodada seguinte passou a ser procurada no mesmo laço, enquanto houver thread livre. O teste novo `test_fills_free_threads_with_the_next_round_at_once` falhou antes dessa correção. A segunda passada ainda apontou duas imprecisões em `workflow-runner.md`, também corrigidas.

Riscos registrados, sem correção: o `Pipeline` não impede que uma montagem manual use a mesma instância de componente em duas etapas (o `build_pipeline` cria uma por etapa).

## Consequências

- **Comportamento de falha com mais de 1 thread:** uma etapa irmã que já estava rodando quando outra falhou termina e grava as suas saídas. Antes, ela nem começava. Continua sem *rollback* (ADR 016).
- **Ordem de execução** entre etapas independentes deixa de ser fixa com mais de 1 thread; a ordem das dependências continua garantida.
- **Componentes precisam ser seguros para rodar ao mesmo tempo que outros componentes.** Hoje são: o `build_pipeline` cria uma instância por etapa, e cada etapa grava os próprios arquivos. O `Pipeline` não confere isso numa montagem manual. Um componente futuro que compartilhe um objeto mutável com outro (por exemplo, um cache de modelos entre etapas) precisa de cuidado próprio.
- **Uma execução por vez no Worker 2 continua valendo** (`prefetch_count=1`); o paralelismo é **dentro** de uma execução.
- **Detalhes:** [WorkflowRunner e execução das etapas](../references/workflow-runner.md), [worker](../references/worker.md) e [implantação](../references/deployment.md).
