---
type: ADR
title: "ADR 023 — class_names conferido com os metadados do ONNX"
description: O YoloDetector compara o class_names configurado com os nomes dos metadados do modelo ao carregá-lo e recusa qualquer diferença de nome ou de ordem; sem class_names, o comportamento não muda; a API continua sem carregar o modelo.
tags:
- adr
- yolo
- onnx
- detector
- validation
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-15T09:59:19-03:00"
evidence_basis: [approved, verified]
---

# ADR 023 — `class_names` conferido com os metadados do ONNX

- **Status:** Aceito. Pedido e aprovado pelo usuário em 15/12/2026, que é a justificativa exigida pelo `CLAUDE.md` para alterar o YOLO. Implementado na branch `feature/dois-workers-api`.
- **Relaciona-se com:** [ADR 022](022-two-workers-crud-api.md) (o cadastro da API leva a configuração do detector).

## Contexto

- O `YoloDetector` usa o índice de classe do modelo como posição em `class_names`. Até aqui, um `class_names` informado **substituía** os metadados sem conferência.
- No teste manual de 15/12/2026 ([worker](../references/worker.md#teste-manual-de-ponta-a-ponta-15122026)), um cadastro com `["Platelets", "RBC", "WBC"]` rotulou as hemácias como plaquetas, sem erro, enquanto o `best.onnx` guarda `{0: 'RBC', 1: 'WBC', 2: 'Platelets'}` (lido em 15/12/2026).

## Decisão

1. Ao carregar o modelo, o detector **sempre** lê os nomes dos metadados (`_read_metadata_class_names`, a mesma leitura de antes extraída para um método).
2. Com `class_names` informado e metadados presentes, nomes e ordem precisam ser **idênticos**; senão, `ValueError` com as duas listas.
3. Com `class_names` e sem a entrada `names` nos metadados, vale o `class_names` (como antes).
4. Sem `class_names`, nada muda: valem os metadados, e a ausência deles é erro.
5. A API **não** carrega o modelo: continua só com o CRUD. O erro aparece quando o Worker 2 cria o detector, dentro do `builder_factory`, e a execução termina `failed` com a mensagem no campo `error`. **Verificado** por `test_class_names_out_of_metadata_order_fail_the_execution` (`tests/integration/worker/test_execution_handler.py`, fábrica e detector reais, sessão ONNX simulada) e pela repetição do teste manual com os serviços reais ([worker](../references/worker.md#teste-manual-de-ponta-a-ponta-15122026)).

## Alternativas consideradas

- **Conferir na API, no cadastro:** daria o erro mais cedo, mas exigiria abrir o ONNX na API, contra a regra de que ela só faz CRUD. Recusada pelo usuário.
- **Ignorar `class_names` quando houver metadados:** esconderia a configuração do usuário sem aviso; um erro explícito é mais claro.
- **Um validador Pydantic no `YoloDetectorConfig`:** a regra depende do modelo carregado, que o Pydantic não alcança. Por isso a validação é manual, no construtor (exceção prevista na regra do Pydantic do `CLAUDE.md`).

## Consequências e limitações

- **Mudança de comportamento:** com `class_names` informado, metadados `names` ilegíveis agora levantam `ValueError`; antes eram ignorados. Nenhum código versionado passava `class_names` (conferido com `git grep` em 15/12/2026).
- A API ainda aceita (201) um cadastro com a ordem errada; o erro só aparece na primeira execução.
- Testes: 9 casos unitários novos em `test_yolo_detector.py`, 1 `real_model` com o ONNX real (ordem dos metadados aceita, ordem invertida recusada) e 1 do Worker 2 (execução `failed` com a mensagem).
