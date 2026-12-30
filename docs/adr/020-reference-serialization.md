---
type: ADR
title: "ADR 020 — Referências e eventos gravados com rótulo de tipo"
description: SerializedReference grava type, name e location e reconstrói a classe concreta por uma tabela; SerializedEvent grava o Event com o sensor_data nesse formato. Permite guardar eventos e saídas em JSON e, depois, no MongoDB.
tags:
- adr
- artifacts
- event
- worker
status: draft
generated:
  by: human:iago.pirone
  at: "2026-12-11T13:19:07-03:00"
evidence_basis: [approved, verified]
---

# ADR 020 — Referências e eventos gravados com rótulo de tipo

- **Status:** Aceito. Parte do plano do Worker aprovado pelo usuário em 11/12/2026 ([plano](../plans/2026-12-10-plan-worker-api-database.md)). Implementado e testado na branch `feature/worker`.
- **Afeta:** [contratos](../references/contracts.md), [worker](../references/worker.md).

## Contexto

- O worker lê o evento de cada execução de um armazenamento (arquivo JSON agora, MongoDB depois).
- `Event.sensor_data` é `InstanceOf[ArtifactReference]`, uma classe **abstrata**, em modo estrito. Um `{"name": ..., "location": ...}` gravado não diz qual classe reconstruir, então o evento gravado **não voltava a ser um objeto**.
- O mesmo vale para as saídas de cada execução, que também precisam ser gravadas.

## Decisão

1. **`SerializedReference`** (`mlops_workflows/artifacts/reference_serialization.py`), `BaseModel` estrito, `frozen`, `extra="forbid"`:
   - campos `type`, `name`, `location`;
   - `type` é um `Literal` com os seis rótulos: `image`, `video`, `detection`, `text`, `class_count`, `execution_report`;
   - **uma tabela** liga cada rótulo à classe concreta; `from_reference` recusa uma classe sem rótulo (`ValueError`), e `to_reference` reconstrói a classe e aplica de novo as validações dela.
2. **`SerializedEvent`** (`mlops_workflows/event/serialized_event.py`): o `Event` com `sensor_data: SerializedReference`; `from_event` e `to_event`.
3. As classes de referência e o `Event` **não mudam**.

## Alternativas

| Alternativa | Por que não |
|---|---|
| Campo `type` em cada classe de referência e união discriminada do Pydantic | Muda as seis classes e o `ArtifactReference`, que estão estáveis, só para resolver a gravação |
| Gravar o caminho completo da classe (`module.Class`) | Acopla os dados gravados à organização do código e permite instanciar classes arbitrárias a partir de dados externos |

## Consequências

- **Positivas:** o evento e as saídas fazem ida e volta por JSON sem perder a classe; as classes existentes não mudam; o formato serve para o MongoDB.
- **Negativas:** um tipo de referência novo precisa entrar na tabela (e no `Literal`); sem isso, gravar falha com `ValueError`, o que é intencional.
- **Testes:** `tests/unit/artifacts/test_reference_serialization.py` (ida e volta dos seis tipos, rótulo desconhecido, classe sem rótulo, campos extras, revalidação) e `tests/unit/event/test_serialized_event.py`.
