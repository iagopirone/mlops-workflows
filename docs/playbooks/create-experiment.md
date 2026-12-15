---
type: Playbook
title: "Criar um experimento"
description: Ciclo completo para verificar se um modelo, hipótese ou abordagem funciona, da hipótese e do critério de sucesso até a decisão de promover, continuar ou descartar.
tags:
- playbook
- experiments
- models
- evaluation
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-01T15:18:03-03:00"
evidence_basis: [verified, approved, proposal]
---

# Criar um experimento

Use este playbook quando a pergunta for **"isto funciona?"**: um modelo novo, uma hipótese (por exemplo, "o MIRAGE devolve caixas confiáveis") ou uma abordagem diferente. Um experimento **não** é um componente: fica em `experiments/<nome>/`, isolado do pacote `mlops_workflows/`, até que uma decisão o promova ou o descarte.

Exemplos reais: MIRAGE ([referência](../references/mirage.md), [avaliador](../references/mirage-evaluation.md)), Florence-2 ([referência](../references/florence2.md), [relatório](../reports/2026-11-18-florence2-cpu-poc.md)), Qwen3-VL ([referência](../references/qwen3vl.md), [relatório](../reports/2026-11-18-qwen3vl-cpu-poc.md), [plano de avaliação](../plans/2026-11-18-plan-qwen3vl-bccd-evaluation.md)) e os pipelines de ponta a ponta ([relatório e drivers](../references/artifact-execution-report.md)).

## Legenda

Cada item abaixo diz de onde vem:

- **[regra]**: aprovada e registrada no `CLAUDE.md` da raiz, numa [invariante](../references/invariants.md) ou num ADR. Não pode ser quebrada sem decisão nova.
- **[convenção]**: padrão observado nos experimentos existentes (verificado no código ou nas páginas técnicas), sem decisão formal. Siga, a menos que haja motivo; se divergir, registre o porquê.
- **[proposta]**: sugestão deste playbook (01/12/2026), **ainda não aprovada**. Serve de ponto de partida para a decisão do usuário.

> **Atualização de 15/12/2026:** quando este playbook foi escrito (01/12/2026, na `feature/experimento-mirage`), só `experiments/mirage/` tinha código naquela branch. Desde a integração da `rc` (PR #14), os quatro experimentos (`mirage`, `florence2`, `qwen3vl` e `e2e`) estão versionados, com código, testes, READMEs e `.gitignore`. Os caminhos citados abaixo foram conferidos com `git ls-files` em 15/12/2026. A exceção é `experiments/e2e/data/BCCD_Dataset-d272fb1.SHA256SUMS`: um arquivo local de dados, que fica fora do Git por regra.

## 1. Hipótese e critério de sucesso

1. Escreva a hipótese numa frase testável. Exemplo: "o Qwen3-VL-2B localiza glóbulos brancos no BCCD com revocação comparável à do YOLO". **[convenção]** (seção 1 do [plano do Qwen3-VL no BCCD](../plans/2026-11-18-plan-qwen3vl-bccd-evaluation.md))
2. Defina **antes de rodar** o que conta como sucesso, inconclusivo ou fracasso, e contra qual referência (por exemplo, o YOLO nas mesmas imagens). **[proposta]** Os experimentos atuais usaram leituras como "E8: inconclusivo", mas o critério não foi fixado por escrito antes de cada execução.
3. Separe o que é **hipótese** do que já foi **verificado**. "JSON bem formado" não é "localização correta" ([ADR 005](../adr/005-strict-json-text-detection-parsing.md)). **[regra]**

## 2. Plano e aprovação

- Ciclo obrigatório: **planejar → aprovação → executar → validar → documentar** ([I16, I18](../references/invariants.md); [documentar uma mudança](document-a-change.md)). **[regra]**
- Apresente o plano antes de qualquer instalação, download ou execução. Instalar dependências, baixar pesos ou mudar versões do ambiente exige aprovação explícita ([I17](../references/invariants.md)). **[regra]**
- Para experimentos com mais de uma etapa, registre o plano em `docs/plans/YYYY-MM-DD-plan-<slug>.md`, com: o que já existe e será reutilizado, seleção dos dados, execução, medidas, riscos, custo computacional, código a escrever e **decisões pendentes** numeradas (Q1, Q2…). **[convenção]** (estrutura do [plano do Qwen3-VL no BCCD](../plans/2026-11-18-plan-qwen3vl-bccd-evaluation.md))
- Decisões tomadas durante o experimento entram no próprio plano como "Atualização de DD/MM/AAAA" ([diretrizes](../references/okf-guidelines.md)). **[regra]**

## 3. Estrutura da pasta

Estrutura observada **[convenção]**:

```text
experiments/<nome>/
├── README.md            # ambiente, procedência, comandos (da raiz do repositório)
├── .gitignore           # .venv/, models/, bin/, data/, outputs/, __pycache__/
├── run_<nome>.py        # executor: roda no ambiente isolado
├── <nome>_detections.py # adaptador da saída bruta para DetectionContent (se houver)
├── render.py            # conversão e visualização, no ambiente do projeto
├── requirements.txt     # + requirements.lock.txt, se houver venv próprio
├── tests/               # testes sintéticos, sem carregar o modelo
└── ruff.toml            # só se o alvo de Python for diferente do projeto
```

- O executor roda no ambiente isolado; o adaptador e o `render.py` rodam no ambiente do projeto e reutilizam componentes existentes (por exemplo, o `DetectionVisualizationComponent`). **[convenção]** ([Florence-2](../references/florence2.md), [Qwen3-VL](../references/qwen3vl.md))
- Um executor sem dependências de terceiros usa só a biblioteca padrão (`run_poc.py`, `run_qwen.py`). Para o MIRAGE isso é regra ([I14](../references/invariants.md)); para os demais, **[convenção]**.
- `ruff.toml` aninhado só quando o alvo de Python difere (o MIRAGE exige 3.10). **[convenção]** ([mecanismos transitórios](../references/transitional-mechanisms.md))
- Não altere componentes de produção dentro de um experimento ("Nenhum componente de produção foi alterado"). **[regra]** para YOLO, `ObjectDetectionComponent` e `DetectionVisualizationComponent` (`CLAUDE.md`); **[convenção]** para os demais.

### Git: o que fica fora

- Pesos, binários, dados baixados, ambientes e saídas **ficam fora do Git**. **[regra]** (`CLAUDE.md`)
- **Dado pesado vai para o `.gitignore`. [regra]** (decisão do usuário, 01/12/2026). Desde 01/12/2026 o `.gitignore` da **raiz** cobre, para qualquer experimento atual ou futuro: `experiments/*/{models,bin,data,inputs}/`, `.venv/`, `outputs/`, `__pycache__/` e os formatos `*.onnx`, `*.gguf`, `*.safetensors`, `*.pt`, `*.pth`, `*.ckpt`, `*.tar.gz` e `*.zip`.
- Guarde pesos em `models/`, binários em `bin/`, dados baixados em `data/` e saídas em `outputs/`. Se o experimento gerar outro tipo de dado pesado, acrescente o padrão ao `.gitignore` da raiz antes do primeiro download. O `.gitignore` próprio de cada experimento (mirage, florence2, qwen3vl, e2e) continua válido, mas não é mais necessário. **[convenção]**
- Confira antes do primeiro download com `git check-ignore`:

  ```bash
  git check-ignore -v experiments/<nome>/models experiments/<nome>/outputs experiments/<nome>/.venv
  git status --short experiments/<nome>/   # nada de pesos ou saídas aqui
  ```

## 4. Ambiente isolado

- Modelo com dependências próprias roda em ambiente isolado: `experiments/<nome>/.venv`, conda ou binário próprio. **Nunca** no `.venv` principal e **nunca** no `pyproject.toml` ([I13](../references/invariants.md), [ADR 004](../adr/004-mirage-out-of-process.md), `CLAUDE.md`). **[regra]**
- Exemplos reais **[convenção]**:
  - Florence-2: `venv` próprio, `torch` só CPU, `requirements.txt` + `requirements.lock.txt`;
  - Qwen3-VL: binário oficial do llama.cpp com digest conferido, executor só com biblioteca padrão rodado por `/usr/bin/python3`;
  - MIRAGE: conda com Python 3.10, numa máquina com GPU (nunca instalado aqui).
- Registre versões, hardware e memória livre no relatório. **[convenção]**

## 5. Pesos e dados

- Só com aprovação ([I17](../references/invariants.md)). **[regra]**
- **[convenção]** (Florence-2, Qwen3-VL, BCCD):
  - fonte oficial, **revisão fixada** (commit ou tag), licença conferida;
  - só a lista explícita de arquivos necessários;
  - SHA-256 conferido contra o publicado e **verificado de novo antes de cada execução** (o `run_qwen.py` recusa rodar se mudar);
  - inferência offline (`HF_HUB_OFFLINE=1`) e cache de código remoto dentro do experimento;
  - código remoto revisado antes de carregar (sem rede, subprocesso, `eval`/`exec`, pickle);
  - dados baixados com SHA-256 de cada arquivo (por exemplo, `experiments/e2e/data/BCCD_Dataset-d272fb1.SHA256SUMS`).
- Dados de avaliação **[convenção]**: congele a seleção **antes** de qualquer predição, registre exclusões e substituições, e verifique vazamento entre treino e teste (seção 2 do [plano do Qwen3-VL no BCCD](../plans/2026-11-18-plan-qwen3vl-bccd-evaluation.md)).

## 6. Execução com teto de memória

- Inferência local pesada roda com teto de memória e sem swap **[regra]** (`CLAUDE.md`):

  ```bash
  systemd-run --user --scope -p MemoryMax=3584M -p MemorySwapMax=0 -- \
    /usr/bin/python3 experiments/<nome>/run_<nome>.py --output-dir experiments/<nome>/outputs/<run-id> ...
  ```

  O valor de `MemoryMax` depende do modelo e da máquina (3584M é o do [Qwen3-VL](../references/qwen3vl.md)).
- O executor **recusa rodar** fora de um escopo com `MemoryMax` e `MemorySwapMax=0` (lê `memory.max` e `memory.swap.max` do cgroup), como o `run_qwen.py`. **[convenção]**
- **[convenção]**:
  - uma pasta por execução em `outputs/<run-id>/`, com saída bruta preservada, `run.json` (parâmetros, versões, tempos) e `SHA256SUMS`;
  - um **piloto** pequeno antes da execução completa ([piloto](../reports/2026-11-18-qwen3vl-bccd-pilot.md));
  - cada configuração muda **uma** variável por vez (configurações nomeadas do `run_qwen.py`);
  - uma execução não autorizada é interrompida e **preservada** com marcação (`INTERRUPTED-not-authorized`), fora da análise, nunca apagada.
- Resultados de experimentos vêm **só de modelos reais**; simuladores `Fake*` ficam nos testes ([ADR 009](../adr/009-execution-report-artifact.md), `CLAUDE.md`). **[regra]**

## 7. Adaptador e saídas

- **Nunca inventar** coordenadas, classes ou confiança ([I7](../references/invariants.md)); sem confiança, `conf=None` ([ADR 003](../adr/003-nullable-detection-confidence.md)). **[regra]**
- Respostas textuais só viram detecções pelo `TextDetectionParser`: JSON puro, convenção de coordenadas explícita, rejeição total se algum item for inválido ([I11](../references/invariants.md), [ADR 005](../adr/005-strict-json-text-detection-parsing.md)). **[regra]**
- **Divergência em aberto (verificada em 01/12/2026):** o Florence-2 e o Qwen3-VL usam adaptadores próprios (`florence_detections.py`, `qwen_detections.py`), e não o `TextDetectionParser`, porque o formato de saída é outro (`<loc_N>`, `bbox_2d` em 0–1000). Não há ADR que autorize essa exceção à I11. **Um experimento novo usa o `TextDetectionParser`**; um adaptador próprio exige aprovação do usuário e, se aprovado, um ADR que ajuste a I11.
- Princípios comuns aos adaptadores existentes **[convenção]**:
  - convenção de coordenadas passada **explicitamente** e verificada numa execução real antes de ser usada;
  - rejeição da resposta inteira se algum item for inválido; texto cortado ou malformado é `invalid_output`;
  - não troca x1/x2, não corta coordenadas, não mapeia rótulos;
  - origem da classe registrada (`class_source`: `model` ou `prompt`).
- Estados de saída distinguem falha de infraestrutura, resposta inválida, sem detecções e detecções produzidas (no relatório: `infrastructure_failure`, `invalid_response`, `succeeded`; nos `summary.json`: `error`, `invalid_output`, `no_detections`, `detections`). **[regra]** para o `ExecutionReport` ([ADR 009](../adr/009-execution-report-artifact.md)); **[convenção]** para os `summary.json`.
- O `ExecutionReport` não foi usado em todo experimento (as provas de conceito do Florence-2 e do Qwen3-VL não o usaram). **[convenção]**
- Quando usado, `ModelIdentity.kind` aceita só `onnx_object_detector`, `mirage_official` e `llamacpp_gguf` (verificado em `mlops_workflows/artifacts/report/execution_report.py`). Um modelo de outro tipo exige estender o esquema, com aprovação e atualização do [ADR 009](../adr/009-execution-report-artifact.md), como na decisão Q2. **[regra]**

## 8. Testes

- Testes automatizados usam simuladores ou dados sintéticos; um teste com modelo real é **pulado** quando o modelo não está configurado ([I5](../references/invariants.md)). **[regra]** Por padrão, os testes do experimento **não carregam o modelo**. **[convenção]**
- Ficam em `experiments/<nome>/tests/`, **fora** de `testpaths = ["tests"]` do `pyproject.toml` ([suíte de testes](../references/test-suite.md)). **[convenção]** registrada em [mecanismos transitórios](../references/transitional-mechanisms.md)
- Acrescente a pasta ao comando de verificação do `CLAUDE.md` e a [testar localmente](test-locally.md). **[convenção]**
- Em `experiments/e2e`, um teste com modelo real só roda com `E2E_ALLOW_REAL_MODELS=1`, além dos caminhos (`experiments/e2e/tests/test_pipelines.py`). **[regra]** (`CLAUDE.md`, só para o e2e). Exigir uma variável de autorização explícita equivalente em todo experimento novo é **[proposta]**.

  ```bash
  uv run python -m pytest -q -rs experiments/<nome>/tests
  ```

## 9. Avaliação

- Compare com **anotações humanas**, usando o avaliador existente (`experiments/mirage/evaluate_detections.py`), sem duplicar lógica. **[convenção]** ([avaliador](../references/mirage-evaluation.md))
- Respostas inválidas ou ausentes contam como **FN** e **nunca** são excluídas; sem AP/mAP, porque não há confiança ([I15](../references/invariants.md), [ADR 006](../adr/006-offline-detection-evaluation.md)). **[regra]**
- Correspondência um-para-um **ótima** (húngaro), não gulosa; há modo independente de classe e matriz de confusão ([ADR 010](../adr/010-optimal-bipartite-matching.md)). **[regra]**
- A visão principal é `all_images`. `completed_inferences` (exclui só falhas de infraestrutura) e `valid_responses` são **visões adicionais**, nunca substitutas ([ADR 009](../adr/009-execution-report-artifact.md)). **[regra]**
- Avalie a referência (por exemplo, o YOLO) **nas mesmas imagens**. **[convenção]**

## 10. Relatório

Um relatório datado em `docs/reports/YYYY-MM-DD-<slug>.md` por execução relevante. **[regra]** ([documentar uma mudança](document-a-change.md))

Seções observadas **[convenção]** ([Florence-2](../reports/2026-11-18-florence2-cpu-poc.md), [Qwen3-VL](../reports/2026-11-18-qwen3vl-cpu-poc.md)):

- configuração e preparação (verificadas);
- problemas encontrados e contornos;
- tempo e memória (pico do cgroup, swap);
- saídas brutas reais e o que foi convertido;
- arquivos fora do Git, com o caminho do `SHA256SUMS`;
- viabilidade ou leitura, separando verificado, hipótese e limitação;
- próximos passos possíveis, **para decisão**.

Execuções posteriores entram como "Atualização de DD/MM/AAAA"; o texto anterior não é reescrito. **[regra]** ([diretrizes](../references/okf-guidelines.md))

## 11. Documentação

No mesmo ciclo, conforme o `CLAUDE.md` e [documentar uma mudança](document-a-change.md) **[regra]**:

| O quê | Onde |
|---|---|
| Plano aprovado | `docs/plans/YYYY-MM-DD-plan-<slug>.md` + `plans/index.md` |
| Como o experimento funciona hoje | `docs/references/<nome>.md` + `references/index.md` |
| O que foi observado | `docs/reports/YYYY-MM-DD-<slug>.md` + `reports/index.md` |
| Pasta nova | [estrutura do repositório](../references/repository-structure.md) |
| O experimento é provisório | linha em [mecanismos transitórios](../references/transitional-mechanisms.md) |
| Estado | [status](../references/status.md), `log.md`, `handoff.md` |
| Comandos de teste | `CLAUDE.md` (verificação), [testar localmente](test-locally.md), [suíte de testes](../references/test-suite.md) |
| Decisão nova (por exemplo, extensão do relatório) | ADR **e** documento vivo, na mesma mudança |

## 12. Decisão: promover, continuar ou descartar

**Toda esta seção é [proposta].** Hoje só existe o critério de saída genérico de [mecanismos transitórios](../references/transitional-mechanisms.md): "concluir a avaliação real e decidir o caminho; então mover para o pacote ou arquivar". A decisão é sempre do usuário.

- **Promover a componente**, quando:
  - houver avaliação real com anotações humanas, comparada com a referência nas mesmas imagens, e o critério do passo 1 tiver sido atingido;
  - estiver decidido como o modelo roda: no processo (dependências compatíveis com o ambiente principal) ou fora dele (mecanismo ainda não definido; [ADR 004](../adr/004-mirage-out-of-process.md));
  - houver aprovação do usuário e um ADR.

  Então siga [criar um adaptador de modelo](create-model-adapter.md) (e [criar um componente](create-component.md), se preciso), remova as linhas do experimento em mecanismos transitórios e atualize a estrutura do repositório.
- **Continuar**, quando o resultado for inconclusivo e houver uma variável concreta a testar (outra configuração, mais imagens, outra semente). Registre como "Atualização" no plano ou um plano novo.
- **Descartar ou arquivar**, quando o critério falhar ou o custo for inviável. Remova o código e as linhas de mecanismos transitórios na mesma mudança, marque a página de referência como `deprecated` e **mantenha** os relatórios e planos, que são temporais.

Não há limiares numéricos definidos para essa decisão.

## Checklist

```text
[ ] Hipótese em uma frase e critério de sucesso definidos antes de rodar
[ ] Plano apresentado e aprovado (docs/plans/ se houver várias etapas)
[ ] Aprovação explícita para instalar dependências e baixar pesos/dados
[ ] experiments/<nome>/ com README; pesos/binários/dados/saídas em models/, bin/, data/, outputs/ (ignorados pelo .gitignore da raiz)
[ ] git check-ignore confirma que pesos e saídas ficam fora do Git
[ ] Ambiente isolado; nada no .venv principal nem no pyproject.toml
[ ] Revisão fixada, licença conferida, SHA-256 verificado antes de cada execução
[ ] Dados de avaliação congelados antes das predições; vazamento verificado
[ ] Execução com systemd-run ... MemoryMax=... MemorySwapMax=0
[ ] Saída bruta, run.json e SHA256SUMS preservados em outputs/<run-id>/
[ ] Piloto antes da execução completa
[ ] Resultados só de modelos reais; Fake* só nos testes
[ ] Detecções via TextDetectionParser (adaptador próprio só com aprovação + ADR)
[ ] Sem coordenadas, classes ou confiança inventadas; conf=None se o modelo não der
[ ] Testes sintéticos em experiments/<nome>/tests, sem carregar o modelo
[ ] Teste com modelo real pulado quando não configurado (e2e: E2E_ALLOW_REAL_MODELS=1)
[ ] Pasta de testes acrescentada ao comando de verificação do CLAUDE.md
[ ] Avaliação: inválidas/ausentes como FN, correspondência ótima, sem AP/mAP
[ ] Referência avaliada nas mesmas imagens
[ ] Relatório em docs/reports/; referência em docs/references/<nome>.md
[ ] repository-structure, transitional-mechanisms, status, log e handoff atualizados
[ ] uv run python scripts/okf_lint.py, ruff check, ruff format --check, pytest
[ ] Decisão (promover, continuar ou descartar) levada ao usuário
```
