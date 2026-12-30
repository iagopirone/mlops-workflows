---
type: Plan
title: Worker, API e Banco de Dados
description: Planejamento aprovado em 10/12/2026 das tarefas Worker (VISRES-310), Banco de Dados (VISRES-306) e API (VISRES-376), com os detalhes que ficaram fora das descrições resumidas do Jira. Nada implementado.
tags:
- worker
- api
- database
- rabbitmq
- mongodb
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-10T18:21:25-03:00"
evidence_basis: [approved, proposal]
---

# Worker, API e Banco de Dados

**Planejamento aprovado, nada implementado.** As descrições no Jira foram resumidas a pedido do usuário. Este documento guarda os detalhes combinados em 10/12/2026 para a implementação.

## 1. Contexto (decisão do usuário)

- A biblioteca `mlops_workflows` será usada por um **worker** que consome e produz mensagens no **RabbitMQ**.
- A **API** será feita com **FastAPI** e o **banco de dados** com **MongoDB**, com CRUD.
- O banco começa com dois pipelines: detecção de células (já existe) e detecção de pessoas. O modelo do segundo ainda vai ser pesquisado.
- As duas tarefas abertas (VISRES-306 e VISRES-310) foram reaproveitadas, e uma terceira foi criada:

| Tarefa | Jira | Origem |
|---|---|---|
| Banco de Dados | VISRES-306 | era o `PipelineRepository` |
| Worker | VISRES-310 | era o `PipelineSelector` |
| API | VISRES-376 | nova |

## 2. Ordem

**Atualização de 10/12/2026:** seguindo o líder, o usuário decidiu **começar pelo Worker**, com a implementação local dos repositórios. Depois vêm o Banco de Dados e, por último, a API. O texto abaixo registra as alternativas avaliadas antes da decisão.

Antes da decisão:

O usuário vai decidir com o líder se começa pelo **Banco de Dados** (recomendação) ou pelo **Worker**. Por isso as tarefas no Jira não indicam ordem. A API fica por último nos dois casos.

- **Banco primeiro:** a estrutura dos dados é definida uma vez, sem código provisório. A garantia contra execuções duplicadas já nasce com o Mongo.
- **Worker primeiro:** a tarefa feita primeiro define as interfaces. O worker usa uma implementação local dos repositórios (em memória ou em arquivos), mais um script local que faz o papel da API (cria a execução e publica o `execution_id`). Depois o Mongo implementa as mesmas interfaces, sem mudar o worker.

## 3. Detalhes combinados

### 3.1 Acesso aos dados

- O Worker e a API acessam os dados só por duas interfaces: `PipelineRepository` (já existe na biblioteca) e um repositório de execuções (novo). Nenhum dos dois fala diretamente com o Mongo.
- Coleções: `pipelines` (`pipeline_id`, nome, parâmetros, `active`) e `executions` (`execution_id`, evento, cópia da configuração, status, horários, saídas, erro).
- Status das execuções: na fila → rodando → concluída ou falha.

### 3.2 Cadastro e lógica dos pipelines

- O banco guarda o **cadastro** (parâmetros como modelo e classes), não a **lógica**. Etapas e componentes continuam em Python, no `PipelineBuilder` de cada pipeline ([ADR 019](../adr/019-pipeline-definition-and-execution.md)).
- Um registro no código liga cada `pipeline_id` ao seu builder. Cada builder declara um modelo Pydantic com os parâmetros que aceita.
- O cadastro é recusado sem builder correspondente ou com parâmetros inválidos.
- **Desativação:** o `DELETE` só marca `active = false`. O pipeline deixa de aceitar pedidos novos, o histórico fica preservado e as execuções já na fila terminam normalmente. Execuções nunca são removidas.

### 3.3 Versionamento

- Não haverá números de versão. Ao criar a execução, a API **copia a configuração atual do pipeline** para o registro da execução, e o worker usa essa cópia.
- Uma alteração no cadastro não afeta execuções que já estão na fila.

### 3.4 Identificação das execuções

- A API gera o `execution_id` e grava a execução no banco **antes** de publicar na fila.
- A mensagem da fila leva **só o `execution_id`**. O banco é a única fonte do evento e da configuração.
- O worker passa o mesmo id ao `Execution.start(execution_id=...)` (que já aceita um id pronto) e nunca gera outro. API, fila, worker, banco e diretório de saída usam o mesmo id.
- Desvantagem aceita: para entender uma mensagem na DLQ, é preciso consultar o banco.

### 3.5 Idempotência

- O RabbitMQ pode entregar a mesma mensagem mais de uma vez.
- O worker começa trocando o status de "na fila" para "rodando" numa única operação condicional, por exemplo `try_start(execution_id) -> bool`. Se a troca não acontecer, ele confirma a mensagem (ack) e não faz nada.
- O `Execution.start()` recusa diretório já existente, o que funciona como segunda barreira.
- Com Mongo, a garantia vale para vários workers. Com a implementação local em arquivos, vale **só para um worker por vez**.

### 3.6 Falhas, novas tentativas e DLQ

- A mensagem só é confirmada (ack) ao final do processamento.
- **Novas tentativas (no máximo 3) só para falhas de infraestrutura _antes_ de o pipeline começar**, como o banco indisponível.
- Mensagem inválida, execução inexistente ou falha **depois** de o pipeline começar: a execução fica com status de falha e a mensagem vai **direto para a DLQ**, sem nova tentativa. Repetir um erro de modelo daria o mesmo erro.
- Motivo da separação: uma nova tentativa depois do início encontraria a execução como "rodando" e seria descartada pela idempotência.

## 4. Decisões do usuário para o Worker (11/12/2026)

| Tema | Decisão |
|---|---|
| Onde fica o código | Pacote `worker/` neste repositório, separado da biblioteca; o cliente do RabbitMQ entra num grupo opcional de dependências |
| Branch | Commit deste planejamento na `feature/definicao-execucao` (PR #19) e nova branch `feature/worker` a partir dela |
| Cópia da configuração | Só gravada na execução; o builder é montado na inicialização do worker. O modelo de parâmetros por builder fica para a tarefa do Banco de Dados |
| Cliente do RabbitMQ | `pika`, com o pipeline numa thread separada para não bloquear o heartbeat da conexão |

O plano de implementação do Worker, com a serialização das referências, o `BloodCellsPipelineBuilder` na biblioteca, o `ExecutionHandler` testável sem RabbitMQ e o marcador `real_broker`, foi apresentado na conversa de 11/12/2026 e será registrado num plano próprio na `feature/worker`.

## 5. Pendências

- **Worker interrompido no meio:** a execução fica como "rodando" para sempre. A solução (monitorar se o worker está vivo ou dar um prazo máximo a cada execução) fica para uma tarefa futura.
- **Modelo do pipeline de pessoas:** ainda a pesquisar.
- **Onde fica o código do worker e da API:** neste repositório ou em repositórios próprios que importam a biblioteca. Decisão do usuário.
- **Dependências novas** (FastAPI, cliente do Mongo, cliente do RabbitMQ) e o RabbitMQ local (por exemplo, via Docker) precisam de aprovação na implementação.
- Cada tarefa terá seu próprio plano de implementação, aprovado antes do código.
