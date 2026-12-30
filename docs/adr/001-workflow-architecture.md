---
type: ADR
title: "ADR 001 — Estrutura genérica para a inferência no ciclo de MLOps"
description: Decisão arquitetural original (proposta em 15/10/2026) do workflow genérico de inferência, com nota de divergência em relação ao código atual.
tags:
- adr
- architecture
- workflow
status: draft
generated:
  by: human:iago.pirone
  at: "2026-11-18T08:28:51-03:00"
evidence_basis: [proposal, verified]
sources:
- id: adr-original
  resource: docs/ADR-001-workflow-architecture.md, commit 6a30f8b (15/10/2026)
  title: Texto original do ADR, preservado abaixo sem alterações
- id: local-checkout
  resource: Checkout local em feature/integracao-mirage (HEAD d0fb7f2 + alterações não commitadas), inspecionado em 17/11/2026
  title: Código, testes e execuções locais
---

> **Origem:** este arquivo era `docs/ADR-001-workflow-architecture.md` (commit `6a30f8b`). Foi movido em 18/11/2026 na reorganização OKF ([plano](../plans/2026-11-18-plan-docs-restructure.md)). O texto original segue **sem alterações** até a seção "Nota de 17/11/2026". Os três diagramas Mermaid também existem como documentos vivos em [diagramas](../diagrams/index.md).

# ADR 001 — Estrutura genérica para a inferência no ciclo de MLOps

> Documento de planejamento e decisão de arquitetura, em fase de refinamento.

**Status:** Proposto
**Data da revisão:** 15/10/2026
**Escopo:** Processamento de inferência, da entrada do pedido à finalização do workflow.

## 1. Contexto

A evolução do repositório de MLOps precisa permitir que a parte de inferência atenda diferentes problemas. O caso de células sanguíneas é um ponto de partida, mas a estrutura proposta deve permitir trabalhar também com outros tipos de dados, modelos e resultados.

Os dados podem ser imagens, vídeos, tabelas ou leituras de sensores. Dependendo do problema, o processamento pode envolver um ou vários modelos e outras operações, como preparação dos dados, acompanhamento de objetos, contagem e organização dos resultados. Nem todo componente precisa executar um modelo.

A entrada do sistema é um **pedido de processamento**. Na modelagem atual, esse pedido é representado por `Event`, que informa o identificador do pipeline (`pipeline_id`), a referência ao dado (`sensor_data: Artifact`), o estabelecimento (`shop_id`) e o sensor (`sensor_id`). O conteúdo será buscado durante a execução.

Os processamentos também podem ter organizações diferentes: etapas em sequência, etapas independentes em paralelo e etapas que precisam reunir saídas anteriores. Por isso, a modelagem precisa representar as dependências entre as etapas, além das operações realizadas por cada uma.

## 2. Problema

**Como estruturar a inferência para atender diferentes entradas, modelos e saídas, mantendo uma coordenação comum entre os processamentos?**

Uma estrutura vinculada a um único caso exige adaptações na coordenação sempre que surge um processamento diferente. Isso pode misturar regras específicas do problema com responsabilidades comuns, como buscar recursos, acompanhar as etapas e registrar resultados.

A modelagem precisa resolver três necessidades:

- **Variação do processamento:** permitir mudar componentes, modelos e configurações conforme o problema.
- **Dependências entre etapas:** identificar quando uma etapa pode começar, considerando as saídas das anteriores e a possibilidade de execução em paralelo.
- **Reutilização das responsabilidades comuns:** manter um ciclo de execução que possa ser usado por diferentes componentes, incluindo o carregamento de recursos e o registro de saídas.

Também é necessário definir quando o processamento está pronto para finalizar. O término de um componente isolado não significa que todas as saídas necessárias já estejam disponíveis.

## 3. Objetivo e limites

Propor uma estrutura comum de inferência em que novos processamentos sejam definidos por pipelines e componentes compatíveis.

Quando os componentes existentes forem suficientes, um novo processamento poderá ser composto por configuração. Quando surgir uma operação ou um formato ainda não suportado, será necessário implementar um componente compatível.

Este documento trata da seleção do pipeline e da coordenação do processamento até a entrega dos resultados. Não define mudanças no treinamento, na avaliação ou na promoção dos modelos, nem escolhe uma ferramenta de orquestração ou tecnologia de armazenamento.

## 4. Decisão proposta

Separar a definição do processamento, sua coordenação e as operações sobre os dados:

- **Pipeline:** define quais componentes usar, suas configurações, suas conexões e as saídas esperadas.
- **Workflow:** coordena a execução do pipeline, acompanhando os pré-requisitos, as etapas em execução e a finalização.
- **Componente:** realiza uma tarefa específica. Pode ser reutilizado em diferentes etapas e pipelines.
- **Artefato:** é um recurso ou dado que uma etapa ou componente utiliza ou produz durante o processamento. `Artifact` guarda sua referência por meio de `name` e `location`.
- **Conteúdo do artefato:** `ArtifactContent` representa os dados efetivamente utilizados ou produzidos pelo componente. `materialize()` disponibiliza esse conteúdo, e `dematerialize(content)` o armazena. A coordenação recebe as referências dos resultados, sem precisar carregar seus conteúdos.

Uma etapa representa o uso de um componente dentro do pipeline, com suas configurações e dependências. O mesmo componente pode aparecer mais de uma vez.

A execução de cada componente segue o ciclo comum de buscar os recursos, preparar e executar a tarefa e registrar suas saídas. O registro das saídas informa o progresso ao workflow; a decisão sobre o próximo passo fica na coordenação.

A **finalização também é um componente dentro do workflow**. Ela recebe as saídas finais previstas no pipeline, organiza os resultados e os salva ou envia ao destino definido. Sua execução só é liberada quando seus pré-requisitos estiverem atendidos. O workflow é considerado concluído com sucesso depois que a finalização termina com sucesso.

A coordenação e o processamento executam em máquinas separadas. A máquina de
coordenação recebe o pedido, seleciona o pipeline e acompanha suas etapas. A máquina
de processamento executa os componentes, materializa as entradas e armazena as saídas.

A comunicação entre elas transporta pedidos de execução e respostas com referências
aos resultados. O pedido identifica a execução, a etapa e o componente e contém as
referências das entradas. A máquina de processamento obtém os conteúdos a partir de
localizações acessíveis a ela. O mecanismo de comunicação ainda será definido.

### 4.1 Diagrama de fluxo

```mermaid
flowchart TD
    entrada["Entrada genérica"] --> seletor["Escolhedor de pipeline"]
    seletor -. Consulta .-> repositorio["Repositório de pipelines"]
    repositorio -. Pipeline selecionado .-> seletor
    seletor -->|Pedido + pipeline| proxima
    subgraph workflow["Workflow"]
        proxima["Definir próxima etapa conforme os pré-requisitos"]
        subgraph ciclo["Execução de componentes — 1 a N"]
            buscar["Buscar e carregar artefatos"]
            executar["Preparar e executar componente"]
            registrar["Registrar saídas"]
            buscar --> executar --> registrar
        end
        proxima -->|Etapas prontas| buscar
        registrar -->|Resultado intermediário| proxima
        subgraph finalizacao["Componente de finalização"]
            finalizar["Organizar resultados finais e salvar/enviar"]
        end
        registrar -->|Saídas finais disponíveis e pré-requisitos atendidos| finalizar
    end
```

O bloco “Execução de componente — 1 a N” representa o ciclo comum aplicado a uma ou várias etapas. As etapas podem executar em sequência ou em paralelo, conforme suas dependências e os recursos disponíveis. O workflow possui pelo menos um componente de processamento e um de finalização. A quantidade de componentes de processamento pode variar.

O retorno de resultados à coordenação permite identificar quais etapas ficaram prontas. Ele não significa repetir automaticamente todo o pipeline. Caso um pipeline precise repetir etapas, as condições de repetição e parada precisam ser definidas.

No desenho, a coordenação libera a finalização quando seus pré-requisitos estão atendidos. Os dados recebidos por esse componente são as saídas finais registradas durante o processamento.

### 4.2 Responsabilidades das caixas

| Caixa | Responsabilidade |
| --- | --- |
| Entrada genérica | Representar o Event com pipeline_id, sensor_data, shop_id e sensor_id. |
| Escolhedor de pipeline | Consultar os pipelines disponíveis e encaminhar o pedido com o pipeline selecionado. |
| Repositório de pipelines | Armazenar as definições dos componentes, configurações, conexões e saídas esperadas. |
| Workflow | Coordenar o processamento seguindo o pipeline selecionado. |
| Definir próxima etapa conforme os pré-requisitos | Identificar as etapas que podem começar, inclusive a finalização. |
| Execução de componente | Representar o ciclo comum de obtenção dos recursos, execução e registro. |
| Buscar e carregar artefatos | Obter o conteúdo de dados, modelos ou resultados anteriores por materialize(). |
| Preparar e executar componente | Organizar as entradas, aplicar as configurações e realizar a tarefa específica. |
| Registrar saídas | Armazenar os conteúdos por dematerialize(content), disponibilizar as referências das saídas e informar a conclusão à coordenação. |
| Componente de finalização do workflow | Organizar as saídas finais e salvá-las ou enviá-las ao destino definido. |

### 4.3 Diagrama de classes

O diagrama a seguir apresenta as classes, os atributos e as assinaturas da
modelagem estrutural de referência. Os pontos de alinhamento com a sequência estão
registrados na seção 6. As relações estruturais são
representadas por linhas contínuas e as dependências de uso por linhas pontilhadas.
A associação entre repositório e pipelines representa uma relação estrutural.
A dependência entre Runner e executor representa colaboração lógica e não uma
chamada local entre objetos na mesma máquina.

```mermaid
classDiagram
    direction TB
    class WorkflowRunner {
        run(event, pipeline)
    }
    class ComponentExecutor {
        execute(component, contents)
    }
    class PipelineSelector {
        execute(event) Pipeline
    }
    class StepSelector {
        execute(pipeline)
    }
    class Event {
        pipeline_id
        sensor_data
        shop_id
        sensor_id
    }
    class PipelineRepository {
        get_by_id(pipeline_id)
    }
    class Pipeline {
        pipeline_id
        steps
    }
    class Step {
        step_name
        depends_on
        input_artifacts
        component
        output_artifacts
    }
    class Component {
        prepare(Artifact)
        execute(prepared_data) Artifact
    }
    class Artifact {
        name
        location
        materialize() content
        dematerialize(content)
    }
    WorkflowRunner ..> Event : utiliza
    WorkflowRunner ..> Pipeline : utiliza
    WorkflowRunner ..> ComponentExecutor : utiliza
    WorkflowRunner ..> StepSelector : utiliza
    PipelineSelector ..> WorkflowRunner : utiliza
    PipelineSelector ..> Event : lê
    PipelineSelector ..> PipelineRepository : consulta
    PipelineRepository --> "1..*" Pipeline : contém
    StepSelector ..> Pipeline : consulta
    StepSelector ..> Step : seleciona
    Pipeline --> "2..*" Step : contém
    Step --> "0..*" Step : depende
    Event --> "1" Artifact : sensor_data
    Step --> "1" Component : component
    Step --> "1..*" Artifact : input_artifacts
    Step --> "1..*" Artifact : output_artifacts
    ComponentExecutor ..> Component : utiliza
    Component ..> Artifact : utiliza
```

`Step` representa o uso de um `Component` em determinada etapa, com suas entradas,
saídas e dependências. `depends_on` referencia as etapas que precisam terminar
antes de ela começar. O componente é a operação reutilizável.

O diagrama de classes indica entradas e saídas como `1..*`. Confirmar se todas
as etapas exigem pelo menos uma entrada e saída ou se algumas podem aceitar
coleções vazias (`0..*`).

### 4.4 Diagrama de sequência

O diagrama descreve uma execução sequencial. Materialização, preparação,
processamento e armazenamento são considerados bem-sucedidos neste cenário.
Também é representado o encerramento por dependências não atendidas.

O grupo azul representa a máquina de coordenação, que executa `PipelineSelector`,
`PipelineRepository`, `WorkflowRunner` e `StepSelector`.

O grupo vermelho representa a máquina de processamento, que executa
`ComponentExecutor`, `Component` e as operações de `Artifact`, além de manipular
os dados de `ArtifactContent`. Embora Artifact guarde referências leves, seus
métodos `materialize()` e `dematerialize(content)` realizam operações potencialmente
pesadas de obtenção e armazenamento dos dados.

A coordenação mantém e transmite referências dos artefatos, como nome e localização,
sem materializar seus conteúdos. Os objetos Python não são compartilhados
automaticamente entre as máquinas: as informações precisam ser representadas nas
mensagens e interpretadas no destino.

As cores identificam as máquinas e suas responsabilidades. Neste cenário sequencial,
a coordenação aguarda a resposta antes de selecionar outra etapa. Essa espera não
escolhe antecipadamente API ou fila. Falhas de comunicação, recuperação e execução
paralela ainda não estão representadas.

`inputContent` e `outputContent` são objetos da mesma classe `ArtifactContent`.
A criação dos objetos está descrita nas notas, sem representar o instante exato
nas linhas de vida.

```mermaid
%%{init: {"theme": "neutral", "sequence": {"mirrorActors": false}}}%%
sequenceDiagram
    actor Caller as Solicitante

    box rgb(225,238,255) Máquina de coordenação
        participant PS as selector:PipelineSelector
        participant PR as repository:PipelineRepository
        participant WR as runner:WorkflowRunner
        participant SS as stepSelector:StepSelector
    end

    box rgb(255,230,230) Máquina de processamento
        participant CE as executor:ComponentExecutor
        participant C as component:Component
        participant AI as input:Artifact
        participant AO as output:Artifact
        participant IC as inputContent:ArtifactContent
        participant OC as outputContent:ArtifactContent
    end

    Note over Caller,OC: Execução sequencial com pipeline encontrado.<br/>Comunicação, processamento e armazenamento bem-sucedidos.
    Note over AI,OC: A criação dos objetos é descrita nas notas.<br/>Seu instante não é representado pelas linhas de vida.

    Caller->>PS: execute(event)
    PS->>PR: get_by_id(event.pipeline_id)
    PR-->>PS: pipeline
    PS->>WR: run(event, pipeline)

    Note over WR: Inicia started_steps e completed_steps vazios.<br/>Disponibiliza a referência event.sensor_data.<br/>Mantém andamento e saídas separados por execução.

    loop enquanto houver etapas pendentes e não houver bloqueio
        WR->>SS: execute(pipeline, started_steps, completed_steps)
        Note over SS: Seleciona etapas não iniciadas<br/>com todas as dependências concluídas.
        SS-->>WR: ready_steps

        alt existe etapa pronta
            Note over WR: Escolhe uma etapa, resolve as referências de entrada<br/>e a adiciona a started_steps.
            Note over WR,CE: Comunicação entre máquinas. Protocolo a definir.<br/>O pedido identifica execução, etapa e componente<br/>e contém as referências dos artefatos de entrada.
            WR->>CE: Solicitar execução da etapa
            Note over WR: Aguarda a resposta antes de selecionar outra etapa.
            Note over CE: Identifica o componente solicitado<br/>e disponibiliza os objetos Artifact a partir das referências.
            CE->>C: prepare(input_artifacts)

            loop para cada artefato de entrada necessário
                C->>AI: materialize()
                Note over AI,IC: Obtém os dados de uma localização acessível<br/>à máquina de processamento e cria ArtifactContent.
                AI-->>C: inputContent
            end

            Note over C,IC: O componente prepara os dados de entrada.
            C-->>CE: prepared_data
            CE->>C: execute(prepared_data)

            loop para cada saída produzida
                Note over C,OC: O componente cria um ArtifactContent<br/>com os dados produzidos.
                Note over C,AO: Cria o Artifact de saída<br/>com name e location.
                C->>AO: dematerialize(outputContent)
                Note over AO,OC: Armazena os dados contidos em outputContent.
                AO-->>C: confirmação
            end

            C-->>CE: output_artifacts
            Note over CE: Prepara a resposta identificando a execução e a etapa.<br/>Envia referências das saídas, sem seus conteúdos.
            CE-->>WR: Conclusão da etapa e referências das saídas
            Note over WR: Associa a resposta à execução e à etapa.<br/>Guarda as referências das saídas<br/>e adiciona a etapa a completed_steps.

        else nenhuma etapa pronta
            Note over WR: Marca bloqueio: há etapas pendentes,<br/>mas nenhuma pode executar.<br/>Neste cenário, não há etapas em andamento.
        end
    end

    Note over WR: A finalização participa do mesmo ciclo.<br/>Suas dependências garantem que seja a última etapa.

    alt todas as etapas obrigatórias concluídas
        WR-->>PS: conclusão
        PS-->>Caller: pipeline
    else execução bloqueada
        WR-->>PS: falha
        PS-->>Caller: falha
    end
```

1. O solicitante envia o Event ao PipelineSelector.
2. O seletor consulta o PipelineRepository pelo pipeline_id e encaminha Event e
   Pipeline ao WorkflowRunner.
3. O Runner inicia started_steps e completed_steps vazios para esta execução e
   disponibiliza event.sensor_data.
4. O StepSelector recebe o pipeline e o andamento e seleciona etapas não iniciadas
   cujas dependências estejam concluídas.
5. O Runner escolhe uma etapa pronta, resolve as referências de entrada e a marca
   como iniciada. Envia o pedido à máquina de processamento e aguarda a resposta.
6. Na máquina de processamento, o executor identifica o componente e interpreta
   as referências recebidas. Chama prepare(input_artifacts). O componente obtém os
   conteúdos por materialize(), recebendo objetos ArtifactContent, e prepara os dados.
7. O executor chama execute(prepared_data). Para cada saída, o componente cria o
   ArtifactContent e sua referência Artifact e armazena os dados por dematerialize().
8. O executor responde pela rede com a conclusão e as referências das saídas,
   identificando a execução e a etapa. O Runner associa a resposta ao pedido e
   adiciona a etapa a completed_steps depois do sucesso das operações.
9. O Runner consulta novamente o seletor. O ciclo continua até concluir todas as
   etapas obrigatórias ou identificar etapas pendentes sem nenhuma pronta.
10. A finalização executa pelo mesmo ciclo, necessariamente por último. No sucesso,
    o Runner informa a conclusão e o seletor devolve Pipeline ao solicitante.
    Se houver bloqueio, a falha é repassada ao solicitante.

## 5. Consequências esperadas

A separação permite reutilizar componentes e manter a mesma coordenação para diferentes pipelines. Também torna explícito o que cada etapa precisa receber antes de começar.

A separação física permite dedicar recursos distintos à coordenação e ao processamento,
mas acrescenta comunicação de rede e a necessidade de identificar pedidos e respostas.

Em contrapartida, será necessário definir entradas e saídas compatíveis entre componentes, acompanhar o estado de cada execução e tratar falhas. Quando não houver etapas prontas, a coordenação precisará distinguir entre aguardar uma etapa em execução, finalizar ou identificar uma dependência que não pode ser atendida.

## 6. Pontos de alinhamento e decisões pendentes

Os seguintes contratos e escolhas precisam ser alinhados durante a implementação:

- O diagrama de classes usa `ComponentExecutor.execute(component, contents)`.
  Definir sua assinatura local e o contrato remoto pelo qual o Runner solicita a
  execução usando identificação do componente e referências de entrada.
- A classe Component apresenta entrada e retorno no singular (`Artifact`), enquanto
  a sequência percorre coleções de entradas e saídas. Confirmar as multiplicidades.
- A sequência explicita `StepSelector.execute(pipeline, started_steps, completed_steps)`.
  O diagrama de classes ainda apresenta `execute(pipeline)` e precisa refletir esse contrato.
- As dependências de execução não definem, sozinhas, qual saída alimenta cada entrada.
  Falta detalhar essa ligação.
- O retorno Pipeline ao solicitante foi mantido. A alternativa de devolver artefatos
  finais ou uma confirmação ainda depende de decisão.
- A sequência inclui `ArtifactContent` como conteúdo separado de `Artifact`.
  O diagrama de classes de referência ainda precisa incorporar essa classe e explicitar
  seu uso no retorno de `materialize()` e no parâmetro de `dematerialize(content)`.

- Definir o mecanismo de comunicação entre as máquinas, como API ou fila.
- Definir o formato do pedido remoto e da resposta, incluindo identificação da
  execução e da etapa, indicação de sucesso ou falha e referências dos artefatos.
- Garantir que as localizações dos artefatos sejam acessíveis à máquina de processamento.
- Definir o tratamento de indisponibilidade, tempo de espera e eventual repetição de
  pedidos, evitando processamento duplicado.

O diagrama de sequência registra saídas por execução. Isso não deve ser entendido
como autorização para alterar objetos Step compartilhados por pedidos simultâneos.
O isolamento dos resultados será detalhado na implementação.

---

## Nota de 17/11/2026: estado do código e recomendações

*Antes em `architecture/adr.md` do bundle antigo. Conteúdo preservado.*

### Fonte arquitetural

O snapshot do repositório contém `docs/ADR-001-workflow-architecture.md`, título **“Estrutura genérica para a inferência no ciclo de MLOps”**, e três diagramas Mermaid. O ADR apresenta contexto, problema, limites, responsabilidades, consequências esperadas e decisões pendentes.

A arquitetura proposta contempla:

- evento de entrada e escolha de pipeline;
- repositório de pipelines e seleção conforme identificador;
- etapas (`Step`) e seus pré-requisitos;
- seleção de próxima etapa pronta;
- busca e materialização de artefatos;
- preparação e execução de componentes;
- registro de saídas intermediárias/finais;
- etapa de finalização e entrega de resultados.

### Distinção fundamental

**Desenho de arquitetura não comprova implementação.** O snapshot confirma as interfaces de componente/artefato, mas não comprova execução funcional de `WorkflowRunner`, `StepSelector`, `PipelineRepository`, `PipelineSelector`, `ComponentExecutor` ou uma plataforma de orquestração completa.

Também há uma diferença entre o diagrama antigo e o contrato Python atual: o ADR ilustra um `Artifact` unificado com métodos de ida/volta, enquanto o código divide o comportamento entre `ArtifactReference.materialize()` e `ArtifactContent.dematerialize(reference)`.

### Estado no código (verificado em 17/11/2026)

- `mlops_workflows/domain.py` define `Event`, `Step`, `Pipeline` e `PipelineRepository`.
- `StepSelector`, `ComponentExecutor`, `WorkflowRunner` e `PipelineSelector` existem só como esqueletos que lançam `NotImplementedError`. **O orquestrador não está implementado.**
- Os componentes são executados manualmente, chamando `prepare()` e depois `execute()`, em testes e scripts.

### Recomendações para atualização do ADR

1. Modelar `ArtifactReference` e `ArtifactContent` separadamente no diagrama de classes.
2. Mostrar `Component.prepare()` e `Component.execute()` com seus tipos reais/pretendidos.
3. Explicitar `ObjectDetector`, `ObjectDetectionComponent`, `DetectionVisualizationComponent`, `VisualQuestionAnswerer` e `VisualQuestionAnsweringComponent`.
4. Diferenciar etapas já implementadas dos módulos somente conceituais.

Origem: `docs/ADR-001-workflow-architecture.md` do snapshot `666fbb5`.

## Nota de 26/11/2026: `Step` e `Pipeline` implementados (VISRES-305)

O texto original acima continua sem alterações. `Step` e `Pipeline` saíram de `domain.py` e foram para `mlops_workflows/pipeline/`, imutáveis e validados na criação ([ADR 012](012-pipeline-structure-validation.md), [pipeline e etapas](../references/pipeline.md)).

**Diferenças em relação ao diagrama de classes:**
- `Step.depends_on` guarda os identificadores das etapas, não objetos `Step`;
- o `Pipeline` guarda a finalização num campo próprio (`finalization`).

**O que a validação cobre agora:**
- a finalização como última etapa: nenhuma etapa depende dela, e todas têm caminho até ela (seção 4);
- dependências que não podem ser atendidas: ciclos e dependências externas são recusados antes de qualquer execução (seção 5).

**Continuam em aberto (seção 6):**
- as multiplicidades de entradas e saídas;
- a ligação entre a saída de uma etapa e a entrada de outra;
- o orquestrador (`StepSelector`, `WorkflowRunner` etc.), que segue como esqueleto.

## Nota de 30/11/2026: `StepSelector` implementado (VISRES-308)

O texto original acima, incluindo o diagrama de classes e as notas anteriores, continua sem alterações. O `StepSelector` saiu de `domain.py` e foi para `mlops_workflows/step_selector/` ([ADR 013](013-step-selection.md), [seleção de etapas](../references/step-selector.md)).

**Diferenças em relação ao texto original:**
- o contrato implementado é o da sequência, `execute(pipeline, started_steps, completed_steps) -> list[Step]`. O diagrama de classes ainda mostra `execute(pipeline)`; essa divergência, listada na seção 6, fica resolvida a favor da sequência;
- `started_steps` é cumulativo: a etapa continua nele depois de concluída, como no passo 5 da sequência;
- as etapas recebidas precisam ser as próprias instâncias do pipeline (identidade). Na coordenação remota, o runner terá de mapear os nomes recebidos nas mensagens para essas instâncias.

**Continuam em aberto:** `ComponentExecutor`, `WorkflowRunner` e `PipelineSelector` seguem como esqueletos; detectar falha e bloqueio a partir do retorno vazio do seletor é papel do `WorkflowRunner`.

## Nota de 01/12/2026: sem etapa de finalização (ADR 015)

O texto original acima, incluindo os diagramas e as notas anteriores, continua sem alterações. Por decisão do usuário ([ADR 015](015-terminal-steps-without-finalization.md)):

- **O "componente de finalização" deixa de ser um elemento especial da arquitetura.** O `Pipeline` não tem mais o campo `finalization`, e todas as etapas têm a mesma estrutura. Se houver uma etapa que organiza e envia os resultados, ela é uma etapa comum.
- **Etapas terminais:** são as etapas sem dependentes. Pode haver uma ou várias, sem marcação.
- **Conclusão (seções 4 e 6, passos 9 e 10 da sequência):** o workflow termina com sucesso quando **todas** as etapas do pipeline foram concluídas com sucesso. O `WorkflowRunner` acompanha esse estado. A frase "a finalização executa necessariamente por último" deixa de valer. A distinção entre conclusão, etapas em andamento e bloqueio continua a cargo do `WorkflowRunner`, porque o retorno vazio do `StepSelector` não basta.
- **A nota de 26/11/2026** sobre "a finalização como última etapa: nenhuma etapa depende dela, e todas têm caminho até ela" foi substituída. Essas regras foram removidas da validação.

## Nota de 04/12/2026: `Step.execute()` e `WorkflowRunner` (ADR 016)

O texto original acima, incluindo os diagramas e as notas anteriores, continua sem alterações. Por decisão do usuário ([ADR 016](016-step-execution-and-workflow-runner.md)):

- **`ComponentExecutor` removido:** o `Step` executa o próprio componente com `Step.execute()`, que chama `prepare()` e `execute()` e confere as saídas contra `output_artifacts`. Os contratos dos componentes não mudam.
- **`StepSelector` removido** (o [ADR 013](013-step-selection.md) foi substituído): a seleção das etapas prontas passou para o `WorkflowRunner`.
- **`WorkflowRunner` implementado** em `mlops_workflows/workflow_runner/`, com `run(pipeline)`: execução sequencial, parada na primeira falha (`StepExecutionError`) e conferência explícita de conclusão.
- **Diferenças em relação aos diagramas originais:** o runner não recebe o `Event` nem chama o `PipelineSelector`, que continua esqueleto; não há `ComponentExecutor` na sequência; o andamento (`started_steps`, `completed_steps`) é local ao runner.
- **Continuam em aberto:** `Event` e `PipelineSelector`, a execução distribuída e concorrente (a coordenação remota da seção 4) e a passagem de artefatos entre etapas.

## Nota de 10/12/2026: definição × execução (ADR 019)

O `PipelineRepository.get_by_id()` passou a devolver um `PipelineBuilder`, ou seja, a definição reutilizável, e não mais um `Pipeline`. Cada `Execution` tem diretório próprio, e o builder monta o `Pipeline` dela com o `sensor_data` do `Event` como entrada. Veja o [ADR 019](019-pipeline-definition-and-execution.md). O `PipelineSelector` continua como esqueleto.

## Nota de 11/12/2026: worker (ADR 021)

O esqueleto `PipelineSelector` foi removido: o `ExecutionHandler` do worker consulta o `PipelineRepository` pelo `pipeline_id` do evento e executa o pipeline com o `WorkflowRunner`. A coordenação remota da seção 4 passa a ser feita pelo RabbitMQ. Veja o [ADR 021](021-worker-rabbitmq.md).

## Nota de 14/12/2026: dois workers e API (ADR 022)

O papel do antigo `PipelineSelector` ficou dividido em dois:

- o **Worker 1** recebe o `Event` e consulta o cadastro do pipeline;
- o **Worker 2** monta o pipeline com o `PipelineBuilder` e o executa com o `WorkflowRunner`.

O `PipelineRepository` passou a guardar o cadastro (parâmetros), acessado só pela API REST sobre MongoDB. Veja o [ADR 022](022-two-workers-crud-api.md) e o [diagrama](../diagrams/two-workers-architecture.md).
