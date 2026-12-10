---
type: Reference
title: ObjectDetectionComponent
description: Adaptação entre artefato de imagem, algoritmo de inferência e artefato JSON.
tags:
- detection
- component
- di
status: draft
generated:
  by: human:iago.pirone
  at: "2026-11-18T08:28:27-03:00"
evidence_basis: [verified]
sources:
- id: local-checkout
  resource: Checkout local em feature/integracao-mirage (HEAD d0fb7f2 + alterações não commitadas), inspecionado e testado em 17/11/2026
  title: Código, testes e execuções locais
- id: conversation
  resource: Relatos de desenvolvimento e decisões do usuário, 10–17/11/2026
  title: Evidências da conversa de desenvolvimento
---

# Contrato

Arquivo: `mlops_workflows/components/object_detection/object_detection_component.py` (commit `c629973`).

O construtor recebe, validado por `@validate_call` estrito ([ADR 017](../adr/017-declared-component-contract.md)):
- `detector: ObjectDetector`: a dependência injetada que implementa `detect(image)`;
- `output_reference: DetectionReference`: o destino do JSON.

Tipo errado em qualquer um gera `pydantic.ValidationError`.

**Contrato declarado:** `input_types = (ImageReference,)` e `output_artifacts = (output_reference,)`.

## `prepare(input_artifacts)`

- Confere as entradas com `validate_inputs`: exatamente um `ImageReference`; senão `ValidationError`.
- Retorna **`ImageContent`** desde 10/12/2026, seguindo o [ADR 002](../adr/002-prepare-returns-artifact-contents.md). Antes devolvia o `np.ndarray` cru; a mudança foi aprovada no item 6 do roteiro de melhorias.
- `examples/demo_detection.py` e o teste com ONNX real foram ajustados para usar `.data`.

## `execute(prepared_data)`

- Exige um `ImageContent` (`TypeAdapter`); senão `ValidationError`.
- Chama `self.detector.detect(prepared_data.data)`, cria `DetectionContent(data=detections)`, salva o JSON em `output_reference` e retorna `[output_reference]`.

## Testes

- 8 unitários com `FakeDetector`, inclusive a declaração de entradas e saídas e a recusa de dependências inválidas no construtor.
- 1 de integração com ONNX real, pulado se as variáveis `DETECTION_MODEL_PATH` e `DETECTION_IMAGE_PATH` não estiverem definidas.
- Esse teste passou em 17/11/2026 com `best.onnx` (YOLO11n: RBC, WBC, Platelets). Executado de novo em 10/12/2026, depois da mudança para `ImageContent`: passou (2 passed, 535 deselected, com `-m real_model`).
