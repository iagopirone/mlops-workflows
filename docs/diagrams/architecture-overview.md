---
type: Diagram
title: Visão geral da arquitetura
description: Camadas do projeto, estado de integração de cada peça (rc, PR aberto, experimental, não implementado), demonstração manual, roteiro de apresentação e o que falta para a orquestração.
tags:
- mermaid
- architecture
- overview
- presentation
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-02T14:10:00-03:00"
evidence_basis: [verified, approved, proposal]
sources:
- id: local-checkout
  resource: Checkout local em feature/selecao-etapas (HEAD 529d428), código inspecionado em 02/12/2026
  title: Código, testes e exemplos
- id: git-remotes
  resource: origin/rc (809d257) e branches remotas dos PRs; gh pr list em 02/12/2026
  title: Estado de integração dos PRs
- id: demo-run
  resource: Execução de examples/demo_class_counting.py --model e do DetectionVisualizationComponent em 02/12/2026, saída fora do repositório
  title: Demonstração YOLO → detecções → visualização e contagem
---

# Visão geral da arquitetura

Página para apresentar ao time o que foi construído até 02/12/2026, como as camadas se ligam e o que falta para a orquestração completa. Os detalhes de cada camada ficam nas páginas de referência; os diagramas anteriores continuam válidos para o seu recorte (veja [relação com os outros diagramas](#relação-com-os-outros-diagramas)).

> **Atualização de 14/12/2026 ([ADR 022](../adr/022-two-workers-crud-api.md)).** Esta página é o retrato de 02/12/2026. A camada "o que falta" (`PipelineSelector`, implementação do `PipelineRepository`) foi **superada**:
>
> - o `PipelineSelector` saiu em 11/12/2026;
> - hoje há dois workers, duas filas, uma API só de CRUD e o MongoDB, onde o `PipelineRepository` guarda o cadastro dos pipelines.
>
> A arquitetura atual está em [dois workers, duas filas e API](two-workers-architecture.md). O restante desta página não foi redesenhado.

> **Atualização de 04/12/2026 ([ADR 016](../adr/016-step-execution-and-workflow-runner.md)).** A camada de orquestração mudou:
> - o `StepSelector` e o `ComponentExecutor` foram **removidos**;
> - o `Step` ganhou `execute()`, que chama `prepare()` e `execute()` do componente e confere as saídas;
> - o `WorkflowRunner` foi **implementado**: seleciona as etapas prontas, executa uma por vez, para na primeira falha e confere a conclusão.
>
> O código está na branch `feature/workflow-runner`, **ainda sem commit nem PR**; nos diagramas, ele aparece em azul com a etiqueta `feature/workflow-runner`. Os diagramas 1 e 2, as respostas 4, 7 e 8, a evolução, o que falta, a decisão pendente 4 e as divergências foram ajustados. O resto da página, incluindo o estado de integração dos PRs, continua como conferido em 02/12/2026; depois disso, os PRs #12 e #13 foram mesclados na `rc` (conferido no `git fetch` de 04/12/2026).

## Como ler os diagramas

Cada peça tem **um** de quatro estados. Eles foram conferidos no código e no Git em 02/12/2026.

| Cor nos diagramas | Etiqueta | Significa |
|---|---|---|
| Verde | `rc` | Código integrado à branch `rc` (PRs #1, #2 e #3 mesclados, mais commits feitos direto na `rc`; o PR #5, também mesclado, é só documentação) |
| Azul | `PR #n` | Código implementado e testado, mas **só num PR aberto**, ainda não mesclado. Os PRs #6 → #7 → #8 → #12 → #13 estão empilhados nessa ordem |
| Laranja | `experimental` | Código testado só com simuladores ou em experimentos isolados; não é resultado de produção |
| Cinza, borda tracejada | `não implementado` | Só esqueleto com `NotImplementedError` ou só a interface abstrata |

Setas **contínuas** existem no código. Setas **tracejadas** são planejadas ([ADR 001](../adr/001-workflow-architecture.md), [ADR 015](../adr/015-terminal-steps-without-finalization.md)) e ainda não são executadas por nenhum código.

## Diagrama 1 — Camadas da arquitetura

```mermaid
flowchart TB
    EV["Event · pedido de processamento<br/>event/ · validado, ainda sem uso"]

    subgraph ORQ["④ Orquestração — quem executa"]
        direction LR
        PS["PipelineSelector<br/>não implementado"]
        REPO["PipelineRepository<br/>interface na rc · sem implementação"]
        WR["WorkflowRunner<br/>seleciona e executa as etapas<br/>confere a conclusão<br/>feature/workflow-runner"]
        PS -.->|"busca o pipeline"| REPO
        PS -.->|"inicia"| WR
    end

    subgraph EST["③ Estrutura do pipeline — o que executar"]
        direction LR
        PL["Pipeline<br/>valida nomes, dependências e ciclos<br/>PR #12"]
        ST["Step<br/>componente + depends_on + artefatos<br/>PR #12 · execute() em feature/workflow-runner"]
        PL -->|"1..* etapas"| ST
    end

    subgraph PROC["② Componentes — interface Component: prepare → execute · rc"]
        direction TB
        DET["Detecção de objetos<br/>YoloDetector · ONNX<br/>rc"]
        VIS["Visualização das detecções<br/>PR #7"]
        CNT["Contagem por classe<br/>PR #8"]
        VQA["VQA + parser de texto<br/>PR #7 · experimental"]
    end

    subgraph ART["① Artefatos e persistência — os dados"]
        direction LR
        AR["ArtifactReference · ArtifactContent<br/>materialize · dematerialize<br/>rc"]
        FS[("Arquivos locais<br/>cada artefato lê e grava o próprio arquivo<br/>sem armazenamento central")]
        AR -->|"lê e grava"| FS
    end

    subgraph LEG["Legenda"]
        direction TB
        L1["integrado à rc"]
        L2["PR aberto ou branch sem PR"]
        L3["experimental"]
        L4["não implementado"]
        L5["seta contínua: existe · tracejada: planejada"]
    end

    EV -.->|"pipeline_id"| ORQ
    ORQ -->|"WorkflowRunner chama Step.execute()"| EST
    EST -->|"Step.execute() chama prepare → execute"| PROC
    PROC -->|"prepare lê · execute grava"| ART
    ART ~~~ LEG

    classDef rc fill:#d4edda,stroke:#2e7d32,color:#1b3d20
    classDef pr fill:#dbe9fb,stroke:#1f5fae,color:#0d2a4d
    classDef exp fill:#fde5c8,stroke:#c26a00,color:#4a2900
    classDef todo fill:#eeeeee,stroke:#888888,color:#444444,stroke-dasharray:5 4
    classDef note fill:#ffffff,stroke:#bbbbbb,color:#333333

    class EV,DET,AR,FS,L1 rc
    class PL,ST,WR,VIS,CNT,L2 pr
    class VQA,L3 exp
    class PS,REPO,L4 todo
    class L5 note
```

**Leitura de baixo para cima, na ordem em que foi construído:**

1. **Artefatos** são os dados que circulam: uma referência (`name`, `location`) e um conteúdo (`data`). `materialize()` lê o arquivo; `dematerialize()` grava. **A persistência é só isso:** cada tipo de artefato lê e grava o seu próprio arquivo local. Não existe camada de armazenamento separada nem armazenamento remoto.
2. **Componentes** transformam artefatos: `prepare()` lê as referências, `execute()` processa, grava a saída e devolve a referência dela. Os modelos entram injetados no construtor (`ObjectDetector`, `VisualQuestionAnswerer`).
3. **Estrutura do pipeline:** um `Step` diz qual componente usar, de quais etapas depende e quais artefatos usa. O `Pipeline` reúne as etapas e recusa estruturas inválidas na criação.
4. **Orquestração:** desde 04/12/2026, o `WorkflowRunner` escolhe as etapas prontas, executa cada uma com `Step.execute()` e decide quando o trabalho acabou (branch `feature/workflow-runner`). Quem recebe o pedido e busca o pipeline (`PipelineSelector`, `PipelineRepository`) ainda não existe.

## Demonstração prática — o que já roda hoje

```mermaid
flowchart LR
    subgraph MANUAL["Encadeado à mão por script — nenhum WorkflowRunner envolvido"]
        direction LR
        IMG[("Imagem de entrada<br/>BloodImage_00236.jpg<br/>ImageReference")]
        DETC["ObjectDetectionComponent<br/>+ YoloDetector · best.onnx<br/>rc"]
        JSON[("detections.json<br/>DetectionReference<br/>17 detecções")]
        VISC["DetectionVisualizationComponent<br/>PR #7"]
        PNG[("annotated.png<br/>ImageReference<br/>caixas + rótulos")]
        CNTC["ClassCountingComponent<br/>classes: RBC · WBC · Platelets<br/>PR #8"]
        CC[("class_counts.json<br/>ClassCountReference<br/>RBC 15 · WBC 1 · Platelets 1")]
        IMG -->|"prepare: materialize"| DETC
        DETC -->|"execute: dematerialize"| JSON
        IMG -->|"prepare: materialize"| VISC
        JSON -->|"prepare: materialize"| VISC
        VISC -->|"execute: dematerialize"| PNG
        JSON -->|"prepare: materialize"| CNTC
        CNTC -->|"execute: dematerialize"| CC
    end

    classDef rc fill:#d4edda,stroke:#2e7d32,color:#1b3d20
    classDef pr fill:#dbe9fb,stroke:#1f5fae,color:#0d2a4d
    classDef file fill:#ffffff,stroke:#555555,color:#222222
    class DETC rc
    class VISC,CNTC pr
    class IMG,JSON,PNG,CC file
```

- **Verificado em 02/12/2026** com o modelo YOLO real (`best.onnx`) e a imagem `BloodImage_00236.jpg` do BCCD: **17 detecções** (15 RBC, 1 WBC, 1 plaqueta), `detections.json`, `class_counts.json` e `annotated.png` gravados em disco. A imagem anotada foi conferida visualmente. A saída ficou fora do repositório.
- **Cada componente foi chamado à mão**, com `prepare()` e `execute()` em sequência, e as referências foram passadas de um componente para o outro pelo script. **Esse encadeamento ainda não é executado automaticamente pelo `WorkflowRunner`.** Atualização de 04/12/2026: o runner já executa esse grafo, com componentes reais e o `FakeDetector`, em `tests/integration/workflow_runner/test_detection_flow.py`, e produz os mesmos arquivos do encadeamento manual. A demonstração com o YOLO real continua manual.
- O mesmo grafo (detectar → visualizar e contar) está cadastrado como definição declarativa (`blood-cells`) em `tests/integration/workflow_runner/test_execution_flow.py`, construído pelo `build_pipeline` e executado com o `FakeDetector`. O `test_example_pipeline.py`, que só o montava e validava, foi removido em 17/12/2026.
- **Onde roda:** a visualização (PR #7) e a contagem (PR #8) ainda não estão na `rc`. A demonstração precisa de uma branch que contenha a pilha de PRs, como `feature/contagem-classes` ou as que estão acima dela (por exemplo `feature/selecao-etapas`).
- `examples/demo_detection.py` desenha as caixas por conta própria e **não** usa o `DetectionVisualizationComponent`. Por isso a visualização da demonstração é feita pelo trecho Python abaixo.

**Comandos da demonstração** (rode da raiz do repositório; troque os caminhos pelos locais, porque o modelo e a imagem não são versionados). Os comandos e o trecho foram executados em 02/12/2026 com saída fora do repositório:

```bash
# 1 e 2: imagem → YOLO → detections.json → contagem → class_counts.json
uv run python -m examples.demo_class_counting \
  --model /caminho/best.onnx --image /caminho/imagem.jpg \
  --classes RBC WBC Platelets --output-dir /tmp/demo

# 3: visualização com o componente, reaproveitando o detections.json salvo
# (salve o trecho Python abaixo como /tmp/demo/visualize.py, fora do repositório,
# e rode a partir da raiz do repositório: lido da entrada padrão, o pacote é encontrado)
uv run python - < /tmp/demo/visualize.py
```

```python
from mlops_workflows.artifacts.detection.detection_reference import DetectionReference
from mlops_workflows.artifacts.image.image_reference import ImageReference
from mlops_workflows.components.detection_visualization.detection_visualization_component import (
    DetectionVisualizationComponent,
)

image = ImageReference(name="input_image", location="/caminho/imagem.jpg")
detections = DetectionReference(name="detections", location="/tmp/demo/detections.json")
annotated = ImageReference(name="annotated_image", location="/tmp/demo/annotated.png")

component = DetectionVisualizationComponent(output_reference=annotated)
print(component.execute(component.prepare([image, detections])))
```

## Roteiro de apresentação (cerca de 3 minutos + demonstração)

1. **Legenda (20 s), no rodapé do diagrama 1.** Verde é `rc`, azul é PR aberto, laranja é experimental, cinza é o que falta. Seta contínua existe; tracejada é plano.
2. **Artefatos (30 s), camada ① do diagrama 1.** Tudo que circula é um artefato: referência + conteúdo, lido e gravado em arquivo local. Foi a primeira coisa construída.
3. **Componentes (40 s).** Interface única `prepare` → `execute`. O modelo é injetado, então trocar o YOLO por outro detector não muda o componente. Mostre que visualização e contagem só consomem o JSON de detecções.
4. **Abra a demonstração.** Rode os comandos acima e mostre `detections.json`, `class_counts.json` e `annotated.png`. Reforce: **foi encadeado à mão**.
5. **Estrutura do pipeline (40 s), volte ao diagrama 1.** O mesmo encadeamento escrito como dados: três `Step`, com `visualize` e `count` dependendo de `detect`. O `Pipeline` recusa nomes repetidos, dependências inexistentes e ciclos. Não há etapa de finalização: `visualize` e `count` são as etapas terminais.
6. **WorkflowRunner (30 s).** Executa as etapas prontas, uma por vez, cada uma com `Step.execute()`; para na primeira falha e confere que todas concluíram. Use a [execução do exemplo](pipeline-architecture.md#execução-do-exemplo).
7. **O que falta (30 s), camada ④ (cinza).** `PipelineSelector` e uma implementação de `PipelineRepository`, além das [quatro decisões pendentes](#decisões-pendentes-para-o-time). Feche com o estado dos PRs: quase tudo que é azul ainda precisa ser revisado e mesclado.

O diagrama 2 fica de apoio para perguntas técnicas.

## Diagrama 2 — Relações entre as principais classes

Fiel às assinaturas de `mlops_workflows/` em 02/12/2026, com a orquestração atualizada em 04/12/2026 (ADR 016). O estado de cada classe aparece na cor (mesma legenda do diagrama 1) e no estereótipo (`rc`, `PR n`, `experimental`, `esqueleto`); o estereótipo escreve `PR 12` sem `#`, que é um caractere especial nesse tipo de diagrama. Cada `*Reference` tem um `*Content` correspondente (por exemplo `ImageContent`), omitido para não poluir.

```mermaid
classDiagram
    direction LR

    class ArtifactReference {
        <<abstract · rc>>
        name: str
        location: str
        materialize() ArtifactContent
    }
    class ArtifactContent {
        <<abstract · rc>>
        data: object
        dematerialize(reference) str
    }
    class ImageReference {
        <<rc>>
    }
    class DetectionReference {
        <<rc>>
    }
    class TextReference {
        <<PR 6>>
    }
    class ClassCountReference {
        <<PR 8>>
    }

    class Component {
        <<abstract · rc>>
        prepare(input_artifacts: list[ArtifactReference]) object
        execute(prepared_data: object) list[ArtifactReference]
    }
    class ObjectDetector {
        <<interface · rc>>
        detect(image: ndarray) list[Detection]
    }
    class YoloDetector {
        <<rc>>
    }
    class ObjectDetectionComponent {
        <<rc>>
        detector: ObjectDetector
        output_reference: DetectionReference
    }
    class DetectionVisualizationComponent {
        <<PR 7>>
        output_reference: ImageReference
    }
    class ClassCountingComponent {
        <<PR 8>>
        classes: list[str] | None
        output_reference: ClassCountReference
    }
    class VisualQuestionAnswerer {
        <<interface · PR 7 · experimental>>
        answer(image: ndarray, question: str) str
    }
    class VisualQuestionAnsweringComponent {
        <<PR 7 · experimental>>
        answerer: VisualQuestionAnswerer
        output_reference: TextReference
    }
    class TextDetectionParsingComponent {
        <<PR 7 · experimental>>
        parser: TextDetectionParser
        output_reference: DetectionReference
    }

    class Step {
        <<BaseModel frozen · PR 12>>
        step_name: str
        component: Component
        depends_on: tuple[str, ...]
        input_artifacts: tuple[ArtifactReference, ...]
        output_artifacts: tuple[ArtifactReference, ...]
        execute() list[ArtifactReference]
    }
    class Pipeline {
        <<BaseModel frozen · PR 12>>
        pipeline_id: str
        steps: tuple[Step, ...]
    }

    class Event {
        <<BaseModel · event/ · VISRES-303 · sem uso>>
        pipeline_id: str
        sensor_data: InstanceOf[ArtifactReference]
        shop_id: str
        sensor_id: str
    }
    class PipelineRepository {
        <<interface · rc · sem implementação>>
        get_by_id(pipeline_id) Pipeline
    }
    class WorkflowRunner {
        <<sem estado · feature/workflow-runner>>
        run(pipeline) None
    }
    class PipelineSelector {
        <<esqueleto>>
        execute(event) Pipeline
    }

    ArtifactReference ..> ArtifactContent : materialize()
    ArtifactContent ..> ArtifactReference : dematerialize(reference)
    ImageReference --|> ArtifactReference
    DetectionReference --|> ArtifactReference
    TextReference --|> ArtifactReference
    ClassCountReference --|> ArtifactReference

    ObjectDetectionComponent --|> Component
    DetectionVisualizationComponent --|> Component
    ClassCountingComponent --|> Component
    VisualQuestionAnsweringComponent --|> Component
    TextDetectionParsingComponent --|> Component
    YoloDetector ..|> ObjectDetector
    ObjectDetectionComponent o-- ObjectDetector : injetado
    VisualQuestionAnsweringComponent o-- VisualQuestionAnswerer : injetado
    Component ..> ArtifactReference : lê e devolve

    Pipeline "1" *-- "1..*" Step : steps
    Step --> "1" Component : component
    Step --> "0..*" ArtifactReference : entradas e saídas
    WorkflowRunner ..> Pipeline : lê as etapas
    WorkflowRunner ..> Step : execute()

    Event --> ArtifactReference : sensor_data
    PipelineRepository ..> Pipeline : get_by_id
    PipelineSelector ..> Event : lê
    PipelineSelector ..> PipelineRepository : consultará
    PipelineSelector ..> WorkflowRunner : iniciará

    style ArtifactReference fill:#d4edda,stroke:#2e7d32,color:#1b3d20
    style ArtifactContent fill:#d4edda,stroke:#2e7d32,color:#1b3d20
    style ImageReference fill:#d4edda,stroke:#2e7d32,color:#1b3d20
    style DetectionReference fill:#d4edda,stroke:#2e7d32,color:#1b3d20
    style Component fill:#d4edda,stroke:#2e7d32,color:#1b3d20
    style ObjectDetector fill:#d4edda,stroke:#2e7d32,color:#1b3d20
    style YoloDetector fill:#d4edda,stroke:#2e7d32,color:#1b3d20
    style ObjectDetectionComponent fill:#d4edda,stroke:#2e7d32,color:#1b3d20
    style Event fill:#d4edda,stroke:#2e7d32,color:#1b3d20
    style TextReference fill:#dbe9fb,stroke:#1f5fae,color:#0d2a4d
    style ClassCountReference fill:#dbe9fb,stroke:#1f5fae,color:#0d2a4d
    style DetectionVisualizationComponent fill:#dbe9fb,stroke:#1f5fae,color:#0d2a4d
    style ClassCountingComponent fill:#dbe9fb,stroke:#1f5fae,color:#0d2a4d
    style Step fill:#dbe9fb,stroke:#1f5fae,color:#0d2a4d
    style Pipeline fill:#dbe9fb,stroke:#1f5fae,color:#0d2a4d
    style WorkflowRunner fill:#dbe9fb,stroke:#1f5fae,color:#0d2a4d
    style VisualQuestionAnswerer fill:#fde5c8,stroke:#c26a00,color:#4a2900
    style VisualQuestionAnsweringComponent fill:#fde5c8,stroke:#c26a00,color:#4a2900
    style TextDetectionParsingComponent fill:#fde5c8,stroke:#c26a00,color:#4a2900
    style PipelineRepository fill:#eeeeee,stroke:#888888,color:#444444,stroke-dasharray:5 4
    style PipelineSelector fill:#eeeeee,stroke:#888888,color:#444444,stroke-dasharray:5 4
```

Nas relações, os verbos no futuro ("consultará", "usará") indicam ligações que só existem nas assinaturas dos esqueletos.

## Como as camadas se ligam

1. **Como um Pipeline é definido.** `Pipeline(pipeline_id, steps)` é um modelo Pydantic estrito e imutável. Na criação ele recusa identificador vazio, pipeline sem etapas, nomes repetidos, dependências fora do pipeline e ciclos. A ordem de declaração é livre. Verificado (PR #12). Veja [pipeline](../references/pipeline.md).
2. **Como Steps referenciam Components.** Cada `Step` guarda a **instância** de um `Component` já construída, com o modelo e o destino de saída (`output_reference`) injetados no construtor do componente. Verificado (PR #12).
3. **Como as dependências são representadas.** `depends_on` é uma tupla com os **nomes** das etapas das quais esta depende, não objetos `Step` ([ADR 012](../adr/012-pipeline-structure-validation.md)). Verificado.
4. **Como as etapas disponíveis são identificadas.** O `WorkflowRunner` escolhe as etapas ainda não iniciadas cujas dependências estão todas concluídas, na ordem de declaração, com o andamento guardado em conjuntos locais de nomes. Verificado em 04/12/2026 (`feature/workflow-runner`). Até então, isso cabia ao `StepSelector` (PR #13), removido pelo [ADR 016](../adr/016-step-execution-and-workflow-runner.md). Veja [WorkflowRunner e execução das etapas](../references/workflow-runner.md).
5. **Como os componentes consomem e produzem artefatos.** `prepare()` recebe referências e as materializa; `execute()` grava o resultado com `dematerialize()` e devolve a referência gravada. Hoje a passagem de uma etapa para a outra acontece porque a saída de uma e a entrada da outra são **a mesma referência** (o mesmo caminho em disco). Nada confere isso automaticamente. Verificado no código e na demonstração.
6. **Como funciona a persistência.** Cada classe de conteúdo grava o seu formato no caminho de `location` (PNG/JPG com OpenCV, JSON com Pydantic ou `json`, texto UTF-8, vídeo com `cv2.VideoWriter`), criando as pastas que faltam. Cada referência lê do mesmo caminho e valida o conteúdo. Não há repositório de artefatos, versionamento nem armazenamento remoto. Verificado.
7. **Como o WorkflowRunner coordena a execução.** Verificado em 04/12/2026 ([ADR 016](../adr/016-step-execution-and-workflow-runner.md)):
   - escolhe as etapas prontas;
   - marca cada uma como iniciada e a executa com `Step.execute()`, que chama `prepare` → `execute` e confere as saídas contra `output_artifacts`;
   - marca a etapa como concluída e repete;
   - na primeira falha, levanta `StepExecutionError` com o nome da etapa e não inicia mais nenhuma.
8. **Como a conclusão é determinada sem um componente de finalização.** Ao fim do laço, o runner confere que o conjunto de etapas concluídas é o de todas as etapas do pipeline ([ADR 015](../adr/015-terminal-steps-without-finalization.md), item 9). Se faltar alguma, levanta `RuntimeError` com as que faltam. Verificado em 04/12/2026.

## Evolução da arquitetura

Baseada nos commits e PRs, conferidos no Git e com `gh` em 02/12/2026.

| Período | O que entrou | Evidência | Integração |
|---|---|---|---|
| 13–15/10/2026 | Contratos iniciais do domínio (`Event`, `Step`, `Pipeline` e esqueletos do orquestrador); ADR 001 com três diagramas; validação Pydantic no `Event` | `49fdc22` (13/10) e `ffb2054` (15/10) direto na `rc`; `3410e1a` e `6a30f8b` via PR #1 | `rc` (PR #1 mesclado em 15/10) |
| 26/10–06/11/2026 | Artefatos de imagem e vídeo; separação entre referência (`materialize`) e conteúdo (`dematerialize`) | `f7f2755`, `73b71a9`, `fbb17d7`, `6594793`; PR #2 | `rc` (mesclado em 06/11) |
| 09–11/11/2026 | Interface `Component` separada, detector ONNX, artefatos de detecção, `YoloDetector` genérico | `49e574d`, `666fbb5`, `b1b3c4f`, `c629973`; PR #3 | `rc` (mesclado em 19/11) |
| 19/11/2026 | Artefatos de texto e `ExecutionReport`; `Detection.conf` opcional; visualização, VQA experimental e parser de texto | `a81ba6f`, `367783f`, `68184f5` (PR #6); `68ea0c5`, `a7fdbe6`, `6d56b22` (PR #7); abertos em 27/11, na divisão do PR #4 | PR aberto |
| 19/11/2026 | Documentação no padrão OKF e validador | `fc4d0a2`; PR #5 | `rc` (mesclado em 01/12) |
| 19/11/2026 | Experimentos MIRAGE, Florence-2, Qwen3-VL e pipelines de ponta a ponta encadeados à mão | `6b50b34` (PR #9); `d3bf067`, `52e4938` (PR #10); `8f9b894` (PR #11) | PR aberto, experimental |
| 23/11/2026 | Contagem por classe (VISRES-337) | `e5c85da`, `95d2af6`; PR #8 | PR aberto |
| 26–27/11/2026 | `Step` e `Pipeline` validados na criação, com etapa de finalização num campo próprio (VISRES-305, [ADR 012](../adr/012-pipeline-structure-validation.md)) | `9810163`, `54a8bb4`; PR #12 | PR aberto |
| 01/12/2026 | `Step` e `Pipeline` em Pydantic ([ADR 014](../adr/014-pydantic-pipeline-layer.md)); finalização removida ([ADR 015](../adr/015-terminal-steps-without-finalization.md)) | `7530817`, `3bc400b`, `c688902`; PR #12 | PR aberto |
| 01/12/2026 | `StepSelector` (VISRES-308, [ADR 013](../adr/013-step-selection.md)) | `3efcde2`, `529d428`; PR #13 | PR aberto |
| 04/12/2026 | `Step.execute()` e `WorkflowRunner`; `StepSelector` e `ComponentExecutor` removidos (VISRES-309 e VISRES-307, [ADR 016](../adr/016-step-execution-and-workflow-runner.md)) | branch `feature/workflow-runner`, commit `e17aa11` | PR #16 (aberto) |

**O que essa sequência mostra:**

- **Artefatos e componentes são a base do pipeline.** O ADR 001 já desenhava o orquestrador em outubro, mas o que foi construído primeiro foi a camada de dados (artefatos) e a de processamento (componentes). Sem eles, um `Step` não teria o que referenciar. Por isso a demonstração de hoje roda sem orquestrador.
- **`Step` e `Pipeline` transformam o encadeamento manual em dados.** O que o script faz à mão (qual componente, em que ordem, com quais arquivos) passa a ser uma estrutura validada. A versão da `rc` ainda é a dataclass original, com `depends_on: list[Step]`; a versão nova, com nomes e validação, está só no PR #12.
- **O `StepSelector` foi a primeira peça da orquestração:** respondia "o que pode começar agora?" sem executar nada e sem guardar estado. Em 04/12/2026, um experimento mostrou que o runner faz essa seleção numa compreensão de lista e que o `Step` pode executar o próprio componente; o `StepSelector` e o `ComponentExecutor` foram removidos ([ADR 016](../adr/016-step-execution-and-workflow-runner.md)).
- **Por que não existe mais etapa de finalização.** O ADR 001 previa um componente de finalização, e o ADR 012 o guardava num campo `finalization`, exigindo que todas as etapas chegassem até ele. Com isso, o pipeline de exemplo precisava de uma etapa simulada só para juntar visualização e contagem. O [ADR 015](../adr/015-terminal-steps-without-finalization.md) (01/12/2026) removeu o campo: um pipeline pode ter várias etapas terminais, e "terminar só depois de tudo" passou a ser responsabilidade do `WorkflowRunner`, que é quem acompanha o andamento. Uma finalização real, se um dia existir, será uma etapa comum.

## O que falta para a execução genérica ponta a ponta

Tudo abaixo é **proposta**; nada foi implementado. As tarefas do Jira são as sugeridas no [handoff](../handoff.md). Atualização de 04/12/2026: o `ComponentExecutor` (VISRES-307) e o `WorkflowRunner` (VISRES-309) saíram desta lista, porque o `Step.execute()` e o runner foram implementados ([ADR 016](../adr/016-step-execution-and-workflow-runner.md)); os PRs #12 e #13 já foram mesclados, e falta revisar e versionar a `feature/workflow-runner`.

| Falta | Papel | Tarefa |
|---|---|---|
| Revisar e mesclar a pilha de PRs | Levar à `rc` os componentes que faltam e a `feature/workflow-runner` | PRs #6–#8; PR da `feature/workflow-runner` |
| Uso do `Event` | Ligar o pedido (`sensor_data`) às entradas da primeira etapa. Atualização de 07/12/2026: a VISRES-303 só organizou e validou o `Event` ([evento de entrada](../references/event.md)); esta ligação continua sem tarefa | — |
| Implementação de `PipelineRepository` | Fornecer a definição (`PipelineBuilder`, desde 10/12/2026) pelo `pipeline_id`. Atualização de 17/12/2026: implementado no MongoDB pela Pipeline API, e a definição passou a ser declarativa ([ADR 025](../adr/025-declarative-pipeline-definitions.md)) | VISRES-306 |
| Dono das saídas de cada execução | Decidir quem guarda as saídas por execução: componente, `Step` ou runner | VISRES-304 |
| `PipelineSelector` | Receber o `Event`, buscar o pipeline e iniciar o runner | VISRES-310 |

## Decisões pendentes para o time

Registradas em [riscos e decisões em aberto](../references/risks-and-open-questions.md#perguntas-pendentes). **Atualização de 10/12/2026:** as decisões 1–3 foram tomadas e implementadas na `feature/definicao-execucao` ([ADR 018](../adr/018-data-flow-validated-on-construction.md) e [ADR 019](../adr/019-pipeline-definition-and-execution.md)): o componente é a fonte única das saídas, o `Pipeline` confere o fluxo de dados na criação, e o `PipelineBuilder` monta um `Pipeline` por execução, com o `sensor_data` como entrada e um diretório exclusivo. A decisão 4 continua aberta.

1. **Quem define o destino das saídas.** O componente recebe `output_reference` no construtor, e o `Step` também declara `output_artifacts`. Desde 04/12/2026, `Step.execute()` confere se os dois coincidem, mas só depois da escrita e só entre instâncias diferentes ([ADR 016](../adr/016-step-execution-and-workflow-runner.md)); a fonte dupla continua.
2. **Como os artefatos passam de uma etapa para a outra.** Só funciona porque as etapas compartilham as mesmas instâncias de referência; o `Pipeline` não confere se as entradas de uma etapa são saídas de outra.
3. **Como o `Event.sensor_data` chega à primeira etapa.** O `Step` é imutável e compartilhado entre execuções, e os caminhos dos artefatos ficam fixos na definição. Cada evento traz uma imagem diferente, e isso ainda não tem solução.
4. **Execução distribuída.** O `StepSelector` reconhecia as etapas pela própria instância do objeto (`is`), o que impedia reconstruir o andamento em outro processo ou máquina sem a mesma instância do pipeline ([ADR 013](../adr/013-step-selection.md)). Desde 04/12/2026, o runner guarda o andamento em memória, por nome, dentro de uma única chamada, e executa em sequência. Execução distribuída e concorrente continuam **sem decisão** ([ADR 016](../adr/016-step-execution-and-workflow-runner.md)).

## Divergências encontradas em 02/12/2026

Os ADRs são documentos temporais e não foram reescritos; as divergências ficam registradas aqui.

- **`ComponentExecutor`:** o código tem `execute(component, input_artifacts)`, e o [modelo de classes do ADR 001](class-model.md) tem `execute(component, contents)`. Removido em 04/12/2026 (ADR 016); a divergência deixou de existir no código.
- **Número mínimo de etapas:** o [modelo de classes do ADR 001](class-model.md) mostra `Pipeline --> "2..*" Step`; o código aceita uma etapa ou mais.
- **Status do [ADR 012](../adr/012-pipeline-structure-validation.md):** a linha de status ainda diz que o código "não foi commitado"; ele foi versionado no PR #12 em 27/11/2026, como dizem os ADRs 014 e 015.
- **`rc` ainda tem o modelo antigo:** o `domain.py` da `rc` define `Step` e `Pipeline` como dataclasses com `depends_on: list[Step]` e mantém um esqueleto de `StepSelector`. A versão nova só existe nos PRs #12 e #13. (Superado: os dois PRs foram mesclados, conferido em 04/12/2026.)
- **`ObjectDetectionComponent.prepare` devolve `np.ndarray`**, e não um `ImageContent`, contra a convenção do [ADR 002](../adr/002-prepare-returns-artifact-contents.md). Já registrado como mecanismo transitório.
- **Validação manual nos componentes:** eles ainda conferem tipos com `isinstance`/`TypeError`, contra a regra do Pydantic do `CLAUDE.md`. Já registrado como pendência.
- **Atualização de 10/12/2026:** as duas divergências acima foram resolvidas pelo [ADR 017](../adr/017-declared-component-contract.md): o `prepare` devolve `ImageContent` e os componentes validam com Pydantic.
- **`PipelineSelector.execute`:** a docstring diz "find a pipeline, run its workflow, and return the pipeline", acumulando busca e disparo da execução numa só operação, como no ADR 001. Vale rever junto com a VISRES-310.

## Relação com os outros diagramas

- [Arquitetura atual do pipeline](pipeline-architecture.md): detalhe de `Pipeline`, `Step` e `WorkflowRunner`, com a execução do exemplo (atualizado em 04/12/2026).
- [Pipeline atual e fluxo-alvo](current-pipeline.md): fluxos de componentes de 17–23/11/2026 e o fluxo-alvo do MIRAGE.
- Diagramas do ADR 001 ([fluxo](workflow-flow.md), [classes](class-model.md), [sequência](execution-sequence.md)): arquitetura **proposta** em outubro, preservada como registro histórico, com notas de divergência.

Os blocos Mermaid desta página foram renderizados e inspecionados em 02/12/2026 com o `@mermaid-js/mermaid-cli` 11.12.0, instalado fora do projeto. A renderização no GitHub não foi conferida; as cores do diagrama de classes usam `style` por classe, recurso do Mermaid 11. Os blocos alterados em 04/12/2026 **não** foram renderizados de novo: o Mermaid CLI de 02/12/2026 não existe mais, e o ambiente não tem renderizador nem navegador headless. Houve só revisão manual da sintaxe.
